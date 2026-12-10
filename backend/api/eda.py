"""Read-only data exploration with private, version-scoped chart artifacts."""
from typing import Annotated, Literal

from fastapi import APIRouter, Query, Response

from backend.schemas.eda import Chart, ChartConfig, Exploration, Recommendation, Settings
from backend.services import eda_service as service
from .datasets import execute

router = APIRouter(prefix="/api/datasets/{dataset_id}/versions/{version_id}/eda", tags=["exploration"])
Sheet = Annotated[str | None, Query(max_length=31)]
AnalysisId = Annotated[str, Query(max_length=32)]


@router.post("", response_model=Exploration)
def explore(dataset_id: str, version_id: str, settings: Settings, sheet: Sheet = None):
    return execute(service.compute, dataset_id, version_id, sheet, settings)


@router.get("", response_model=Exploration)
def stored(dataset_id: str, version_id: str, analysis_id: AnalysisId, sheet: Sheet = None):
    return execute(service.get, dataset_id, version_id, sheet, analysis_id)


@router.get("/recommendations", response_model=list[Recommendation])
def recommendations(dataset_id: str, version_id: str, analysis_id: AnalysisId, sheet: Sheet = None):
    return execute(service.get, dataset_id, version_id, sheet, analysis_id)["recommendations"]


@router.post("/charts", response_model=Chart)
def custom(dataset_id: str, version_id: str, analysis_id: AnalysisId, config: ChartConfig, sheet: Sheet = None):
    return execute(service.add_chart, dataset_id, version_id, sheet, analysis_id, config)


@router.get("/charts/{chart_id}", response_model=Chart)
def chart(dataset_id: str, version_id: str, chart_id: str, analysis_id: AnalysisId, sheet: Sheet = None):
    return execute(service.chart, dataset_id, version_id, sheet, analysis_id, chart_id)


@router.get("/charts/{chart_id}/download")
def download(dataset_id: str, version_id: str, chart_id: str, analysis_id: AnalysisId,
             sheet: Sheet = None, format: Literal["png", "svg"] = "png"):
    return Response(execute(service.download, dataset_id, version_id, sheet, analysis_id, chart_id, format),
                    media_type="image/png" if format == "png" else "image/svg+xml",
                    headers={"Content-Disposition": f'attachment; filename="pipelinex-chart.{format}"',
                             "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                             "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; sandbox"})

