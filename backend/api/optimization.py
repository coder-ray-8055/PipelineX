"""Version and baseline scoped hyperparameter search endpoints."""
from fastapi import APIRouter, Response

from backend.schemas.feature_engineering import RunId
from backend.schemas.optimization import OptimizationRun, Options, SearchRequest, Summary
from backend.services import optimization_service as service
from .datasets import execute
from .features import Sheet

router = APIRouter(prefix="/api/datasets/{dataset_id}/versions/{version_id}/automl/{source_id}/optimization",
                   tags=["optimization"])


@router.get("/options", response_model=Options)
def options(dataset_id: str, version_id: str, source_id: RunId, sheet: Sheet = None):
    return execute(service.options, dataset_id, version_id, sheet, source_id)


@router.post("", response_model=OptimizationRun, status_code=201)
def create(dataset_id: str, version_id: str, source_id: RunId, request: SearchRequest, sheet: Sheet = None):
    return execute(service.create, dataset_id, version_id, sheet, source_id, request)


@router.get("", response_model=list[Summary])
def list_runs(dataset_id: str, version_id: str, source_id: RunId, sheet: Sheet = None):
    return execute(service.list_runs, dataset_id, version_id, sheet, source_id)


@router.get("/{run_id}", response_model=OptimizationRun)
def get(dataset_id: str, version_id: str, source_id: RunId, run_id: RunId, sheet: Sheet = None):
    return execute(service.get, dataset_id, version_id, sheet, source_id, run_id)


@router.delete("/{run_id}", status_code=204)
def delete(dataset_id: str, version_id: str, source_id: RunId, run_id: RunId, sheet: Sheet = None):
    execute(service.get, dataset_id, version_id, sheet, source_id, run_id, True)
    return Response(status_code=204)
