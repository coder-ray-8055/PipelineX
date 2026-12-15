import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import joblib
import numpy as np
import pandas as pd
import pytest

from backend.core import config
from backend.services import automl_service
from backend.tests.test_cleaning_api import fixture_file, post
from backend.tests.test_datasets_api import request


@pytest.fixture
def source(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "STORAGE", tmp_path)
    raw = ("x,y,when\n" + "".join(f"{i},{i*3+10},2026-01-{i%28+1:02}\n" for i in range(1,49))).encode()
    path, folder, _ = fixture_file(data=raw)
    version = request("GET", path + "/versions")[1]["active"]
    scope = path + "/versions/" + version
    status, prep, _ = post(scope + "/preprocessing", {"confirmed":True,"task":"regression","target":"y",
        "features":[{"column":"x","scaling":"standard"}]})
    assert status == 201, prep
    return scope, folder, prep, raw


def test_run_artifact_reload_and_held_out_mutation_invariance(source, monkeypatch):
    scope, folder, prep, raw = source
    endpoint = scope + "/automl"
    body = {"preparation_id":prep["id"],"candidates":["linear","dummy"],"folds":3}
    status, first, _ = post(endpoint, body)
    assert status == 201, first
    assert first["artifact_ready"] and first["leader"] == "linear"
    stage = folder / "automl" / first["id"]
    saved = joblib.load(stage / "model.joblib")
    assert {"derive","prepare","model"} == set(saved.named_steps)
    partition = json.loads((folder/"preprocessing"/prep["id"]/"partition.json").read_text())
    load = automl_service.preparation.source

    def mutate(*args):
        context, frame, audit = load(*args)
        frame.loc[partition["test_indices"], ["x","y"]] = None
        return context, frame, audit

    monkeypatch.setattr(automl_service.preparation, "source", mutate)
    status, second, _ = post(endpoint, body)
    assert status == 201, second
    assert first["folds"] == second["folds"] and first["leader"] == second["leader"]
    assert first["training_records"] == [i+1 for i in partition["train_indices"]]
    assert [c["fold_scores"] for c in first["candidates"]] == [c["fold_scores"] for c in second["candidates"]]
    second_model = joblib.load(folder / "automl" / second["id"] / "model.joblib")
    sample = pd.DataFrame({"x":[3,9,15]})
    np.testing.assert_array_equal(saved.predict(sample), second_model.predict(sample))
    assert request("GET", endpoint + "/" + first["id"])[1] == first
    assert len(request("GET", endpoint)[1]) == 2
    assert request("DELETE", endpoint + "/" + first["id"])[0] == 204 and not stage.exists()
    assert (folder / "original").read_bytes() == raw


def test_engineered_run_and_artifact_failure(source, monkeypatch):
    scope, folder, prep, _ = source
    status, feat, _ = post(scope + "/features", {"preparation_id":prep["id"],"approved":True,
        "transformations":[{"method":"date","column":"when","components":["day"]}]})
    assert status == 201, feat
    body = {"preparation_id":prep["id"],"feature_id":feat["id"],"candidates":["linear"]}
    status, run, _ = post(scope + "/automl", body)
    assert status == 201 and run["artifact_ready"]
    assert {"name":"when · day","original_columns":["when"]} in run["lineage"]

    def broken_reload(path):
        raise OSError("test")

    monkeypatch.setattr(automl_service.joblib, "load", broken_reload)
    status, run, _ = post(scope + "/automl", body)
    assert status == 201 and not run["artifact_ready"] and run["refit_error"]
    assert not (folder/"automl"/run["id"]/"model.joblib").exists()


def test_invalid_request_and_missing_partition(source):
    scope, folder, prep, _ = source
    route = scope + "/automl"
    body = {"preparation_id":prep["id"],"candidates":["dummy"]}
    assert post(route, body | {"folds":6})[0] == 422
    assert post(route, body | {"candidates":["dummy","dummy"]})[0] == 422
    assert post(route, body | {"preparation_id":"0"*32})[0] == 404
    (folder/"preprocessing"/prep["id"]/"partition.json").unlink()
    assert post(route, body)[0] == 409


def test_training_does_not_hold_dataset_lock(source, monkeypatch):
    scope, _, prep, _ = source
    entered, release = Event(), Event()
    compare = automl_service.compare

    def pause(*args):
        entered.set()
        assert release.wait(timeout=5)
        return compare(*args)

    monkeypatch.setattr(automl_service, "compare", pause)
    route = scope + "/automl"
    body = {"preparation_id":prep["id"],"candidates":["dummy"]}
    with ThreadPoolExecutor(max_workers=2) as pool:
        active = pool.submit(post, route, body)
        try:
            assert entered.wait(timeout=5)
            assert pool.submit(request, "GET", route).result(timeout=2)[0] == 200
            assert pool.submit(post, route, body).result(timeout=2)[0] == 409
        finally:
            release.set()
        assert active.result(timeout=5)[0] == 201
