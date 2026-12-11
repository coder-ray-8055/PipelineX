"""Version-scoped feature engineering endpoints."""
from typing import Annotated

from fastapi import APIRouter, Query, Response

from backend.schemas.feature_engineering import FeatureGuide, FeaturePreview, FeatureRequest, RunId, SavedRun
from backend.services import feature_service as service
from .datasets import execute

router = APIRouter(prefix="/api/datasets/{dataset_id}/versions/{version_id}/features", tags=["feature engineering"])
Sheet = Annotated[str | None, Query(max_length=31)]


@router.get("/recommendations", response_model=FeatureGuide)
def recommendations(dataset_id: str, version_id: str, preparation_id: RunId, sheet: Sheet = None):
    return execute(service.guide, dataset_id, version_id, sheet, preparation_id)


@router.post("", response_model=FeaturePreview, status_code=201)
def create(dataset_id: str, version_id: str, request: FeatureRequest, sheet: Sheet = None):
    return execute(service.create, dataset_id, version_id, sheet, request)


@router.get("", response_model=list[SavedRun])
def list_runs(dataset_id: str, version_id: str, sheet: Sheet = None):
    return execute(service.list_runs, dataset_id, version_id, sheet)


@router.get("/{run_id}", response_model=FeaturePreview)
def get(dataset_id: str, version_id: str, run_id: RunId, sheet: Sheet = None):
    return execute(service.get, dataset_id, version_id, sheet, run_id)


@router.delete("/{run_id}", status_code=204)
def delete(dataset_id: str, version_id: str, run_id: RunId, sheet: Sheet = None):
    execute(service.get, dataset_id, version_id, sheet, run_id, True)
    return Response(status_code=204)

