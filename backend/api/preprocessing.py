"""Version-scoped preparation endpoints for the local workspace."""
from typing import Annotated

from fastapi import APIRouter, Query, Response

from backend.schemas.preprocessing import Guidance, PreparationPlan, Preview, SavedPreview
from backend.services import preprocessing_service as service
from .datasets import execute

router = APIRouter(prefix="/api/datasets/{dataset_id}/versions/{version_id}/preprocessing", tags=["preprocessing"])
Sheet = Annotated[str | None, Query(max_length=31)]


@router.get("/recommendations", response_model=Guidance)
def recommendations(dataset_id: str, version_id: str, sheet: Sheet = None):
    return execute(service.guidance, dataset_id, version_id, sheet)


@router.post("", response_model=Preview, status_code=201)
def prepare(dataset_id: str, version_id: str, plan: PreparationPlan, sheet: Sheet = None):
    return execute(service.create, dataset_id, version_id, sheet, plan)


@router.get("/{run_id}", response_model=Preview)
def preview(dataset_id: str, version_id: str, run_id: str, sheet: Sheet = None):
    return execute(service.get, dataset_id, version_id, sheet, run_id)


@router.delete("/{run_id}", status_code=204)
def delete_preview(dataset_id: str, version_id: str, run_id: str, sheet: Sheet = None):
    execute(lambda: service.get(dataset_id, version_id, sheet, run_id, delete=True))
    return Response(status_code=204)




@router.get("", response_model=list[SavedPreview])
def runs(dataset_id: str, version_id: str, sheet: Sheet = None):
    return execute(service.list_runs, dataset_id, version_id, sheet)
