"""Deterministic cleaning operations over a copy indexed by source record number."""
from collections import Counter, defaultdict
from datetime import datetime
from math import isfinite
import re

import pandas as pd

from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.data_intelligence.profiler import scalar
from backend.engines.data_intelligence.type_detector import number
from backend.schemas.cleaning import Operation

FIELDS = {
    "fill_constant": {"value"}, "duplicate_selected": {"rows"}, "replace_categories": {"replacements"},
    "to_boolean": {"replacements"}, "parse_date": {"input_format"},
    "format_date": {"input_format", "output_format"}, "replace_unusual": {"rows", "value"},
    "drop_unusual": {"rows"}, "fixed_limits": {"minimum", "maximum"}, "rename": {"name"},
}
LEARNED = {"fill_mean", "fill_median", "fill_mode", "clip_iqr"}
REMOVALS = {"drop_incomplete", "duplicate_first", "duplicate_last", "duplicate_selected", "drop_unusual", "drop_columns"}
DATE_FORMATS = {
    "%Y-%m-%d": r"\d{4}-\d{2}-\d{2}", "%d/%m/%Y": r"\d{2}/\d{2}/\d{4}",
    "%m/%d/%Y": r"\d{2}/\d{2}/\d{4}", "%Y/%m/%d": r"\d{4}/\d{2}/\d{2}",
    "%d-%m-%Y": r"\d{2}-\d{2}-\d{4}", "%m-%d-%Y": r"\d{2}-\d{2}-\d{4}",
}
TEXT = {"trim", "collapse_spaces", "lower", "upper", "title"}
TYPED = {"to_number", "to_text", "to_boolean", "parse_date", "format_date"}


def key(value) -> tuple:
    return type(value).__name__, scalar(value)


def column_groups(frame: pd.DataFrame, columns: list[str]) -> list[list[int]]:
    """Group equal values with type-sensitive comparison."""
    groups = defaultdict(list)
    source = frame[columns] if columns else frame
    for index, row in zip(frame.index, source.itertuples(index=False, name=None)):
        groups[tuple(map(key, row))].append(int(index))
    return [group for group in groups.values() if len(group) > 1]


def unusual_rows(series: pd.Series) -> tuple[list[int], tuple[float, float] | None]:
    numbers = series.dropna().map(number)
    if len(numbers) < 8 or numbers.isna().any() or series.dropna().nunique() < 4:
        return [], None
    q1, q3 = numbers.quantile([.25, .75])
    width = q3 - q1
    low, high = q1 - 1.5 * width, q3 + 1.5 * width
    if width <= 0 or not isfinite(low) or not isfinite(high):
        return [], None
    return numbers.index[(numbers < low) | (numbers > high)].tolist(), (float(low), float(high))


def validate(frame: pd.DataFrame, op: Operation) -> None:
    supplied = {k for k in op.model_fields_set - {"method", "columns"} if getattr(op, k) not in (None, [])}
    if supplied != FIELDS.get(op.method, set()):
        raise DatasetError("This improvement is missing a setting or contains a setting it does not use.")
    columns = op.columns
    if len(set(columns)) != len(columns) or not set(columns).issubset(frame.columns):
        raise DatasetError("Choose existing columns without repeating them.")
    if op.method.startswith("duplicate_"):
        pass  # An empty list means match complete records.
    elif op.method in {"drop_columns", "drop_incomplete", "reorder"}:
        if not columns:
            raise DatasetError("Choose at least one column.")
    elif len(columns) != 1:
        raise DatasetError("Choose one column for this improvement.")
    if len(op.rows) != len(set(op.rows)) or not set(op.rows).issubset(frame.index):
        raise DatasetError("Choose record numbers that still exist in this plan.")
    if op.method in {"parse_date", "format_date"} and (op.input_format not in DATE_FORMATS or
            (op.method == "format_date" and op.output_format not in DATE_FORMATS)):
        raise DatasetError("Choose an explicit date format.")
    if op.method == "fixed_limits" and op.minimum > op.maximum:
        raise DatasetError("The lower limit must be no greater than the upper limit.")
    if op.method in {"replace_categories", "to_boolean"}:
        sources = {key(pair.source) for pair in op.replacements}
        if len(sources) != len(op.replacements):
            raise DatasetError("Each original value can be mapped only once.")
        if op.method == "to_boolean" and any(type(pair.value) is not bool for pair in op.replacements):
            raise DatasetError("Choose true or false for each Boolean mapping.")


def transform_value(value, op: Operation, mapping: dict):
    """Return a converted value, preserving failed inputs in the caller."""
    method = op.method
    if method in TEXT:
        if not isinstance(value, str):
            return value
        if method == "collapse_spaces":
            return re.sub(r" {2,}", " ", value)
        return value.strip() if method == "trim" else getattr(value, method)()
    if method == "replace_categories":
        return mapping.get(key(value), value)
    if method == "to_boolean":
        if isinstance(value, bool):
            return value
        return mapping[key(value)]
    if method == "to_number":
        converted = number(value)
        if converted is None:
            raise ValueError("Not a number")
        if isinstance(value, int):
            return value
        if isinstance(value, str) and re.fullmatch(r"[+-]?\d+", value.strip()):
            integer = int(value)
            if abs(integer) > 2**53 - 1:
                raise ValueError("Integer too large for reliable spreadsheet conversion")
            return integer
        return converted
    if method == "to_text":
        return str(value) if number(value) is not None else value
    if isinstance(value, datetime):
        parsed = value
    elif not isinstance(value, str) or not re.fullmatch(DATE_FORMATS[op.input_format], value):
        raise ValueError("Date format did not match")
    else:
        parsed = datetime.strptime(value, op.input_format)
    return parsed if method == "parse_date" else parsed.strftime(op.output_format)


