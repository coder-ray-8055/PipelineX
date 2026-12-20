from fastapi import APIRouter,Request
from backend.schemas.assistant import ConversationRequest,Question
from backend.services import assistant_service as assistant, assistant_providers
from .datasets import execute

router=APIRouter(prefix="/api",tags=["assistant"])


@router.post("/projects/{project_id}/assistant/conversations",status_code=201)
def create(request:Request,project_id:str,body:ConversationRequest): return execute(assistant.create,request.state.user["id"],project_id,body)


@router.get("/projects/{project_id}/assistant/conversations")
def listing(request:Request,project_id:str): return execute(assistant.listing,request.state.user["id"],project_id)


@router.get("/assistant/conversations/{key}")
def get(request:Request,key:str): return execute(assistant.get,request.state.user["id"],key)


@router.get("/assistant/conversations/{key}/suggestions")
def suggestions(request:Request,key:str): return execute(assistant.suggestions,request.state.user["id"],key)


@router.post("/assistant/conversations/{key}/messages")
def ask(request:Request,key:str,body:Question): return execute(assistant.ask,request.state.user["id"],key,body)


@router.delete("/assistant/conversations/{key}",status_code=204)
def remove(request:Request,key:str): return execute(assistant.remove,request.state.user["id"],key)


@router.get("/assistant/status")
def status(): return assistant_providers.status()


@router.get("/assistant/context")
def context(request:Request,dataset_id:str,version_id:str|None=None,sheet:str|None=None):
    owner=request.state.user["id"]
    source=execute(assistant.projects.authorize_dataset,owner,dataset_id)
    return {"project_id":source["project_id"],"context":execute(assistant.ctx.context,owner,source["project_id"],dataset_id,None if version_id=="original" else version_id,sheet)}
