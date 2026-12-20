from backend.services import job_service as jobs
from backend.workers.dispatcher import recover_jobs, ownership
from backend.tests.test_jobs import fixture
from backend.engines.data_intelligence.loader import DatasetError
import pytest


def test_interrupted_is_not_retried(isolated_database,tmp_path,monkeypatch):
    owner,project,body=fixture(isolated_database,tmp_path,monkeypatch)
    job=jobs.submit(owner,body,project,{})
    jobs.claim("previous-runtime")
    recover_jobs()
    assert jobs.get(owner,job["id"])["status"]=="interrupted"
    with pytest.raises(DatasetError): jobs.retry(owner,job["id"],True)
    assert jobs.claim("new-runtime") is None


def test_runtime_exclusion(isolated_database,tmp_path,monkeypatch):
    fixture(isolated_database,tmp_path,monkeypatch)
    with ownership():
        with pytest.raises(DatasetError):
            with ownership(): pass


def test_cancel_reaps_spawned_child_before_return():
    from time import sleep,monotonic
    from backend.services.optimization_worker import isolated
    from backend.workers import progress
    token=progress.cancel_check.set(lambda:True)
    started=monotonic()
    try:
        with pytest.raises(progress.JobCancelled): isolated(sleep,(10,),15)
    finally:
        progress.cancel_check.reset(token)
    assert monotonic()-started<8
