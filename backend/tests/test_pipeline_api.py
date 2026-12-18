import json
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from uuid import uuid4

import pytest

from backend.core import config
from backend.pipeline import registry
from backend.services import pipeline_service
from backend.tests.test_cleaning_api import fixture_file, post
from backend.tests.test_datasets_api import request


def node(key, stage, settings=None, **extra):
    return {"id":key,"stage":stage,"config":settings or {},**extra}


def fixture(task="regression"):
    raw = ("x,z,answer\n"+"".join(f"{i},{i%7},{3*i+8 if task=='regression' else ('a' if i<32 else 'b')}\n"
                              for i in range(1,65))).encode()
    dataset,folder,_ = fixture_file(data=raw)
    version = request("GET",dataset+"/versions")[1]["active"]
    definition = {"name":"Test workflow","version_id":version,"nodes":[node("source","source"),
        node("prep","prepare",{"target":"answer","task":task,"confirmed":True,
                               "features":[{"column":"x","scaling":"standard"},{"column":"z"}]}),
        node("compare","compare",{"candidates":["linear"],"folds":3}),node("model","model"),
        node("eda","explore")],"edges":[{"source":a,"target":b} for a,b in
            [("source","prep"),("prep","compare"),("compare","model"),("source","eda")]]}
    status,pipeline,_ = post(dataset+"/pipelines",definition)
    assert status==201,pipeline
    return dataset+"/pipelines/"+pipeline["id"],folder,pipeline


def begin(path, rev=1, targets=None, authorized=True):
    check = {"revision":rev,"targets":targets or []}
    status, preview,_ = post(path+"/validate",check)
    assert status==200 and not any(row["error"] for row in preview["stages"]),preview
    status,run,_ = post(path+"/runs",check|{"preview_identity":preview["identity"],"authorize_fitting":authorized,
                                              "request_id":uuid4().hex})
    assert status==201,run
    return path+"/runs/"+run["id"]


def dispatch(run, stage, attempt=None):
    return post(run+"/steps",{"node":stage,"attempt_id":attempt or uuid4().hex})


@pytest.mark.parametrize("task",["regression","classification"])
def test_real_pipeline_reuse_layout_and_revision(tmp_path,monkeypatch,task):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    path,folder,pipeline = fixture(task)
    run = begin(path)
    for key in ["source","prep","compare","model","eda"]:
        status,body,_ = dispatch(run,key)
        assert status==200 and body["states"][key]["status"]=="completed",body
    assert body["states"]["model"]["artifact"]["checksum"]
    another = begin(path,targets=["compare"])
    for key in ["source","prep","compare"]:
        status,result,_ = dispatch(another,key)
        assert status==200,result
    assert result["states"]["compare"]["disposition"]=="reused"
    assert len(list((folder/"automl").glob("*/model.joblib")))==1
    definition = pipeline["definition"]
    definition["nodes"][1]["x"] = 96
    update=lambda rev: request("PATCH",path,body=json.dumps(definition|{"revision":rev}).encode(),content_type="application/json")
    assert update(1)[0]==200 and update(1)[0]==409
    assert request("GET",run)[1]["states"]["model"]["status"]=="completed"
    definition["nodes"][1]["config"]["seed"] = 73
    assert update(2)[0]==200
    states = request("GET",run)[1]["states"]
    assert states["prep"]["status"]==states["model"]["status"]=="stale"
    assert states["eda"]["status"]=="completed"


def test_concurrent_fit_and_ambiguous_failure(tmp_path,monkeypatch):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    path,folder,_ = fixture()
    denied = begin(path,targets=["compare"],authorized=False)
    assert dispatch(denied,"source")[0]==200 and dispatch(denied,"prep")[0]==200
    assert dispatch(denied,"compare")[0]==409
    run = begin(path,targets=["compare"])
    assert dispatch(run,"source")[0]==200 and dispatch(run,"prep")[0]==200
    real = registry.execute
    entered,release = Event(),Event()
    calls = []

    def interrupted(dataset,definition,node,inputs):
        if node["stage"]=="compare":
            calls.append(node["id"])
            entered.set()
            assert release.wait(5)
            raise OSError("Lost completion receipt")
        return real(dataset,definition,node,inputs)

    monkeypatch.setattr(registry,"execute",interrupted)
    attempt = uuid4().hex
    with ThreadPoolExecutor() as pool:
        first = pool.submit(dispatch,run,"compare",attempt)
        try:
            assert entered.wait(5)
            assert dispatch(run,"compare",attempt)[1]["states"]["compare"]["status"]=="running"
            assert dispatch(run,"compare")[0]==409
        finally:
            release.set()
        assert first.result(timeout=8)[1]["states"]["compare"]["status"]=="blocked"
    assert dispatch(run,"compare")[0]==409 and calls==["compare"]


