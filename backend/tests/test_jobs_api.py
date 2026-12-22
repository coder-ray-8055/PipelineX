from backend.core import config
from backend.tests.test_cleaning_api import fixture_file,post
from backend.tests.test_datasets_api import request
from backend.services import job_service as jobs
from backend.workers.dispatcher import dispatch
from uuid import uuid4
import pytest


def test_job_history_batch_keeps_limit_order_and_ownership(isolated_database):
    from datetime import timedelta
    from backend.database.repository import now
    from backend.tests.conftest import make_actor

    owner, project, headers = make_actor(isolated_database)
    other, other_project, _ = make_actor(isolated_database)
    stamp = now()
    active, removed, foreign = [uuid4().hex for _ in range(3)]
    isolated_database.datasets.insert_many([
        {"_id":key,"owner_id":actor,"project_id":p,"status":status,"created_at":stamp}
        for key, actor, p, status in [(active,owner,project,"active"),(removed,owner,project,"deleted"),
                                     (foreign,other,other_project,"active")]])
    identities=[]
    for index, dataset in enumerate([active, active, foreign, removed, active]):
        key=uuid4().hex
        identities.append(key)
        isolated_database.jobs.insert_one({"_id":key,"owner_id":owner,"project_id":project,"dataset_id":dataset,
            "status":"succeeded","request_id":uuid4().hex,"created_at":stamp+timedelta(seconds=index),
            "kind":"automl","configuration":{"private":"never returned"}})
    for route in ("/api/jobs",f"/api/projects/{project}/jobs"):
        status, result, _ = request("GET",route+"?limit=4",auth_headers=headers)
        assert status==200
        assert [item["id"] for item in result]==[identities[4],identities[1]]
        assert all("configuration" not in item for item in result)


def test_real_queued_model_comparison(tmp_path,monkeypatch):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    root,_,_=fixture_file(data=b"x,z,answer\n"+b"".join(f"{i},{i%7},{i*2+5}\n".encode() for i in range(1,40)))
    dataset=root.rsplit("/",1)[-1]
    version=request("GET",root+"/versions")[1]["active"]
    scope=root+"/versions/"+version
    status,prep,_=post(scope+"/preprocessing",{"target":"answer","task":"regression","confirmed":True,
        "features":[{"column":"x","scaling":"standard"},{"column":"z"}]})
    assert status==201,prep
    status,job,_=post("/api/jobs",{"dataset_id":dataset,"version_id":version,"request_id":uuid4().hex,"approved":True,
        "operation":{"kind":"automl","settings":{"preparation_id":prep["id"],"candidates":["linear"],"folds":3}}})
    assert status==202,job
    item=jobs.claim("test-worker")
    assert item["_id"]==job["id"]
    result=dispatch(item)
    assert result["status"]=="succeeded",result
    model=request("GET",scope+"/automl/"+result["result_reference"]["id"])[1]
    assert model["artifact_ready"] and model["candidates"][0]["mean"]==pytest.approx(1.0337884770791914)
    assert request("GET","/api/jobs/"+job["id"])[1]["status"]=="succeeded"


