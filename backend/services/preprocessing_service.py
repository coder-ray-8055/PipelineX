"""Worksheet lineage audit, training preview, and private artifact storage."""
import re
import shutil
from datetime import datetime, timezone
from uuid import uuid4

import joblib
from . import evaluation_provenance

from backend.core.config import limit
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.preprocessing.engine import prepare, recommendations
from backend.schemas.preprocessing import PreparationPlan
from . import dataset_service as datasets, version_service as versions

MAX_RUNS = limit("PREPROCESSING_MAX_RUNS", 10)
MAX_ARTIFACT_BYTES = limit("PREPROCESSING_MAX_ARTIFACT_BYTES", 10_000_000)
STRUCTURAL = {"rename", "reorder"}


def inspect_lineage(context, version_id, columns):
    folder, _, _, original, _, state = context
    chain = []
    cursor = version_id
    while cursor != original:
        if cursor not in state["versions"] or cursor in chain:
            raise DatasetError("This worksheet version or its history was not found.", 404)
        chain.append(cursor)
        cursor = state["versions"][cursor]["parent"]
    lineage = {name: name for name in columns}
    history, deferred, warnings = [], [], []
    eligible = True
    for vid in chain:
        content = datasets.read_json(versions.stored_path(folder, vid), "A version in this worksheet history was not found.")
        items = content.get("operations")
        if not isinstance(items, list):
            eligible = False
            warnings.append("This version lacks an auditable operation history.")
            items = []
        for op in reversed(items):
            method = op.get("method")
            allowed = method in STRUCTURAL
            eligible &= allowed
            history.append({"version_id": vid, "method": method, "columns": op.get("columns", []), "eligible": allowed})
            if not allowed:
                warnings.append(f"Version {vid[:8]} used {method} before splitting. Use the original worksheet for prediction preparation.")
            if method == "rename" and op.get("columns") and op.get("name"):
                lineage = {name: op["columns"][0] if source == op["name"] else source for name, source in lineage.items()}
        deferred.extend({"version_id": vid, **op} for op in content.get("deferred", []))
    if deferred:
        warnings.append("Saved cleaning rules remain deferred. Choose matching preparation settings explicitly to learn them after splitting.")
    warnings.append("The upload's history outside PipelineX is unknown. Verify the spreadsheet did not use future information or full-dataset transformations.")
    return {"eligible": eligible, "versions": [original, *reversed(chain)], "operations": list(reversed(history)),
            "deferred": deferred, "warnings": list(dict.fromkeys(warnings)), "lineage": lineage}


def source(dataset_id, version_id, sheet):
    context = versions.scope(dataset_id, sheet)
    if version_id != context[3] and version_id not in context[-1]["versions"]:
        raise DatasetError("This worksheet version was not found.", 404)
    frame, _ = versions.payload(dataset_id, context, version_id)
    audit = inspect_lineage(context, version_id, frame.columns)
    return context, frame, audit


def guidance(dataset_id, version_id, sheet):
    with datasets.LOCK:
        context, frame, audit = source(dataset_id, version_id, sheet)
        return {"dataset_id": dataset_id, "filename": context[1]["filename"], "sheet": context[2],
                "version_id": version_id, "rows": len(frame), "columns": list(frame.columns),
                "audit": audit, "recommendations": recommendations(frame.columns, audit["deferred"])}


def artifact_root(context):
    return context[0] / "preprocessing"


def protection_path(context):
    return artifact_root(context) / (context[3] + "-targets.json")


def confirmed_targets(context):
    path = protection_path(context)
    if not path.exists():
        return set()
    return set(datasets.read_json(path, "Saved prediction protection was not found.")["columns"])


def create(dataset_id, version_id, sheet, plan: PreparationPlan):
    with datasets.LOCK:
        context, frame, audit = source(dataset_id, version_id, sheet)
        if not audit["eligible"]:
            raise DatasetError("This version changed values or records before splitting. Choose the original worksheet to prepare predictions.", 409)
        if plan.mode == "raw" and version_id != context[3]:
            raise DatasetError("Raw Dataset mode uses the original worksheet. Choose Clean Dataset or Custom Pipeline mode for an eligible saved version.")
        directory = artifact_root(context)
        if directory.exists() and sum(p.is_dir() and not p.name.startswith(".") for p in directory.iterdir()) >= MAX_RUNS:
            raise DatasetError("This dataset has reached its saved preparation limit. Remove an older preparation preview.", 409)
        result, fitted, partition = prepare(frame, plan, audit["lineage"])
        run_id = uuid4().hex
        report = {**result, "id": run_id, "dataset_id": dataset_id, "filename": context[1]["filename"],
                  "sheet": context[2], "version_id": version_id, "created_at": versions.now(),
                  "spec": plan.model_dump(), "audit": audit}
        staged = directory / ("." + run_id)
        staged.mkdir(parents=True, mode=0o700)
        try:
            datasets.write_json(staged / "spec.json", {"engine_version": 1, "dataset_id": dataset_id,
                "worksheet": context[2], "version_id": version_id, "plan": plan.model_dump(), "audit": audit})
            datasets.write_json(staged / "preview.json", report)
            saved_partition = {
                key: partition[key].tolist() for key in ("train_indices", "test_indices", "groups")
            } | {"method": result["split"]["method"]}
            datasets.write_json(staged / "partition.json", saved_partition)
            evaluation_provenance.bind_preparation(staged, report, frame, saved_partition)
            joblib.dump({"pipeline": fitted, "partition": partition}, staged / "fitted.joblib", compress=3)
            if sum(p.stat().st_size for p in staged.iterdir()) > MAX_ARTIFACT_BYTES:
                raise DatasetError("This preview is too large to save. Use fewer inputs or a smaller worksheet.", 413)
            published = directory / run_id
            staged.rename(published)
            try:
                targets = confirmed_targets(context) | {audit["lineage"][plan.target]}
                datasets.write_json(protection_path(context), {"columns": sorted(targets)})
            except BaseException:
                shutil.rmtree(published)
                raise
        finally:
            if staged.exists():
                shutil.rmtree(staged)
        return report


def get(dataset_id, version_id, sheet, run_id, *, delete=False):
    with datasets.LOCK:
        if not re.fullmatch(r"[0-9a-f]{32}", run_id):
            raise DatasetError("This preparation preview was not found.", 404)
        context = versions.scope(dataset_id, sheet)
        if version_id != context[3] and version_id not in context[-1]["versions"]:
            raise DatasetError("This worksheet version was not found.", 404)
        folder = artifact_root(context) / run_id
        report = datasets.read_json(folder / "preview.json", "This preparation preview was not found.")
        if report["sheet"] != context[2] or report["version_id"] != version_id or report["dataset_id"] != dataset_id:
            raise DatasetError("This preparation preview was not found for the selected version.", 404)
        if delete:
            shutil.rmtree(folder)
        return report



def list_runs(dataset_id, version_id, sheet):
    with datasets.LOCK:
        context = versions.scope(dataset_id, sheet)
        if version_id != context[3] and version_id not in context[-1]["versions"]:
            raise DatasetError("This worksheet version was not found.", 404)
        runs = []
        for path in artifact_root(context).glob("*/spec.json"):
            if not re.fullmatch(r"[0-9a-f]{32}", path.parent.name):
                continue
            item = datasets.read_json(path, "This preparation preview was not found.")
            if item["version_id"] == version_id and item["worksheet"] == context[2]:
                created = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat()
                runs.append({"id": path.parent.name, "target": item["plan"]["target"], "created_at": created})
        return sorted(runs, key=lambda item: item["created_at"], reverse=True)
