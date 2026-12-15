import json
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from threading import Event

import pytest

from backend.core import config
from backend.services import evaluation_service as evaluation
from backend.tests.test_datasets_api import request
from backend.tests.test_cleaning_api import approval, post, prepare
from backend.tests.test_optimization_api import setup


@pytest.fixture
def storage(monkeypatch,tmp_path):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    return tmp_path


def scoped_setup(task):
    route,folder,run = setup(task)
    return route, route.split("/automl/")[0]+"/evaluations",folder,run


def confirm(endpoint,run,**options):
    return post(endpoint+"/confirmations",{"auto_id":run["id"],"confirmed":True,**options})


def test_baseline_idempotence_scope_artifact_and_exposure(storage,monkeypatch):
    route, endpoint, folder, baseline = scoped_setup("classification")
    assert baseline["evaluation_ready"]
    options = request("GET",endpoint+"/options")[1][0]
    positive = options["classes"][0]["id"]
    other = options["classes"][1]["id"]
    assert confirm(endpoint,baseline)[0]==422
    assert post(endpoint,{"confirmation_id":"0"*32})[0]==409
    status, chosen, _ = confirm(endpoint,baseline,positive=positive)
    assert status==200,chosen
    assert confirm(endpoint,baseline,positive=other)[0]==200
    artifact = folder/"automl"/baseline["id"]/"model.joblib"
    digest = sha256(artifact.read_bytes()).hexdigest()
    status, report, _ = post(endpoint,chosen)
    assert status==200,report
    assert not report["exploratory"] and report["metrics"]["accuracy"] > .8
    assert "predictions" not in report and sha256(artifact.read_bytes()).hexdigest()==digest
    assert post(endpoint,{"confirmation_id":confirm(endpoint,baseline,positive=positive)[1]["confirmation_id"]})[1]==report
    _, page, _ = request("GET",endpoint+"/"+report["id"]+"/predictions?limit=3&offset=1")
    partition = json.loads((folder/"preprocessing"/baseline["preparation_id"]/"partition.json").read_text())
    assert page["total"]==len(partition["test_indices"])
    assert [row["record"] for row in page["rows"]]==[index+1 for index in partition["test_indices"][1:4]]
    assert request("DELETE",route)[0]==409
    assert request("DELETE",endpoint+"/"+report["id"])[0]==204
    assert post(endpoint,chosen)[0]==410
    assert confirm(endpoint,baseline,positive=other)[0]==409
    status, reused, _ = confirm(endpoint,baseline,positive=other,acknowledge_reuse=True)
    assert status==200
    assert post(endpoint,reused)[1]["exploratory"]


def test_optimized_artifact_and_checksum_before_load(storage,monkeypatch):
    route, endpoint, folder, baseline = scoped_setup("regression")
    status, run, _ = post(route+"/optimization",{"candidate":"linear","strategy":"grid","space":{"alpha":[.1]}})
    assert status==201 and run["evaluation_ready"],run
    chosen = confirm(endpoint,baseline,optimization_id=run["id"])[1]
    status, report, _ = post(endpoint,chosen)
    assert status==200 and report["metrics"]["mae"]<1,report
    assert report["gap"]==pytest.approx(report["metrics"]["mae"]-run["optimized_score"])
    assert request("DELETE",route+"/optimization/"+run["id"])[0]==409
    chosen = confirm(endpoint,baseline,acknowledge_reuse=True)[1]
    artifact = folder/"automl"/baseline["id"]/"model.joblib"
    artifact.write_bytes(b"untrusted bytes")
    monkeypatch.setattr(evaluation.joblib,"load",lambda *args: pytest.fail("Untrusted artifact was deserialized"))
    status,error,_ = post(endpoint,chosen)
    assert status==409 and "checksum" in error["detail"]


