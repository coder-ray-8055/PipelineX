from copy import deepcopy

import numpy as np
import pandas as pd
import pytest
from scipy.sparse import csr_matrix
from sklearn.base import clone
from sklearn.model_selection import KFold

from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.features.derivation import RawFeatures, date_value, definitions
from backend.engines.features.engine import build_feature_pipeline, run
from backend.engines.features.selection import FilterFeatures, ReduceFeatures
from backend.schemas.feature_engineering import Derivation, FeatureOptions, FeatureRequest
from backend.tests.test_preprocessing import config


def operation(method, column, **values):
    return Derivation(method=method, column=column, **values).model_dump()


def definition(frame, rules, options=None, task="regression"):
    plan = config(*rules, task=task)
    return {"preparation": plan.model_dump(), "options": FeatureOptions.model_validate(options or {}).model_dump(),
            "columns": list(frame), "source_lineage": {name: name for name in frame}}


def test_date_parts_and_ambiguous_formats():
    frame = pd.DataFrame({"date": ["2026-07-04", "01/02/2026", "invalid", None],
                          "date · year": [1,2,3,4]})
    op = operation("date","date",components=["year","month","day","weekday","quarter","weekend"])
    derivation = RawFeatures(list(frame), [], [op]).fit(frame)
    values = derivation.transform(frame)
    assert values.iloc[0].tolist() == [2026,7,4,5,3,1]
    assert values.iloc[1:].isna().all().all()
    assert values.columns[0] == "date · year (2)"
    op.update(date_format="dmy")
    assert RawFeatures(list(frame),[],[op]).fit_transform(frame).iloc[1].tolist()[:3] == [2026,2,1]


def test_log_interactions_invalid_inputs_and_fitted_binning():
    frame = pd.DataFrame({"x":[0,1,2,-2,1e308, "bad"],"y":[1,0,2,2,1e308,2]},dtype=object)
    operations = [operation("log","x"), *[operation(method,"x",other="y") for method in
                                         ["add","subtract","multiply","divide"]]]
    transformed = RawFeatures(list(frame),[],operations).fit_transform(frame)
    assert transformed.iloc[0].tolist() == [0,1,-1,0,0]
    assert transformed.iloc[1,0] == pytest.approx(np.log(2))
    assert pd.isna(transformed.iloc[1,4]) and pd.isna(transformed.iloc[3,0])
    assert pd.isna(transformed.iloc[4,1]) and pd.isna(transformed.iloc[4,3])
    assert transformed.iloc[5].isna().all()
    for strategy in ["quantile","uniform"]:
        fitted = RawFeatures(["x"],[],[operation("bin","x",bins=2,strategy=strategy)]).fit(pd.DataFrame({"x":[0,2,4,6]}))
        assert fitted.transform(pd.DataFrame({"x":[-999,1,5,999,None]})).iloc[:4,0].tolist() == [0,0,1,1]
        assert fitted.edges_[0][1].tolist() == [.5]
    with pytest.raises(DatasetError, match="no usable"):
        RawFeatures(["x"],[],[operation("log","x")]).fit(pd.DataFrame({"x":[-1,-2]}))


def test_variance_and_redundancy_filter_preserve_reasons():
    matrix = np.asarray([[1,0,0],[1,1,2],[1,2,4],[1,3,6.]],dtype=float)
    filt = FilterFeatures({"variance":0.,"correlation":.99,"method":"none","count":None},"regression",42).fit(csr_matrix(matrix))
    assert filt.indices_.tolist() == [1]
    assert "Variation" in filt.removed_[0] and "Redundant" in filt.removed_[2]
    assert filt.transform(matrix).ravel().tolist() == [0,1,2,3]
    with pytest.raises(DatasetError,match="every input"):
        FilterFeatures({"variance":10.,"correlation":None,"method":"none","count":None},"regression",42).fit(matrix)


