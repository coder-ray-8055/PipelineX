"""Validated chart calculations for an immutable worksheet snapshot."""
import hashlib
from collections import Counter, defaultdict
from datetime import timedelta
import re

import numpy as np
import pandas as pd

from backend.engines.cleaning.operations import key, unusual_rows
from backend.engines.data_intelligence.loader import DatasetError
from backend.schemas.eda import ChartConfig, Settings

from .statistics import describe, frequencies, histogram, numeric, parse_date, related, summarize

RESTRICTED = ("To keep your future prediction results fair, this comparison will be available "
              "after your data is separated for training and testing.")
RELATIONSHIPS = {"scatter", "heatmap", "group", "time"}
METHODS = {"scatter": {"method"}, "heatmap": {"method"}, "group": {"aggregation", "top_n"},
           "time": {"aggregation", "interval", "date_format"}, "bar": {"top_n"}, "histogram": {"bins"}}
REQUIREMENTS = {"histogram": "One numerical column", "box": "One numerical column",
                "bar": "One category or record label column", "scatter": "Two distinct numerical columns",
                "heatmap": "Two or more distinct numerical columns", "group": "One category and one numerical column",
                "time": "One date column and, for summaries, one numerical column", "missing": "Any columns in this worksheet"}
TITLES = {"histogram": "How numerical values are spread", "box": "Find unusually high or low values",
          "bar": "How often values appear", "scatter": "Compare two numerical columns",
          "heatmap": "How information is related", "group": "Compare information across groups",
          "time": "How information changes over time", "missing": "Where information is missing"}
ASSOCIATION = "These are observed relationships. They cannot establish cause or statistical significance."


def chart_id(config: ChartConfig) -> str:
    return hashlib.sha256(config.model_dump_json().encode()).hexdigest()[:24]


