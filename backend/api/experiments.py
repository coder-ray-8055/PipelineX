from typing import Annotated
from fastapi import APIRouter, Query, Request
from pydantic import Field
from backend.schemas.preprocessing import Input
from backend.services import experiment_service as service
from .datasets import execute

router=APIRouter(prefix="/api/projects/{project_id}/experiments",tags=["experiments"])


class Compare(Input):
    ids: Annotated[list[str],Field(min_length=2,max_length=8)]


@router.get("")
def history(request:Request,project_id:str,offset:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=100)):
    return execute(service.history,request.state.user["id"],project_id,offset,limit)


@router.post("/compare")
def compare(request:Request,project_id:str,body:Compare):
    return execute(service.compare,request.state.user["id"],project_id,body.ids)


@router.get("/operations")
def operations(request:Request,project_id:str,offset:int=Query(0,ge=0),limit:int=Query(50,ge=1,le=100)):
    return execute(service.operation_history,request.state.user["id"],project_id,offset,limit)


@router.get("/{experiment_id}")
def detail(request:Request,project_id:str,experiment_id:str):
    return execute(service.detail,request.state.user["id"],project_id,experiment_id)
