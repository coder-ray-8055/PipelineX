from fastapi import APIRouter, Request
from backend.schemas.project import ProjectBody, DeleteProject
from backend.services import project_service as service
from .datasets import execute

router=APIRouter(prefix="/api/projects",tags=["projects"])


@router.get("")
def list_projects(request:Request):
    return execute(service.list_projects,request.state.user["id"])


@router.post("",status_code=201)
def create(request:Request,body:ProjectBody):
    return execute(service.create,request.state.user["id"],body)


@router.get("/{project_id}")
def get(request:Request,project_id:str):
    return execute(service.get,request.state.user["id"],project_id)


@router.patch("/{project_id}")
def update(request:Request,project_id:str,body:ProjectBody):
    return execute(service.update,request.state.user["id"],project_id,body)


@router.get("/{project_id}/datasets")
def datasets(request:Request,project_id:str):
    return execute(service.list_datasets,request.state.user["id"],project_id)


@router.delete("/{project_id}",status_code=204)
def delete(request:Request,project_id:str,body:DeleteProject):
    execute(service.delete_project,request.state.user["id"],project_id,body.confirmed)