def test_all_background_adapters_and_workflow_pause(tmp_path,monkeypatch):
    from backend.tests.test_pipeline_api import fixture,begin
    from backend.tests.test_prediction_api import upload_batch
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    path,folder,definition=fixture()
    run_path=begin(path,targets=["model"])
    layout=definition["definition"]
    layout["nodes"][0]["x"]=80
    import json
    assert request("PATCH",path,body=json.dumps(layout|{"revision":definition["revision"]}).encode(),content_type="application/json")[0]==200
    dataset=path.split("/pipelines/")[0].rsplit("/",1)[-1]
    version=definition["definition"]["version_id"]
    scope="/api/datasets/"+dataset+"/versions/"+version
    def execute(operation,expected="succeeded"):
        code,job,_=post("/api/jobs",{"dataset_id":dataset,"version_id":version,"request_id":uuid4().hex,"approved":True,"operation":operation})
        assert code==202,job
        item=jobs.claim("worker")
        done=dispatch(item)
        assert done["status"]==expected,done
        code,report,_=request("GET","/api/jobs/"+job["id"]+"/result")
        assert code==200,report
        return job,report
    job,first=execute({"kind":"workflow","pipeline_id":definition["id"],"run_id":run_path.rsplit("/",1)[-1],"pause_after_stage":True},"awaiting_approval")
    assert first["states"]["source"]["status"]=="completed"
    assert first["pipeline_id"]==definition["id"]
    for _ in range(3):
        assert post("/api/jobs/"+job["id"]+"/retry",{"approved":True})[0]==200
        done=dispatch(jobs.claim("worker"))
    assert done["status"]=="succeeded",done
    run=request("GET",run_path)[1]
    auto=run["states"]["model"]["artifact"]["auto_id"]
    _,optimized=execute({"kind":"optimization","source_id":auto,"settings":{"candidate":"linear","strategy":"grid","space":{"alpha":[0.1]}}})
    assert optimized["artifact_ready"]
    choice={"auto_id":auto,"optimization_id":optimized["id"]}
    code,confirmation,_=post(scope+"/evaluations/confirmations",choice|{"confirmed":True})
    assert code==200,confirmation
    _,evaluation=execute({"kind":"evaluation","settings":confirmation})
    assert evaluation["metrics"]["mae"]>=0 and "predictions" not in evaluation
    _,global_report=execute({"kind":"explanation","settings":choice|{"scope":"global"}})
    assert global_report["selection"]["scope"]=="global"
    record=global_report["selection"]["reference_records"][0]
    _,local_report=execute({"kind":"explanation","settings":choice|{"scope":"local","record":record}})
    assert local_report["selection"]["record"]==record
    endpoint=scope+"/predictions"
    code,preview,_=upload_batch(endpoint,auto,b"x,z\n50,2\n10,1\n",optimized["id"])
    assert code==200,preview
    _,predictions=execute({"kind":"prediction","settings":choice|{"schema_identity":preview["schema_identity"],
        "request_id":uuid4().hex,"preview_id":preview["id"],"preview_identity":preview["preview_identity"],"approved":True}})
    assert predictions["count"]==2 and "rows" not in predictions
    _,exported=execute({"kind":"export","settings":choice|{"request_id":uuid4().hex,"approved":True}})
    assert exported["reload_verified"] and request("GET",scope+"/exports/"+exported["id"]+"/download",raw=True)[0]==200
    # Both options aliases must expose the exact verified baseline and optimized artifacts.
    options=request("GET",scope+"/predictions/options")[1]
    assert request("GET",scope+"/exports/options")[1]==options
    assert {(row["auto_id"],row["optimization_id"]) for row in options}=={(auto,None),(auto,optimized["id"])}
    artifact=folder/"automl"/auto/"optimization"/optimized["id"]/"model.joblib"
    payload=artifact.read_bytes()
    try:
        artifact.write_bytes(payload+b"tamper")
        assert {(row["auto_id"],row["optimization_id"]) for row in request("GET",scope+"/predictions/options")[1]}=={(auto,None)}
    finally:
        artifact.write_bytes(payload)
    from backend.tests import test_datasets_api as helper
    project=helper.PROJECT_ID
    context=request("GET","/api/assistant/context?dataset_id="+dataset+"&version_id="+version)[1]
    assert context["project_id"]==project
    code,conversation,_=post("/api/projects/"+project+"/assistant/conversations",{"dataset_id":dataset,"version_id":version})
    assert code==201,conversation
    convo_path="/api/assistant/conversations/"+conversation["id"]
    assert any(row["id"]==conversation["id"] for row in request("GET","/api/projects/"+project+"/assistant/conversations")[1])
    suggestions=request("GET",convo_path+"/suggestions")[1]
    assert "Which model led the comparison?" in suggestions
    for question,kind,expected_id in (("Which model led the comparison?","automl",auto),
                                      ("Did model improvement help?","optimization",optimized["id"]),
                                      ("How did the independent check perform?","evaluation",evaluation["id"]),
                                      ("What influences the saved predictions?","explanation",local_report["id"])):
        code,answer,_=post(convo_path+"/messages",{"text":question,"request_id":uuid4().hex})
        assert code==200,answer
        assert answer["mode"]=="local"
        assert any(fact["source_kind"]==kind and fact["source_id"]==expected_id for fact in answer["evidence"]),answer


