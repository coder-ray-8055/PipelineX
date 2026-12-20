from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
import pytest
from backend.core import config
from backend.schemas.jobs import JobRequest
from backend.services import project_service as projects, job_service as jobs
from backend.tests.conftest import make_actor
from backend.engines.data_intelligence.loader import DatasetError
from backend.services import version_service


def fixture(db,tmp_path,monkeypatch):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    owner,project,_=make_actor(db)
    data=projects.upload(owner,project,"synthetic.csv",b"x,y\n1,2\n3,4\n",None)
    _,_,sheet,version,*_=version_service.scope(data["id"],None)
    body=JobRequest.model_validate({"dataset_id":data["id"],"version_id":version,"sheet":sheet,"request_id":uuid4().hex,
        "approved":True,"operation":{"kind":"automl","settings":{"preparation_id":"1"*32,"candidates":["dummy"]}}})
    return owner,project,body


def test_atomic_reservation_and_cancel(isolated_database,tmp_path,monkeypatch):
    owner,project,body=fixture(isolated_database,tmp_path,monkeypatch)
    with ThreadPoolExecutor(2) as pool:
        items=list(pool.map(lambda _:jobs.submit(owner,body,project,{}),range(2)))
    assert items[0]["id"]==items[1]["id"]
    key=items[0]["id"]
    assert isolated_database.operations.count_documents({"job_id":key})==1
    with pytest.raises(DatasetError): projects.delete_dataset(owner,body.dataset_id)
    other,_,_=make_actor(isolated_database)
    with pytest.raises(DatasetError): jobs.get(other,key)
    assert jobs.cancel(owner,key)["status"]=="cancelled"
    projects.delete_dataset(owner,body.dataset_id)
    assert isolated_database.jobs.count_documents({"_id":key})==0


def test_claim_is_atomic_and_cancellation_waits(isolated_database,tmp_path,monkeypatch):
    owner,project,body=fixture(isolated_database,tmp_path,monkeypatch)
    item=jobs.submit(owner,body,project,{})
    with ThreadPoolExecutor(2) as pool:
        claims=list(pool.map(jobs.claim,["first","second"]))
    claim=next(value for value in claims if value)
    assert sum(value is not None for value in claims)==1
    assert claim["_id"]==item["id"]
    assert jobs.cancel(owner,item["id"])["status"]=="cancel_requested"
    assert jobs.complete(claim,"cancelled")["status"]=="cancelled"
    with pytest.raises(DatasetError): jobs.transition(claim,["running"],status="succeeded")


def test_duplicate_alias_survives_completion(isolated_database,tmp_path,monkeypatch):
    owner,project,body=fixture(isolated_database,tmp_path,monkeypatch)
    a=jobs.submit(owner,body,project,{})
    alias=body.model_copy(update={"request_id":uuid4().hex})
    b=jobs.submit(owner,alias,project,{})
    assert a["id"]==b["id"]
    jobs.cancel(owner,a["id"])
    assert jobs.submit(owner,alias,project,{})["id"]==a["id"]


def test_global_claim_limit_with_multiple_waiting_accounts(isolated_database,tmp_path,monkeypatch):
    owner,project,body=fixture(isolated_database,tmp_path,monkeypatch)
    other,other_project,second=fixture(isolated_database,tmp_path,monkeypatch)
    a=jobs.submit(owner,body,project,{})
    b=jobs.submit(other,second,other_project,{})
    claim=jobs.claim("first")
    assert claim["_id"] in (a["id"],b["id"])
    assert jobs.claim("second") is None
    jobs.complete(claim,"cancelled")
    remaining=jobs.claim("second")
    assert remaining["_id"]!=claim["_id"]
    jobs.complete(remaining,"cancelled")


def test_retry_rejects_equivalent_active_job(isolated_database,tmp_path,monkeypatch):
    owner,project,body=fixture(isolated_database,tmp_path,monkeypatch)
    first=jobs.submit(owner,body,project,{})
    claim=jobs.claim("first")
    jobs.complete(claim,"failed",retryable=True)
    second=jobs.submit(owner,body.model_copy(update={"request_id":uuid4().hex}),project,{})
    with pytest.raises(DatasetError,match="equivalent job"):
        jobs.retry(owner,first["id"],True)
    assert jobs.get(owner,first["id"])["status"]=="failed"
    assert jobs.get(owner,second["id"])["status"]=="queued"
    jobs.cancel(owner,second["id"])
    assert jobs.retry(owner,first["id"],True)["status"]=="queued"
    jobs.cancel(owner,first["id"])


def test_cancelling_paused_job_clears_obsolete_approval_message(isolated_database,tmp_path,monkeypatch):
    owner,project,body=fixture(isolated_database,tmp_path,monkeypatch)
    item=jobs.submit(owner,body,project,{})
    claim=jobs.claim("worker")
    jobs.complete(claim,"awaiting_approval",error="Review remaining stages.")
    cancelled=jobs.cancel(owner,item["id"])
    assert cancelled["status"]=="cancelled" and cancelled["error"] is None
    assert isolated_database.operations.find_one({"job_id":item["id"]})["status"]=="failed"
