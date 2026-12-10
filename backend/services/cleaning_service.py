"""Bind previews to a worksheet revision and execute approved plans transactionally."""
import hashlib
import hmac
import json
import secrets
import time

from backend.engines.cleaning import executor, planner
from backend.engines.cleaning.operations import column_groups, unusual_rows
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.data_intelligence.profiler import analyze, preview, scalar
from backend.schemas.cleaning import Approval, Plan, TargetChange

from . import version_service as versions
from .dataset_service import LOCK

PREVIEW_KEY = secrets.token_bytes(32)
PREVIEW_SECONDS = 1800


def sign(dataset_id, state, plan, deadline):
    signed = [dataset_id, state["revision"], deadline, plan.model_dump(mode="json")]
    return hmac.new(PREVIEW_KEY, json.dumps(signed, sort_keys=True).encode(), hashlib.sha256).hexdigest()


def effective_goal(state, requested):
    return requested if requested != "understand" else state["target_goal"] or requested


def active_plan(dataset_id, plan):
    context = versions.scope(dataset_id, plan.sheet)
    state = context[-1]
    if state["active"] != plan.source_version:
        raise DatasetError("The active version changed. Open a fresh preview.", 409)
    normalized = Plan.model_validate(plan.model_dump(include=set(Plan.model_fields)))
    normalized = normalized.model_copy(update={"sheet": context[2], "goal": effective_goal(state, plan.goal)})
    return context, normalized


def review(dataset_id, sheet, goal):
    with LOCK:
        context = versions.scope(dataset_id, sheet)
        state = context[-1]
        goal = effective_goal(state, goal)
        frame, saved = versions.payload(dataset_id, context, state["active"], goal)
        profile = analyze(frame, goal, versions.quality_weights())
        profile["dataset"] = saved["dataset"]
        indexed = frame.set_axis(range(1, len(frame) + 1))
        unusual = {item["columns"][0]: unusual_rows(indexed[item["columns"][0]])[0][:50]
                   for item in profile["issues"] if item["type"] == "unusual"}
        return {"dataset_id": dataset_id, "sheet": context[2], "active": state["active"],
                "target": state["target"], "target_goal": state["target_goal"],
                "profile": profile, "recommendations": planner.recommend(profile, goal != "understand", state["target"]),
                "duplicate_groups": [group[:50] for group in column_groups(indexed, [])[:20]],
                "unusual_rows": unusual,
                "unusual_values": {name: [(row, scalar(indexed.at[row, name])) for row in rows]
                                   for name, rows in unusual.items()}}


def set_target(dataset_id, change: TargetChange):
    with LOCK:
        context = versions.scope(dataset_id, change.sheet)
        state = context[-1]
        if state["active"] != change.source_version:
            raise DatasetError("The active version changed. Refresh before confirming a column.", 409)
        frame, _ = versions.payload(dataset_id, context, state["active"], change.goal)
        column = change.column
        if column is not None and column not in frame.columns:
            raise DatasetError("Choose a column from the active version.")
        if state["target"] != column or state["target_goal"] != change.goal:
            state["target"], state["target_goal"] = column, change.goal
            state["history"].append({"action": "target", "timestamp": versions.now(),
                                     "source": state["active"], "result": state["active"], "target": column})
            versions.stamp(context[4], state)
        return review(dataset_id, context[2], change.goal)


def run_plan(dataset_id, context, plan):
    state = context[-1]
    frame, source_profile = versions.payload(dataset_id, context, plan.source_version, plan.goal)
    frame, report, comparison, target = executor.execute(frame, plan, state["target"], versions.quality_weights())
    versions.attach_dataset(report, context[1], context[2], source_profile["dataset"]["parser"])
    return frame, report, comparison, target


def preview_plan(dataset_id, submitted: Plan):
    with LOCK:
        context, plan = active_plan(dataset_id, submitted)
        _, _, comparison, _ = run_plan(dataset_id, context, plan)
        deadline = int(time.time()) + PREVIEW_SECONDS
        token = f"{deadline}.{sign(dataset_id, context[-1], plan, deadline)}"
        return {**comparison, "dataset_id": dataset_id, "sheet": plan.sheet,
                "source_version": plan.source_version, "preview_token": token}


def apply_plan(dataset_id, approval: Approval):
    with LOCK:
        if not approval.approved:
            raise DatasetError("Approve the preview before applying changes.")
        context, plan = active_plan(dataset_id, approval)
        deadline, _, signature = approval.preview_token.partition(".")
        if (not deadline.isascii() or not deadline.isdigit() or len(deadline) > 12
                or int(deadline) <= time.time() or not signature.isascii()
                or not hmac.compare_digest(signature, sign(dataset_id, context[-1], plan, int(deadline)))):
            raise DatasetError("This preview expired or the plan changed. Open a fresh preview.", 409)
        frame, report, comparison, target = run_plan(dataset_id, context, plan)
        if comparison["requires_removal"] and not approval.confirm_removal:
            raise DatasetError("Confirm the record or column changes before applying.")
        if comparison["requires_target"] and not approval.confirm_target:
            raise DatasetError("Reconfirm the prediction goal before changing its column.")
        return versions.commit(context, frame, report, comparison, plan, target)


def list_versions(dataset_id, sheet, goal):
    with LOCK:
        return versions.list_versions(dataset_id, versions.scope(dataset_id, sheet), goal)


def get_version(dataset_id, sheet, version_id, goal):
    with LOCK:
        return versions.version_info(dataset_id, versions.scope(dataset_id, sheet), version_id, goal)


def get_profile(dataset_id, sheet, version_id, goal):
    with LOCK:
        return versions.payload(dataset_id, versions.scope(dataset_id, sheet), version_id, goal)[1]


def get_preview(dataset_id, sheet, version_id, offset, limit):
    with LOCK:
        frame, _ = versions.payload(dataset_id, versions.scope(dataset_id, sheet), version_id)
        return preview(frame, offset, limit)


def restore(dataset_id, version_id, change):
    with LOCK:
        return versions.restore(dataset_id, versions.scope(dataset_id, change.sheet),
                                version_id, change.source_version)


def history(dataset_id, sheet):
    with LOCK:
        return list(reversed(versions.scope(dataset_id, sheet)[-1]["history"]))


