"""Version-bound preparation reuse, training recommendations, and private feature artifacts."""
import re
import shutil
from uuid import uuid4

import joblib
import numpy as np

from backend.core.config import limit
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.features.derivation import readable
from backend.engines.features.engine import run
from backend.engines.features.recommendations import recommendations
from backend.engines.preprocessing.engine import valid_labels
from backend.schemas.preprocessing import PreparationPlan
from . import dataset_service as datasets, preprocessing_service as preparation, version_service as versions

MAX_RUNS = limit("FEATURE_MAX_RUNS", 10)
MAX_BYTES = limit("FEATURE_MAX_ARTIFACT_BYTES", 12_000_000)


def source(dataset_id, version_id, sheet, preparation_id):
    context, frame, audit = preparation.source(dataset_id, version_id, sheet)
    if not audit["eligible"]:
        raise DatasetError("This worksheet version changed before splitting. Prepare the original worksheet before engineering inputs.", 409)
    report = preparation.get(dataset_id, version_id, context[2], preparation_id)
    plan = PreparationPlan.model_validate(report["spec"])
    frame, labels, excluded = valid_labels(frame, plan)
    stored_path = preparation.artifact_root(context) / preparation_id / "partition.json"
    previous = report["split"]
    # Preview windows cannot prove that a reconstructed split matches the full saved split.
    if not stored_path.is_file():
        raise DatasetError("The saved split is missing. Create a fresh preparation preview first.", 409)
    data = datasets.read_json(stored_path, "The saved partition could not be found.")
    positions = {int(index): i for i,index in enumerate(frame.index)}
    try:
        a = np.asarray([positions[index] for index in data["train_indices"]], dtype=int)
        b = np.asarray([positions[index] for index in data["test_indices"]], dtype=int)
        groups = np.asarray(data["groups"])
        method = data["method"]
    except (KeyError, TypeError, ValueError):
        raise DatasetError("The saved split no longer matches this worksheet. Create a fresh preparation preview first.", 409) from None
    expected_a = [int(i)+1 for i in frame.index[a[:8]]]
    expected_b = [int(i)+1 for i in frame.index[b[:8]]]
    if (groups.shape != (len(frame),) or len(set(np.r_[a,b])) != len(frame) or len(a)+len(b) != len(frame)
            or set(groups[a]).intersection(groups[b]) or len(a) != previous["train_rows"] or len(b) != previous["test_rows"]
            or expected_a != previous["train_preview"]["records"] or expected_b != previous["test_preview"]["records"]
            or method != previous["method"] or excluded != previous["excluded_missing_target"]):
        raise DatasetError("The saved split could not be reproduced. Create a fresh preparation preview first.", 409)
    return context, audit, report, plan, frame, labels, a, b, groups


def guide(dataset_id, version_id, sheet, preparation_id):
    with datasets.LOCK:
        _, _, _, plan, frame, labels, a, b, _ = source(dataset_id, version_id, sheet, preparation_id)
        candidates = [name for name in frame if name not in {plan.target, plan.group_column}]
        inputs = [rule.column for rule in plan.features]
        findings, correlations, warnings = recommendations(frame.iloc[a][candidates],
                                                            [readable(value) for value in labels[a]], inputs)
        return {"preparation_id": preparation_id, "target": plan.target, "task": plan.task,
                "original_inputs": inputs, "candidate_columns": candidates, "training_count": len(a),
                "held_out_count": len(b), "recommendations": findings, "correlations": correlations,
                "warnings": warnings}


def root(context):
    return context[0] / "feature-engineering"


def create(dataset_id, version_id, sheet, options):
    if not options.approved:
        raise DatasetError("Approve the transformations and selection settings before creating a preview.")
    with datasets.LOCK:
        context, audit, report, plan, frame, labels, a, b, groups = source(dataset_id, version_id, sheet, options.preparation_id)
        if not set(options.excluded) <= {rule.column for rule in plan.features} or len(set(options.excluded)) != len(options.excluded):
            raise DatasetError("Choose distinct saved inputs to exclude.")
        directory = root(context)
        if directory.exists() and sum(p.is_dir() and not p.name.startswith(".") for p in directory.iterdir()) >= MAX_RUNS:
            raise DatasetError("The dataset has reached its feature preview limit. Remove an older run.", 409)
        historical_targets = preparation.confirmed_targets(context)
        protected = [name for name, original in audit["lineage"].items() if original in historical_targets and name != plan.target]
        spec = {"engine_version": 1, "protected_columns": protected, "preparation_id": options.preparation_id,
                "preparation": plan.model_dump(), "options": options.model_dump(exclude={"approved","preparation_id"}),
                "columns": list(frame.columns), "source_lineage": audit["lineage"],
                "dataset_id": dataset_id, "sheet": context[2], "version_id": version_id,
                "order": ["derive", "prepare", "select", *(["reduce"] if options.pca else [])]}
        output, fitted = run(spec, frame.iloc[a], labels[a], frame.iloc[b], report["feature_count"])
        identifier = uuid4().hex
        result = {**output, "id": identifier, "dataset_id": dataset_id, "version_id": version_id,
                  "sheet": context[2], "preparation_id": options.preparation_id, "created_at": versions.now(),
                  "specification": spec, "split": {key: report["split"][key] for key in
                                                  ("method","train_rows","test_rows","groups","actual_test_fraction")}}
        staged = directory / ("." + identifier)
        staged.mkdir(parents=True, mode=0o700)
        try:
            datasets.write_json(staged / "spec.json", spec)
            datasets.write_json(staged / "preview.json", result)
            datasets.write_json(staged / "partition.json", {"train_indices": frame.index[a].tolist(),
                                                             "test_indices": frame.index[b].tolist(), "groups": groups.tolist(),
                                                             "eligible_indices": frame.index.tolist()})
            joblib.dump(fitted, staged / "fitted.joblib", compress=3)
            if sum(p.stat().st_size for p in staged.iterdir()) > MAX_BYTES:
                raise DatasetError("This feature preview is too large. Reduce its width or use fewer transformations.", 413)
            staged.rename(directory / identifier)
        finally:
            if staged.exists():
                shutil.rmtree(staged)
        return result


def scoped(dataset_id, version_id, sheet):
    context = versions.scope(dataset_id, sheet)
    if version_id != context[3] and version_id not in context[-1]["versions"]:
        raise DatasetError("This worksheet version was not found.", 404)
    return context


def get(dataset_id, version_id, sheet, identifier, delete=False):
    with datasets.LOCK:
        context = scoped(dataset_id, version_id, sheet)
        if not re.fullmatch(r"[0-9a-f]{32}", identifier):
            raise DatasetError("This feature preview was not found.", 404)
        folder = root(context) / identifier
        result = datasets.read_json(folder / "preview.json", "This feature preview was not found.")
        if (result["version_id"], result["sheet"]) != (version_id, context[2]):
            raise DatasetError("This feature preview belongs to another worksheet version.", 404)
        if delete:
            shutil.rmtree(folder)
        return result


def list_runs(dataset_id, version_id, sheet):
    with datasets.LOCK:
        context = scoped(dataset_id, version_id, sheet)
        result = []
        for path in root(context).glob("*/preview.json"):
            if not re.fullmatch(r"[0-9a-f]{32}", path.parent.name):
                continue
            item = datasets.read_json(path, "This feature preview was not found.")
            if (item["version_id"], item["sheet"]) == (version_id, context[2]):
                result.append({key: item[key] for key in ("id","preparation_id","created_at","final_count")})
        return sorted(result, key=lambda item: item["created_at"], reverse=True)


