"""Stateless category normalization, shared by splitting and transformers."""
import json

from backend.engines.data_intelligence.profiler import scalar


def token(value):
    return json.dumps([type(value).__name__, scalar(value)], ensure_ascii=False)

MISSING_CATEGORY = "<PipelineX missing>"


def category_token(value, trim=False, case="none"):
    if isinstance(value, str):
        if trim:
            value = value.strip()
        if case != "none":
            value = getattr(value, case)()
    return token(value)


def category_name(value):
    if value == MISSING_CATEGORY:
        return "Missing"
    try:
        kind, original = json.loads(value)
    except (TypeError, ValueError):
        return str(value)
    if original is None:
        return "Missing"
    if kind == "bool":
        return ("True" if original else "False") + " (yes/no)"
    if kind == "str":
        return original or "(empty text)"
    return f"{original} ({kind})"


