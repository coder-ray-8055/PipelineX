import json
from uuid import uuid4
from zipfile import ZipFile
from io import BytesIO

import pytest

from backend.core import config
from backend.tests.test_cleaning_api import post
from backend.tests.test_datasets_api import request
from backend.tests.test_pipeline_api import fixture, begin, dispatch


@pytest.mark.parametrize("task", ["regression", "classification"])
def test_predict_and_export(tmp_path, monkeypatch, task):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    workflow,folder,definition=fixture(task)
    run=begin(workflow,targets=["model"])
    for stage in ("source","prep","compare","model"):
        status,result,_=dispatch(run,stage)
        assert status==200 and result["states"][stage]["status"]=="completed",result
    model=result["states"]["model"]["artifact"]
    dataset=workflow.split("/pipelines/")[0]
    scope=dataset+"/versions/"+model["version_id"]
    endpoint=scope+"/predictions"
    query="?auto_id="+model["auto_id"]
    status,schema,_=request("GET",endpoint+"/schema"+query)
    assert status==200,schema
    assert [field["name"] for field in schema["fields"]]==["x","z"]
    body={"auto_id":model["auto_id"],"schema_identity":schema["identity"],"request_id":uuid4().hex,
          "inputs":{"x":50,"z":2}}
    assert post(endpoint+"/single",body|{"inputs":{"x":float("nan"),"z":2}})[0]==422
    from backend.services import prediction_service
    from backend.engines.data_intelligence.loader import DatasetError
    if task=="regression":
        def interrupted(*args,**kwargs):
            raise DatasetError("Prediction timed out.",408)
        with monkeypatch.context() as patch:
            patch.setattr(prediction_service,"execute_worker",interrupted)
            assert post(endpoint+"/single",body)[0]==408
            assert not (folder/"predictions"/(body["request_id"]+".json")).exists()
        assert post(endpoint+"/single",body|{"inputs":{"x":4,"z":2}})[0]==409
    status,result,_=post(endpoint+"/single",body)
    assert status==200,result
    assert result["count"]==1
    if task=="regression":
        assert result["rows"][0]["prediction"]==pytest.approx(158,rel=.08)
    else:
        assert result["rows"][0]["prediction"]=="b"
        assert sum(result["rows"][0]["probabilities"])==pytest.approx(1)
    assert post(endpoint+"/single",body)[1]==result
    assert post(endpoint+"/single",body|{"inputs":{"x":5,"z":2}})[0]==409
    with monkeypatch.context() as patch:
        patch.setattr(prediction_service,"MAX_RUNS",1)
        assert post(endpoint+"/single",body|{"request_id":uuid4().hex})[0]==409
    assert not (folder/"evaluations").exists()
    original=(folder/"automl"/model["auto_id"]/"model.joblib").read_bytes()
    status,export,_=post(scope+"/exports",{"auto_id":model["auto_id"],"request_id":uuid4().hex,"approved":True})
    assert status==201 and export["reload_verified"],export
    archive=folder/"exports"/(export["id"]+".zip")
    with ZipFile(archive) as package:
        assert package.read("model.joblib")==original
        assert "input-schema.json" in package.namelist()
    assert (folder/"automl"/model["auto_id"]/"model.joblib").read_bytes()==original
    assert request("DELETE",endpoint+"/"+result["id"])[0]==204
    assert post(endpoint+"/single",body)[0]==409
    artifact=folder/"automl"/model["auto_id"]/"model.joblib"
    artifact.write_bytes(original+b"tamper")
    assert request("GET",endpoint+"/schema"+query)[0]==409
    artifact.write_bytes(original)

