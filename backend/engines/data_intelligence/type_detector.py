"""Infer descriptive roles separately from the values read from the source."""
import re
from datetime import date, datetime, time
from math import isfinite

import pandas as pd

DATE_PATTERN = r"^\d{1,4}[-/]\d{1,2}[-/]\d{1,4}(?:[ T].*)?$"
NUMBER_PATTERN = r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$"
_NUMBER = re.compile(NUMBER_PATTERN)
_LEADING_ZERO = re.compile(r"[+-]?0\d+")
_CODE = re.compile(r"0\d+|[A-Za-z]{1,6}[-_]\d+|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


def number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    token = str(value).strip()
    if not _NUMBER.fullmatch(token) or _LEADING_ZERO.fullmatch(token):
        return None
    candidate = float(token)
    return candidate if isfinite(candidate) else None


def kind(value: object) -> str:
    if isinstance(value, (date, datetime, time)):
        return "date"
    if isinstance(value, bool) or str(value).strip().lower() in {"true", "false", "yes", "no"}:
        return "boolean"
    if number(value) is not None:
        return "number"
    return "text"


def role(name: str, values: pd.Series, unique: int, kinds: set[str], dates: int) -> tuple[str, str]:
    if values.empty:
        return "unknown", "There are no values to classify."
    key = re.sub(r"([a-z])([A-Z])", r"\1_\2", name).lower()
    named_id = bool(re.search(r"(?:^|[^a-z0-9])(id|identifier|uuid|key|sku)(?:$|[^a-z0-9])", key))
    distinct = unique / len(values)
    if len(values) >= 2 and distinct >= 0.85:
        if named_id or (len(values) >= 5 and values.map(lambda v: bool(_CODE.fullmatch(str(v)))).mean() >= 0.9):
            return "identifier", "Most values are different and the name or value pattern resembles a record code."
    if dates / len(values) >= 0.8:
        return "date", "Most entries are dates or look like readable dates."
    if kinds == {"number"}:
        return "number", "Every nonempty entry can be read as a number."
    if kinds == {"boolean"}:
        return "boolean", "The entries use yes/no or true/false values."
    if kinds == {"text"} and not dates:
        if values.map(lambda value: len(str(value).split()) >= 5 or len(str(value)) >= 45).mean() >= 0.5:
            return "free_text", "Many entries look like descriptions or sentences."
        return "category", "The entries are short text labels or codes."
    return "unknown", "The entries do not share one clear type."

