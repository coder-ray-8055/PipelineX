"""Rebuildable sklearn preprocessing. All inferred roles and learned state belong to fit."""
from math import isfinite

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, MinMaxScaler, OneHotEncoder, OrdinalEncoder, RobustScaler, StandardScaler

from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.data_intelligence.type_detector import number
from .categories import MISSING_CATEGORY, category_name, category_token
from .review import datetime_like

ONEHOT_WARNING_LIMIT = 32
TOTAL_WARNING_LIMIT = 256


def normalize(frame, *, kind, trim=False, case="none"):
    series = frame.iloc[:, 0]
    if kind == "numeric":
        return series.map(number).astype(float).to_numpy().reshape(-1, 1)
    return np.asarray([np.nan if pd.isna(value) else category_token(value, trim, case) for value in series], dtype=object).reshape(-1, 1)


class TrainingColumns(TransformerMixin, BaseEstimator):
    """Resolve auto roles from the current fit partition and build an independent ColumnTransformer."""

    def __init__(self, rules, allow_high_cardinality=False):
        self.rules = rules
        self.allow_high_cardinality = allow_high_cardinality

    def fit(self, X, y=None):
        self.resolved_ = []
        transformers = []
        estimated = 0
        for i, rule in enumerate(self.rules):
            column = rule["column"]
            values = X[column].dropna()
            kind = rule["kind"]
            date_detected = datetime_like(values)
            if kind == "auto" and date_detected:
                raise DatasetError(f"{column} looks like a date or time in the training records. Leave it out, or explicitly choose categories to keep it. Date features belong to a later phase.")
            if kind == "auto":
                kind = "numeric" if not values.empty and all(number(v) is not None for v in values) else "category"
            strategy = rule["imputation"]
            if strategy == "auto":
                strategy = ("median" if kind == "numeric" else "most_frequent") if not values.empty else "constant"
            trim = rule.get("trim_categories", False)
            case = rule.get("category_case", "none")
            if kind == "numeric" and (trim or case != "none"):
                raise DatasetError(f"{column} is numerical. Turn category formatting off or explicitly choose categories.")
            kwargs = {"kind": kind, "trim": trim, "case": case}
            normalized = normalize(X[[column]], **kwargs)
            distinct = len(set(normalized[:, 0][pd.notna(normalized[:, 0])])) if kind == "category" else None
            expanded = kind == "category" and rule["encoding"] == "onehot"
            high = bool(expanded and distinct >= ONEHOT_WARNING_LIMIT)
            if high and not self.allow_high_cardinality:
                raise DatasetError(f"{column} has {distinct} different training categories. Separate flags could create many inputs and test records may contain unseen categories. Choose numbered categories, leave this input out, or accept the wide encoding.")
            estimated += distinct + 1 if expanded else 1
            stage = [("parse", FunctionTransformer(normalize, kw_args=kwargs, feature_names_out="one-to-one"))]
            if kind == "numeric" and len(values) and np.isfinite(normalized).sum() != len(values):
                raise DatasetError(f"{column} contains unreadable numbers in training. Choose categories or exclude this column.")
            if not values.size and strategy not in {"constant", "none"}:
                raise DatasetError(f"{column} has no filled training values. Choose a fixed fill value or exclude it.")
            if kind == "category" and strategy in {"mean", "median"}:
                raise DatasetError(f"{column} needs a category fill method.")
            if kind == "category" and rule["scaling"] != "none":
                raise DatasetError(f"{column} is a category. Choose no scaling or explicitly use numbers.")
            constant = rule["constant"]
            if strategy != "none":
                if strategy == "constant":
                    if kind == "numeric":
                        constant = 0.0 if constant is None else number(constant)
                        if constant is None or not isfinite(constant):
                            raise DatasetError(f"Enter a finite number to fill {column}.")
                    else:
                        constant = MISSING_CATEGORY if constant is None else category_token(str(constant), trim, case)
                stage.append(("impute", SimpleImputer(strategy=strategy, fill_value=constant, keep_empty_features=True)))
            if kind == "category":
                encoder = (OneHotEncoder(handle_unknown="ignore", sparse_output=True)
                           if rule["encoding"] == "onehot" else
                           OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1, encoded_missing_value=-2))
                stage.append(("encode", encoder))
            elif rule["scaling"] != "none":
                scalers = {"standard": StandardScaler, "minmax": MinMaxScaler, "robust": RobustScaler}
                stage.append(("scale", scalers[rule["scaling"]]()))
            if kind == "numeric" and strategy == "none" and np.isnan(normalized).any() and rule["scaling"] != "none":
                raise DatasetError(f"Choose a fill method or turn scaling off for missing values in {column}.")
            name = f"input{i}"
            transformers.append((name, Pipeline(stage), [column]))
            self.resolved_.append({"column": column, "kind": kind, "imputation": strategy,
                                   "encoding": rule["encoding"] if kind == "category" else None,
                                   "scaling": rule["scaling"], "step": name, "training_categories": distinct,
                                   "wide_encoding": high, "datetime_like": date_detected,
                                   "trim_categories": trim, "category_case": case})
        if estimated > 2000:
            raise DatasetError("These category choices would create too many inputs. Exclude high-cardinality columns or use numbered categories.", 413)
        if estimated >= TOTAL_WARNING_LIMIT and not self.allow_high_cardinality:
            raise DatasetError(f"These training categories could create about {estimated} prepared inputs. Choose fewer flags or explicitly accept the wide encoding.")
        self.transformer_ = ColumnTransformer(transformers, sparse_threshold=1.0)
        self.transformer_.fit(X)
        self.feature_names_ = []
        used = set()
        for rule in self.resolved_:
            column = rule["column"]
            stage = self.transformer_.named_transformers_[rule["step"]]
            labels = ([f"{column} = {category_name(value)}" for value in stage.named_steps["encode"].categories_[0]]
                      if rule["encoding"] == "onehot" else
                      [column + " (category code)" if rule["encoding"] == "ordinal" else column])
            for label in labels:
                text = label
                suffix = 1
                while text in used:
                    suffix += 1
                    text = f"{label} ({suffix})"
                used.add(text)
                self.feature_names_.append(text)
        return self

    def transform(self, X):
        return self.transformer_.transform(X)

    def get_feature_names_out(self, input_features=None):
        if hasattr(self, "feature_names_"):
            return np.asarray(self.feature_names_, dtype=object)
        return self.transformer_.get_feature_names_out(input_features)


def build_pipeline(rules, allow_high_cardinality=False):
    """Return a fresh unfitted pipeline suitable for cloning inside future validation folds."""
    return Pipeline([("prepare", TrainingColumns(rules, allow_high_cardinality))])




