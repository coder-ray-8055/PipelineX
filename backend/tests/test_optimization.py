from time import sleep

import numpy as np
import pandas as pd
import pytest

from backend.engines import optimization as search
from backend.engines import automl
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.training_identity import fingerprint
from backend.services import optimization_worker


def test_grid_random_and_budget():
    assert [search.trial_limit(f) for f in range(2,6)] == [12,12,12,10]
    allowed = search.choices("classification", "linear")
    space = {"C":[.1,1], "class_weight":[None,"balanced"]}
    grid = search.configurations(space, allowed, "grid", None, 5, 42)
    assert grid == [{"C": c, "class_weight": w} for c in (.1,1.) for w in (None,"balanced")]
    first = search.configurations(space, allowed, "random", 3, 5, 42)
    second = search.configurations(dict(reversed(list(space.items()))), allowed, "random", 3, 5, 42)
    assert first == second and len({search.parameter_key(row) for row in first}) == 3
    forest = search.choices("regression", "forest")
    with pytest.raises(DatasetError):
        search.configurations(forest, forest, "grid", None, 5, 42)
    with pytest.raises(DatasetError):
        search.configurations({"n_estimators":[16.]}, forest, "grid", None, 5, 42)


def test_baseline_tolerance_and_metric_direction():
    assert search.matches(.5, .5000000001) and not search.matches(.5,.501)
    for direction, expected in [("higher", .8), ("lower", .2)]:
        rows = [{"status":"complete","mean":score,"parameters":{"alpha":score}} for score in [.2,.8]]
        rows.append({"status":"failed","mean":1.,"parameters":{}})
        best, gain, outcome = search.rank(rows, direction, .5)
        assert best["mean"] == expected and gain == pytest.approx(.3) and outcome == "improved"
        assert "rank" not in rows[-1]
    assert search.rank([{"status":"failed"}], "lower", 1.) == (None,None,None)


def test_saved_groups_and_fingerprint():
    groups = np.array([0,0,1,1])
    labels = np.array([0,1,0,1])
    saved = [{"fold":1,"train_count":2,"validation_records":[1,2]},
             {"fold":2,"train_count":2,"validation_records":[3,4]}]
    assert search.saved_folds([1,2,3,4], groups, labels, saved, "classification")[0][1].tolist() == [0,1]
    saved[0]["validation_records"] = [1,3]
    with pytest.raises(DatasetError, match="isolate groups"):
        search.saved_folds([1,2,3,4], groups, labels, saved, "classification")
    frame = pd.DataFrame({"x":["1","2","3","4"]})
    source = {"protected_columns":[],"preparation":{"target":"answer"}}
    one = fingerprint(frame, labels, groups, source)
    assert one == fingerprint(frame.copy(), labels.copy(), groups, source)
    assert one != fingerprint(frame, labels[::-1], groups, source)
    assert one != fingerprint(frame.rename(index={0:9}), labels, groups, source)
    frame.iloc[0,0] = "changed"
    assert one != fingerprint(frame, labels, groups, source)


def write_late(path):
    sleep(2)
    path.write_text("Worker survived deadline")


def test_real_spawned_process_is_terminated(tmp_path):
    marker = tmp_path / "late.txt"
    timeout, _ = optimization_worker.isolated(write_late, (marker,), timeout=.2)
    assert timeout
    sleep(2.1)
    assert not marker.exists()


@pytest.mark.parametrize("fail_refit", [False, True])
def test_worker_keeps_failure_details_without_artifact(monkeypatch, tmp_path, fail_refit):
    import json

    calls = 0

    def scores(*args):
        nonlocal calls
        calls += 1
        if calls == 1 or fail_refit:
            return {"fold_scores":[.5,.5],"mean":.5,"stddev":0.,"rank":None,"status":"complete",
                    "error":None,"duration_seconds":.01}
        return {"fold_scores":[],"mean":None,"stddev":None,"rank":None,"status":"failed",
                "error":"Fold 1. Choose fewer PCA components.","duration_seconds":.01}

    def incompatible(*args):
        raise DatasetError("Refit could not make enough components.")

    monkeypatch.setattr(automl,"score_configuration",scores)
    monkeypatch.setattr(automl,"composite",incompatible)
    optimization_worker.run_worker(tmp_path,pd.DataFrame({"x":[1,2]}),np.array([0,1]),
        {"preparation":{"task":"regression","seed":42}}, [], {"id":"linear","parameters":{},
        "mean":.5,"fold_scores":[.5,.5]}, [{"alpha":1.}], "lower")
    checkpoints = sorted(tmp_path.glob("checkpoint-*.json"))
    assert len(checkpoints)==4 and not json.loads(checkpoints[0].read_text())["done"]
    state = json.loads(checkpoints[-1].read_text())
    assert state["done"] and not state["artifact_ready"] and not (tmp_path/"model.joblib").exists()
    if fail_refit:
        assert "components" in state["refit_error"]
    else:
        assert state["trials"][0]["status"] == "failed" and state["trials"][0]["rank"] is None
