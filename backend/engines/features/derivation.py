"""Deterministic raw feature derivation with training-fitted bin edges."""
from datetime import datetime
import json
from math import isclose
import re

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin

from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.data_intelligence.type_detector import number
from backend.engines.eda.statistics import parse_date
from backend.engines.preprocessing.engine import risk
from backend.engines.preprocessing.review import pair_proxy_warnings, proxy_mapping
from backend.engines.preprocessing.categories import token

INTERACTIONS = {"add": np.add, "subtract": np.subtract, "multiply": np.multiply, "divide": np.divide}
DATE_PARTS = {"year": lambda d: d.year, "month": lambda d: d.month, "day": lambda d: d.day,
              "weekday": lambda d: d.weekday(), "quarter": lambda d: (d.month - 1) // 3 + 1,
              "weekend": lambda d: int(d.weekday() >= 5)}


def readable(value):
    text = str(value)
    if text.startswith("["):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, list) and len(parsed) == 2:
                return str(parsed[1])
        except ValueError:
            pass
    return text


def identifier_like(series):
    """Flag mostly unique code-like text using only the current training partition."""
    values = series.dropna()
    if len(values) < 8 or values.nunique() / len(values) < .9:
        return False
    pattern = r"(?:0\d{3,}|[A-Za-z]{1,6}[-_]\d+|[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})"
    return sum(isinstance(value, str) and re.fullmatch(pattern, value) is not None
               for value in values) / len(values) >= .9


def numeric(series):
    return series.map(number).astype(float).to_numpy()


def date_value(value, mode):
    parsed = parse_date(value, mode)
    if parsed is not None or not isinstance(value, str):
        return parsed
    value = value.strip()
    match = re.fullmatch(r"(\d{1,2}([/-])\d{1,2}\2\d{4})[ T](\d{2}:\d{2}(?::\d{2})?)", value)
    if mode in {"dmy", "mdy"} and match:
        try:
            datetime.strptime(match[3], "%H:%M:%S" if len(match[3]) == 8 else "%H:%M")
        except ValueError:
            return None
        return parse_date(match.group(1), mode)
    if mode == "iso" and re.fullmatch(r"\d{4}[-/]\d{1,2}[-/]\d{1,2}", value):
        try:
            return datetime.strptime(value.replace("/", "-"), "%Y-%m-%d").date()
        except ValueError:
            return None
    return None


def definitions(original, operations):
    """Resolve collision-safe names without examining any values."""
    used = set(original)
    out = []
    for op in operations:
        method, column = op["method"], op["column"]
        other, parts = op.get("other"), op.get("components", [])
        if method in INTERACTIONS and (not other or other == column):
            raise DatasetError("Choose two different columns for an interaction.")
        if method not in INTERACTIONS and other:
            raise DatasetError("Only interactions use a second column.")
        if method == "date" and (not parts or len(parts) != len(set(parts))):
            raise DatasetError("Choose distinct date parts to extract.")
        if method != "date" and parts:
            raise DatasetError("Only calendar transformations accept date parts.")
        defaults = {"bins": 5, "strategy": "quantile", "date_format": "iso"}
        accepted = {"bin": {"bins", "strategy"}, "date": {"date_format"}}.get(method, set())
        if any(op.get(key, value) != value and key not in accepted for key, value in defaults.items()):
            raise DatasetError("One or more settings do not apply to the chosen transformation.")
        labels = ([f"{column} · {part}" for part in parts] if method == "date" else
                  [f"{column} {method} {other}" if other else f"{column} · {method}"])
        names = []
        for label in labels:
            name, index = label, 1
            while name in used:
                index += 1
                name = f"{label} ({index})"
            used.add(name)
            names.append(name)
        out.append({"config": op, "names": names, "sources": [column, other] if other else [column]})
    return out


