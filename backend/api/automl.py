"""Version-scoped model comparison endpoints."""
from fastapi import APIRouter, Response

from backend.schemas.automl import AutoMLRequest, AutoMLRun, SavedRun
from backend.schemas.feature_engineering import RunId
from backend.services import automl_service as service
from .datasets import execute
from .features import Sheet

router = APIRouter(prefix="/api/datasets/{dataset_id}/versions/{version_id}/automl", tags=["automl"])


@router.post("", response_model=AutoMLRun, status_code=201)
def create(dataset_id: str, version_id: str, request: AutoMLRequest, sheet: Sheet = None):
    return execute(service.create, dataset_id, version_id, sheet, request)


@router.get("", response_model=list[SavedRun])
def list_runs(dataset_id: str, version_id: str, sheet: Sheet = None):
    return execute(service.list_runs, dataset_id, version_id, sheet)


@router.get("/{run_id}", response_model=AutoMLRun)
def get(dataset_id: str, version_id: str, run_id: RunId, sheet: Sheet = None):
    return execute(service.get, dataset_id, version_id, sheet, run_id)


@router.delete("/{run_id}", status_code=204)
def delete(dataset_id: str, version_id: str, run_id: RunId, sheet: Sheet = None):
    execute(service.get, dataset_id, version_id, sheet, run_id, True)
    return Response(status_code=204)
