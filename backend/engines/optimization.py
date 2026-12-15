"""Bounded search and exact replay of saved development folds."""
from itertools import product
import json
from math import isclose, prod
from random import Random

import numpy as np

from backend.engines.data_intelligence.loader import DatasetError

MAX_TRIALS = 12
MAX_FITS = 60
TOLERANCE = 1e-9
RTOL = 1e-8


def trial_limit(folds):
    if not 2 <= folds <= 5:
        raise DatasetError("Create a fresh AutoML comparison with two to five folds.", 409)
    return min(MAX_TRIALS, (MAX_FITS - 1) // folds - 1)


def choices(task, candidate):
    if candidate == "linear":
        return ({"C": [0.01, 0.1, 1.0, 10.0], "class_weight": [None, "balanced"]}
                if task == "classification" else {"alpha": [0.01, 0.1, 1.0, 10.0, 100.0]})
    space = {"n_estimators": [16, 32, 64], "max_depth": [4, 7, 10],
             "min_samples_split": [2, 5, 10], "min_samples_leaf": [1, 2, 4],
             "max_features": ["sqrt", "log2", 1.0]}
    if task == "classification":
        space["class_weight"] = [None, "balanced"]
    return space


def parameter_key(parameters):
    return json.dumps(parameters, sort_keys=True, separators=(",", ":"))


def configurations(space, allowed, strategy, trials, folds, seed):
    """Validate the complete request before any fit, then enumerate or sample."""
    limit = trial_limit(folds)
    if not space or not set(space) <= allowed.keys():
        raise DatasetError("Choose settings supported by this model.")
    ordered = {}
    for name, values in sorted(space.items()):
        if (not values or len(set(values)) != len(values)
                or any(not any((type(value) is type(option) or type(option) is float and type(value) is int)
                               and value == option for option in allowed[name])
                       for value in values)):
            raise DatasetError(f"Choose distinct supported values for {name}.")
        ordered[name] = [option for option in allowed[name] if option in values]
    total = prod(map(len, ordered.values()))
    count = total if strategy == "grid" else trials
    if count is None or count < 1 or count > limit or count > total:
        raise DatasetError(f"This search needs between 1 and {min(total, limit)} trials. Reduce settings or the randomized trial count.")
    if strategy == "grid" and trials is not None:
        raise DatasetError("Grid search tries every combination. Clear the randomized trial count.")
    combinations = [dict(zip(ordered, values)) for values in product(*ordered.values())]
    return combinations if strategy == "grid" else Random(seed).sample(combinations, count)


def saved_folds(records, groups, labels, saved, task):
    """Resolve original record identifiers and prove disjoint, complete coverage."""
    trial_limit(len(saved))
    positions = {value: i for i, value in enumerate(records)}
    classes = set(labels)
    used, folds = set(), []
    for number, fold in enumerate(saved, 1):
        values = fold["validation_records"]
        membership = set(values)
        if (fold["fold"] != number or not values or len(membership) != len(values)
                or membership & used or not membership <= positions.keys()):
            raise DatasetError("The saved validation folds are incompatible. Create a fresh AutoML comparison.", 409)
        a = np.asarray([i for i, record in enumerate(records) if record not in membership], dtype=int)
        b = np.asarray([positions[value] for value in values], dtype=int)
        if (not len(a) or len(a) != fold["train_count"] or set(groups[a]) & set(groups[b])
                or task == "classification" and (set(labels[a]) != classes or set(labels[b]) != classes)):
            raise DatasetError("The saved folds no longer isolate groups or cover all answer categories. Create a fresh AutoML comparison.", 409)
        used.update(values)
        folds.append((a, b))
    if used != positions.keys():
        raise DatasetError("The saved folds do not cover the training records. Create a fresh AutoML comparison.", 409)
    return folds


def matches(left, right):
    return isclose(left, right, rel_tol=RTOL, abs_tol=TOLERANCE)


def rank(trials, direction, baseline):
    ranked = sorted((row for row in trials if row["status"] == "complete"),
                    key=lambda row: ((-1 if direction == "higher" else 1) * row["mean"],
                                     parameter_key(row["parameters"])))
    for index, row in enumerate(ranked, 1):
        row["rank"] = index
    if not ranked:
        return None, None, None
    best = ranked[0]
    delta = (best["mean"] - baseline) * (1 if direction == "higher" else -1)
    return best, delta, "matched" if matches(best["mean"], baseline) else "improved" if delta > 0 else "degraded"
