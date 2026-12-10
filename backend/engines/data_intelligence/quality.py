"""Quality estimates use only dimensions supported by evidence."""
from collections.abc import Mapping

DEFAULT_WEIGHTS = {"completeness": 0.6, "uniqueness": 0.4}
EXPLANATION = ("This estimate combines how much information is present and how many records are distinct. "
               "It cannot tell whether the information is correct or whether repeated records are intentional.")


def score(rows: int, cells: int, missing: int, repeated: int,
          weights: Mapping[str, float] = DEFAULT_WEIGHTS) -> dict:
    """Normalize available positive weights and report unmeasured dimensions."""
    from math import isfinite

    if not rows > 0 or not cells >= rows or not 0 <= missing <= cells or not 0 <= repeated < rows:
        raise ValueError("Invalid dataset counts")
    dimensions = {"completeness": 100 * (1 - missing / cells), "uniqueness": 100 * (1 - repeated / rows)}
    if set(weights) != set(dimensions) or any(not isfinite(w) or w < 0 for w in weights.values()) or not sum(weights.values()):
        raise ValueError("Provide finite nonnegative completeness and uniqueness weights")
    normalized = {name: weights[name] / sum(weights.values()) for name in dimensions}
    return {
        "overall": round(sum(normalized[k] * v for k, v in dimensions.items()), 2),
        "dimensions": {name: round(value, 2) for name, value in dimensions.items()},
        "unavailable": {"validity": "No rules for correct values were supplied.",
                        "consistency": "No agreed formats or cross-column rules were supplied."},
        "weights": normalized, "explanation": EXPLANATION,
    }