class RawFeatures(TransformerMixin, BaseEstimator):
    def __init__(self, original_columns, retained, operations, allow_risky=False, protected=()):
        self.original_columns = original_columns
        self.retained = retained
        self.operations = operations
        self.allow_risky = allow_risky
        self.protected = protected

    def fit(self, X, y=None):
        self.definitions_ = definitions(self.original_columns, self.operations)
        self.edges_ = {}
        needed = set(self.retained)
        for item in self.definitions_:
            needed.update(item["sources"])
        if not needed.issubset(X.columns):
            raise DatasetError("A chosen column is missing from this worksheet.")
        for index, item in enumerate(self.definitions_):
            op = item["config"]
            if op["method"] == "bin":
                values = numeric(X[op["column"]])
                values = values[np.isfinite(values)]
                if len(np.unique(values)) < 2:
                    raise DatasetError(f"{op['column']} needs at least two different training numbers for ranges.")
                scale = np.abs(values).max() or 1.
                scaled = values / scale
                grid = np.linspace(0, 1, op["bins"] + 1)
                edges = np.quantile(scaled, grid) if op["strategy"] == "quantile" else np.linspace(scaled.min(), scaled.max(), len(grid))
                self.edges_[index] = (float(scale), np.unique(edges)[1:-1])
        derived = self.transform(X)
        self.missing_ = {name: int(derived[name].isna().sum()) for item in self.definitions_ for name in item["names"]}
        self.warnings_ = []
        for name, count in self.missing_.items():
            if count == len(X):
                raise DatasetError(f"{name} produced no usable training values. Check its date format, numbers or domain.")
        original_risk = [name for name in self.retained if risk(name) or name in self.protected or identifier_like(X[name])]
        if original_risk:
            self.warnings_.append("Review possible identifiers or post-event inputs: " + ", ".join(original_risk))
        for item in self.definitions_:
            if any(risk(source) or source in self.protected or identifier_like(X[source]) for source in item["sources"]):
                self.warnings_.append("Review the timing of sources used to make " + ", ".join(item["names"]) + ".")
        if y is not None:
            labels = np.asarray(y)
            for name in derived:
                values = derived[name]
                valid = values.notna().to_numpy()
                if valid.sum() < 3:
                    continue
                left, right = values.to_numpy()[valid], labels[valid]
                right = [readable(value) for value in right]
                comparisons = [(number(a), number(b)) for a, b in zip(left, right)]
                if all((isclose(a, b, rel_tol=1e-12, abs_tol=1e-12) if a is not None and b is not None else str(raw).strip().casefold() == answer.strip().casefold())
                       for (a,b),raw,answer in zip(comparisons,left,right)):
                    self.warnings_.append(f"{name} matches the answer in every comparable training row. Review this possible target copy.")
                elif len(left) >= 8 and proxy_mapping(map(token, left), right):
                    self.warnings_.append(f"{name} maps repeated training inputs to single answers. Check whether this input reveals the answer.")
            readable_labels = [readable(value) for value in labels] if len(derived.columns) else labels
            self.warnings_.extend(pair_proxy_warnings(derived, readable_labels, list(derived.columns)))
        if self.warnings_ and not self.allow_risky:
            raise DatasetError(self.warnings_[0] + " Remove the input or transformation, or explicitly acknowledge the risk before continuing.")
        return self

    def transform(self, X):
        result = X[self.retained].copy()
        for index,item in enumerate(self.definitions_):
            op, names = item["config"], item["names"]
            raw = X[op["column"]]
            method = op["method"]
            if method == "date":
                parsed = [date_value(value, op["date_format"]) for value in raw]
                for name, part in zip(names, op["components"]):
                    result[name] = np.asarray([DATE_PARTS[part](value) if value is not None else np.nan for value in parsed])
                continue
            values = numeric(raw)
            with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
                if method == "log":
                    values = np.log1p(np.where(values >= 0, values, np.nan))
                elif method == "bin":
                    scale, edges = self.edges_[index]
                    values = np.where(np.isfinite(values), np.searchsorted(edges, values / scale, side="right"), np.nan)
                else:
                    other = numeric(X[op["other"]])
                    values = INTERACTIONS[method](values, np.where(other == 0, np.nan, other) if method == "divide" else other)
            result[names[0]] = np.where(np.isfinite(values), values, np.nan)
        return result

    def get_feature_names_out(self, input_features=None):
        return np.asarray(self.retained + [name for item in self.definitions_ for name in item["names"]], dtype=object)




