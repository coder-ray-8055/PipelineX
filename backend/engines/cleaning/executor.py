"""Evaluate a whole ordered plan without mutating the supplied dataset."""
from math import isfinite

import pandas as pd

from backend.core import config
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.data_intelligence.profiler import analyze, scalar
from backend.schemas.cleaning import Plan

from .operations import LEARNED, apply_operation, column_groups, key, validate


def summary(profile: dict) -> dict:
    return {"rows": profile["rows"], "columns": profile["column_count"],
            "quality": profile["quality"]["overall"], "missing": profile["missing_cells"],
            "repeated": profile["repeated_rows"], "issues": len(profile["issues"]),
            "dimensions": profile["quality"]["dimensions"]}


def differences(before: pd.DataFrame, after: pd.DataFrame, lineage: dict[str, str]) -> tuple[int, list[dict]]:
    count, examples = 0, []
    for name in after.columns:
        previous = before.loc[after.index, lineage[name]]
        for row, old, new in zip(after.index, previous, after[name]):
            if key(old) != key(new):
                count += 1
                if len(examples) < 12:
                    examples.append({"row": int(row), "column": name, "before": scalar(old), "after": scalar(new)})
    return count, examples


def audit_parameters(op) -> dict:
    values = op.model_dump(exclude_none=True, exclude_defaults=True, exclude={"method", "columns"})
    for name in ("value", "replacements"):
        if name in values:
            values[name] = {"provided": True, "count": len(op.replacements) if name == "replacements" else 1}
    return values


def execute(source: pd.DataFrame, plan: Plan, target: str | None, weights: dict):
    """Return the improved frame, profile, combined changes, and remaining target."""
    before = source.copy(deep=True)
    before.index = pd.RangeIndex(1, len(source) + 1)
    frame = before.copy(deep=True)
    original_profile = analyze(before, plan.goal, weights)
    identifiers = {column["name"] for column in original_profile["columns"] if column["role"] == "identifier"}
    lineage = {column: column for column in before.columns}
    deferred, effects, warnings = [], [], []
    target_changed = False
    for op in plan.operations:
        validate(frame, op)
        if op.method == "to_number" and op.columns[0] in identifiers:
            raise DatasetError("This column looks like a record identifier. Keep its codes as text.")
        touches_target = target is not None and target in op.columns
        if plan.goal != "understand" and op.method in LEARNED:
            if not target:
                raise DatasetError("Confirm the column you want to predict before saving a rule for model preparation.")
            if touches_target:
                raise DatasetError("Rules that learn from the data cannot fill or change prediction labels.")
            values = frame[op.columns[0]].dropna()
            if values.empty or (op.method != "fill_mode" and values.map(
                    lambda value: key(value)[0] == "bool" or _not_numerical(value)).any()):
                raise DatasetError("Choose a column with suitable values for this later rule.")
            deferred.append(op.model_dump(exclude_none=True, exclude_defaults=True))
            continue

        previous = frame.copy(deep=True)
        groups = column_groups(frame, op.columns) if op.method.startswith("duplicate_") else None
        frame, failed, notes = apply_operation(frame, op, groups)
        if frame.empty:
            raise DatasetError("This plan would leave no records or no columns. Keep at least one of each.")
        if frame.size > config.MAX_CELLS or len(frame) > config.MAX_ROWS or len(frame.columns) > config.MAX_COLUMNS:
            raise DatasetError("This version exceeds the processing limits.", 413)
        mapping = {name: name for name in frame.columns}
        if op.method == "rename":
            old = op.columns[0]
            mapping[op.name] = old
            lineage[op.name] = lineage.pop(old)
            if old in identifiers:
                identifiers.remove(old)
                identifiers.add(op.name)
            if touches_target and op.name != old:
                target, target_changed = op.name, True
        if op.method == "drop_columns":
            for name in op.columns:
                lineage.pop(name)
                identifiers.discard(name)
            if touches_target:
                target, target_changed = None, True
        if touches_target and op.method not in {"rename", "drop_columns", "reorder"} and target in frame.columns:
            target_changed |= any(key(old) != key(new) for old, new in zip(previous.loc[frame.index, target], frame[target]))
        count, _ = differences(previous, frame, mapping)
        warnings.extend(notes)
        effects.append({
            "method": op.method, "columns": op.columns, "parameters": audit_parameters(op),
            "before_rows": len(previous), "after_rows": len(frame),
            "before_columns": len(previous.columns), "after_columns": len(frame.columns),
            "changed_cells": count, "removed_rows": len(previous) - len(frame),
            "failed": len(failed), "failed_rows": failed[:20], "warnings": notes,
            "repeated_groups": [group[:50] for group in (groups or [])[:20]],
        })

    if any(isinstance(value, str) and len(value) > 16_384
           for row in frame.itertuples(index=False, name=None) for value in row):
        raise DatasetError("An improvement would create an entry longer than the workspace supports.", 413)
    if deferred and any(spec["columns"][0] not in frame.columns for spec in deferred):
        raise DatasetError("A rule for model preparation refers to a column renamed or removed later in this plan. Put the rule after those changes.")
    if deferred and any(target in spec["columns"] for spec in deferred):
        raise DatasetError("A rule for model preparation cannot change the prediction column.")
    count, examples = differences(before, frame, lineage)
    removed = [column for column in before.columns if column not in lineage.values()]
    report = analyze(frame, plan.goal, weights)
    comparison = {
        "before": summary(original_profile), "after": summary(report), "changed_cells": count,
        "removed_rows": len(before) - len(frame), "removed_columns": removed, "examples": examples,
        "removed_record_examples": before.index.difference(frame.index).tolist()[:20],
        "effects": effects, "warnings": list(dict.fromkeys(warnings)), "deferred": deferred,
        "requires_removal": len(frame) < len(before) or bool(removed) or any(
            op.method.startswith("duplicate_") and op.columns for op in plan.operations),
        "requires_target": target_changed,
        "reordered": list(lineage[name] for name in frame.columns) != [name for name in before.columns if name not in removed],
        "renamed_columns": {old: name for name, old in lineage.items() if old != name},
    }
    return frame, report, comparison, target


def _not_numerical(value) -> bool:
    from backend.engines.data_intelligence.type_detector import number
    result = number(value)
    return result is None or not isfinite(result)