def test_malformed_artifact_and_modified_preview_are_rejected(tmp_path,monkeypatch):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    path,_,pipeline = fixture()
    check = {"revision":1,"targets":["compare"]}
    preview = post(path+"/validate",check)[1]
    draft = pipeline["definition"]
    draft["nodes"][1]["artifact_id"]="../artifact"
    assert request("PATCH",path,body=json.dumps(draft|{"revision":1}).encode(),content_type="application/json")[0]==422
    del draft["nodes"][1]["artifact_id"]
    draft["nodes"][2]["config"]["folds"]=4
    assert request("PATCH",path,body=json.dumps(draft|{"revision":1}).encode(),content_type="application/json")[0]==200
    assert post(path+"/runs",{"revision":2,"targets":["compare"],"preview_identity":preview["identity"],
                               "authorize_fitting":True,"request_id":uuid4().hex})[0]==409


def test_storage_limits_keep_existing_execution_receipts(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STORAGE", tmp_path)
    monkeypatch.setattr(pipeline_service, "MAX_WORKFLOWS", 1)
    monkeypatch.setattr(pipeline_service, "MAX_RUNS", 1)
    path, folder, pipeline = fixture()
    base = path.rsplit("/", 1)[0]
    status, blocked, _ = post(base, pipeline["definition"])
    assert status == 409 and "Remove an older workflow" in blocked["detail"]
    run = begin(path, targets=["source"])
    assert dispatch(run, "source")[1]["states"]["source"]["status"] == "completed"
    check = {"revision":1,"targets":["source"]}
    preview = post(path+"/validate", check)[1]
    status, blocked, _ = post(path+"/runs", check | {"preview_identity":preview["identity"],"request_id":uuid4().hex})
    assert status == 409 and "Reopen an existing run to continue" in blocked["detail"]
    assert request("GET", path+"/runs")[1][0]["id"] == run.rsplit("/", 1)[1]
    assert request("DELETE", path)[0] == 204
    assert len(list((folder/"pipelines").glob("*/runs/*.json"))) == 1


def test_optimized_model_global_explanation_and_evaluation_boundary(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "STORAGE", tmp_path)
    path, _, pipeline = fixture()
    definition = pipeline["definition"]
    definition["nodes"].extend([
        node("search", "optimize", {"candidate":"linear", "strategy":"grid", "space":{"alpha":[.01, 1]}}),
        node("why", "explain", {"scope":"global"}),
        node("report", "evaluate"),
    ])
    definition["edges"].remove({"source":"compare", "target":"model"})
    definition["edges"].extend({"source":a, "target":b} for a,b in [
        ("compare","search"), ("search","model"), ("model","why"), ("model","report"),
    ])
    update = request("PATCH", path, body=json.dumps(definition|{"revision":1}).encode(),
                     content_type="application/json")
    assert update[0] == 200, update[1]
    run = begin(path, rev=2, targets=["why", "report"])
    for key in ["source", "prep", "compare", "search", "model", "why"]:
        status, body, _ = dispatch(run, key)
        assert status == 200 and body["states"][key]["status"] == "completed", body
    states = body["states"]
    assert states["model"]["artifact"]["optimization_id"] == states["search"]["artifact"]["id"]
    assert states["why"]["artifact"]["kind"] == "explain"
    status, body, _ = dispatch(run, "report")
    assert status == 409, body
    model = states["model"]["artifact"]
    dataset = path.split("/pipelines/")[0]
    scope = dataset+"/versions/"+model["version_id"]+"/evaluations"
    query = "?auto_id="+model["auto_id"]
    options = dataset+"/pipelines/compatible-evaluations/"+model["version_id"]+query
    confirmation = post(scope+"/confirmations", {"auto_id":model["auto_id"],
        "optimization_id":model["optimization_id"],"confirmed":True})[1]
    report = post(scope,confirmation)[1]
    assert request("GET",options)[1] == []
    assert [item["id"] for item in request("GET",options+"&optimization_id="+model["optimization_id"])[1]] == [report["id"]]
