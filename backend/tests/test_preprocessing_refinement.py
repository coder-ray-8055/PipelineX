import math
from datetime import datetime

import numpy as np
import pandas as pd
import pytest
from scipy import sparse

from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.preprocessing.engine import recommendations
from backend.engines.preprocessing.pipeline import build_pipeline
from backend.engines.preprocessing.review import datetime_like, pair_proxy_warnings
from backend.engines.preprocessing.splitting import matching_groups
from backend.schemas.preprocessing import FeatureRule
from backend.tests.test_preprocessing import config, run


def rule(column, **options):
    return FeatureRule(column=column, **options).model_dump()


def dense(matrix):
    return matrix.toarray() if sparse.issparse(matrix) else matrix


def test_explicit_median_standard_and_onehot_math():
    train = pd.DataFrame({"price": [2, None, 6], "region": ["B", "A", "A"]}, dtype=object)
    test = pd.DataFrame({"price": [10, None], "region": ["Unseen", "B"]}, dtype=object)
    fitted = build_pipeline([rule("price", kind="numeric", imputation="median", scaling="standard"),
                             rule("region", kind="category")])
    actual_train = dense(fitted.fit_transform(train))
    actual_test = dense(fitted.transform(test))
    scale = math.sqrt(8 / 3)
    np.testing.assert_allclose(actual_train, [[-2/scale, 0, 1], [0, 1, 0], [2/scale, 1, 0]])
    np.testing.assert_allclose(actual_test, [[6/scale, 0, 0], [0, 0, 1]])
    assert fitted.get_feature_names_out().tolist() == ["price", "region = A", "region = B"]


@pytest.mark.parametrize("scaling,expected", [("minmax", [0, .5, 1, 2]), ("robust", [-1, 0, 1, 3])])
def test_mean_fill_minmax_and_robust_math(scaling, expected):
    pipeline = build_pipeline([rule("v", imputation="mean", scaling=scaling)])
    train = pd.DataFrame({"v": [2, None, 6]}, dtype=object)
    result = pipeline.fit_transform(train)
    test = pipeline.transform(pd.DataFrame({"v": [10]}, dtype=object))
    np.testing.assert_allclose(np.r_[result[:, 0], test[:, 0]], expected)


def test_optional_normalization_preserves_types_missing_and_blank():
    train = pd.DataFrame({"region": [" A ", "a", "B", None, "", False, "FALSE"]}, dtype=object)
    test = pd.DataFrame({"region": [" A ", "B", "c", None, "  ", False, "false"]}, dtype=object)
    prepared = build_pipeline([rule("region", kind="category", trim_categories=True,
                                    category_case="lower", imputation="most_frequent", encoding="ordinal")])
    result = prepared.fit_transform(train)[:, 0]
    assert result[0] == result[1] == result[3]
    assert len(set(result)) == 5
    np.testing.assert_array_equal(prepared.transform(test)[:, 0], [result[0],result[2],-1,result[0],result[4],result[5],result[6]])
    untouched = build_pipeline([rule("region", kind="category")]).fit(train)
    assert "region =  A " in untouched.get_feature_names_out()


def test_datetime_training_gate_and_explicit_category_override():
    values = ["2026-07-03", "03/07/2026", "2026-07-05T10:30:00+03:00", datetime(2026, 7, 6), "not a date"]
    assert datetime_like(values)
    assert not datetime_like(["2026-02-31", "103", "0001", "item-2026"])
    time = pd.DataFrame({"when": values}, dtype=object)
    with pytest.raises(DatasetError, match="looks like a date or time"):
        build_pipeline([rule("when")]).fit(time)
    pipeline = build_pipeline([rule("when", kind="category")]).fit(time)
    assert pipeline.get_feature_names_out().size == 5
    ordinary = build_pipeline([rule("when")]).fit(pd.DataFrame({"when": ["A", "B", "C"]}))
    assert dense(ordinary.transform(time)).sum() == 0
    assert recommendations(["ordered_at", "item", "refund_status"], [])[0]["include"] is False
    assert recommendations(["refund_status"], [])[0]["risk"] is True


def test_wide_encoding_permission_and_unique_feature_names():
    wide = pd.DataFrame({"cat": [f"label{i}" for i in range(35)]})
    with pytest.raises(DatasetError, match="35 different training categories"):
        build_pipeline([rule("cat")]).fit(wide)
    assert build_pipeline([rule("cat")], allow_high_cardinality=True).fit_transform(wide).shape == (35,35)
    assert build_pipeline([rule("cat", encoding="ordinal")]).fit_transform(wide).shape == (35,1)
    train = pd.DataFrame({"cat": ["A", "B"], "cat = A": [1, 2]})
    names = build_pipeline([rule("cat"), rule("cat = A")]).fit(train).get_feature_names_out().tolist()
    assert names == ["cat = A", "cat = B", "cat = A (2)"]


def test_target_extremes_use_training_only():
    frame = pd.DataFrame({"x": range(24), "answer": range(24)}, dtype=object)
    plan = config({"column": "x"}, test_fraction=.25)
    first, _, partition = run(frame, plan)
    assert first["target_extremes"]["count"] == 0
    frame.at[partition["test_indices"][0], "answer"] = 9_000_000
    test_only, _, _ = run(frame, plan)
    assert test_only["target_extremes"] == first["target_extremes"]
    frame.at[partition["train_indices"][0], "answer"] = 7_000_000
    training, _, _ = run(frame, plan)
    assert training["target_extremes"]["count"] == 1
    assert any("squared-error" in message for message in training["warnings"])


def test_pair_proxy_requires_repeated_training_combinations_and_normalized_duplicates_group():
    train = pd.DataFrame({"a": [0,0,1,1]*3, "b": [0,1,0,1]*3, "unrelated_id": range(12)})
    labels = pd.Series(["no","yes","yes","no"]*3)
    assert any("a + b" in warning for warning in pair_proxy_warnings(train, labels, list(train)))
    assert pair_proxy_warnings(train.iloc[:4], labels.iloc[:4], list(train)) == []
    frame = pd.DataFrame({"a": [" North ", "north", "South"], "account": ["x", "y", "y"]})
    rules = [FeatureRule(column="a", kind="category", trim_categories=True, category_case="lower")]
    groups = matching_groups(frame, ["a"], "account", rules)
    assert len(set(groups)) == 1



def test_ordinal_codes_match_sorted_categories_and_unknown_sentinel():
    pipeline = build_pipeline([rule("region", kind="category", encoding="ordinal", imputation="none")])
    train = pd.DataFrame({"region": ["B", "A", None]}, dtype=object)
    test = pd.DataFrame({"region": ["A", "C", "B", None]}, dtype=object)
    np.testing.assert_array_equal(pipeline.fit_transform(train)[:,0], [1, 0, -2])
    np.testing.assert_array_equal(pipeline.transform(test)[:,0], [0, -1, 1, -2])