def test_reconcile_published_comparison_without_new_fit(tmp_path,monkeypatch):
    from backend.workers.dispatcher import recover_jobs
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    root,folder,_=fixture_file(data=b"x,z,answer\n"+b"".join(f"{i},{i%7},{i*2+5}\n".encode() for i in range(1,40)))
    dataset=root.rsplit("/",1)[-1];version=request("GET",root+"/versions")[1]["active"]
    _,prep,_=post(root+"/versions/"+version+"/preprocessing",{"target":"answer","task":"regression","confirmed":True,"features":[{"column":"x","scaling":"standard"},{"column":"z"}]})
    _,job,_=post("/api/jobs",{"dataset_id":dataset,"version_id":version,"approved":True,"request_id":uuid4().hex,"operation":{"kind":"automl","settings":{"preparation_id":prep["id"],"candidates":["linear"]}}})
    item=jobs.claim("worker")
    with monkeypatch.context() as patch:
        def outage(*args,**kwargs):raise RuntimeError("Synthetic metadata failure")
        patch.setattr(jobs,"complete",outage)
        with pytest.raises(RuntimeError):dispatch(item)
    assert request("GET","/api/jobs/"+job["id"])[1]["status"]=="publishing"
    before=list((folder/"automl").glob("*/model.joblib"))
    recover_jobs()
    assert request("GET","/api/jobs/"+job["id"])[1]["status"]=="succeeded"
    assert list((folder/"automl").glob("*/model.joblib"))==before and len(before)==1


def test_cancel_during_real_fit_does_not_claim_work_stopped(tmp_path,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from backend.services import automl_service
    from backend.tests.conftest import make_actor
    from backend.database.connection import database
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    root,_,_=fixture_file(data=b"x,z,answer\n"+b"".join(f"{i},{i%7},{i*2+5}\n".encode() for i in range(1,40)))
    dataset=root.rsplit("/",1)[-1];version=request("GET",root+"/versions")[1]["active"]
    _,prep,_=post(root+"/versions/"+version+"/preprocessing",{"target":"answer","task":"regression","confirmed":True,"features":[{"column":"x","scaling":"standard"},{"column":"z"}]})
    _,job,_=post("/api/jobs",{"dataset_id":dataset,"version_id":version,"approved":True,"request_id":uuid4().hex,"operation":{"kind":"automl","settings":{"preparation_id":prep["id"],"candidates":["linear"]}}})
    item=jobs.claim("worker")
    ready,proceed=Event(),Event(); original=automl_service.compare
    def blocked(*args,**kwargs):
        ready.set();assert proceed.wait(8)
        return original(*args,**kwargs)
    monkeypatch.setattr(automl_service,"compare",blocked)
    with ThreadPoolExecutor(1) as pool:
        operation=pool.submit(dispatch,item)
        try:
            assert ready.wait(5)
            assert post("/api/jobs/"+job["id"]+"/cancel",{})[1]["status"]=="cancel_requested"
            assert request("DELETE",root)[0]==409
            _,_,other=make_actor(database())
            for path in ("/api/jobs/"+job["id"],"/api/jobs/"+job["id"]+"/result"):
                assert request("GET",path,auth_headers=other)[0]==404
        finally: proceed.set()
        assert operation.result(8)["status"]=="succeeded"
