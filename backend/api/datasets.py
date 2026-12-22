"""HTTP routes for local spreadsheet analysis."""
import logging
import asyncio
from time import monotonic

from fastapi import APIRouter, HTTPException, Query, Request, Response
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.requests import ClientDisconnect

from backend.core import config
from backend.engines.data_intelligence.loader import DatasetError
from backend.schemas.dataset import Dataset, Preview, Profile, ProfileRequest, UploadLimits
from backend.services import dataset_service as service
from backend.services import project_service

router = APIRouter(prefix="/api/datasets", tags=["datasets"])
logger = logging.getLogger(__name__)


def execute(operation, *args):
    try:
        return operation(*args)
    except DatasetError as error:
        raise HTTPException(error.status, str(error)) from None
    except (OSError, ValueError) as error:
        logger.warning("Dataset operation failed (%s)", type(error).__name__)
        raise HTTPException(500, "The workspace could not finish this request. Try again.") from None


@router.get("/limits", response_model=UploadLimits)
def limits():
    return dict(max_bytes=config.UPLOAD_BYTES, max_rows=config.MAX_ROWS,
                max_columns=config.MAX_COLUMNS, max_cells=config.MAX_CELLS)


@router.post("", status_code=201, response_model=Dataset)
async def upload(request: Request, project_id: str):
    # Bound the entire request before multipart parsing, including chunked uploads.
    if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "multipart/form-data":
        raise HTTPException(415, "Choose a CSV or XLSX file to upload.")
    original_receive = request.receive
    consumed = 0
    expired = False
    deadline = monotonic() + config.limit("API_UPLOAD_TIMEOUT_SECONDS", 120)

    async def bounded_receive():
        nonlocal consumed, expired
        from starlette.formparsers import MultiPartException
        try:
            message = await asyncio.wait_for(original_receive(), max(0, deadline-monotonic()))
        except TimeoutError:
            expired = True
            raise MultiPartException("The upload took too long.") from None
        consumed += len(message.get("body", b""))
        if consumed > config.UPLOAD_BYTES + 65_536:
            # Use the parser's cleanup path for any partially spooled files.
            raise MultiPartException("This file exceeds the upload limit.")
        return message

    bounded = Request(request.scope, bounded_receive)
    try:
        async with bounded.form(max_files=1, max_fields=1, max_part_size=1024) as form:
            file, sheet = form.get("file"), form.get("sheet")
            if not isinstance(file, UploadFile) or (sheet is not None and (not isinstance(sheet, str) or len(sheet) > 31)):
                raise HTTPException(422, "Choose one spreadsheet and an optional worksheet.")
            data = await file.read(config.UPLOAD_BYTES + 1)
            return await run_in_threadpool(execute, project_service.upload, request.state.user["id"],project_id,file.filename or "", data, sheet)
    except ClientDisconnect:
        raise HTTPException(400, "The upload was interrupted.") from None
    except HTTPException:
        raise
    except Exception as error:
        from starlette.exceptions import HTTPException as StarletteHTTPException
        if isinstance(error, StarletteHTTPException):
            if expired:
                raise HTTPException(408, "The upload took too long.") from None
            if consumed > config.UPLOAD_BYTES + 65_536:
                raise HTTPException(413, "This file exceeds the upload limit.") from None
            raise HTTPException(400, "The upload could not be read. Choose one file and try again.") from None
        if type(error).__module__.startswith(("python_multipart", "multipart")):
            raise HTTPException(400, "The upload could not be read. Choose one file and try again.") from None
        raise


@router.get("/{dataset_id}", response_model=Dataset)
def dataset(dataset_id: str):
    return execute(service.metadata, dataset_id)


@router.post("/{dataset_id}/profile", response_model=Profile)
def profile(dataset_id: str, options: ProfileRequest = ProfileRequest()):
    return execute(service.build_profile, dataset_id, options.sheet, options.goal)


@router.get("/{dataset_id}/profile", response_model=Profile)
def saved(dataset_id: str):
    return execute(service.saved_profile, dataset_id)


@router.get("/{dataset_id}/preview", response_model=Preview)
def preview(dataset_id: str, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=50)):
    return execute(service.preview, dataset_id, offset, limit)


@router.delete("/{dataset_id}", status_code=204)
def delete(dataset_id: str, request: Request):
    execute(project_service.delete_dataset,request.state.user["id"],dataset_id)
    return Response(status_code=204)

