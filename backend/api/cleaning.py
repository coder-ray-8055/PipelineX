"""Local API for review, immutable versions, restoration, and downloads."""
from typing import Literal

from fastapi import APIRouter, Query, Response
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from backend.schemas.cleaning import (Approval, Context, HistoryEvent, Plan, PreviewResult,
                                      Review, TargetChange, Version, VersionList)
from backend.schemas.dataset import Goal, Preview, Profile
from backend.services import cleaning_service as service
from backend.services.dataset_exports import download
from .datasets import execute

router = APIRouter(prefix="/api/datasets/{dataset_id}", tags=["cleaning"])
Sheet = Query(default=None, max_length=31)


class CleaningBodyLimit:
    """Bound JSON cleaning requests before deserialization, including chunked bodies."""

    def __init__(self, app: ASGIApp, max_bytes: int = 1_000_000):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        if not (scope["type"] == "http" and scope.get("method") in {"POST", "PATCH"}
                and (path.startswith("/api/auth/") or path.startswith("/api/assistant/") or path.startswith("/api/jobs") or path.startswith("/api/projects") or
                path.startswith("/api/datasets/") and ("/cleaning/" in path or path.endswith("/restore") or "/eda" in path or "/pipelines" in path or path.endswith(("/preprocessing", "/features", "/predictions/single", "/predictions/batch", "/exports"))))):
            await self.app(scope, receive, send)
            return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > self.max_bytes:
                response = JSONResponse({"detail": "This request is too large. Use fewer operations or columns."}, 413)
                await response(scope, receive, send)
                return
            body.extend(chunk)
            if not message.get("more_body"):
                break
        delivered = False

        async def replay():
            nonlocal delivered
            if delivered:
                return await receive()
            delivered = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)


@router.get("/cleaning/recommendations", response_model=Review)
def recommend(dataset_id: str, sheet: str | None = Sheet, goal: Goal = "understand"):
    return execute(service.review, dataset_id, sheet, goal)


@router.post("/cleaning/target", response_model=Review)
def target(dataset_id: str, selection: TargetChange):
    return execute(service.set_target, dataset_id, selection)


@router.post("/cleaning/preview", response_model=PreviewResult)
def preview_plan(dataset_id: str, plan: Plan):
    return execute(service.preview_plan, dataset_id, plan)


@router.post("/cleaning/apply", response_model=Version, status_code=201)
def apply_plan(dataset_id: str, approval: Approval):
    return execute(service.apply_plan, dataset_id, approval)


@router.get("/versions", response_model=VersionList)
def list_versions(dataset_id: str, sheet: str | None = Sheet, goal: Goal = "understand"):
    return execute(service.list_versions, dataset_id, sheet, goal)


@router.get("/versions/{version_id}", response_model=Version)
def get_version(dataset_id: str, version_id: str, sheet: str | None = Sheet, goal: Goal = "understand"):
    return execute(service.get_version, dataset_id, sheet, version_id, goal)


@router.get("/versions/{version_id}/profile", response_model=Profile)
def get_profile(dataset_id: str, version_id: str, sheet: str | None = Sheet, goal: Goal = "understand"):
    return execute(service.get_profile, dataset_id, sheet, version_id, goal)


@router.get("/versions/{version_id}/preview", response_model=Preview)
def get_preview(dataset_id: str, version_id: str, sheet: str | None = Sheet,
                offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=50)):
    return execute(service.get_preview, dataset_id, sheet, version_id, offset, limit)


@router.post("/versions/{version_id}/restore", response_model=Version)
def restore(dataset_id: str, version_id: str, change: Context):
    return execute(service.restore, dataset_id, version_id, change)


@router.get("/versions/{version_id}/download")
def export(dataset_id: str, version_id: str, sheet: str | None = Sheet,
           format: Literal["csv", "xlsx"] = "csv"):
    data = execute(download, dataset_id, sheet, version_id, format)
    media = "text/csv" if format == "csv" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return Response(data, media_type=media, headers={
        "Content-Disposition": f'attachment; filename="pipelinex-data.{format}"',
        "Cache-Control": "no-store",
    })


@router.get("/history", response_model=list[HistoryEvent])
def history(dataset_id: str, sheet: str | None = Sheet):
    return execute(service.history, dataset_id, sheet)
