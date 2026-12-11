"""Bounded diagnostics. Pass training rows only for data-derived checks."""
from datetime import date, datetime, time
from itertools import combinations
import re

import numpy as np

from backend.engines.eda.statistics import parse_date
from backend.engines.data_intelligence.profiler import scalar
from .splitting import token

LOCAL_DATE = re.compile(r"\d{1,2}([/-])\d{1,2}\1\d{4}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?")
ISO_DATETIME = re.compile(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}[ T]\d{2}:\d{2}.*")


def looks_datetime(value):
    if isinstance(value, (date, time)):
        return True
    if not isinstance(value, str):
        return False
    text = value.strip()
    if parse_date(text, "iso") is not None:
        return True
    # Identify either convention without choosing which date was intended.
    if re.fullmatch(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", text):
        try:
            datetime.strptime(text.replace("/", "-"), "%Y-%m-%d")
        except ValueError:
            return False
        return True
    if LOCAL_DATE.fullmatch(text):
        date_text = re.split("[ T]", text)[0]
        return any(parse_date(date_text, mode) is not None for mode in ("dmy", "mdy"))
    if ISO_DATETIME.fullmatch(text):
        try:
            datetime.fromisoformat(text.replace("/", "-"))
        except ValueError:
            return False
        return True
    return False


def datetime_like(values):
    return len(values) > 0 and sum(looks_datetime(value) for value in values) / len(values) >= .8


def extreme_target(values):
    """Return a conservative extreme count using outer (3 IQR) fences."""
    if len(values) < 8 or len(set(values)) < 4:
        return None
    scale = np.abs(values).max()
    scaled = values / scale
    low, high = np.quantile(scaled, [.25, .75])
    spread = high - low
    if spread <= 0:
        return None
    count = int(((scaled < low - 3 * spread) | (scaled > high + 3 * spread)).sum())
    return {"count": count, "training_count": len(values), "method": "outer_3_iqr"}


def proxy_mapping(inputs, labels):
    mapping = {}
    for key, label in zip(inputs, labels):
        if key not in mapping:
            mapping[key] = [label, 0, True]
        group = mapping[key]
        group[1] += 1
        group[2] &= group[0] == label
    return 2 <= len(mapping) and all(count >= 2 and consistent for _, count, consistent in mapping.values())


def pair_proxy_warnings(train, labels, included):
    """Review up to 12 low-cardinality inputs, with repeated support for every combination."""
    if len(train) < 8 or len(set(labels)) < 2:
        return []
    columns = []
    labels = [token(value) for value in labels]
    for name in included:
        series = train[name]
        if series.isna().any() or not 2 <= series.nunique() <= min(12, len(train) // 2):
            continue
        values = series.map(token).tolist()
        if not proxy_mapping(values, labels):
            columns.append((name, values))
        if len(columns) >= 12:
            break
    return [f"{left} + {right}: each repeated combination maps to one answer in training. Review whether the pair reveals the answer or uses post-event information."
            for (left, x), (right, y) in combinations(columns, 2) if proxy_mapping(zip(x, y), labels)][:6]


