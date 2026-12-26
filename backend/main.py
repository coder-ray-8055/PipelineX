import logging
import os
from pathlib import Path
from tempfile import TemporaryFile
from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.middleware.cors import CORSMiddleware

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from backend.api.datasets import router as datasets_router
from backend.api.cleaning import router as cleaning_router
from backend.api.eda import router as eda_router
from backend.api.preprocessing import router as preprocessing_router
from backend.api.features import router as features_router
from backend.api.automl import router as automl_router
from backend.api.optimization import router as optimization_router
from backend.api.evaluation import router as evaluation_router
from backend.api.explanations import router as explanations_router
from backend.api.pipelines import router as pipelines_router
from backend.api.predictions import router as predictions_router
from backend.api.auth import router as auth_router
from backend.api.jobs import router as jobs_router
from backend.api.assistant import router as assistant_router
from backend.api.projects import router as projects_router
from backend.api.experiments import router as experiments_router
from backend.database.connection import close as close_database, database
from backend.database.migrations import migrate
from backend.services import auth_service
from backend.services import project_service
from backend.services import experiment_service, recovery_service
from backend.workers.dispatcher import Dispatcher, ownership, recover_jobs
from backend.engines.data_intelligence.loader import DatasetError
from backend.core import security
from backend.core import config
from backend.database.connection import settings as database_settings
from pymongo.errors import PyMongoError
from starlette.concurrency import run_in_threadpool

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())
logger = logging.getLogger("pipelinex.api")


def local_cors_origins() -> list[str]:
    """Return explicit browser origins for the selected environment."""
    return security.origins()


@asynccontextmanager
async def lifespan(app):
    if security.production():
        database_settings()
        if not os.getenv("DATASET_STORAGE") or not config.STORAGE.is_absolute():
            raise ValueError("Configure an explicit absolute production storage path.")
    await run_in_threadpool(migrate)
    with ownership() as worker:
        await run_in_threadpool(recover_jobs)
        await run_in_threadpool(lambda: database().assistant_messages.update_many({"status":"pending"},{"$set":{"status":"interrupted"}}))
        await run_in_threadpool(recovery_service.recover_interrupted)
        dispatcher=Dispatcher(worker)
        dispatcher.start()
        app.state.dispatcher = dispatcher
        try:
            yield
        finally:
            app.state.dispatcher = None
            await run_in_threadpool(dispatcher.close)
    close_database()


app = FastAPI(
    title="PipelineX API",
    description="Local development API for PipelineX.",
    version="0.1.0",
    lifespan=lifespan,
    docs_url=None if security.production() else "/docs",
    redoc_url=None if security.production() else "/redoc",
    openapi_url=None if security.production() else "/openapi.json",
    debug=False,
)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=security.allowed_hosts())


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, error: RequestValidationError):
    # Pydantic's default error payload includes rejected input (including passwords).
    return JSONResponse({"detail": "Check the supplied information and try again."}, status_code=422)


@app.middleware("http")
async def restrict_cross_origin_writes(request: Request, call_next):
    origin = request.headers.get("origin")
    path = request.url.path
    write = request.method in {"POST", "PUT", "PATCH", "DELETE"}
    if not path.startswith("/api/") or request.method == "OPTIONS" or path == "/api/health":
        return await call_next(request)
    if write and origin not in local_cors_origins():
        return JSONResponse({"detail": "Open PipelineX from the configured local address."}, status_code=403)
    operation = None
    dataset = None
    try:
        if path not in {"/api/auth/register", "/api/auth/login"}:
            token = request.cookies.get(auth_service.COOKIE)
            user, session = await run_in_threadpool(auth_service.current, token)
            request.state.user = user
            security.account_admission(user["id"], write)
            if write:
                auth_service.check_csrf(token, session, request.headers.get("x-csrf-token"))
            if path.startswith("/api/datasets/"):
                dataset = path[len("/api/datasets/"):].split("/",1)[0]
                if dataset and dataset != "limits":
                    if not (request.method=="DELETE" and path.rstrip("/")=="/api/datasets/"+dataset):
                        await run_in_threadpool(project_service.authorize_dataset,user["id"],dataset)
                    if write and not (request.method=="DELETE" and path.rstrip("/")=="/api/datasets/"+dataset):
                        if request.method!="DELETE" and await run_in_threadpool(experiment_service.size_of_owner,user["id"])>=project_service.MAX_USER_BYTES:
                            raise DatasetError("Your private storage limit has been reached. Remove unused artifacts.",413)
                        operation=await run_in_threadpool(experiment_service.reserve,user["id"],dataset,request.method,path,
                                                         request.headers.get("x-operation-id"))
        response = await call_next(request)
        if operation:
            await run_in_threadpool(experiment_service.finish,request.state.user["id"],dataset,operation,response.status_code)
            response.headers["X-Operation-ID"]=operation
        response.headers["Cache-Control"] = "no-store"
        return response
    except DatasetError as error:
        return JSONResponse({"detail": str(error)}, status_code=error.status)
    except PyMongoError:
        return JSONResponse({"detail": "The workspace database is unavailable."}, status_code=503)


app.add_middleware(security.RequestSecurity)
app.add_middleware(
    CORSMiddleware,
    allow_origins=local_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Accept", "Content-Type", "X-CSRF-Token", "X-Operation-ID"],
    expose_headers=["X-Operation-ID"],
)


@app.get("/api/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Report that the API process is responding."""
    return {"status": "ok", "service": "PipelineX API"}


@app.get("/readyz", include_in_schema=False)
def readiness_check(request: Request):
    """Check owned dispatcher, writable primary, and private storage."""
    try:
        dispatcher = getattr(request.app.state, "dispatcher", None)
        if dispatcher is None or not dispatcher.thread.is_alive() or dispatcher.stop.is_set():
            raise RuntimeError("dispatcher unavailable")
        if not database().client.admin.command("hello").get("isWritablePrimary"):
            raise RuntimeError("database unavailable")
        with TemporaryFile(dir=config.STORAGE) as probe:
            probe.write(b"ready")
            probe.flush()
    except (OSError, RuntimeError, PyMongoError, DatasetError):
        return JSONResponse({"status": "unavailable"}, status_code=503, headers={"Cache-Control": "no-store"})
    return JSONResponse({"status": "ready"}, headers={"Cache-Control": "no-store"})

app.include_router(datasets_router)
app.include_router(cleaning_router)
app.include_router(eda_router)
app.include_router(preprocessing_router)
app.include_router(features_router)
app.include_router(automl_router)
app.include_router(optimization_router)
app.include_router(evaluation_router)
app.include_router(explanations_router)
app.include_router(pipelines_router)
app.include_router(predictions_router)
app.include_router(auth_router)
app.include_router(projects_router)
app.include_router(experiments_router)

app.include_router(jobs_router)

app.include_router(assistant_router)
