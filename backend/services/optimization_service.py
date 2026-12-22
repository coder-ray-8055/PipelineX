"""Validate AutoML provenance and publish separate optimization runs."""
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from uuid import uuid4

from backend.core import config
from backend.engines import automl, optimization
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.training_identity import fingerprint
from backend.schemas.automl import AutoMLRequest
from backend.schemas.optimization import Summary
from . import automl_service as baseline, dataset_service as datasets, version_service as versions
from . import optimization_worker
from . import evaluation_provenance as provenance

MAX_RUNS = 10
MAX_BYTES = 16_000_000


def current_run(dataset_id, version_id, sheet, source_id):
    run = baseline.get(dataset_id, version_id, sheet, source_id)
    directory = datasets.directory(dataset_id) / "automl" / source_id
    return run, directory


def eligible(run):
    return [candidate for candidate in run["candidates"] if candidate["id"] in {"linear", "forest"}
            and candidate["status"] == "complete" and candidate["mean"] is not None
            and len(candidate["fold_scores"]) == len(run["folds"])]


def options(dataset_id, version_id, sheet, source_id):
    with datasets.LOCK:
        run, _ = current_run(dataset_id, version_id, sheet, source_id)
        folds = len(run["folds"])
        return {"folds": folds, "max_trials": optimization.trial_limit(folds), "max_fits": optimization.MAX_FITS,
                "candidates": [{"id": item["id"], "name": item["name"],
                                "space": optimization.choices(run["task"], item["id"])} for item in eligible(run)]}


def snapshot(dataset_id, version_id, sheet, run, directory):
    source_request = AutoMLRequest(preparation_id=run["preparation_id"], feature_id=run["feature_id"],
                                  candidates=["linear"], folds=len(run["folds"]))
    _, source, train, labels, groups = baseline.training_source(dataset_id, version_id, sheet, source_request)
    try:
        saved = datasets.read_json(directory / "spec.json", "The original training specification is missing.")
    except DatasetError:
        raise DatasetError("The original training specification is missing. Create a fresh AutoML comparison.", 409) from None
    records = (train.index.to_numpy() + 1).tolist()
    if (saved != source | {"engine_version": 1} or run["dependencies"] != baseline.dependencies()
            or run["seed"] != source["preparation"]["seed"] or run["task"] != source["preparation"]["task"]
            or run["training_records"] != records or run["training_groups"] != groups.tolist()
            or (run["metric"], run["direction"]) != (
                ("balanced_accuracy", "higher") if run["task"] == "classification" else ("mean_absolute_error", "lower"))):
        raise DatasetError("The original training settings or dependencies changed. Create a fresh AutoML comparison.", 409)
    digest = fingerprint(train, labels, groups, source)
    if run.get("training_fingerprint") is not None and run["training_fingerprint"] != digest:
        raise DatasetError("The training records no longer match the original comparison. Create a fresh AutoML comparison.", 409)
    return source, train, labels, groups, records, digest


def publish(directory, folder, result, source, seal, classes):
    staged = directory / ("." + result["id"])
    staged.mkdir(parents=True, mode=0o700)
    try:
        if result["artifact_ready"]:
            artifact = folder / "model.joblib"
            if artifact.stat().st_size > MAX_BYTES:
                raise DatasetError("The optimized pipeline exceeds the storage limit. Try a smaller model.", 413)
            shutil.move(artifact, staged / artifact.name)
            provenance.model_manifest(staged, result, seal, result["best_parameters"], classes, source, "optimized")
        datasets.write_json(staged / "spec.json", source | {"engine_version": 1})
        datasets.write_json(staged / "run.json", result)
        if sum(path.stat().st_size for path in staged.iterdir()) > MAX_BYTES:
            raise DatasetError("The optimization run exceeds the storage limit. Try a smaller search.", 413)
        staged.rename(directory / result["id"])
    finally:
        if staged.exists():
            shutil.rmtree(staged)


