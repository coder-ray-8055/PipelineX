"""Resolve the training partition and publish bounded private AutoML runs."""
from importlib.metadata import version
import platform
import shutil
from threading import Lock
from uuid import uuid4

import joblib
import numpy as np

from backend.engines.automl import compare
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.preprocessing.engine import valid_labels
from backend.engines.training_identity import fingerprint
from backend.schemas.preprocessing import PreparationPlan
from . import dataset_service as datasets, feature_service as features, preprocessing_service as preparation
from . import version_service as versions
from . import evaluation_provenance as provenance

TRAINING = Lock()
MAX_ROWS = 10_000
MAX_CELLS = 500_000
MAX_RUNS = 10
MAX_BYTES = 16_000_000


def dependencies():
    return {"python": platform.python_version(), **{
        name: version(name) for name in ("scikit-learn", "numpy", "scipy", "pandas", "joblib", "threadpoolctl")
    }}


def training_source(dataset_id, version_id, sheet, request):
    context, frame, audit = preparation.source(dataset_id, version_id, sheet)
    if not audit["eligible"]:
        raise DatasetError("This worksheet changed before splitting. Prepare the original worksheet to build a model.", 409)
    report = preparation.get(dataset_id, version_id, context[2], request.preparation_id)
    plan = PreparationPlan.model_validate(report["spec"])
    if not plan.confirmed:
        raise DatasetError("Confirm the answer and prediction type in preparation first.", 409)
    engineering = None
    if request.feature_id:
        feature = features.get(dataset_id, version_id, context[2], request.feature_id)
        if feature["preparation_id"] != request.preparation_id:
            raise DatasetError("Choose a feature preview made from this preparation.", 409)
        engineering = feature["specification"]
    try:
        saved = datasets.read_json(preparation.artifact_root(context) / request.preparation_id / "partition.json",
                                   "The saved split could not be found.")
        a, b, groups = (saved[key] for key in ("train_indices", "test_indices", "groups"))
        joined = sorted(a + b)
        split = report["split"]
        if (len(a) != split["train_rows"] or len(b) != split["test_rows"]
                or len(set(joined)) != len(joined) or len(joined) != len(groups)
                or len(joined) + split["excluded_missing_target"] != len(frame)
                or [i + 1 for i in a[:8]] != split["train_preview"]["records"]
                or [i + 1 for i in b[:8]] != split["test_preview"]["records"]
                or saved["method"] != split["method"] or not set(joined) <= set(frame.index)):
            raise ValueError
        assignments = dict(zip(joined, groups))
        train_groups = np.asarray([assignments[i] for i in a], dtype=int)
        if set(train_groups) & {assignments[i] for i in b}:
            raise ValueError
    except (DatasetError, KeyError, ValueError, TypeError, OverflowError):
        raise DatasetError("The exact saved split is missing or invalid. Create a new preparation preview.", 409) from None
    if len(a) > MAX_ROWS or len(a) * len(frame.columns) > MAX_CELLS:
        raise DatasetError("This training set is too large for a local comparison. Prepare a smaller worksheet.", 413)
    known_targets = preparation.confirmed_targets(context)
    protected = [name for name, original in audit["lineage"].items() if original in known_targets and name != plan.target]
    source = {"preparation": plan.model_dump(), "engineering": engineering, "columns": list(frame),
              "source_lineage": audit["lineage"], "protected_columns": protected}
    train, labels, excluded = valid_labels(frame.loc[a], plan)
    if excluded:
        raise DatasetError("The saved training records have changed. Create a new preparation preview.", 409)
    return context, source, train, labels, train_groups


def root(context):
    return context[0] / "automl"


