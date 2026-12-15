"""Orchestrate a held-out preprocessing preview without model fitting."""
from collections import Counter
import re

import numpy as np
from scipy import sparse

from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.data_intelligence.profiler import scalar
from backend.engines.data_intelligence.type_detector import number
from .categories import category_name
from .pipeline import TOTAL_WARNING_LIMIT, build_pipeline
from .review import extreme_target, pair_proxy_warnings
from .splitting import split, token


def risk(name):
    words = re.sub(r"([a-z])([A-Z])", r"\1 \2", name).lower()
    if re.search(r"\b(id|identifier|uuid|key|sku)\b", words.replace("_", " ")):
        return "This may identify a record. Exclude it unless the value is genuinely available and useful at prediction time."
    if re.search(r"target|label|outcome|result|after|post[_ -]|future|actual|resolved|closed|paid[_ -]|settled|delivered[_ -]|completed[_ -]|refund", words):
        return "This name may describe an answer or information recorded after the event. Check when it becomes available."
    return None


def recommendations(columns, deferred):
    ideas = []
    for name in columns:
        words = re.sub(r"([a-z])([A-Z])", r"\1 \2", name).lower().replace("_", " ")
        date_hint = bool(re.search(r"\b(date|time|datetime|timestamp|created at|updated at|ordered at)\b", words))
        warning = risk(name) or ("This name suggests a date or time. Leave raw timestamps out unless you explicitly want to treat them as categories." if date_hint else None)
        ideas.append({"column": name, "include": warning is None, "kind": "auto",
                      "reason": warning or "Check the training values to choose numbers or categories. Fill with a training middle value or most common category.",
                      "risk": bool(warning), "datetime_hint": date_hint})
    for rule in deferred:
        for idea in ideas:
            if idea["column"] in rule.get("columns", []):
                idea["deferred_method"] = rule["method"]
    return ideas


def valid_labels(frame, plan, *, evaluation=False):
    target = frame[plan.target]
    missing = target.isna() | target.map(lambda value: isinstance(value, str) and not value.strip())
    if missing.any() and not plan.exclude_missing_target:
        raise DatasetError("Some records have no answer. Explicitly exclude those records or choose a different answer column.")
    selected = frame.loc[~missing].copy()
    if plan.task == "regression":
        labels = selected[plan.target].map(number).astype(float).to_numpy()
        if not np.isfinite(labels).all():
            raise DatasetError("Predicting a number requires a readable number for every remaining answer.")
    else:
        labels = selected[plan.target].map(token).to_numpy(dtype=str)
        if not evaluation and not 2 <= len(set(labels)) <= 100:
            raise DatasetError("Predicting a category requires between 2 and 100 distinct answers.")
    if not evaluation and len(set(labels)) < 2:
        raise DatasetError("The answer needs at least two different values.")
    return selected, labels, int(missing.sum())


def short_preview(matrix, indexes, records):
    window = matrix[:8, :20]
    if sparse.issparse(window):
        window = window.toarray()
    return {"records": [int(records[i]) + 1 for i in indexes[:8]], "rows": [
        [scalar(v) for v in row] for row in np.asarray(window)
    ]}


def distribution(labels, task, display):
    if task == "classification":
        return {"classes": [{"label": display[value], "count": count} for value, count in sorted(Counter(labels).items())]}
    lo, hi = float(labels.min()), float(labels.max())
    scale = max(abs(lo), abs(hi)) or 1.0
    return {"min": lo, "max": hi, "mean": float(np.mean(labels / scale) * scale)}


def learned_details(fitted, train, test, original_names):
    lineage, details, warnings = [], [], []
    step = fitted.named_steps["prepare"]
    names = fitted.get_feature_names_out()
    for rule in step.resolved_:
        column = rule["column"]
        pipeline = step.transformer_.named_transformers_[rule["step"]]
        stages = pipeline.named_steps
        positions = step.transformer_.output_indices_[rule["step"]]
        lineage.extend({"name": str(name), "column": column, "original_column": original_names[column]} for name in names[positions])
        train_values = stages["parse"].transform(train[[column]])
        test_values = stages["parse"].transform(test[[column]])
        item = {**rule, "train_missing": int(train[column].isna().sum()),
                "test_missing": int(test[column].isna().sum()), "output_count": positions.stop - positions.start}
        if "impute" in stages:
            item["learned_fill"] = scalar(stages["impute"].statistics_[0])
            if rule["kind"] == "category":
                item["fill_display"] = category_name(stages["impute"].statistics_[0])
            test_values = stages["impute"].transform(test_values)
        if "encode" in stages:
            known = {token(value) for value in stages["encode"].categories_[0]}
            unseen = sum(token(value) not in known for value in test_values[:, 0])
            item["unseen_test"] = unseen
            if unseen:
                warnings.append(f"{column}: {unseen} test entries use categories absent from training.")
        if rule["wide_encoding"]:
            warnings.append(f"{column}: {rule['training_categories']} different training categories expanded into separate flags. More inputs can make future models slower, and new categories have no trained flag.")
        if rule["datetime_like"]:
            warnings.append(f"{column}: training values look like dates or times and were kept as categories by your choice. No calendar features were extracted.")
        if "scale" in stages:
            scaler = stages["scale"]
            item["fitted_scale"] = {attr: scalar(getattr(scaler, attr)[0]) for attr in
                                    ("mean_", "var_", "scale_", "center_", "data_min_", "data_max_") if hasattr(scaler, attr)}
        if rule["kind"] == "numeric" and np.isnan(stages["parse"].transform(test[[column]])).sum() > test[column].isna().sum():
            warnings.append(f"{column}: unreadable test numbers were treated as missing under the chosen rule.")
        if rule["imputation"] == "none" and (pd.isna(train_values).any() or pd.isna(test_values).any()):
            warnings.append(f"{column}: missing information was left for a future compatible model or a revised preparation plan.")
        details.append(item)
    return lineage, details, warnings