def create(dataset_id, version_id, sheet, source_id, request):
    if not baseline.TRAINING.acquire(blocking=False):
        raise DatasetError("A training operation is already running. Wait for it to finish and retry.", 409)
    try:
        with datasets.LOCK:
            run, directory = current_run(dataset_id, version_id, sheet, source_id)
            candidate = next((item for item in eligible(run) if item["id"] == request.candidate), None)
            if not candidate:
                raise DatasetError("Choose a model that completed all validation folds in the original comparison.")
            if candidate["parameters"] != automl.estimator(run["task"], candidate["id"], run["seed"]).get_params():
                raise DatasetError("The original model settings are incompatible. Create a fresh AutoML comparison.", 409)
            configurations = optimization.configurations(request.space, optimization.choices(run["task"], request.candidate),
                                                           request.strategy, request.trials, len(run["folds"]), run["seed"])
            artifact_root = directory / "optimization"
            if sum(1 for path in directory.parent.glob("*/optimization/*/run.json")
                   if not path.parent.name.startswith(".")) >= MAX_RUNS:
                raise DatasetError("Remove an older optimization run before saving another.", 409)
            source, train, labels, groups, records, digest = snapshot(dataset_id, version_id, sheet, run, directory)
            context = baseline.features.scoped(dataset_id, version_id, sheet)
            seal = provenance.original_preparation(context, run["preparation_id"])
            parent_manifest = directory / "evaluation.json"
            if not parent_manifest.is_file() or (seal and datasets.read_json(
                    parent_manifest, "The model manifest is missing.")["preparation_manifest"] != provenance.identity(seal)):
                seal = None
            folds = optimization.saved_folds(records, groups, labels, run["folds"], run["task"])
        with TemporaryDirectory(prefix=".optimization-", dir=config.STORAGE) as temporary:
            folder = datasets.private_path(Path(temporary))
            timed_out, state = optimization_worker.execute(folder, train, labels, source, folds,
                                                            candidate, configurations, run["direction"])
            trials = state["trials"]
            best, delta, outcome = optimization.rank(trials, run["direction"], candidate["mean"])
            result = {**{key: run[key] for key in ("dataset_id", "version_id", "sheet", "preparation_id", "feature_id",
                                                   "metric", "direction", "folds", "seed", "dependencies",
                                                   "training_records", "training_groups")},
                      "id": uuid4().hex, "created_at": versions.now(), "source_run_id": source_id,
                      "candidate": request.candidate, "candidate_name": candidate["name"], "strategy": request.strategy,
                      "status": "timeout" if timed_out else "complete", "training_fingerprint": digest,
                      "exact_identity_verified": bool(run.get("training_fingerprint")),
                      "baseline_replayed": state.get("baseline_replayed", False),
                      "baseline_score": candidate["mean"], "baseline_fold_scores": candidate["fold_scores"],
                      "space": request.space, "requested_trials": len(configurations), "executed_trials": len(trials),
                      "estimated_fits": (len(configurations) + 1) * len(folds) + 1, "trials": trials,
                      "best_parameters": candidate["parameters"] | best["parameters"] if best else None,
                      "optimized_score": best["mean"] if best else None, "improvement": delta, "outcome": outcome,
                      "artifact_ready": state["artifact_ready"], "refit_error": state.get("refit_error"),
                      "lineage": state.get("lineage", []) if state["artifact_ready"] else [],
                      "rationale": ("Best mean development score across completed trials; ties use canonical parameter order."
                                    if best else "No configuration completed every validation fold.")}
            with datasets.LOCK:
                current, _ = current_run(dataset_id, version_id, sheet, source_id)
                if current != run or snapshot(dataset_id, version_id, sheet, current, directory)[-1] != digest:
                    raise DatasetError("The training source changed during optimization. Start a new comparison.", 409)
                if seal != provenance.original_preparation(context, run["preparation_id"]):
                    seal = None
                result["evaluation_ready"] = bool(seal and result["artifact_ready"])
                publish(artifact_root, folder, result, source, seal, state.get("classes", []))
        return result
    finally:
        baseline.TRAINING.release()


def list_runs(dataset_id, version_id, sheet, source_id):
    with datasets.LOCK:
        _, directory = current_run(dataset_id, version_id, sheet, source_id)
        runs = [datasets.read_json(path, "This optimization run was not found.")
                for path in (directory / "optimization").glob("*/run.json") if not path.parent.name.startswith(".")]
        return [{key: run[key] for key in Summary.model_fields}
                for run in sorted(runs, key=lambda item: item["created_at"], reverse=True)]


def get(dataset_id, version_id, sheet, source_id, run_id, delete=False):
    with datasets.LOCK:
        _, directory = current_run(dataset_id, version_id, sheet, source_id)
        if len(run_id) != 32 or any(char not in "0123456789abcdef" for char in run_id):
            raise DatasetError("This optimization run was not found.", 404)
        folder = directory / "optimization" / run_id
        result = datasets.read_json(folder / "run.json", "This optimization run was not found.")
        if delete:
            provenance.protect_source(directory.parent.parent, "optimization_id", run_id)
            shutil.rmtree(folder)
        return result
