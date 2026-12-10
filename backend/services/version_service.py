"""Immutable worksheet versions with one atomic active-state manifest."""
from datetime import date, datetime, time, timezone
from hashlib import sha256
import os
from uuid import uuid4

import pandas as pd

from backend.core import config
from backend.engines.cleaning.executor import summary
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.data_intelligence.profiler import analyze, scalar

from . import dataset_service as datasets


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def quality_weights() -> dict:
    return {"completeness": float(os.getenv("DATASET_COMPLETENESS_WEIGHT", "0.6")),
            "uniqueness": float(os.getenv("DATASET_UNIQUENESS_WEIGHT", "0.4"))}


def scope(dataset_id: str, requested: str | None):
    """Resolve the exact worksheet; original versions are stable per worksheet."""
    folder = datasets.directory(dataset_id)
    info = datasets.metadata(dataset_id)
    sheet = requested if requested is not None else info["sheet"]
    if info["sheets"] and sheet not in info["sheets"]:
        raise DatasetError("Choose an available worksheet before improving your data.")
    if not info["sheets"] and sheet is not None:
        raise DatasetError("This file does not have worksheets.")
    identity = sha256((sheet or "").encode()).hexdigest()[:24]
    original = "original-" + identity
    state_path = folder / f"cleaning-{identity}.json"
    if state_path.exists():
        state = datasets.read_json(state_path, "This worksheet was not found.")
    else:
        state = {"active": original, "revision": "initial", "versions": {}, "history": [],
                 "target": None, "target_goal": None}
    return folder, info, sheet, original, state_path, state


def stamp(state_path, state):
    if len(state["history"]) > config.MAX_CLEANING_EVENTS:
        raise DatasetError("This worksheet has reached its change history limit.", 409)
    state["revision"] = uuid4().hex
    datasets.write_json(state_path, state)


def original_data(dataset_id, info, sheet, goal):
    frame, _, parser = datasets.table(dataset_id, info, sheet)
    report = analyze(frame, goal, quality_weights())
    attach_dataset(report, info, sheet, parser)
    return frame, report


def attach_dataset(report, info, sheet, parser):
    report["dataset"] = {**info, "sheet": sheet, "parser": parser,
                         "rows": report["rows"], "column_count": report["column_count"]}


def encoded(value):
    if isinstance(value, (datetime, date, time)):
        return {"type": type(value).__name__, "value": value.isoformat()}
    return scalar(value)


def decoded(value):
    if isinstance(value, dict):
        types = {"datetime": datetime, "date": date, "time": time}
        return types[value["type"]].fromisoformat(value["value"])
    return value


def stored_path(folder, version_id):
    return folder / "versions" / (version_id + ".json")


def payload(dataset_id, context, version_id, goal="understand"):
    folder, info, sheet, original, _, state = context
    if version_id == original:
        return original_data(dataset_id, info, sheet, goal)
    if version_id not in state["versions"]:
        raise DatasetError("This dataset version was not found.", 404)
    saved = datasets.read_json(stored_path(folder, version_id), "This dataset version was not found.")
    data = [[decoded(value) for value in row] for row in saved["rows"]]
    return pd.DataFrame(data, columns=saved["columns"], dtype=object), saved["profile"]


def version_info(dataset_id, context, version_id, goal):
    folder, _, sheet, original, _, state = context
    if version_id == original:
        _, report = payload(dataset_id, context, original, goal)
        timestamp = datetime.fromtimestamp((folder / "original").stat().st_mtime, timezone.utc).isoformat()
        item = {"id": original, "parent": None, "created_at": timestamp, "sheet": sheet,
                "target": None, "goal": goal, "summary": summary(report), "comparison": None}
    elif version_id in state["versions"]:
        item = state["versions"][version_id]
    else:
        raise DatasetError("This dataset version was not found.", 404)
    return {**item, "active": version_id == state["active"],
            "target": state["target"] if version_id == state["active"] else item["target"]}


def list_versions(dataset_id, context, goal):
    state = context[-1]
    return {"active": state["active"], "revision": state["revision"],
            "versions": [version_info(dataset_id, context, key, goal)
                         for key in [context[3], *state["versions"]]]}


def commit(context, frame, report, comparison, plan, target):
    folder, _, sheet, _, state_path, state = context
    if len(state["versions"]) >= config.MAX_VERSIONS:
        raise DatasetError("This worksheet has reached its saved version limit.", 409)
    version_id, timestamp = uuid4().hex, now()
    # Audit summaries exclude raw cell examples and replacement literals.
    logged = {**comparison, "examples": []}
    item = {"id": version_id, "parent": state["active"], "created_at": timestamp,
            "sheet": sheet, "target": target, "goal": plan.goal,
            "summary": summary(report), "comparison": logged}
    content = {"columns": list(frame.columns), "rows": [
        [encoded(value) for value in row] for row in frame.itertuples(index=False, name=None)
    ], "profile": report, "operations": [op.model_dump(exclude_defaults=True) for op in plan.operations
                                          if op.model_dump(exclude_none=True, exclude_defaults=True) not in comparison["deferred"]],
        "deferred": comparison["deferred"]}
    path = stored_path(folder, version_id)
    path.parent.mkdir(exist_ok=True)
    try:
        datasets.write_json(path, content)
        state["history"].append({"action": "apply", "timestamp": timestamp, "source": state["active"],
                                 "result": version_id, "comparison": logged, "target": target})
        state["versions"][version_id] = item
        state["active"] = version_id
        state["target"] = target
        state["target_goal"] = plan.goal if plan.goal != "understand" else state["target_goal"]
        stamp(state_path, state)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return {**item, "active": True}


def restore(dataset_id, context, version_id, source_version):
    _, _, _, original, state_path, state = context
    if state["active"] != source_version:
        raise DatasetError("The active version changed. Refresh before restoring.", 409)
    if version_id != original and version_id not in state["versions"]:
        raise DatasetError("This dataset version was not found.", 404)
    if version_id != source_version:
        frame, _ = payload(dataset_id, context, version_id)
        # Use the restored version's confirmed target if its lineage renamed that column.
        restored_target = state["versions"].get(version_id, {}).get("target")
        target = state["target"] if state["target"] in frame.columns else restored_target
        state["target"] = target if target in frame.columns else None
        state["history"].append({"action": "restore", "timestamp": now(), "source": source_version,
                                 "result": version_id, "target": state["target"]})
        state["active"] = version_id
        stamp(state_path, state)
    return version_info(dataset_id, context, version_id, state["target_goal"] or "understand")

