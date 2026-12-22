"""Compute descriptive summaries and evidence-based next actions."""
from collections import Counter
from datetime import date, time
import math
import re

import numpy as np
import pandas as pd

from .issue_detector import detect, issue
from .quality import score
from .type_detector import DATE_PATTERN, kind, number, role

_DATE = re.compile(DATE_PATTERN)


def scalar(value):
    if isinstance(value, np.generic):
        value = value.item()
    if value is pd.NA or value is pd.NaT or (isinstance(value, float) and not math.isfinite(value)):
        return None
    if isinstance(value, (date, time)):
        return value.isoformat()
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return str(value)


def preview(frame: pd.DataFrame, offset: int = 0, limit: int = 20) -> dict:
    return {"columns": list(frame.columns), "total": len(frame), "offset": offset, "limit": limit,
            "rows": [[scalar(v) for v in row] for row in frame.iloc[offset:offset + limit].itertuples(index=False, name=None)]}


def row_identity(row):
    # CSV rows already contain only immutable strings and None. Their raw
    # values encode the complete type identity without allocating a tag per cell.
    # Mixed Excel or derived rows retain the typed representation.
    if all(type(value) is str or value is None for value in row):
        return row
    return tuple((type(value).__name__, scalar(value)) for value in row)


def column_profile(name: str, series: pd.Series) -> tuple[dict, list]:
    values = series.dropna()
    # Reuse frequency counts for homogeneous CSV strings. Mixed Excel cells
    # keep the original typed path so equal-looking values retain their type.
    strings = None
    if len(values) and all(type(v) is str for v in values):
        strings = Counter(values)
        parsed = Counter()
        for value, count in strings.items():
            parsed[kind(value)] += count
        date_like = [value for value in strings if _DATE.fullmatch(value.strip())]
        date_values = pd.to_datetime(pd.Series(date_like, dtype=object), format="mixed", errors="coerce")
        date_count = sum(strings[value] for value in date_like)
        valid_text_dates = sum(strings[value] for value, valid in zip(date_like, date_values.notna()) if valid)
        distinct = len(strings)
        parsed_type = "str"
        examples = list(strings)[:5]
    else:
        counts = Counter((type(v).__name__, scalar(v)) for v in values)
        parsed = Counter(kind(v) for v in values)
        date_like = [str(v) for v in values if isinstance(v, str) and _DATE.fullmatch(v.strip())]
        date_values = pd.to_datetime(pd.Series(date_like, dtype=object), format="mixed", errors="coerce")
        date_count = len(date_like)
        valid_text_dates = int(date_values.notna().sum())
        distinct = len(counts)
        parsed_type = ", ".join(sorted({t for t, _ in counts})) or "empty"
        examples = [value for _, value in list(counts)[:5]]
    valid_dates = valid_text_dates + parsed["date"]
    roles = set(parsed)
    if date_count and date_count == parsed["text"] and valid_text_dates:
        roles.discard("text")
        roles.add("date")
    suggested, reason = role(name, values, distinct, roles, valid_dates)
    missing = len(series) - len(values)
    result = {
        "name": name, "role": suggested, "reason": reason,
        "parsed_type": parsed_type,
        "missing": missing, "missing_percent": round(100 * missing / len(series), 2),
        "non_missing": len(values), "unique": distinct,
        "examples": examples,
        "constant": distinct == 1,
        "high_cardinality": distinct >= 20 and distinct / len(values) >= .8,
        "numeric": None, "frequent": [],
    }
    numbers = pd.Series(dtype=float)
    if suggested == "number":
        if strings is not None and distinct < len(values) / 2:
            numbers = values.map({value: number(value) for value in strings}).astype(float)
        else:
            numbers = values.map(number).astype(float)
        with np.errstate(over="ignore", invalid="ignore"):
            quantiles = numbers.quantile([.25, .5, .75])
            result["numeric"] = {key: scalar(value) for key, value in {
                "minimum": numbers.min(), "maximum": numbers.max(), "mean": numbers.mean(),
                "median": quantiles[.5], "standard_deviation": numbers.std(),
                "q1": quantiles[.25], "q3": quantiles[.75],
                "skewness": numbers.skew() if len(numbers) >= 3 and distinct > 1 else None,
            }.items()}
    if suggested in {"category", "boolean"}:
        frequent = strings.most_common(8) if strings is not None else [(value, count) for (_, value), count in counts.most_common(8)]
        result["frequent"] = [{"value": value, "count": count} for value, count in frequent]
    patterns = {("-" if "-" in value[:10] else "/", len(re.split(r"[-/]", value.strip(), maxsplit=1)[0]) == 4)
                for value in date_like}
    invalid = len(values) - valid_dates if suggested == "date" else date_count - valid_text_dates
    return result, detect(name, values, result, roles, invalid, len(patterns), numbers, string_counts=strings)


def suggestions(columns: list[dict], goal: str) -> list[dict]:
    if goal not in {"category", "number"}:
        return []
    matches = []
    for column in columns:
        name, role_name, distinct = column["name"], column["role"], column["unique"]
        if distinct < 2 or column["missing_percent"] >= 50 or role_name == "identifier":
            continue
        name_hint = bool(re.search(r"target|outcome|price|sales|revenue|salary|class|label|churn|status", name, re.I))
        if goal == "number" and role_name == "number":
            reason = f"Contains numbers with {distinct} different values."
        elif goal == "category" and role_name in {"category", "boolean", "number"} and distinct <= min(20, max(2, column["non_missing"] // 2)):
            reason = f"Contains {distinct} different values that could form categories."
        else:
            continue
        matches.append((name_hint, {"column": name, "reason": reason + (" The name also resembles a result you might predict." if name_hint else "")}))
    return [item for _, item in sorted(matches, key=lambda pair: not pair[0])[:5]]


def analyze(frame: pd.DataFrame, goal: str, weights: dict | None = None) -> dict:
    columns, issues = [], []
    for name, series in frame.items():
        column, findings = column_profile(name, series)
        columns.append(column)
        issues.extend(findings)
    rows, width = frame.shape
    missing = sum(item["missing"] for item in columns)
    # Use source values with type tags, before any semantic conversion.
    repeated = rows - len({row_identity(row) for row in frame.itertuples(index=False, name=None)})
    if repeated:
        issues.insert(0, issue("repeated", [], repeated, "Some records repeat every entry in another record.",
                               "Check whether these repeated records should be kept."))
    quality = score(rows, rows * width, missing, repeated, **({"weights": weights} if weights is not None else {}))
    recommendations = [{"issue": item["type"], "columns": item["columns"], "action": item["action"]}
                       for item in issues]
    return {"rows": rows, "column_count": width, "total_cells": rows * width, "missing_cells": missing,
            "missing_percent": round(100 * missing / (rows * width), 2), "repeated_rows": repeated,
            "memory_bytes": int(frame.memory_usage(deep=True).sum()),
            "type_counts": dict(Counter(item["role"] for item in columns)), "columns": columns,
            "issues": issues, "quality": quality, "recommendations": recommendations,
            "suggestions": suggestions(columns, goal), "preview": preview(frame)}

