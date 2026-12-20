from fastapi import APIRouter, Query, Request
from backend.schemas.jobs import JobRequest, Approve
from backend.services import job_service as jobs
from .datasets import execute

router=APIRouter(prefix="/api",tags=["jobs"])


@router.post("/projects/{project_id}/jobs",status_code=202)
def submit_project(request:Request,project_id:str,body:JobRequest):
    return execute(jobs.submit,request.state.user["id"],body,project_id)


@router.post("/jobs",status_code=202)
def submit(request:Request,body:JobRequest):
    return execute(jobs.submit,request.state.user["id"],body)


@router.get("/projects/{project_id}/jobs")
def list_project(request:Request,project_id:str,limit:int=Query(50,ge=1,le=100)):
    return execute(jobs.list_jobs,request.state.user["id"],project_id,limit)


@router.get("/jobs")
def list_all(request:Request,limit:int=Query(50,ge=1,le=100)):
    return execute(jobs.list_jobs,request.state.user["id"],None,limit)


@router.get("/jobs/{job_id}")
def get(request:Request,job_id:str):
    return execute(jobs.get,request.state.user["id"],job_id)


@router.post("/jobs/{job_id}/cancel")
def cancel(request:Request,job_id:str):
    return execute(jobs.cancel,request.state.user["id"],job_id)


@router.post("/jobs/{job_id}/retry")
def retry(request:Request,job_id:str,body:Approve):
    return execute(jobs.retry,request.state.user["id"],job_id,body.approved)


@router.get("/jobs/{job_id}/result")
def result(request:Request,job_id:str):
    return execute(jobs.result,request.state.user["id"],job_id)
