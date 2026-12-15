import json

import joblib
import numpy as np
import pandas as pd
import pytest

from backend.core import config
from backend.services import automl_service, optimization_service, optimization_worker
from backend.tests.test_cleaning_api import fixture_file, post
from backend.tests.test_datasets_api import request


def setup(task):
    raw = ("x,z,answer\n" + "".join(f"{i},{i%7},{3*i+8 if task=='regression' else ('a' if i<32 else 'b')}\n"
                                  for i in range(1,65))).encode()
    path, folder, _ = fixture_file(data=raw)
    scope = path + "/versions/" + request("GET",path+"/versions")[1]["active"]
    status, prep, _ = post(scope+"/preprocessing",
        {"target":"answer","task":task,"confirmed":True,"features":[{"column":"x","scaling":"standard"},{"column":"z"}]})
    assert status == 201, prep
    status, baseline, _ = post(scope+"/automl",{"preparation_id":prep["id"],"candidates":["linear"],"folds":3})
    assert status == 201 and baseline["artifact_ready"], baseline
    return scope+"/automl/"+baseline["id"], folder, baseline


@pytest.mark.parametrize("task,strategy,parameter", [("regression","grid","alpha"),("classification","random","C")])
def test_real_optimization_pipeline_and_source_lifecycle(task,strategy,parameter,monkeypatch,tmp_path):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    route, folder, source = setup(task)
    baseline = folder/"automl"/source["id"]
    original = (baseline/"model.joblib").read_bytes()
    endpoint = route+"/optimization"
    body = {"candidate":"linear","strategy":strategy,"space":{parameter:[.01,.1,1]},"trials":2 if strategy=="random" else None}
    options = request("GET",endpoint+"/options")[1]
    assert options["max_trials"] == 12 and options["folds"] == 3
    status, result, _ = post(endpoint,body)
    assert status == 201 and result["artifact_ready"], result
    assert result["folds"] == source["folds"] and result["training_fingerprint"] == source["training_fingerprint"]
    assert result["exact_identity_verified"] and result["baseline_replayed"]
    assert result["estimated_fits"] == (result["executed_trials"] + 1) * 3 + 1
    scores = [trial["mean"] for trial in result["trials"]]
    assert result["optimized_score"] == (min(scores) if task=="regression" else max(scores))
    assert result["improvement"] == pytest.approx((result["optimized_score"]-result["baseline_score"]) *
                                                (-1 if task=="regression" else 1))
    if task == "regression":
        for trial in result["trials"]:
            expected = []
            for fold in result["folds"]:
                validation = np.asarray(fold["validation_records"])
                train = np.asarray(sorted(set(source["training_records"]) - set(validation)))
                fit = np.column_stack(((train-train.mean())/train.std(), train%7))
                check = np.column_stack(((validation-train.mean())/train.std(), validation%7))
                centered = fit-fit.mean(axis=0)
                labels = 3*train+8
                coefficients = np.linalg.solve(centered.T@centered + trial["parameters"]["alpha"]*np.eye(2),
                                               centered.T@(labels-labels.mean()))
                predicted = (check-fit.mean(axis=0))@coefficients + labels.mean()
                expected.append(np.mean(np.abs(predicted-(3*validation+8))))
            assert trial["fold_scores"] == pytest.approx(expected, rel=.025)
    model = baseline/"optimization"/result["id"]/"model.joblib"
    sample = pd.DataFrame({"x":[8,55],"z":[1,2]})
    fitted = joblib.load(model)
    assert {"derive","prepare","model"} == set(fitted.named_steps)
    if task == "regression":
        np.testing.assert_allclose(fitted.predict(sample), [32,173], atol=.1)
    else:
        assert [json.loads(value)[1] for value in fitted.predict(sample)] == ["a","b"]
    assert (baseline/"model.joblib").read_bytes() == original
    assert request("GET",endpoint+"/"+result["id"])[1] == result
    assert len(request("GET",endpoint)[1]) == 1
    assert request("DELETE",route)[0] == 409
    assert request("DELETE",endpoint+"/"+result["id"])[0] == 204
    assert request("DELETE",route)[0] == 204
    assert not list(tmp_path.glob(".optimization-*"))


def test_legacy_replay_and_held_out_mutation(monkeypatch,tmp_path):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    route, folder, source = setup("regression")
    path = folder/"automl"/source["id"]/"run.json"
    saved = json.loads(path.read_text(encoding="utf8"))
    saved.pop("training_fingerprint")
    path.write_text(json.dumps(saved),encoding="utf8")
    held = json.loads((folder/"preprocessing"/source["preparation_id"]/"partition.json").read_text())["test_indices"]
    real = automl_service.preparation.source

    def altered(*args):
        context, frame, audit = real(*args)
        frame.loc[held,["x","answer"]] = None
        return context, frame, audit

    monkeypatch.setattr(automl_service.preparation,"source",altered)
    body = {"candidate":"linear","strategy":"grid","space":{"alpha":[1]}}
    status, result, _ = post(route+"/optimization",body)
    assert status == 201 and result["artifact_ready"], result
    assert not result["exact_identity_verified"] and result["baseline_replayed"] and result["outcome"] == "matched"
    assert result["training_fingerprint"] == source["training_fingerprint"]
    saved["candidates"][0]["fold_scores"][0] += 1
    path.write_text(json.dumps(saved),encoding="utf8")
    assert post(route+"/optimization",body)[0] == 409


def test_shared_slot_timeout_cleanup_and_invalid_grid(monkeypatch,tmp_path):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    route, _, _ = setup("classification")
    endpoint = route+"/optimization"
    body = {"candidate":"linear","strategy":"grid","space":{"C":[.1]}}
    assert post(endpoint,body | {"space":{"C":[0]}})[0] == 422
    with automl_service.TRAINING:
        assert post(endpoint,body)[0] == 409
    launch = optimization_worker.execute
    monkeypatch.setattr(optimization_service.optimization_worker,"execute",
                        lambda *args: launch(*args,timeout=.05))
    status, result, _ = post(endpoint,body)
    assert status == 201 and result["status"] == "timeout" and not result["artifact_ready"]
    assert not list(tmp_path.glob(".optimization-*"))


def test_deleted_source_cannot_publish_in_flight(monkeypatch,tmp_path):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    route, folder, source = setup("regression")

    def deleted(*args):
        automl_service.get(source["dataset_id"], source["version_id"], None, source["id"], True)
        return True, {"trials":[],"artifact_ready":False}

    monkeypatch.setattr(optimization_worker,"execute",deleted)
    status, _, _ = post(route+"/optimization",{"candidate":"linear","strategy":"grid","space":{"alpha":[1]}})
    assert status == 404 and not (folder/"automl"/source["id"]).exists()
    assert not list(tmp_path.glob(".optimization-*"))