def create(dataset_id, version_id, sheet, request):
    if not TRAINING.acquire(blocking=False):
        raise DatasetError("A training operation is already running. Wait for it to finish and try again.", 409)
    try:
        with datasets.LOCK:
            context, source, train, labels, groups = training_source(dataset_id, version_id, sheet, request)
            seal = provenance.original_preparation(context, request.preparation_id)
            directory = root(context)
            if sum(p.is_dir() and not p.name.startswith(".") for p in directory.glob("*")) >= MAX_RUNS:
                raise DatasetError("The dataset has reached its model comparison limit. Remove an older run.", 409)
        output, pipeline = compare(train, labels, groups, source, request.candidates, request.folds)
        run_id = uuid4().hex
        plan = source["preparation"]
        result = {**output, "id": run_id, "dataset_id": dataset_id, "version_id": version_id, "sheet": context[2],
                  "preparation_id": request.preparation_id, "feature_id": request.feature_id,
                  "seed": plan["seed"], "target": plan["target"], "task": plan["task"], "created_at": versions.now(),
                  "dependencies": dependencies(), "artifact_ready": False, "evaluation_ready": False}
        result["training_fingerprint"] = fingerprint(train, labels, groups, source)
        with datasets.LOCK:
            current = features.scoped(dataset_id, version_id, context[2])
            preparation.get(dataset_id, version_id, context[2], request.preparation_id)
            if request.feature_id:
                features.get(dataset_id, version_id, context[2], request.feature_id)
            targets = preparation.confirmed_targets(current)
            protected = {name for name, original in source["source_lineage"].items()
                         if original in targets and name != plan["target"]}
            if protected != set(source["protected_columns"]):
                raise DatasetError("Confirmed answer columns changed during training. Start a new comparison.", 409)
            staged = directory / ("." + run_id)
            staged.mkdir(parents=True, mode=0o700)
            try:
                if pipeline is not None:
                    artifact = staged / "model.joblib"
                    try:
                        joblib.dump(pipeline, artifact, compress=3)
                        # Only the file just produced by this process is ever loaded.
                        check = train.iloc[:8]
                        if not np.array_equal(pipeline.predict(check), joblib.load(artifact).predict(check)):
                            raise ValueError("Round-trip predictions differed")
                    except Exception:
                        artifact.unlink(missing_ok=True)
                        result["refit_error"] = "The fitted model could not be saved and verified. No model artifact was published."
                    else:
                        result["artifact_ready"] = True
                        classes = getattr(pipeline, "classes_", np.asarray([])).tolist()
                        params = pipeline.named_steps["model"].get_params()
                        if seal is not None and seal == provenance.original_preparation(current, request.preparation_id):
                            result["evaluation_ready"] = True
                            provenance.model_manifest(staged, result, seal, params, classes, source, "baseline")
                datasets.write_json(staged / "spec.json", source | {"engine_version": 1})
                datasets.write_json(staged / "run.json", result)
                if sum(item.stat().st_size for item in staged.iterdir()) > MAX_BYTES:
                    raise DatasetError("This run is too large to save. Use fewer records or inputs.", 413)
                staged.rename(directory / run_id)
            finally:
                if staged.exists():
                    shutil.rmtree(staged)
        return result
    finally:
        TRAINING.release()


def list_runs(dataset_id, version_id, sheet):
    with datasets.LOCK:
        context = features.scoped(dataset_id, version_id, sheet)
        reports = [datasets.read_json(path, "This comparison was not found.")
                   for path in root(context).glob("*/run.json") if not path.parent.name.startswith(".")]
        keys = ("id", "target", "task", "created_at", "leader", "artifact_ready")
        return sorted(({key: report[key] for key in keys} for report in reports
                       if (report["version_id"], report["sheet"]) == (version_id, context[2])),
                      key=lambda item: item["created_at"], reverse=True)


def get(dataset_id, version_id, sheet, run_id, delete=False):
    with datasets.LOCK:
        context = features.scoped(dataset_id, version_id, sheet)
        if len(run_id) != 32 or any(c not in "0123456789abcdef" for c in run_id):
            raise DatasetError("This comparison was not found.", 404)
        folder = root(context) / run_id
        report = datasets.read_json(folder / "run.json", "This comparison was not found.")
        if (report["version_id"], report["sheet"]) != (version_id, context[2]):
            raise DatasetError("This comparison was not found for this worksheet.", 404)
        if delete:
            provenance.protect_source(context[0], "auto_id", run_id)
            if any(p.is_dir() and not p.name.startswith(".") for p in (folder / "optimization").glob("*")):
                raise DatasetError("Remove this comparison's saved optimization runs before removing the comparison.", 409)
            shutil.rmtree(folder)
        return report
