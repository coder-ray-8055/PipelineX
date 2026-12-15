"""Routes for confirmed, predict-only held-out evaluation."""
from fastapi import APIRouter, Query, Response

from backend.schemas.evaluation import Execution, ModelOption, PredictionPage, Selection, Summary
from backend.schemas.feature_engineering import RunId
from backend.services import evaluation_service as service
from .datasets import execute
from .features import Sheet

router = APIRouter(prefix="/api/datasets/{dataset_id}/versions/{version_id}/evaluations",tags=["evaluation"])


def summary(report):
    return {key:value for key,value in report.items() if key!="predictions"}


@router.get("/options",response_model=list[ModelOption])
def options(dataset_id: str, version_id: str, sheet: Sheet = None):
    return execute(service.options,dataset_id,version_id,sheet)


@router.post("/confirmations",response_model=Execution)
def confirm(dataset_id: str, version_id: str, request: Selection, sheet: Sheet = None):
    return execute(service.confirm,dataset_id,version_id,sheet,request)


@router.post("")
def create(dataset_id: str, version_id: str, request: Execution, sheet: Sheet = None):
    return summary(execute(service.create,dataset_id,version_id,sheet,request.confirmation_id))


@router.get("",response_model=list[Summary])
def list_reports(dataset_id: str, version_id: str, sheet: Sheet = None):
    return execute(service.list_reports,dataset_id,version_id,sheet)


@router.get("/{report_id}")
def get(dataset_id: str, version_id: str, report_id: RunId, sheet: Sheet = None):
    return summary(execute(service.get,dataset_id,version_id,sheet,report_id))


@router.get("/{report_id}/predictions",response_model=PredictionPage,response_model_exclude_none=True)
def predictions(dataset_id: str, version_id: str, report_id: RunId, sheet: Sheet = None,
                offset: int = Query(0,ge=0,le=10_000), limit: int = Query(25,ge=1,le=100)):
    values = execute(service.get,dataset_id,version_id,sheet,report_id)["predictions"]
    return {"offset":offset,"total":len(values),"rows":values[offset:offset+limit]}


@router.delete("/{report_id}",status_code=204)
def delete(dataset_id: str, version_id: str, report_id: RunId, sheet: Sheet = None):
    execute(service.get,dataset_id,version_id,sheet,report_id,True)
    return Response(status_code=204)