@pytest.mark.parametrize("task",["classification","regression"])
@pytest.mark.parametrize("method",["f","mutual_info","model"])
def test_selection_methods_and_counts(task,method):
    x = np.arange(36)
    y = (x >= 18).astype(int) if task=="classification" else x.astype(float)
    work = np.c_[x,np.sin(x*4.51),np.cos(x*1.733)]
    settings = {"variance":None,"correlation":None,"method":method,"count":1}
    selection = FilterFeatures(settings,task,9).fit(work,y)
    assert selection.indices_.tolist() == [0]
    assert set(selection.scores_) == {0,1,2}
    assert len(selection.removed_) == 2
    assert FilterFeatures(settings,task,9).fit(work,y).scores_ == selection.scores_


def test_pca_explained_variation_and_dense_budget():
    matrix = np.asarray([[0,0,0],[1,2,0],[2,4,0],[3,6,0]],dtype=float)
    for cfg in ({"components":1,"variance":None},{"components":None,"variance":.9}):
        fitted = ReduceFeatures(cfg).fit(csr_matrix(matrix))
        assert fitted.transform(matrix).shape == (4,1)
        assert fitted.pca_.explained_variance_[0] == pytest.approx(25/3)
        assert fitted.pca_.explained_variance_ratio_.tolist() == pytest.approx([1])
    with pytest.raises(DatasetError,match="smaller"):
        ReduceFeatures({"components":1,"variance":None}).fit(csr_matrix((2000,2000)))


def test_composite_clone_training_only_statistics_and_unknown_categories():
    frame = pd.DataFrame({"x":[1,2,4,8,16,32,64,128], "category":["A","B"]*4,"answer":range(8)})
    spec = definition(frame,[{"column":"x","scaling":"standard"},{"column":"category","kind":"category"}],
                      {"transformations":[operation("bin","x",bins=2)],"pca":{"components":1}})
    original = build_feature_pipeline(spec)
    fitted_scales = []
    for a,b in KFold(2).split(frame):
        fitted = clone(original).fit(frame.iloc[a],frame.iloc[a].answer)
        assert not hasattr(original.named_steps["derive"],"edges_")
        actual = fitted.named_steps["prepare"].named_steps["prepare"].transformer_.named_transformers_["input0"].named_steps["scale"].mean_[0]
        fitted_scales.append(actual)
        assert actual == pytest.approx(frame.iloc[a].x.mean())
        test = frame.iloc[b].copy()
        test["category"] = "unseen"
        test["x"] = 10000
        assert fitted.transform(test).shape == (4,1)
        assert fitted.named_steps["derive"].edges_[0][0] == frame.iloc[a].x.max()
    assert fitted_scales[0] != fitted_scales[1]
    train,y = frame.iloc[:5],frame.answer.to_numpy()[:5]
    test = frame.iloc[5:].copy()
    first,_ = run(spec,train,y,test,3)
    test["x"] = 100000
    test["category"] = "new category only in test"
    second,_ = run(spec,train,y,test,3)
    assert first["lineage"] == second["lineage"] and first["selection"] == second["selection"]
    assert first["pca"] == second["pca"] and first["train_preview"] == second["train_preview"]
    assert first["lineage"][0]["original_columns"] == ["x"]


def test_interaction_reconstructing_target_needs_explicit_review():
    frame = pd.DataFrame({"x":[1,2,4,8],"y":[3,6,11,13],"answer":[4,8,15,21]})
    spec = definition(frame,[{"column":"x"}],{"transformations":[operation("add","x",other="y")]})
    with pytest.raises(DatasetError,match="matches the answer"):
        build_feature_pipeline(spec).fit(frame,frame.answer)
    spec["options"]["allow_risky"] = True
    fitted = build_feature_pipeline(spec).fit(frame,frame.answer)
    assert "matches the answer" in fitted.named_steps["derive"].warnings_[0]
    spec["options"]["transformations"][0]["other"] = "answer"
    with pytest.raises(DatasetError,match="answer and grouping"):
        build_feature_pipeline(spec)


