import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import balanced_accuracy_score, mean_absolute_error

from backend.engines import automl
from backend.engines.data_intelligence.loader import DatasetError
from backend.schemas.preprocessing import FeatureRule, PreparationPlan
from backend.schemas.feature_engineering import FeatureOptions


def fixture(task):
    x = np.arange(36)
    frame = pd.DataFrame({"x": x, "target": x * 3 + 10 if task == "regression" else x > 17})
    plan = PreparationPlan(task=task, target="target", confirmed=True, features=[{"column":"x","scaling":"standard"}])
    source = {"preparation": plan.model_dump(), "engineering": None, "columns": list(frame),
              "source_lineage": {name: name for name in frame}, "protected_columns": []}
    return frame, frame.target.to_numpy(), source


@pytest.mark.parametrize("task", ["classification", "regression"])
def test_shared_deterministic_folds_and_independent_baseline_math(task):
    frame, labels, source = fixture(task)
    groups = np.arange(len(frame))
    run, model = automl.compare(frame, labels, groups, source, ["dummy", "linear", "forest"], 3)
    again, _ = automl.compare(frame, labels, groups, source, ["forest", "linear", "dummy"], 3)
    assert run["folds"] == again["folds"]
    assert run["strategy"] == ("KFold" if task == "regression" else "StratifiedKFold")
    scores = []
    for fold in run["folds"]:
        validation = np.asarray(fold["validation_records"]) - 1
        fit = np.delete(labels, validation)
        if task == "regression":
            expected = mean_absolute_error(labels[validation], np.repeat(np.median(fit), len(validation)))
        else:
            expected = balanced_accuracy_score(labels[validation], np.repeat(np.unique(fit)[0], len(validation)))
        scores.append(expected)
    dummy = run["candidates"][0]
    assert dummy["fold_scores"] == pytest.approx(scores)
    assert dummy["mean"] == pytest.approx(np.mean(scores))
    assert dummy["stddev"] == pytest.approx(np.std(scores))
    ordered = sorted(run["candidates"], key=lambda row: row["rank"])
    assert [row["mean"] for row in ordered] == sorted([row["mean"] for row in ordered], reverse=task=="classification")
    assert {r["id"]:r["fold_scores"] for r in run["candidates"]} == {r["id"]:r["fold_scores"] for r in again["candidates"]}
    assert model is not None and run["lineage"] == [{"name":"x","original_columns":["x"]}]


@pytest.mark.parametrize("task", ["classification", "regression"])
def test_group_isolation_and_feasibility(task):
    labels = np.tile([0,1], 12)
    groups = np.repeat(np.arange(12), 2)
    name, folds = automl.validation_folds(labels, groups, task, 3, 42)
    assert name == ("StratifiedGroupKFold" if task == "classification" else "GroupKFold")
    assert sorted(np.concatenate([b for _, b in folds])) == list(range(24))
    assert all(not (set(groups[a]) & set(groups[b])) for a,b in folds)
    with pytest.raises(DatasetError, match="too few"):
        automl.validation_folds(labels, np.zeros(24), task, 3, 42)
    with pytest.raises(DatasetError, match="answer category"):
        automl.validation_folds(np.r_[1, np.zeros(23)], groups, "classification", 3, 42)


def test_fold_training_statistics_and_partial_candidate_failure(monkeypatch):
    frame, labels, source = fixture("regression")
    real = automl.composite
    seen = []

    def intercept(spec, estimator):
        pipeline = real(spec, estimator)
        fit = pipeline.fit

        def spy(x, y):
            if estimator.__class__.__name__ == "DummyRegressor" and len(seen) == 1:
                raise ValueError("test failure")
            fit(x, y)
            steps = pipeline.named_steps["prepare"].named_steps["prepare"].transformer_.named_transformers_
            assert steps["input0"].named_steps["scale"].mean_[0] == pytest.approx(x.x.mean())
            seen.append(x.index.tolist())
            return pipeline

        pipeline.fit = spy
        return pipeline

    monkeypatch.setattr(automl, "composite", intercept)
    run, model = automl.compare(frame, labels, np.arange(len(frame)), source, ["dummy","linear"], 3)
    first, second = run["candidates"]
    assert first["status"] == "failed" and len(first["fold_scores"]) == 1 and first["rank"] is None
    assert first["mean"] is None
    for records, fold in zip(seen[1:4], run["folds"]):
        assert {i+1 for i in records}.isdisjoint(fold["validation_records"])
    assert len(seen[-1]) == len(frame) and second["rank"] == 1 and model is not None


