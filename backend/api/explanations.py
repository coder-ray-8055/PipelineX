"""Version-scoped training-only explanation endpoints."""
from fastapi import APIRouter, Query, Response

from backend.schemas.explainability import ExplanationReport, ExplainRequest
from backend.schemas.feature_engineering import RunId
from backend.services import explanation_service as service
from .datasets import execute
from .features import Sheet

router = APIRouter(prefix="/api/datasets/{dataset_id}/versions/{version_id}/explanations",tags=["explanations"])


@router.get("/options")
def options(dataset_id: str, version_id: str, sheet: Sheet = None, auto_id: RunId | None = None,
            optimization_id: RunId | None = None, offset: int = Query(0,ge=0,le=10_000),
            limit: int = Query(25,ge=1,le=100)):
    return execute(service.options,dataset_id,version_id,sheet,auto_id,optimization_id,offset,limit)


@router.post("",status_code=201,response_model=ExplanationReport)
def create(dataset_id: str, version_id: str, request: ExplainRequest, sheet: Sheet = None):
    return execute(service.create,dataset_id,version_id,sheet,request)


@router.get("")
def list_reports(dataset_id: str, version_id: str, sheet: Sheet = None):
    return execute(service.list_reports,dataset_id,version_id,sheet)


@router.get("/{report_id}",response_model=ExplanationReport)
def get(dataset_id: str, version_id: str, report_id: RunId, sheet: Sheet = None):
    return execute(service.get,dataset_id,version_id,sheet,report_id)


@router.delete("/{report_id}",status_code=204)
def delete(dataset_id: str, version_id: str, report_id: RunId, sheet: Sheet = None):
    execute(service.get,dataset_id,version_id,sheet,report_id,True)
    return Response(status_code=204)
