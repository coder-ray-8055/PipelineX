from hashlib import sha256
import json

import pytest

from backend.core import config
from backend.services import explanation_service, optimization_worker
from backend.tests.test_cleaning_api import post
from backend.tests.test_datasets_api import request
from backend.tests.test_optimization_api import setup


@pytest.mark.parametrize("task",["classification","regression"])
def test_training_only_explanations_and_report_lifecycle(task,tmp_path,monkeypatch):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    route,folder,base = setup(task)
    endpoint = route.split("/automl/")[0]+"/explanations"
    assert request("GET",endpoint+"/options")[1]["models"]
    options = request("GET",endpoint+"/options?auto_id="+base["id"])[1]
    rows = options["records"]
    choice = options["model"]["classes"][0]["id"] if task=="classification" else None
    optimization = None
    if task=="regression":
        status,run,_ = post(route+"/optimization",{"candidate":"linear","strategy":"grid","space":{"alpha":[.1]}})
        assert status==201 and run["evaluation_ready"],run
        optimization = run["id"]
    body = {"auto_id":base["id"],"optimization_id":optimization,"scope":"global","selected_class":choice}
    artifact = folder/"automl"/base["id"]
    if optimization:
        artifact = artifact/"optimization"/optimization
    artifact = artifact/"model.joblib"
    digest = sha256(artifact.read_bytes()).hexdigest()
    status,report,_ = post(endpoint,body)
    assert status==201,report
    assert report["method"]=="linear_shap" and report["max_additivity_error"]<1e-6
    assert set(report["selection"]["reference_records"])==set(base["training_records"])
    assert report["grouped"] and not report["model_output"]
    assert post(endpoint,body)[1]==report
    real = explanation_service.automl_service.preparation.source
    indices = json.loads((folder/"preprocessing"/base["preparation_id"]/"partition.json").read_text())["test_indices"]

    def mutate_heldout(*args):
        context,frame,audit = real(*args)
        frame.loc[indices,"x"] = 9999
        return context,frame,audit

    monkeypatch.setattr(explanation_service.automl_service.preparation,"source",mutate_heldout)
    assert post(endpoint,body)[1]==report
    assert request("GET",endpoint+"/"+report["id"])[1]==report
    held = json.loads((folder/"preprocessing"/base["preparation_id"]/"partition.json").read_text())["test_indices"]
    assert post(endpoint,body|{"scope":"local","record":held[0]+1})[0]==422
    status,local,_ = post(endpoint,body|{"scope":"local","record":rows[0]})
    assert status==201,local
    assert local["reference_output"]+sum(row["value"] for row in local["grouped"])==pytest.approx(local["model_output"])
    assert sha256(artifact.read_bytes()).hexdigest()==digest
    source = route+"/optimization/"+optimization if optimization else route
    assert request("DELETE",source)[0]==409
    for report_id in (report["id"],local["id"]):
        assert request("DELETE",endpoint+"/"+report_id)[0]==204
    assert request("DELETE",source)[0]==204
    assert not list(tmp_path.glob(".shap-*"))


def test_timeout_shared_slot_checksum_and_legacy(tmp_path,monkeypatch):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    route,folder,base = setup("regression")
    endpoint = route.split("/automl/")[0]+"/explanations"
    body = {"auto_id":base["id"],"scope":"global"}
    with explanation_service.automl_service.TRAINING:
        assert post(endpoint,body)[0]==409
    real = optimization_worker.isolated
    monkeypatch.setattr(optimization_worker,"isolated",lambda target,args,timeout:real(target,args,.05))
    assert post(endpoint,body)[0]==408
    assert not list(tmp_path.glob(".shap-*")) and request("GET",endpoint)[1]==[]
    model = folder/"automl"/base["id"]
    (model/"model.joblib").write_bytes(b"changed")
    assert post(endpoint,body)[0]==409
    (model/"evaluation.json").unlink()
    assert post(endpoint,body)[0]==409 and request("GET",route)[0]==200


def test_training_fingerprint_and_dependency_cache_invalidation(tmp_path,monkeypatch):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    route,folder,base = setup("regression")
    endpoint = route.split("/automl/")[0]+"/explanations"
    body = {"auto_id":base["id"],"scope":"global"}
    status,report,_ = post(endpoint,body)
    assert status==201,report
    original = explanation_service.dependencies
    with monkeypatch.context() as change:
        change.setattr(explanation_service,"dependencies",lambda:original()|{"shap":"different"})
        assert request("GET",endpoint+"/"+report["id"])[0]==409
    ids = json.loads((folder/"preprocessing"/base["preparation_id"]/"partition.json").read_text())["train_indices"]
    load = explanation_service.automl_service.preparation.source

    def altered(*args):
        context,frame,audit = load(*args)
        frame.loc[ids[0],"x"] = 9999
        return context,frame,audit

    monkeypatch.setattr(explanation_service.automl_service.preparation,"source",altered)
    assert post(endpoint,body)[0]==409


def test_source_deleted_during_worker_cannot_publish(tmp_path,monkeypatch):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    route,folder,base = setup("regression")
    endpoint = route.split("/automl/")[0]+"/explanations"

    def deleted(target,args,timeout):
        assert request("DELETE",route)[0]==204
        explanation_service.datasets.write_json(args[0]/"result.json",{"result":{}})
        return False,0

    monkeypatch.setattr(optimization_worker,"isolated",deleted)
    assert post(endpoint,{"auto_id":base["id"],"scope":"global"})[0]==404
    assert not (folder/"explanations").exists() and not list(tmp_path.glob(".shap-*"))