def compatible_constant(series: pd.Series, value):
    present = series.dropna()
    if present.empty:
        return value
    if all(number(v) is not None for v in present):
        candidate = number(value)
        if candidate is None:
            raise DatasetError("Enter a number for this numerical column.")
        return candidate
    if all(type(v) is bool for v in present):
        if type(value) is not bool:
            raise DatasetError("Choose true or false for this column.")
    elif all(isinstance(v, str) for v in present) and not isinstance(value, str):
        raise DatasetError("Enter text for this column.")
    if isinstance(value, str) and value == "":
        raise DatasetError("Use a nonempty value to fill missing information.")
    return value


def apply_operation(frame: pd.DataFrame, op: Operation, groups: list[list[int]] | None = None) -> tuple[pd.DataFrame, list[int], list[str]]:
    """Apply one validated operation and return failures and warnings."""
    method, columns = op.method, op.columns
    failed, warnings = [], []
    if method.startswith("duplicate_"):
        if groups is None:
            groups = column_groups(frame, columns)
        if method == "duplicate_selected":
            known = {row for group in groups for row in group}
            if not set(op.rows) <= known or any(set(group) <= set(op.rows) for group in groups):
                raise DatasetError("Select repeated records and keep at least one from each group.")
            removal = op.rows
        else:
            removal = [row for group in groups for row in (group[1:] if method == "duplicate_first" else group[:-1])]
        if columns:
            warnings.append("Records may differ in other columns even though the chosen values match.")
        return frame.drop(index=removal), failed, warnings
    if method == "drop_incomplete":
        return frame.dropna(subset=columns), failed, warnings
    if method == "drop_columns":
        return frame.drop(columns=columns), failed, warnings
    if method == "reorder":
        if set(columns) != set(frame.columns):
            raise DatasetError("List every column exactly once to reorder them.")
        return frame[columns], failed, warnings
    column = columns[0]
    if method == "rename":
        if not op.name.strip() or (op.name != column and op.name in frame.columns):
            raise DatasetError("Choose a different, nonempty column name.")
        return frame.rename(columns={column: op.name}), failed, warnings
    series = frame[column]
    if method.startswith("fill_"):
        present = series.dropna()
        if method == "fill_constant":
            if op.value == "":
                raise DatasetError("Use a nonempty value to fill missing information.")
            value = compatible_constant(series, op.value)
        elif present.empty:
            raise DatasetError("This column has no values to learn from. Enter a value or leave it unchanged.")
        elif method == "fill_mode":
            counts = Counter(key(value) for value in present)
            winner = counts.most_common(1)[0][0]
            value = next(item for item in present if key(item) == winner)
            if sum(count == counts[winner] for count in counts.values()) > 1:
                warnings.append("Several values are equally common. The first one in this version was used.")
        else:
            numbers = present.map(number)
            if numbers.isna().any():
                raise DatasetError("Average and middle values require a numerical column.")
            value = float(numbers.mean() if method == "fill_mean" else numbers.median())
            if not isfinite(value):
                raise DatasetError("A finite fill value could not be calculated.")
        frame.loc[series.isna(), column] = value
    elif method in {"replace_unusual", "drop_unusual", "fixed_limits", "clip_iqr"}:
        if method == "fixed_limits":
            bounds = op.minimum, op.maximum
            flagged = []
        else:
            flagged, bounds = unusual_rows(series)
        if method in {"replace_unusual", "drop_unusual"}:
            if not set(op.rows) <= set(flagged):
                raise DatasetError("Choose records that are currently flagged as unusual in this column.")
            if method == "drop_unusual":
                return frame.drop(index=op.rows), failed, warnings
            replacement = number(op.value)
            if replacement is None:
                raise DatasetError("Enter a valid numerical replacement.")
            frame.loc[op.rows, column] = replacement
        else:
            if bounds is None:
                raise DatasetError("There are too few suitable numbers to calculate limits.")
            low, high = bounds
            for row, original in series.dropna().items():
                value = number(original)
                if value is None:
                    failed.append(int(row))
                elif value < low or value > high:
                    frame.at[row, column] = min(max(value, low), high)
    else:
        mapping = {key(pair.source): pair.value for pair in op.replacements}
        for row, original in series.dropna().items():
            try:
                frame.at[row, column] = transform_value(original, op, mapping)
            except (ValueError, KeyError, OverflowError):
                failed.append(int(row))
    if failed:
        warnings.append(f"{len(failed)} entries could not be converted and kept their original values.")
    return frame, failed, warnings