def prepare(frame, plan, original_names):
    if not plan.confirmed:
        raise DatasetError("Confirm both what you want to predict and the type of prediction.")
    features = [rule.column for rule in plan.features]
    allowed = set(frame)
    if (len(set(features)) != len(features) or plan.target in features or
            not {plan.target, *features}.issubset(allowed)):
        raise DatasetError("Choose distinct input columns and keep the answer separate.")
    if plan.group_column and (plan.group_column not in allowed or plan.group_column == plan.target or plan.group_column in features):
        raise DatasetError("Choose a separate record grouping column that is neither an input nor the answer.")
    selected, labels, excluded = valid_labels(frame, plan)
    a, b, groups, method, warnings = split(selected, labels, features, plan)
    train, test = selected.iloc[a][features], selected.iloc[b][features]
    # The held-out frame is never supplied to fitting, including role inference.
    rules = [rule.model_dump() for rule in plan.features]
    fitted = build_pipeline(rules, allow_high_cardinality=plan.allow_high_cardinality)
    try:
        train_matrix = fitted.fit_transform(train)
        test_matrix = fitted.transform(test)
        if any(np.isinf(matrix.data if sparse.issparse(matrix) else matrix).any() for matrix in (train_matrix, test_matrix)):
            raise DatasetError("Some values exceed the numerical range after preparation. Change the scaling or review those columns.")
        lineage, transformations, notes = learned_details(fitted, train, test, original_names)
    except DatasetError:
        raise
    except (ValueError, OverflowError, FloatingPointError):
        raise DatasetError("These settings could not prepare the selected data. Check missing values, column types, and unusually large numbers.") from None
    for name in features:
        if warning := risk(name):
            warnings.append(name + ": " + warning)
        examples = list(zip(train[name], selected.iloc[a][plan.target]))
        comparable = [(x, y) for x, y in examples if not (scalar(x) is None or scalar(y) is None)]
        if len(comparable) >= 3 and all(str(x).strip().casefold() == str(y).strip().casefold() for x, y in comparable):
            warnings.append(f"{name}: all comparable training values match the answer. Review this possible answer copy before training.")
        elif len(comparable) >= 8:
            mapping = {}
            for x, y in comparable:
                mapping.setdefault(token(x), set()).add(token(y))
            if 2 <= len(mapping) <= len(comparable) // 2 and all(len(v) == 1 for v in mapping.values()):
                warnings.append(f"{name}: repeated values map to one answer in training. Check whether this information would exist when making a prediction.")
    warnings.extend(pair_proxy_warnings(train, selected.iloc[a][plan.target], features))
    if len(lineage) >= TOTAL_WARNING_LIMIT:
        warnings.append(f"This preview generated {len(lineage)} inputs. A wide encoding can use more memory and make future model training slower.")
    extremes = extreme_target(labels[a]) if plan.task == "regression" else None
    if extremes and extremes["count"]:
        warnings.append(f"{extremes['count']} of {extremes['training_count']} training answers are unusually far from the middle. Extreme answers can strongly influence future training, especially with squared-error losses. Review their source. No answers were changed.")
    display = dict(zip(labels, [scalar(v) for v in selected[plan.target]])) if plan.task == "classification" else {}
    records = selected.index.to_numpy()
    result = {"feature_count": len(lineage), "feature_lineage": lineage, "transformations": transformations,
              "target_extremes": extremes,
              "warnings": [*warnings, *notes, "Review data collection, timing, and related records before future evaluation. This preview cannot verify those sources."],
              "split": {"method": method, "train_rows": len(a), "test_rows": len(b), "excluded_missing_target": excluded,
                        "actual_test_fraction": len(b) / len(selected), "groups": len(set(groups)),
                        "train_distribution": distribution(labels[a], plan.task, display),
                        "test_distribution": distribution(labels[b], plan.task, display),
                        "train_preview": short_preview(train_matrix, a, records), "test_preview": short_preview(test_matrix, b, records)}}
    return result, fitted, {"train_indices": records[a], "test_indices": records[b], "groups": groups,
                            "eligible_indices": records, "labels": labels}