def test_preparation_tamper_and_legacy_behavior(storage):
    route, endpoint, folder, baseline = scoped_setup("regression")
    partition = folder/"preprocessing"/baseline["preparation_id"]/"partition.json"
    original = partition.read_text()
    contents = json.loads(original)
    contents["test_indices"][-1],contents["test_indices"][-2] = contents["test_indices"][-2],contents["test_indices"][-1]
    partition.write_text(json.dumps(contents))
    assert confirm(endpoint,baseline)[0]==409
    partition.write_text(original)
    (folder/"automl"/baseline["id"]/"evaluation.json").unlink()
    status,result,_ = confirm(endpoint,baseline)
    assert status==409 and "fresh preparation" in result["detail"]
    assert request("GET",route)[0]==200


def test_overlap_across_versions_and_pending_revalidation(storage):
    route, endpoint, _, baseline = scoped_setup("regression")
    chosen = confirm(endpoint,baseline)[1]
    dataset_route = route.split("/versions/")[0]
    plan, preview = prepare(dataset_route,[{"method":"rename","columns":["z"],"name":"renamed"}])
    status, cleaned, _ = post(dataset_route+"/cleaning/apply",approval(plan,preview))
    assert status==201,cleaned
    scope = dataset_route+"/versions/"+cleaned["id"]
    status, prep, _ = post(scope+"/preprocessing",{"target":"answer","task":"regression","confirmed":True,
        "mode":"clean","features":[{"column":"x","scaling":"standard"},{"column":"renamed"}]})
    assert status==201,prep
    status, model, _ = post(scope+"/automl",{"preparation_id":prep["id"],"candidates":["linear"]})
    assert status==201,model
    pending = confirm(scope+"/evaluations",model)[1]
    assert post(endpoint,chosen)[0]==200
    assert post(scope+"/evaluations",pending)[0]==409
    updated = confirm(scope+"/evaluations",model,acknowledge_reuse=True)[1]
    assert post(scope+"/evaluations",updated)[1]["exploratory"]


@pytest.mark.parametrize("delete_source",[False,True])
def test_concurrent_evaluation_and_source_deletion(storage,monkeypatch,delete_source):
    route, endpoint, _, baseline = scoped_setup("regression")
    chosen = confirm(endpoint,baseline)[1]
    entered,release = Event(),Event()
    real = evaluation.engine.evaluate

    def paused(*args):
        entered.set()
        assert release.wait(5)
        return real(*args)

    monkeypatch.setattr(evaluation.engine,"evaluate",paused)
    with ThreadPoolExecutor() as pool:
        first = pool.submit(post,endpoint,chosen)
        try:
            assert entered.wait(5)
            assert post(endpoint,chosen)[0]==409
            assert request("GET",endpoint)[1]==[]
            if delete_source:
                assert request("DELETE",route)[0]==204
        finally:
            release.set()
        status,report,_ = first.result(timeout=8)
    if delete_source:
        assert status==404 and request("GET",endpoint)[1]==[]
    else:
        assert status==200 and post(endpoint,chosen)[1]==report
    assert not evaluation.ACTIVE.locked() and not evaluation.baseline.TRAINING.locked()


@pytest.mark.parametrize("partition_side",["train_indices","test_indices"])
def test_changed_values_fail_original_fingerprints(storage,monkeypatch,partition_side):
    _,endpoint,folder,run = scoped_setup("regression")
    original = evaluation.preprocessing_service.source
    ids = json.loads((folder/"preprocessing"/run["preparation_id"]/"partition.json").read_text())[partition_side]

    def changed(*args):
        context,frame,audit = original(*args)
        frame.loc[ids[0],"x"] = 1000
        return context,frame,audit

    monkeypatch.setattr(evaluation.preprocessing_service,"source",changed)
    assert confirm(endpoint,run)[0]==409


def test_failure_releases_slot_and_does_not_publish(storage,monkeypatch):
    _,endpoint,_,run = scoped_setup("regression")
    chosen = confirm(endpoint,run)[1]
    real = evaluation.engine.evaluate

    def invalid(*args):
        raise ValueError("Invalid model fixture")

    monkeypatch.setattr(evaluation.engine,"evaluate",invalid)
    assert post(endpoint,chosen)[0]==409
    assert request("GET",endpoint)[1]==[]
    monkeypatch.setattr(evaluation.engine,"evaluate",real)
    status,report,_ = post(endpoint,chosen)
    assert status==200 and not report["exploratory"]
