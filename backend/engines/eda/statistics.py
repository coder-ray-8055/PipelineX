"""Statistical primitives for read-only worksheet exploration."""
from collections import Counter
from datetime import date, datetime
from math import ceil, isfinite, log2
import re

import numpy as np
import pandas as pd

from backend.engines.cleaning.operations import key
from backend.engines.data_intelligence.type_detector import number

DATE_FORMATS = {
    "dmy": (("%d/%m/%Y", r"\d{1,2}/\d{1,2}/\d{4}"), ("%d-%m-%Y", r"\d{1,2}-\d{1,2}-\d{4}")),
    "mdy": (("%m/%d/%Y", r"\d{1,2}/\d{1,2}/\d{4}"), ("%m-%d-%Y", r"\d{1,2}-\d{1,2}-\d{4}")),
}


def finite(value):
    return float(value) if value is not None and isfinite(value) else None


def numeric(series: pd.Series) -> pd.Series:
    """Parse only finite numbers and preserve index alignment for pairwise checks."""
    return series.map(number).astype(float).dropna()


def describe(values: pd.Series) -> dict:
    """Scale extreme values before numerical reductions and report unavailable measures."""
    names = ("min", "max", "mean", "median", "std", "variance", "q1", "q3", "iqr", "skewness")
    if values.empty:
        return dict.fromkeys(names)
    raw = values.to_numpy(dtype=float)
    scale = max(abs(raw.min()), abs(raw.max())) or 1.0
    scaled = raw / scale
    with np.errstate(over="ignore", invalid="ignore", under="ignore"):
        q1, median, q3 = np.quantile(scaled, [.25, .5, .75])
        deviation = np.std(scaled, ddof=1) * scale if len(raw) > 1 else None
        skew = pd.Series(scaled).skew() if len(raw) > 2 and raw.min() != raw.max() else None
        return dict(zip(names, map(finite, (
            raw.min(), raw.max(), np.mean(scaled) * scale, median * scale,
            deviation, np.square(deviation) if deviation is not None else None,
            q1 * scale, q3 * scale, (q3 - q1) * scale, skew,
        ))))


def histogram(values: pd.Series, maximum: int, requested: int | None) -> list[dict]:
    if values.empty:
        return []
    low, high = float(values.min()), float(values.max())
    if low == high:
        return [{"label": f"{low:.7g}", "lower": low, "upper": high, "value": len(values)}]
    # An equal-width grid in scaled space avoids overflow across extreme ranges.
    scale = max(abs(low), abs(high))
    scaled = values.to_numpy() / scale
    bins = requested or min(maximum, ceil(log2(len(values))) + 1)
    edges = np.unique(np.linspace(scaled.min(), scaled.max(), bins + 1))
    if len(edges) < 2:
        return [{"label": f"{low:.7g} to {high:.7g}", "lower": low, "upper": high, "value": len(values)}]
    counts, _ = np.histogram(scaled, bins=edges)
    return [{"label": f"{a * scale:.7g} to {b * scale:.7g}", "lower": float(a * scale),
             "upper": float(b * scale), "value": int(count)} for a, b, count in zip(edges[:-1], edges[1:], counts)]


def frequencies(series: pd.Series, top: int) -> tuple[list[dict], dict]:
    counts = Counter(key(value) for value in series.dropna())
    ordered = counts.most_common()
    valid = sum(counts.values())

    def label(token):
        kind, value = token
        text = str(value)
        if len(text) > 140:
            text = text[:137] + "…"
        if value == "Other" or any(other[0] != kind and str(other[1]) == str(value) for other in counts):
            return f"{text} ({kind} category)"
        return text

    rows = [{"label": label(token), "value": count, "percent": 100 * count / valid,
             "rare": count / valid < .05, "aggregate": False} for token, count in ordered[:top]]
    rest = sum(count for _, count in ordered[top:])
    if rest:
        rows.append({"label": "Other categories (combined)", "value": rest, "percent": 100 * rest / valid,
                     "rare": False, "aggregate": True})
    return rows, {"distinct": len(counts), "rare_categories": sum(count / valid < .05 for count in counts.values()),
                  "most_common_percent": 100 * ordered[0][1] / valid if valid else None,
                  "least_common_count": ordered[-1][1] if valid else None}


def related(x: pd.Series, y: pd.Series, method: str, minimum: int):
    pairs = pd.concat([x.rename("x"), y.rename("y")], axis=1).dropna()
    if len(pairs) < minimum or pairs.x.nunique() < 2 or pairs.y.nunique() < 2:
        return pairs, None
    if method == "spearman":
        arrays = pairs.rank(method="average").to_numpy()
    else:
        arrays = pairs.to_numpy()
        arrays = arrays / np.abs(arrays).max(axis=0)
    with np.errstate(invalid="ignore", divide="ignore"):
        coefficient = np.corrcoef(arrays, rowvar=False)[0, 1]
    return pairs, finite(np.clip(coefficient, -1, 1))


def parse_date(value, mode: str):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if not isinstance(value, str):
        return None
    value = value.strip()
    if re.fullmatch(r"\d{4}[-/]\d{2}[-/]\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?)?", value):
        try:
            return datetime.fromisoformat(value.replace("/", "-")).date()
        except ValueError:
            return None
    for fmt, pattern in DATE_FORMATS.get(mode, ()):
        if re.fullmatch(pattern, value):
            try:
                return datetime.strptime(value, fmt).date()
            except ValueError:
                return None
    return None


def summarize(values: pd.Series, method: str):
    if method == "count":
        return len(values)
    if values.empty:
        return None
    if method == "sum":
        array = values.to_numpy()
        scale = np.abs(array).max() or 1.0
        with np.errstate(over="ignore"):
            return finite(np.sum(array / scale) * scale)
    return describe(values)[method]

