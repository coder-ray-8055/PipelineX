"""Versioned visual workflow and one-stage execution endpoints."""
from fastapi import APIRouter, Response

from backend.schemas.feature_engineering import RunId
from backend.schemas.pipeline import Definition, PreviewRequest, Start, Step, Update
from backend.services import pipeline_service as service
from .datasets import execute
from .features import Sheet

router = APIRouter(prefix="/api/datasets/{dataset_id}/pipelines",tags=["pipelines"])


@router.get("/compatible-evaluations/{version_id}")
def compatible_evaluations(dataset_id: str, version_id: str, auto_id: RunId,
                           optimization_id: RunId | None = None, sheet: Sheet = None):
    return execute(service.compatible_evaluations,dataset_id,version_id,sheet,auto_id,optimization_id)


@router.get("")
def list_pipelines(dataset_id: str):
    return execute(service.list_pipelines,dataset_id)


@router.post("",status_code=201)
def create(dataset_id: str, body: Definition):
    return execute(service.save,dataset_id,body)


@router.get("/{pipeline_id}")
def get(dataset_id: str, pipeline_id: RunId):
    return execute(service.get,dataset_id,pipeline_id)


@router.patch("/{pipeline_id}")
def update(dataset_id: str, pipeline_id: RunId, body: Update):
    return execute(service.save,dataset_id,body,pipeline_id)


@router.delete("/{pipeline_id}",status_code=204)
def delete(dataset_id: str, pipeline_id: RunId):
    execute(service.delete,dataset_id,pipeline_id)
    return Response(status_code=204)


@router.post("/{pipeline_id}/validate")
def validate(dataset_id: str, pipeline_id: RunId, body: PreviewRequest):
    return execute(service.preview,dataset_id,pipeline_id,body)


@router.post("/{pipeline_id}/runs",status_code=201)
def start(dataset_id: str, pipeline_id: RunId, body: Start):
    return execute(service.start,dataset_id,pipeline_id,body)


@router.get("/{pipeline_id}/runs")
def list_runs(dataset_id: str, pipeline_id: RunId):
    return execute(service.list_runs,dataset_id,pipeline_id)


@router.get("/{pipeline_id}/runs/{run_id}")
def get_run(dataset_id: str, pipeline_id: RunId, run_id: RunId):
    return execute(service.get_run,dataset_id,pipeline_id,run_id)


@router.post("/{pipeline_id}/runs/{run_id}/steps")
def step(dataset_id: str, pipeline_id: RunId, run_id: RunId, body: Step):
    return execute(service.step,dataset_id,pipeline_id,run_id,body)