def test_explicit_datetime_formats_validate_clock_values():
    assert date_value("31/01/2026 23:59:59", "dmy").isoformat() == "2026-01-31"
    assert date_value("01/31/2026T00:01", "mdy").isoformat() == "2026-01-31"
    for clock in ("24:00", "12:60", "12:30:60"):
        assert date_value(f"31/01/2026 {clock}", "dmy") is None


def test_held_out_mutation_cannot_change_scores_bins_or_pca():
    i = np.arange(1., 25.)
    frame = pd.DataFrame({"x": i**2, "z": np.sin(i), "answer": np.log(i)})
    spec = definition(frame, [{"column":"x","scaling":"standard"},{"column":"z"}],
                      {"transformations":[operation("bin","x",bins=3,strategy="uniform")],
                       "selection":{"method":"f","count":2},"pca":{"components":1}})
    train, test = frame.iloc[:18], frame.iloc[18:].copy()
    first, fitted = run(spec, train, train.answer, test, 2)
    test.loc[:, ["x","z","answer"]] = 1e6
    second, refit = run(spec, train, train.answer, test, 2)
    for key in ("selection", "lineage", "train_preview", "pca"):
        assert first[key] == second[key]
    assert first["test_preview"] != second["test_preview"]
    bin_rule = next(entry["method"] for entry in first["lineage"] if entry["method"])
    assert bin_rule["training_bin_edges"] == pytest.approx([1 + 323/3, 1 + 2*323/3])
    assert sum(row["score"] is not None for row in first["selection"]) >= 2
    np.testing.assert_array_equal(fitted.named_steps["reduce"].pca_.components_,
                                  refit.named_steps["reduce"].pca_.components_)


def test_product_proxy_and_selection_validation():
    frame = pd.DataFrame({"Quantity":[1,2,4,8], "Unit_Price":[2,3,9,7],
                          "Revenue":[2,6,36,56]})
    spec = definition(frame,[{"column":"Quantity"}],
                      {"transformations":[operation("multiply","Quantity",other="Unit_Price")]})
    spec["preparation"]["target"] = "Revenue"
    with pytest.raises(DatasetError,match="matches the answer"):
        build_feature_pipeline(spec).fit(frame,frame.Revenue)
    matrix = np.asarray([[1,2],[2,3],[3,4],[4,8]])
    settings = {"variance":None,"correlation":None,"method":"f","count":3}
    with pytest.raises(DatasetError,match="Only 2 inputs"):
        FilterFeatures(settings,"regression",42).fit(matrix,[1,2,3,4])
    with pytest.raises(DatasetError,match="two training records per"):
        FilterFeatures({**settings,"count":1},"classification",42).fit(matrix,[0,0,0,1])
    with pytest.raises(DatasetError,match="compatible component count"):
        ReduceFeatures({"components":3,"variance":None}).fit(matrix)


def test_non_finite_inputs_and_distinct_bin_edges():
    frame = pd.DataFrame({"x":[0,1,2,97,100,np.inf,None]})
    for strategy, expected in [("uniform",50),("quantile",2)]:
        rule = operation("bin","x",bins=2,strategy=strategy)
        fitted = RawFeatures(["x"],[],[rule]).fit(frame)
        scale, cut = fitted.edges_[0]
        assert cut * scale == pytest.approx([expected])
        assert fitted.transform(frame).iloc[-2:,0].isna().all()
        assert fitted.transform(pd.DataFrame({"x":[10,60]})).iloc[:,0].tolist() == (
            [0,1] if strategy == "uniform" else [1,1])


def test_duplicate_transformations_have_deterministic_distinct_names():
    rules = [operation("log","x"), operation("log","x")]
    result = definitions(["x","x · log"], rules)
    assert [item["names"] for item in result] == [["x · log (2)"],["x · log (3)"]]
    assert [item["sources"] for item in result] == [["x"],["x"]]

