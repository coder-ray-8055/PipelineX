"""Fixed baseline comparison on a sealed development partition."""
from time import perf_counter

import numpy as np
from sklearn.dummy import DummyClassifier, DummyRegressor
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import balanced_accuracy_score, mean_absolute_error
from sklearn.model_selection import GroupKFold, KFold, StratifiedGroupKFold, StratifiedKFold
from sklearn.pipeline import Pipeline
from threadpoolctl import threadpool_limits

from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.features.derivation import RawFeatures
from backend.engines.features.engine import build_feature_pipeline
from backend.engines.preprocessing.pipeline import build_pipeline


MODELS = {
    "classification": {"dummy": "Most common category", "linear": "Logistic regression", "forest": "Random forest"},
    "regression": {"dummy": "Middle value", "linear": "Ridge regression", "forest": "Random forest"},
}
FIT_ERRORS = (DatasetError, ValueError, OverflowError, FloatingPointError, np.linalg.LinAlgError)


def estimator(task, candidate, seed):
    if task == "classification":
        models = {
            "dummy": DummyClassifier(strategy="most_frequent"),
            "linear": LogisticRegression(max_iter=500, random_state=seed),
            "forest": RandomForestClassifier(n_estimators=32, max_depth=10, n_jobs=1, random_state=seed),
        }
    else:
        models = {
            "dummy": DummyRegressor(strategy="median"),
            "linear": Ridge(solver="lsqr"),
            "forest": RandomForestRegressor(n_estimators=32, max_depth=10, n_jobs=1, random_state=seed),
        }
    return models[candidate]


def validation_folds(y, groups, task, count, seed):
    classification = task == "classification"
    grouped = len(set(groups)) < len(groups)
    if len(y) < count or len(set(groups)) < count:
        raise DatasetError("There are too few training records or independent groups. Choose fewer folds.")
    classes = set(y) if classification else set()
    if classification and any(len(set(groups[y == label])) < count for label in classes):
        raise DatasetError("Each answer category needs enough independent training groups for every fold. Choose fewer folds.")
    splitter_type = (StratifiedGroupKFold if grouped else StratifiedKFold) if classification else (
        GroupKFold if grouped else KFold)
    splitter = splitter_type(n_splits=count, shuffle=True, random_state=seed)
    folds = list(splitter.split(np.arange(len(y)), y, groups if grouped else None))
    for a, b in folds:
        if (not len(a) or not len(b) or set(groups[a]) & set(groups[b])
                or classification and (set(y[a]) != classes or set(y[b]) != classes)):
            raise DatasetError("These folds cannot keep groups together and include every answer category. Choose fewer folds or review your groups.")
    return splitter_type.__name__, folds


def composite(source, model):
    plan = source["preparation"]
    if source["engineering"] is not None:
        spec = {**source["engineering"], "protected_columns": source["protected_columns"],
                "options": {**source["engineering"]["options"], "allow_risky": False}}
        stages = build_feature_pipeline(spec).steps
    else:
        rules = plan["features"]
        guard = RawFeatures(source["columns"], [rule["column"] for rule in rules], [],
                            protected=source["protected_columns"])
        stages = [("derive", guard), ("prepare", build_pipeline(rules, plan["allow_high_cardinality"]))]
    return Pipeline([*stages, ("model", model)])


def fitted_lineage(pipeline, source):
    prep = pipeline.named_steps["prepare"].named_steps["prepare"]
    raw = pipeline.named_steps["derive"]
    origins = {name: [name] for name in raw.retained}
    for item in raw.definitions_:
        origins.update({name: item["sources"] for name in item["names"]})
    names = prep.get_feature_names_out().tolist()
    lineage = {}
    for rule in prep.resolved_:
        column = rule["column"]
        for name in names[prep.transformer_.output_indices_[rule["step"]]]:
            lineage[name] = [source["source_lineage"][original] for original in origins[column]]
    if "select" in pipeline.named_steps:
        names = [names[i] for i in pipeline.named_steps["select"].indices_]
    if "reduce" in pipeline.named_steps:
        combined = sorted({original for name in names for original in lineage[name]})
        return [{"name": f"Component {i + 1}", "original_columns": combined, "input_features": names}
                for i in range(pipeline.named_steps["reduce"].pca_.n_components_)]
    return [{"name": name, "original_columns": lineage[name]} for name in names]


