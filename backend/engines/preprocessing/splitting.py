"""Reproducible holdouts that keep matching feature rows and named groups together."""
from collections import Counter

import numpy as np
from sklearn.model_selection import GroupShuffleSplit, train_test_split

from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.data_intelligence.profiler import scalar
from backend.engines.data_intelligence.type_detector import number


from .categories import category_token, token


def matching_groups(frame, columns, group_column, rules=()):
    """Union matching feature rows and explicitly related records transitively."""
    parent = list(range(len(frame)))
    roots = {}

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def join(i, key):
        first = roots.setdefault(key, i)
        left, right = root(i), root(first)
        if left != right:
            parent[left] = right

    explicit = frame[group_column].tolist() if group_column else [None] * len(frame)
    metadata = {rule.column: rule for rule in rules}

    def key(value, column):
        rule = metadata.get(column)
        if rule and (rule.kind == "category" or rule.trim_categories or rule.category_case != "none"):
            return "category", category_token(value, rule.trim_categories, rule.category_case)
        numeric = number(value)
        return ("number", numeric) if numeric is not None else ("value", token(value))

    for i, row in enumerate(frame[columns].itertuples(index=False, name=None)):
        # Group byte-for-byte matches and equivalent readable numeric representations.
        values = tuple(key(value, column) for value, column in zip(row, columns))
        join(i, ("features", values))
        value = explicit[i]
        if value is not None and scalar(value) is not None and str(value).strip():
            join(i, ("explicit", token(value)))
    return np.asarray([root(i) for i in range(len(frame))])


def split(frame, labels, columns, plan):
    n = len(frame)
    if n < 5:
        raise DatasetError("At least five records with usable answers are needed to make two sets.")
    indices = np.arange(n)
    groups = matching_groups(frame, columns, plan.group_column, plan.features)
    grouped = len(set(groups)) < n or plan.group_column is not None
    classification = plan.task == "classification"
    if not classification and plan.stratify == "yes":
        raise DatasetError("Keeping category proportions is only available when predicting a category.")
    classes = set(labels) if classification else set()
    stratify = classification and plan.stratify != "no"
    notes = []
    if not grouped:
        try:
            a, b = train_test_split(indices, test_size=plan.test_fraction, random_state=plan.seed,
                                    stratify=labels if stratify else None)
        except ValueError:
            if plan.stratify == "yes":
                raise DatasetError("There are too few examples per category for this test size. Adjust the size or turn category balancing off.") from None
            stratify = False
            grouped = True  # Search deterministic alternatives that still cover the training categories.
            notes.append("The requested category proportions were not feasible for this test size.")
        else:
            if not classification or (set(labels[a]) == classes and (not stratify or set(labels[b]) == classes)):
                return np.sort(a), np.sort(b), groups, "stratified" if stratify else "random", notes
            if plan.stratify == "yes":
                raise DatasetError("The requested split cannot put every category in both sets.")
            grouped = True
            stratify = False
            notes.append("The requested split left a category out of training. A different split was needed.")
    if len(set(groups)) < 2:
        raise DatasetError("Matching or linked records form one group, so they cannot be separated. Review your inputs or grouping column.")
    candidates = GroupShuffleSplit(n_splits=64, test_size=plan.test_fraction, random_state=plan.seed)
    expected = Counter(labels) if classification else {}
    best = None
    fallback = None
    for a, b in candidates.split(indices, groups=groups):
        if len(a) < 2 or (classification and set(labels[a]) != classes):
            continue
        size_error = abs(len(b) / n - plan.test_fraction)
        imbalance = sum(abs(count / n - np.count_nonzero(labels[b] == label) / len(b))
                        for label, count in expected.items())
        basic = (size_error, a, b)
        if fallback is None or basic[0] < fallback[0]:
            fallback = basic
        if stratify and set(labels[b]) == classes:
            item = (size_error + imbalance, a, b)
            if best is None or item[0] < best[0]:
                best = item
    if not best and (not fallback or plan.stratify == "yes"):
        raise DatasetError("A suitable split was not found with these groups and category settings. Try a different test size or review the grouping column.")
    _, a, b = best or fallback
    if stratify and best is None:
        notes.append("Some categories could not be represented in both sets. The training set contains every category.")
    if abs(len(b) / n - plan.test_fraction) > .02:
        notes.append("The actual test share differs from the requested share to keep related records together.")
    method = "grouped_approximate_stratification" if best else "grouped" if len(set(groups)) < n or plan.group_column else "random_category_coverage"
    return np.sort(a), np.sort(b), groups, method, notes