def upload_batch(endpoint,auto_id,payload,opt_id=None,types=None):
    parts=[b'--data\r\nContent-Disposition: form-data; name="file"; filename="new.csv"\r\nContent-Type: text/csv\r\n\r\n'+payload+b'\r\n']
    fields={"auto_id":auto_id,"types":json.dumps(types or {})}
    if opt_id:
        fields["optimization_id"]=opt_id
    for key,value in fields.items():
        parts.append(f'--data\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode())
    return request("POST",endpoint+"/batch/preview",body=b"".join(parts)+b"--data--\r\n",
                   content_type="multipart/form-data; boundary=data")


@pytest.mark.parametrize("task,parameter",[("regression","alpha"),("classification","C")])
def test_optimized_batch_and_workflow(tmp_path,monkeypatch,task,parameter):
    from backend.tests.test_optimization_api import setup
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    route,folder,baseline=setup(task)
    status,optimized,_=post(route+"/optimization",{"candidate":"linear","strategy":"grid","space":{parameter:[.01,1]}})
    assert status==201,optimized
    scope=route.split("/automl/")[0]
    endpoint=scope+"/predictions"
    model={"auto_id":baseline["id"],"optimization_id":optimized["id"]}
    query="?auto_id="+model["auto_id"]+"&optimization_id="+model["optimization_id"]
    schema=request("GET",endpoint+"/schema"+query)[1]
    assert request("GET",endpoint+"/template"+query,raw=True)[1].decode("utf-8-sig").strip()=="x,z"
    assert upload_batch(endpoint,model["auto_id"],b"x,x\n1,2\n",model["optimization_id"])[0]==422
    status,preview,_=upload_batch(endpoint,model["auto_id"],b"z,x\n2,50\n1,10\n",model["optimization_id"])
    assert status==200,preview
    body=model|{"schema_identity":schema["identity"],"preview_id":preview["id"],"preview_identity":preview["preview_identity"],
                 "request_id":uuid4().hex,"approved":True}
    assert post(endpoint+"/batch",body|{"preview_identity":"0"*64})[0]==409
    assert post(endpoint+"/batch",body|{"approved":False})[0]==409
    status,result,_=post(endpoint+"/batch",body)
    assert status==200 and result["count"]==2,result
    rows=request("GET",endpoint+"/"+result["id"]+"/preview")[1]["rows"]
    if task=="regression":
        assert [row["prediction"] for row in rows]==pytest.approx([158,38],rel=.06)
    else:
        assert [row["prediction"] for row in rows]==["b","a"]
    assert request("GET",endpoint+"/"+result["id"]+"/download",raw=True)[0]==200
    status,package,_=post(scope+"/exports",model|{"request_id":uuid4().hex,"approved":True})
    assert status==201 and package["reload_verified"],package
    assert request("GET",scope+"/exports/"+package["id"]+"/download",raw=True)[0]==200
    assert not (folder/"evaluations").exists()
    assert request("DELETE",route+"/optimization/"+optimized["id"])[0]==409


def test_workflow_output_generation_and_reuse(tmp_path,monkeypatch):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    path,folder,pipeline=fixture()
    run=begin(path,targets=["model"])
    for stage in ("source","prep","compare","model"):
        status,body,_=dispatch(run,stage)
        assert status==200 and body["states"][stage]["status"]=="completed",body
    model=body["states"]["model"]["artifact"]
    scope=path.split("/pipelines/")[0]+"/versions/"+model["version_id"]
    status,preview,_=upload_batch(scope+"/predictions",model["auto_id"],b"x,z\n50,2\n")
    assert status==200,preview
    definition=pipeline["definition"]
    definition["nodes"] += [{"id":"predict","stage":"predict","config":{
        "preview_id":preview["id"],"preview_identity":preview["preview_identity"],
        "schema_identity":preview["schema_identity"],"request_id":uuid4().hex,"approved":True}},
        {"id":"export","stage":"export","config":{"request_id":uuid4().hex,"approved":True}}]
    definition["edges"] += [{"source":"model","target":key} for key in ("predict","export")]
    definition["nodes"][-2]["config"]["rows"]=[{"x":50}]
    assert request("PATCH",path,body=json.dumps(definition|{"revision":1}).encode(),content_type="application/json")[0]==422
    del definition["nodes"][-2]["config"]["rows"]
    assert request("PATCH",path,body=json.dumps(definition|{"revision":1}).encode(),content_type="application/json")[0]==200
    next_run=begin(path,rev=2,targets=["predict","export"],authorized=False)
    for key in ("source","prep","compare","model","predict","export"):
        status,result,_=dispatch(next_run,key)
        assert status==200 and result["states"][key]["status"]=="completed",result
    assert result["states"]["compare"]["disposition"]=="reused"
    assert result["states"]["predict"]["disposition"]=="generated"
    assert result["states"]["export"]["disposition"]=="generated"
    assert len(list((folder/"automl").glob("*/model.joblib")))==1
