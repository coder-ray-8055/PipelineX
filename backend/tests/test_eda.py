import json

import pandas as pd
import pytest

from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.data_intelligence.profiler import analyze
from backend.engines.eda.analyzer import overview
from backend.engines.eda.charts import Explorer
from backend.engines.eda.statistics import describe, frequencies, histogram
from backend.schemas.eda import ChartConfig, Settings
from backend.services.eda_service import LIMITS


def engine(rows, columns, **options):
    data = pd.DataFrame(rows, columns=columns, dtype=object)
    return Explorer(data, analyze(data, "understand"), options.get("protected", set()),
                    Settings(min_pairs=options.get("minimum", 4)), {**LIMITS, **options.get("limits", {})})


def build(explorer, kind, *columns, **options):
    return explorer.build(ChartConfig(kind=kind, columns=list(columns), **options))


def test_numerical_summary_and_bins():
    data = engine([[-2], [0], [2], [4], [None]], ["a"])
    chart = build(data, "histogram", "a", bins=3)
    details = chart["details"]
    assert details["mean"] == 1 and details["median"] == 1
    assert details["variance"] == pytest.approx(20 / 3)
    assert (details["q1"], details["q3"], details["iqr"], details["missing"]) == (-.5, 2.5, 3, 1)
    assert [row["value"] for row in chart["data"]] == [1, 1, 2]
    assert chart["observations"] == 4
    assert build(data, "box", "a")["data"][0]["median"] == 1


def test_edge_cases_and_safe_serialization():
    assert describe(pd.Series([], dtype=float))["mean"] is None
    assert describe(pd.Series([0.]))["std"] is None
    assert describe(pd.Series([3., 3., 3.]))["skewness"] is None
    assert histogram(pd.Series([0., 0.]), 10, None)[0]["value"] == 2
    chart = build(engine([[-1e308], [1e308]], ["x"]), "histogram", "x")
    assert sum(row["value"] for row in chart["data"]) == 2
    assert chart["details"]["variance"] is None
    json.dumps(chart, allow_nan=False)
    missing = engine([[None], [None]], ["a"])
    assert missing.numerical == []
    assert build(missing, "missing")["details"]["affected_records"] == 2


def test_categories_never_confuse_literal_other_with_the_aggregate():
    rows, details = frequencies(pd.Series(["Other", "Other", "A", "B", None]), 1)
    assert details["distinct"] == 3 and details["least_common_count"] == 1
    assert [(row["value"], row["percent"], row["aggregate"]) for row in rows] == [(2, 50, False), (2, 50, True)]
    assert rows[0]["label"] != rows[1]["label"]


def test_relationship_methods_counts_and_sampling():
    data = engine([[1, 1, 5], [2, 4, 5], [3, 9, 5], [4, 16, 5], [5, None, 5]],
                  ["a", "b", "constant"], limits={"points": 2})
    spearman = build(data, "scatter", "a", "b", method="spearman")
    pearson = build(data, "scatter", "a", "b", method="pearson")
    assert spearman["details"]["coefficient"] == pytest.approx(1)
    assert pearson["details"]["coefficient"] == pytest.approx(.9843740387)
    assert spearman["observations"] == 4 and spearman["omitted"] == 1
    assert spearman["sampled"] and len(spearman["data"]) == 2
    assert spearman["data"] == build(data, "scatter", "a", "b", method="spearman")["data"]
    heat = build(data, "heatmap", "a", "b", "constant")
    assert next(row for row in heat["data"] if row["x"] == "a" and row["y"] == "constant")["value"] is None
    small = engine([[1, 2], [2, 4], [3, 6]], ["a", "b"], minimum=4)
    assert build(small, "scatter", "a", "b")["details"]["coefficient"] is None


def test_groups_missing_and_dates_with_explicit_format():
    data = engine([["A", 2, "01/02/2026"], ["A", 4, "15/02/2026"], ["B", None, "01/03/2026"],
                   ["B", 8, "bad"], [None, 10, None]], ["team", "sales", "day"])
    groups = build(data, "group", "team", "sales", aggregation="mean")
    assert [(row["value"], row["records"], row["n"]) for row in groups["data"]] == [(3, 2, 2), (8, 2, 1)]
    counts = build(data, "group", "team", "sales", aggregation="count")
    assert [row["value"] for row in counts["data"]] == [2, 2]
    dates = build(data, "time", "day", "sales", date_format="dmy", interval="month")
    assert [(row["label"], row["value"]) for row in dates["data"]] == [("2026-02", 3), ("2026-03", None)]
    assert dates["details"]["invalid_dates"] == dates["details"]["missing_dates"] == 1
    ambiguous = build(data, "time", "day")
    assert ambiguous["data"] == [] and ambiguous["details"]["invalid_dates"] == 4
    assert build(data, "missing")["details"]["affected_records"] == 2


def test_insights_and_target_safeguards():
    data = engine([[i, i * 2, "A" if i % 3 else "B"] for i in range(1, 18)] +
                  [[0, None, "B"]], ["sales", "target", "team"], protected={"target"})
    review = overview(data)
    assert all(item["chart_id"] in {chart["id"] for chart in review["charts"]} for item in review["insights"])
    assert review["insights"][0]["evidence"]["Affected records"] == 1
    assert all(not (item["config"]["kind"] in {"scatter","heatmap","group","time"}
                and "target" in item["config"]["columns"]) for item in review["recommendations"])
    with pytest.raises(DatasetError, match="future prediction"):
        build(data, "group", "team", "target")
    with pytest.raises(DatasetError):
        build(data, "scatter", "sales", "sales")
    with pytest.raises(DatasetError):
        build(data, "histogram", "sales", bins=999)
    assert build(data, "histogram", "target")["observations"] == 17

