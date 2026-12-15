import numpy as np
import pandas as pd
import pytest

from backend.engines import evaluation
from backend.engines.data_intelligence.loader import DatasetError


def test_binary_probability_order_and_metrics():
    actual = ["yes","no","yes","no"]
    predicted = ["yes","yes","yes","no"]
    p = [[.9,.1],[.8,.2],[.6,.4],[.2,.8]]
    result = evaluation.classification(actual,predicted,["yes","no"],"yes",p)
    assert result["confusion"] == [[2,0],[1,1]]
    assert result["metrics"]["accuracy"] == .75
    assert result["metrics"]["balanced_accuracy"] == .75
    assert result["metrics"]["macro_precision"] == pytest.approx(5/6)
    assert result["metrics"]["macro_f1"] == pytest.approx((.8+2/3)/2)
    assert result["metrics"]["roc_auc"] == .75
    assert result["metrics"]["average_precision"] == pytest.approx(5/6)
    assert result["metrics"]["log_loss"] == pytest.approx(-np.log([.9,.2,.6,.8]).mean())


def test_multiclass_missing_coverage_and_invalid_probabilities():
    actual = ["a","a","b","c"]
    predicted = ["a","b","b","b"]
    classes = ["c","a","b"]
    p = [[0,1,0],[0,.2,.8],[0,0,1],[.4,0,.6]]
    result = evaluation.classification(actual,predicted,classes,None,p)
    assert result["confusion"] == [[0,0,1],[0,1,1],[0,0,1]]
    assert result["metrics"]["balanced_accuracy"] == .5
    assert result["per_class"][0]["precision"] is None
    assert result["per_class"][0]["f1"] == 0
    assert result["metrics"]["weighted_precision"] == pytest.approx(7/9)
    assert len(result["curves"]) == 3
    assert result["metrics"]["roc_auc"] == pytest.approx(1)
    missing = evaluation.classification(["a","b"],["a","a"],classes,None,None)
    assert not missing["coverage_complete"] and missing["metrics"]["log_loss"] is None
    assert missing["per_class"][0]["f1"] is None
    for invalid in ([[1,1],[0,1]], [[float("nan"),0],[0,1]], [[1],[1]]):
        with pytest.raises(DatasetError,match="invalid probabilities"):
            evaluation.classification(["a","b"],["a","b"],["a","b"],"a",invalid)


def test_regression_exact_math_and_full_sample():
    result = evaluation.regression([1,2,3],[2,2,1])
    assert result["metrics"] == pytest.approx({"mae":1,"mse":5/3,"rmse":np.sqrt(5/3),
                                                 "r2":-1.5,"median_absolute_error":1})
    assert result["residual_statistics"]["mean"] == pytest.approx(1/3)
    assert result["scatter"][0]["residual"] == -1
    assert evaluation.regression([1,1],[1,2])["metrics"]["r2"] is None
    assert evaluation.regression([1],[0])["metrics"]["r2"] is None
    with pytest.raises(DatasetError,match="not finite"):
        evaluation.regression([1],[np.inf])
    y = np.arange(1001)
    sampled = evaluation.regression(y,np.zeros(len(y)))
    assert len(sampled["scatter"])==1000 and sampled["scatter_sampled"]
    assert sampled["metrics"]["mae"]==pytest.approx(500)
    assert sum(row["count"] for row in sampled["residual_distribution"])==1001


def test_probability_limit_is_checked_before_call(monkeypatch):
    class Fixed:
        classes_ = ["a","b"]
        def predict(self,frame):
            assert "answer" not in frame.columns
            return np.asarray(["a","b"])
        def predict_proba(self,frame):
            pytest.fail("probability calculation exceeded the allowed size")
        def fit(self,*args):
            pytest.fail("evaluation attempted to fit")

    monkeypatch.setattr(evaluation,"MAX_PROBABILITIES",2)
    result = evaluation.evaluate(Fixed(),pd.DataFrame({"x":[0,1]},index=[4,15]),
                                 np.asarray(["a","b"]),"classification",["a","b"],"a")
    assert result["metrics"]["accuracy"]==1 and result["metrics"]["roc_auc"] is None
    assert [row["record"] for row in result["predictions"]]==[5,16]