def failure_message(error):
    if isinstance(error, DatasetError):
        return str(error)
    return ("These inputs could not train this model. Review missing values, large numbers, "
            "feature counts, and PCA settings.")


def score_configuration(frame, y, source, folds, make_model):
    """Measure a fixed configuration with fresh fold-local pipelines."""
    score = balanced_accuracy_score if source["preparation"]["task"] == "classification" else mean_absolute_error
    values, duration, error = [], 0.0, None
    for index, (a, b) in enumerate(folds, 1):
        try:
            started = perf_counter()
            try:
                fitted = composite(source, make_model()).fit(frame.iloc[a], y[a])
            finally:
                duration += perf_counter() - started
            value = float(score(y[b], fitted.predict(frame.iloc[b])))
            if not np.isfinite(value):
                raise DatasetError("The validation score was outside the supported numerical range.")
            values.append(value)
        except FIT_ERRORS as failure:
            error = f"Fold {index}. {failure_message(failure)}"
            break
    mean, stddev = None, None
    if error is None:
        scale = max(values) or 1.0
        normalized = np.asarray(values) / scale
        mean, stddev = float(np.mean(normalized) * scale), float(np.std(normalized) * scale)
    return {"fold_scores": values, "mean": mean, "stddev": stddev, "rank": None,
            "status": "failed" if error else "complete", "error": error, "duration_seconds": duration}


def compare(frame, y, groups, source, candidates, count):
    """Fit fresh full pipelines on shared folds and refit only the leading complete candidate."""
    plan = source["preparation"]
    task, seed = plan["task"], plan["seed"]
    classification = task == "classification"
    strategy, folds = validation_folds(y, groups, task, count, seed)
    records = frame.index.to_numpy() + 1
    results = []
    with threadpool_limits(limits=1):
        for candidate in candidates:
            model = estimator(task, candidate, seed)
            row = score_configuration(frame, y, source, folds, lambda: estimator(task, candidate, seed))
            results.append({"id": candidate, "name": MODELS[task][candidate], "parameters": model.get_params(), **row})
        ranked = sorted((row for row in results if row["status"] == "complete"),
                        key=lambda row: ((-1 if classification else 1) * row["mean"], row["id"]))
        for rank, row in enumerate(ranked, 1):
            row["rank"] = rank
        winner = ranked[0] if ranked else None
        pipeline, lineage, refit_error, refit_seconds = None, [], None, None
        if winner:
            started = perf_counter()
            try:
                fitted = composite(source, estimator(task, winner["id"], seed)).fit(frame, y)
                sample = fitted.predict(frame.iloc[:8])
                if not classification and not np.isfinite(sample).all():
                    raise DatasetError("The refitted model produced numbers outside the supported range.")
                lineage = fitted_lineage(fitted, source)
                pipeline = fitted
            except FIT_ERRORS as error:
                refit_error = failure_message(error)
            refit_seconds = perf_counter() - started
    return {
        "metric": "balanced_accuracy" if classification else "mean_absolute_error",
        "direction": "higher" if classification else "lower", "strategy": strategy,
        "folds": [{"fold": i, "train_count": len(a), "validation_records": records[b].tolist()}
                  for i, (a, b) in enumerate(folds, 1)],
        "training_records": records.tolist(), "training_groups": groups.tolist(),
        "candidates": results, "leader": winner["id"] if winner else None,
        "refit_error": refit_error, "refit_seconds": refit_seconds, "lineage": lineage,
        "rationale": ("Best mean development score among candidates that finished every fold. Ties use candidate ID order."
                      if winner else "No candidate finished every fold."),
    }, pipeline