class Explorer:
    def __init__(self, frame: pd.DataFrame, profile: dict, protected: set[str], settings: Settings, limits: dict):
        self.frame = frame
        self.profile = profile
        self.protected = protected
        self.settings = settings
        self.limits = limits
        self.roles = {column["name"]: column for column in profile["columns"]}
        self.numerical = [name for name, column in self.roles.items() if column["role"] == "number"]
        self.categorical = [name for name, column in self.roles.items() if column["role"] in {"category", "boolean"}]
        self.identifiers = [name for name, column in self.roles.items() if column["role"] == "identifier"]
        self.dates = [name for name, column in self.roles.items() if column["role"] == "date"]
        self._numbers = {}

    def numbers(self, column):
        if column not in self._numbers:
            self._numbers[column] = numeric(self.frame[column])
        return self._numbers[column]

    def validate(self, cfg):
        names, kind = cfg.columns, cfg.kind
        if len(set(names)) != len(names) or any(name not in self.roles for name in names):
            raise DatasetError("Choose distinct columns from this worksheet version.")
        if kind in RELATIONSHIPS and len(names) > 1 and self.protected.intersection(names):
            raise DatasetError(RESTRICTED, 403)
        supplied = set(cfg.model_dump(exclude_none=True)) - {"kind", "columns"}
        if supplied - METHODS.get(kind, set()):
            raise DatasetError("Some settings do not apply to this chart.")
        single = {"histogram", "box", "bar"}
        if ((kind in single and len(names) != 1) or (kind in {"scatter", "group"} and len(names) != 2)
                or (kind == "heatmap" and not 2 <= len(names) <= self.limits["heatmap"])
                or (kind == "time" and not 1 <= len(names) <= 2)):
            raise DatasetError(REQUIREMENTS[kind] + " is required.")
        if kind in {"histogram", "box", "scatter", "heatmap"} and any(name not in self.numerical for name in names):
            raise DatasetError("Choose numerical columns that contain readable numbers.")
        if kind == "bar" and names[0] not in self.categorical + self.identifiers:
            raise DatasetError("Choose a category or record label column.")
        if kind == "group" and (names[0] not in self.categorical or names[1] not in self.numerical):
            raise DatasetError("Choose a category column followed by a numerical column.")
        if kind == "time" and len(names) == 2 and names[1] not in self.numerical:
            raise DatasetError("Choose numerical information to summarize over time.")
        if cfg.bins is not None and cfg.bins > self.limits["bins"]:
            raise DatasetError(f"Choose at most {self.limits['bins']} groups of numbers.")
        top_limit = self.limits["groups" if kind == "group" else "categories"]
        if cfg.top_n is not None and cfg.top_n > top_limit:
            raise DatasetError(f"Choose at most {top_limit} categories.")
        if kind in {"group", "time"}:
            method = cfg.aggregation or ("mean" if len(names) == 2 else "count")
            if len(names) == 1 and method != "count":
                raise DatasetError("Choose a numerical column or count records over time.")
            if method == "sum" and re.search(r"%|percent|ratio|rate|index|average|score|latitude|longitude", names[1], re.I):
                raise DatasetError("This column may contain values that are not meaningful to add. Try the average instead.")

    def build(self, cfg: ChartConfig) -> dict:
        self.validate(cfg)
        dispatch = {
            "histogram": self.distribution, "box": self.distribution, "bar": self.category,
            "scatter": self.relationship, "heatmap": self.relationship, "group": self.group,
            "time": self.time, "missing": self.missing,
        }
        chart = dispatch[cfg.kind](cfg)
        title = TITLES[cfg.kind] + (" · " + " / ".join(cfg.columns[:2]) if cfg.columns and cfg.kind != "heatmap" else "")
        return {"id": chart_id(cfg), "config": cfg.model_dump(), "title": title, "sampled": False,
                **chart}

    def distribution(self, cfg):
        name = cfg.columns[0]
        series = self.frame[name]
        values = self.numbers(name)
        stats = describe(values)
        flags, bounds = unusual_rows(series)
        notes = ["Density curves are omitted. These charts describe the observed values."]
        if values.nunique() <= 1:
            notes.append("The values have no measurable spread.")
        if any(value is None for value in stats.values()):
            notes.append("Some measures need more variation or observations, or exceed the finite numerical range.")
        if bounds is None:
            notes.append("The unusual-value rule needs eight observations, four distinct values, and a positive middle spread.")
        if cfg.kind == "box":
            inner = values[(values >= bounds[0]) & (values <= bounds[1])] if bounds else values
            data = [{"label": name, "min": None if inner.empty else float(inner.min()), "q1": stats["q1"],
                     "median": stats["median"], "q3": stats["q3"], "max": None if inner.empty else float(inner.max())}] if len(values) else []
        else:
            data = histogram(values, self.limits["bins"], cfg.bins)
        return {"data": data, "x_label": name, "y_label": "Records" if cfg.kind == "histogram" else "Observed values",
                "observations": len(values), "omitted": len(series) - len(values),
                "details": {**stats, "valid": len(values), "missing": int(series.isna().sum()), "unusual": len(flags),
                            "unusual_rule_available": bounds is not None, "binning": "Equal width; capped Sturges rule by default"},
                "limitations": notes}

    def category(self, cfg):
        name = cfg.columns[0]
        series = self.frame[name]
        data, details = frequencies(series, cfg.top_n or self.limits["categories"])
        return {"data": data, "x_label": name, "y_label": "Records", "observations": int(series.count()),
                "omitted": int(series.isna().sum()), "details": {**details, "rare_rule": "Less than 5% of valid entries"},
                "limitations": ["Percentages use records with a value in this column. The combined bar contains categories outside the displayed list."]}

    def relationship(self, cfg):
        names = cfg.columns
        method = cfg.method or "pearson"
        minimum = self.settings.min_pairs
        notes = [ASSOCIATION, f"Each pair needs at least {minimum} records with both values. A constant column has no relationship measure."]
        if cfg.kind == "scatter":
            pairs, coefficient = related(self.numbers(names[0]), self.numbers(names[1]), method, minimum)
            n = len(pairs)
            used = min(n, self.limits["points"])
            chosen = pairs.iloc[np.sort(np.random.default_rng(42).choice(n, size=used, replace=False))] if used < n else pairs
            if used < n:
                notes.append(f"The chart shows a reproducible sample of {used} of {n} complete pairs. The relationship measure uses all {n}.")
            if coefficient is None:
                notes.append("The relationship measure is unavailable for this pair.")
            elif abs(coefficient) < .05:
                notes.append("The measured association is close to zero for this method.")
            else:
                notes.append("These values tend to increase together." if coefficient > 0 else "When one increases, the other tends to decrease.")
            return {"data": chosen.to_dict("records"), "x_label": names[0], "y_label": names[1],
                    "observations": n, "omitted": len(self.frame) - n, "sampled": used < n,
                    "details": {"method": method, "coefficient": coefficient, "pairs": n, "displayed": used},
                    "limitations": notes}
        data = []
        counts = []
        for i, left in enumerate(names):
            for right in names[i:]:
                pairs, value = related(self.numbers(left), self.numbers(right), method, minimum)
                count = len(pairs)
                counts.append(count)
                data.append({"x": left, "y": right, "value": value, "n": count})
                if left != right:
                    data.append({"x": right, "y": left, "value": value, "n": count})
        return {"data": data, "x_label": "Column", "y_label": "Column", "observations": len(self.frame),
                "omitted": 0, "details": {"method": method, "smallest_pair": min(counts), "minimum_pairs": minimum},
                "limitations": [*notes, "Each cell shows its own number of complete pairs."]}

    def group(self, cfg):
        category, column = cfg.columns
        method = cfg.aggregation or "mean"
        groups = defaultdict(list)
        for row, value in self.frame[category].dropna().items():
            groups[key(value)].append(row)
        numbers = self.numbers(column)
        data = []
        for token, rows in sorted(groups.items(), key=lambda item: -len(item[1]))[:cfg.top_n or self.limits["groups"]]:
            valid = numbers.reindex(rows).dropna()
            label = str(token[1])
            data.append({"label": label[:140], "records": len(rows), "n": len(valid),
                         "value": len(rows) if method == "count" else summarize(valid, method)})
        return {"data": data, "x_label": category, "y_label": "Records" if method == "count" else column,
                "observations": int(len(self.frame[category].dropna())) if method == "count" else int(numbers.index.isin(self.frame[category].dropna().index).sum()),
                "omitted": len(self.frame) - (int(self.frame[category].count()) if method == "count" else int(numbers.index.isin(self.frame[category].dropna().index).sum())),
                "details": {"summary": method, "groups": len(groups), "displayed_groups": len(data)},
                "limitations": ["Groups are shown in order of record count. Missing values are excluded from numerical summaries. Small groups can change substantially with one record.",
                                "Use totals only when adding values is meaningful for the selected column."]}

    def time(self, cfg):
        name = cfg.columns[0]
        interval = cfg.interval or "month"
        mode = cfg.date_format or "iso"
        method = cfg.aggregation or ("mean" if len(cfg.columns) == 2 else "count")
        groups = defaultdict(list)
        series = self.frame[name]
        first, last, invalid = None, None, 0
        for row, value in series.dropna().items():
            day = parse_date(value, mode)
            if day is None:
                invalid += 1
                continue
            first = day if first is None else min(first, day)
            last = day if last is None else max(last, day)
            if interval == "week":
                day -= timedelta(days=day.weekday())
            label = day.isoformat()[:{"day": 10, "week": 10, "month": 7, "year": 4}[interval]]
            groups[label].append(row)
        values = self.numbers(cfg.columns[1]) if len(cfg.columns) == 2 else pd.Series(dtype=float)
        dates_valid = sum(map(len, groups.values()))
        n = dates_valid if method == "count" else 0
        if method != "count":
            valid_rows = {row for rows in groups.values() for row in rows}
            n = int(values.index.isin(valid_rows).sum())
        data = [{"label": label, "value": len(rows) if method == "count" else summarize(values.reindex(rows).dropna(), method),
                 "records": len(rows), "n": len(rows) if method == "count" else int(values.reindex(rows).count())}
                for label, rows in sorted(groups.items())[-self.limits["periods"]:]]
        notes = ["Date-only summaries use the written calendar date. Empty periods are omitted. Observed changes are not forecasts.",
                 "Choose an explicit day/month or month/day format for ambiguous entries."]
        if len(groups) > len(data):
            notes.append(f"Only the latest {len(data)} of {len(groups)} periods are shown.")
        return {"data": data, "x_label": name, "y_label": "Records" if method == "count" else cfg.columns[1],
                "observations": n, "omitted": len(series) - n,
                "details": {"first_date": first.isoformat() if first else None, "last_date": last.isoformat() if last else None,
                            "missing_dates": int(series.isna().sum()), "invalid_dates": invalid, "valid_dates": dates_valid,
                            "interval": interval, "date_format": mode, "summary": method, "periods": len(groups)},
                "limitations": notes}

    def missing(self, cfg):
        mask = self.frame[cfg.columns or list(self.frame.columns)].isna()
        counts = mask.sum().sort_values(ascending=False, kind="stable")
        patterns = Counter(tuple(np.flatnonzero(row)) for row in mask.to_numpy() if row.any())
        groups = list(patterns.most_common(5))
        return {"data": [{"label": name, "value": int(count), "percent": 100 * int(count) / len(mask)}
                         for name, count in counts.head(self.limits["categories"]).items()],
                "x_label": "Column", "y_label": "Missing entries", "observations": len(mask), "omitted": 0,
                "details": {"affected_records": int(mask.any(axis=1).sum()), "distinct_combinations": len(patterns),
                            "top_combinations": "; ".join(f"{', '.join(mask.columns[i] for i in pattern)[:160]} ({count})" for pattern, count in groups)},
                "limitations": ["Counts describe where information is absent. They do not explain why it is absent.",
                                f"Showing up to {self.limits['categories']} columns, ordered by missing entries."] }

