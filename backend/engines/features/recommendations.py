"""Small, descriptive guidance computed exclusively from training rows."""
from collections import Counter
from itertools import combinations

import numpy as np
import pandas as pd

from backend.engines.preprocessing.engine import risk
from backend.engines.preprocessing.review import datetime_like, pair_proxy_warnings
from backend.engines.preprocessing.categories import token
from .derivation import identifier_like, numeric


def recommendations(train, labels, inputs):
    suggestions, correlations, numbers, warnings = [], [], [], []

    def add(kind, columns, reason, **evidence):
        suggestions.append({"kind": kind, "columns": columns, "reason": reason, "evidence": evidence})

    for name in train:
        values = train[name].dropna()
        count, distinct = len(values), values.nunique()
        if warning := risk(name):
            add("review", [name], warning)
        elif identifier_like(train[name]):
            add("review", [name], "Most training values are unique record-like codes. Review whether this identifies records rather than describing them.")
        if not count:
            continue
        if datetime_like(values):
            add("date", [name], "Training entries look like calendar dates. Extract only parts that would be known when predicting.", observations=count)
            continue
        if name not in inputs:
            continue
        frequencies = Counter(map(token, values))
        dominant = frequencies.most_common(1)[0][1] / count
        if distinct == 1 or (count >= 10 and dominant >= .95):
            add("variance", [name], "Most training entries are the same. Review whether this input adds useful information.", largest_share=round(dominant, 3))
        vals = numeric(train[name])
        valid = vals[np.isfinite(vals)]
        if len(valid) == count and count >= 3:
            scale = np.abs(valid).max() or 1.
            normalized = valid / scale
            if np.ptp(normalized) > 0:
                numbers.append((name, vals / scale))
                skew = float(pd.Series(normalized).skew())
                if count >= 8 and np.isfinite(skew) and abs(skew) >= 1 and valid.min() >= 0:
                    add("log", [name], "Training numbers are unevenly spread. A log can reduce the influence of large values.", skewness=round(skew, 3))
        elif distinct >= 32:
            add("category", [name], "Many training categories can create many flags or lead to unseen values later. Review the encoding.", categories=distinct)
        if count >= 3 and all(str(v).strip().casefold() == str(y).strip().casefold() for v,y in zip(train[name],labels)):
            add("review", [name], "This column matches the training answer. Review whether it would be available at prediction time.")
    for (left, x), (right, y) in combinations(numbers[:24], 2):
        use = np.isfinite(x) & np.isfinite(y)
        if use.sum() < 5 or not np.ptp(x[use]) or not np.ptp(y[use]):
            continue
        value = float(np.clip(np.corrcoef(x[use], y[use])[0,1], -1, 1))
        if np.isfinite(value) and abs(value) >= .9:
            correlations.append({"left": left, "right": right, "value": value, "observations": int(use.sum())})
    correlations.sort(key=lambda item: -abs(item["value"]))
    for item in correlations[:8]:
        add("correlation", [item["left"],item["right"]], "These inputs moved together in training. Keeping both may add redundant information.", correlation=round(item["value"],3))
    if len(numbers) >= 2:
        left, right = numbers[0][0], numbers[1][0]
        add("interaction", [left,right], "These columns both contain varying training numbers. Consider a difference, product, or ratio only if their units and meaning support it.")
    warnings.extend(pair_proxy_warnings(train, labels, inputs))
    return suggestions[:40], correlations[:20], warnings



