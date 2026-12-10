"""Turn measured profiling findings into optional, configurable suggestions."""
import hashlib
import json

from .operations import FIELDS, LEARNED, REMOVALS

OPTIONS = {
    "missing": ["fill_constant", "fill_mean", "fill_median", "fill_mode", "drop_incomplete", "drop_columns"],
    "repeated": ["duplicate_first", "duplicate_last", "duplicate_selected"],
    "whitespace": ["trim", "collapse_spaces"],
    "category_format": ["replace_categories", "lower", "upper", "title"],
    "mixed": ["to_number", "to_text", "to_boolean", "parse_date"],
    "date_format": ["parse_date", "format_date"],
    "unusual": ["replace_unusual", "drop_unusual", "fixed_limits", "clip_iqr"],
    "constant": ["drop_columns"],
}


def recommend(profile: dict, prediction: bool, target: str | None) -> list[dict]:
    columns = {item["name"]: item for item in profile["columns"]}
    result = []
    for issue in profile["issues"]:
        category, affected = issue["type"], issue["columns"]
        choices = list(OPTIONS.get(category, []))
        column = columns[affected[0]] if affected else None
        if category == "missing":
            if column["role"] != "number":
                choices = [method for method in choices if method not in {"fill_mean", "fill_median"}]
            if not column["non_missing"]:
                choices.remove("fill_mode")
        if target and target in affected:
            choices = [method for method in choices if method not in LEARNED]
        if column and column["role"] == "identifier" and category != "missing":
            choices = [method for method in choices if method in {"trim", "collapse_spaces"}]
        suggested = choices[0] if choices else None
        removable = any(choice in REMOVALS for choice in choices)
        deferred = [choice for choice in choices if prediction and choice in LEARNED]
        result.append({
            "id": hashlib.sha256(json.dumps([category, affected]).encode()).hexdigest()[:20],
            "issue": category, "columns": affected, "reason": issue["explanation"],
            "action": issue["action"], "count": issue["count"],
            "unit": "records" if category == "repeated" else "entries",
            "suggested": suggested, "alternatives": choices[1:],
            "parameters": {"columns": affected},
            "method_parameters": {choice: sorted(FIELDS.get(choice, set())) for choice in choices},
            "consequences": ("Removing records or columns leaves them out of the new version."
                             if removable else "Check the preview to make sure the change matches your intent."),
            "removes_information": removable,
            "requires_confirmation": removable or bool(target and target in affected),
            "deferred": suggested in deferred, "deferred_methods": deferred,
        })
    return result

