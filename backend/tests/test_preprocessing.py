import numpy as np
import pandas as pd
import pytest
from sklearn.base import clone
from sklearn.exceptions import NotFittedError
from sklearn.utils.validation import check_is_fitted

from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.preprocessing.engine import prepare
from backend.engines.preprocessing.pipeline import build_pipeline
from backend.schemas.preprocessing import PreparationPlan


def config(*rules, **options):
    return PreparationPlan.model_validate({"task": "regression", "target": "answer", "confirmed": True,
                                           "features": list(rules), **options})


def run(frame, plan):
    return prepare(frame, plan, {name: name for name in frame})


def test_fit_only_on_training_even_when_test_contains_extremes_and_unseen_values():
    frame = pd.DataFrame({"amount": list(range(1, 15)), "area": ["A", "B"] * 7, "answer": list(range(2, 16))}, dtype=object)
    plan = config({"column": "amount", "kind": "numeric", "imputation": "mean", "scaling": "standard"},
                  {"column": "area", "kind": "category"})
    _, _, original = run(frame, plan)
    test_row = original["test_indices"][0]
    train_row = original["train_indices"][0]
    frame.at[test_row, "amount"] = 1_000_000
    frame.at[test_row, "area"] = "TEST-ONLY"
    frame.at[train_row, "amount"] = None
    result, fitted, partition = run(frame, plan)
    assert partition["test_indices"].tolist() == original["test_indices"].tolist()
    assert not set(partition["train_indices"]) & set(partition["test_indices"])
    expected = [value for value in frame.loc[partition["train_indices"], "amount"] if value is not None]
    numeric, category = result["transformations"]
    assert numeric["learned_fill"] == pytest.approx(np.mean(expected))
    assert numeric["fitted_scale"]["mean_"] == pytest.approx(np.mean(expected))
    assert "TEST-ONLY" not in " ".join(fitted.get_feature_names_out())
    assert category["unseen_test"] == 1
    assert result["split"]["test_preview"]["rows"][0][0] > 1000
    assert result["split"]["test_preview"]["rows"][0][1:] == [0, 0]
    assert frame.at[train_row, "amount"] is None


def test_reusable_spec_reinfers_types_inside_each_fit():
    spec = [{"column": "variable", "kind": "auto", "imputation": "auto", "encoding": "ordinal", "scaling": "none", "constant": None}]
    pipeline = build_pipeline(spec)
    with pytest.raises(NotFittedError):
        check_is_fitted(pipeline)
    a = clone(pipeline).fit(pd.DataFrame({"variable": ["1", "3", None]}))
    b = clone(pipeline).fit(pd.DataFrame({"variable": ["one", "two", None]}))
    assert a.named_steps["prepare"].resolved_[0]["kind"] == "numeric"
    assert b.named_steps["prepare"].resolved_[0]["kind"] == "category"
    assert b.transform(pd.DataFrame({"variable": ["unseen"]})).tolist() == [[-1.0]]
    with pytest.raises(NotFittedError):
        check_is_fitted(pipeline)


def test_grouped_classification_and_duplicate_features_are_kept_together():
    frame = pd.DataFrame({"input": list(range(10)) * 2, "answer": ["A","B"] * 10,
                          "account": [f"person{i}" for i in range(10)] * 2}, dtype=object)
    plan = config({"column": "input"}, task="classification", stratify="yes", group_column="account", seed=7)
    result, _, partition = run(frame, plan)
    assert result["split"]["method"] == "grouped_approximate_stratification"
    assert set(frame.loc[partition["train_indices"], "account"]).isdisjoint(frame.loc[partition["test_indices"], "account"])
    assert set(frame.loc[partition["train_indices"], "input"]).isdisjoint(frame.loc[partition["test_indices"], "input"])
    second = run(frame, plan)[2]
    assert second["test_indices"].tolist() == partition["test_indices"].tolist()
    assert len(result["split"]["test_distribution"]["classes"]) == 2


def test_classification_regular_stratification_and_small_class_error():
    frame = pd.DataFrame({"x": range(12), "answer": ["yes"]*6 + ["no"]*6}, dtype=object)
    r, _, _ = run(frame, config({"column": "x"}, task="classification", stratify="yes", test_fraction=.34))
    assert r["split"]["method"] == "stratified"
    frame["answer"] = ["yes"] * 11 + ["no"]
    with pytest.raises(DatasetError, match="few examples"):
        run(frame, config({"column": "x"}, task="classification", stratify="yes"))
    preview, _, _ = run(frame, config({"column": "x"}, task="classification"))
    assert any("not feasible" in warning for warning in preview["warnings"])


def test_target_validation_missing_and_unsupported_settings():
    frame = pd.DataFrame({"x": range(9), "answer": [None, 1, 2, 3, 4, 5, 6, 7, 8], "category": ["A", "B", "C"] * 3}, dtype=object)
    with pytest.raises(DatasetError, match="Confirm"):
        run(frame, config({"column": "x"}, confirmed=False))
    with pytest.raises(DatasetError, match="no answer"):
        run(frame, config({"column": "x"}))
    r, _, partition = run(frame, config({"column": "x"}, exclude_missing_target=True))
    assert r["split"]["excluded_missing_target"] == 1 and 0 not in partition["eligible_indices"]
    with pytest.raises(DatasetError, match="keep the answer separate"):
        run(frame, config({"column": "answer"}, exclude_missing_target=True))
    with pytest.raises(DatasetError, match="category fill"):
        run(frame, config({"column": "category", "imputation": "mean"}, exclude_missing_target=True))
    frame.at[1,"answer"] = "unreadable"
    with pytest.raises(DatasetError, match="readable number"):
        run(frame, config({"column": "x"}, exclude_missing_target=True))


def test_empty_train_and_proxy_warnings():
    frame = pd.DataFrame({"x": list(range(14)), "proxy": list(range(14)), "empty": [None]*14,
                          "answer": list(range(14))}, dtype=object)
    r, _, _ = run(frame, config({"column": "x"}, {"column": "proxy"}, {"column": "empty", "kind": "numeric"}))
    assert any("possible answer copy" in warning for warning in r["warnings"])
    assert r["transformations"][2]["learned_fill"] == 0
    with pytest.raises(DatasetError, match="no filled training"):
        run(frame, config({"column": "x"}, {"column": "empty", "kind": "numeric", "imputation": "median"}))
    with pytest.raises(DatasetError, match="five records"):
        run(frame.head(4), config({"column": "x"}))