def test_refit_failure_is_explicit_and_dummy_can_lead(monkeypatch):
    frame, labels, source = fixture("regression")
    complete, _ = automl.compare(frame, labels, np.arange(len(frame)), source, ["dummy"], 3)
    assert complete["leader"] == "dummy"
    real = automl.composite

    def intercept(spec, estimator):
        pipeline = real(spec, estimator)
        fit = pipeline.fit

        def fail_on_refit(x, y):
            if len(x) == len(frame):
                raise ValueError("refit failed")
            return fit(x, y)

        pipeline.fit = fail_on_refit
        return pipeline

    monkeypatch.setattr(automl, "composite", intercept)
    result, model = automl.compare(frame, labels, np.arange(len(frame)), source, ["dummy"], 3)
    assert result["leader"] == "dummy" and model is None and result["refit_error"]


def test_engineered_pipeline_refits_bins_selector_and_pca_inside_every_fold(monkeypatch):
    frame, labels, source = fixture("regression")
    frame["signal"] = np.sin(frame.x)
    source["columns"] = list(frame)
    source["source_lineage"]["signal"] = "signal"
    source["preparation"]["features"].append(FeatureRule(column="signal").model_dump())
    source["engineering"] = {
        **source,
        "options": FeatureOptions.model_validate({
            "transformations":[{"method":"bin","column":"x","strategy":"uniform","bins":3}],
            "selection":{"method":"f","count":2}, "pca":{"components":1},
        }).model_dump(),
    }
    real = automl.composite
    observations = []

    def intercept(spec, estimator):
        pipeline = real(spec, estimator)
        fit = pipeline.fit

        def inspect(x, y):
            fit(x, y)
            stages = pipeline.named_steps
            scale, edges = stages["derive"].edges_[0]
            assert edges * scale == pytest.approx(np.linspace(x.x.min(), x.x.max(), 4)[1:-1])
            prepared = pipeline[:2].transform(x)
            selected = stages["select"].transform(prepared)
            expected = np.asarray(selected.mean(axis=0)).ravel()
            np.testing.assert_allclose(stages["reduce"].pca_.mean_, expected, atol=1e-12)
            assert stages["select"].scores_ and len(stages["select"].indices_) == 2
            observations.append(x.index.tolist())
            return pipeline

        pipeline.fit = inspect
        return pipeline

    monkeypatch.setattr(automl, "composite", intercept)
    result, pipeline = automl.compare(frame, labels, np.arange(len(frame)), source, ["linear"], 3)
    assert pipeline is not None and len(observations) == 4
    for fitted_records, fold in zip(observations[:3], result["folds"]):
        assert set(fold["validation_records"]) == set(frame.index + 1) - {i+1 for i in fitted_records}
    assert result["lineage"][0]["name"] == "Component 1"


def test_incompatible_pca_does_not_publish_a_candidate():
    frame, labels, source = fixture("regression")
    source["engineering"] = {
        **source, "options": FeatureOptions(pca={"components":9}).model_dump(),
    }
    result, pipeline = automl.compare(frame, labels, np.arange(len(frame)), source, ["linear"], 3)
    assert pipeline is None and result["leader"] is None
    failed = result["candidates"][0]
    assert failed["rank"] is None and "compatible component count" in failed["error"]
