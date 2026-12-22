"""Review candidates from explicit, repeatable checks."""
from collections import Counter
import re

import pandas as pd


def issue(code: str, columns: list[str], count: int, explanation: str, action: str,
          severity: str = "review", **details) -> dict:
    return dict(type=code, columns=columns, count=count, severity=severity,
                explanation=explanation, action=action, details=details)


def detect(name: str, values: pd.Series, column: dict, kinds: set[str],
           invalid_dates: int, date_styles: int, numbers: pd.Series, *, string_counts=None) -> list[dict]:
    result = []

    def add(code, count, explanation, action, severity="review", **details):
        if count:
            result.append(issue(code, [name], count, explanation, action, severity, **details))

    n = len(values)
    add("missing", column["missing"], "Some entries are empty.", "Review which entries are missing.",
        "high" if column["missing_percent"] >= 50 else "review")
    add("constant", n if column["constant"] else 0, "The filled entries all have the same value.",
        "Consider whether this column adds useful information.", "info")
    add("identifier", n if column["role"] == "identifier" else 0, "This may be a record identifier.",
        "Check whether the column is a label for records or useful information.", "info")
    add("high_cardinality", n if column["high_cardinality"] else 0, "This column has many different values.",
        "Check whether these are codes, names, or categories with few records.", "info",
        distinct=column["unique"])
    if len(kinds) > 1:
        add("mixed", n, "This column contains different types of information.",
            "Check whether the entries should use a common format.", types=sorted(kinds))
    strings = string_counts if string_counts is not None else Counter(v for v in values if isinstance(v, str))
    add("whitespace", sum(count for value, count in strings.items() if value != value.strip() or re.search(r"\s{2,}", value)),
        "Some entries contain extra spaces.", "Review spacing before grouping these values.")
    if column["role"] in {"category", "boolean"}:
        aliases: dict[str, tuple[int, int]] = {}
        for value, count in strings.items():
            key = " ".join(value.split()).casefold()
            distinct, total = aliases.get(key, (0, 0))
            aliases[key] = distinct+1, total+count
        add("category_format", sum(total for distinct, total in aliases.values() if distinct > 1),
            "Some labels differ only in capitalization or spaces.", "Check whether these labels mean the same thing.")
    if invalid_dates or date_styles > 1:
        add("date_format", n if date_styles > 1 else invalid_dates,
            "Some dates use different formats or could not be read.", "Check the date format against your source.",
            unreadable=invalid_dates, formats=date_styles)
    if column["role"] == "number" and len(numbers) >= 8 and column["unique"] >= 4:
        q1, q3 = numbers.quantile([.25, .75])
        spread = q3 - q1
        low, high = q1 - 1.5 * spread, q3 + 1.5 * spread
        from math import isfinite
        if spread > 0 and isfinite(low) and isfinite(high):
            add("unusual", int(((numbers < low) | (numbers > high)).sum()),
                "Some numbers are far from most of the others.", "Check whether these numbers are correct for their records.",
                lower=float(low), upper=float(high), rule="1.5 × interquartile range")
    return result

