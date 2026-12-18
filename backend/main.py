import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.middleware.cors import CORSMiddleware

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

from backend.api.datasets import router as datasets_router
from backend.api.cleaning import CleaningBodyLimit, router as cleaning_router
from backend.api.eda import router as eda_router
from backend.api.preprocessing import router as preprocessing_router
from backend.api.features import router as features_router
from backend.api.automl import router as automl_router
from backend.api.optimization import router as optimization_router
from backend.api.evaluation import router as evaluation_router
from backend.api.explanations import router as explanations_router
from backend.api.pipelines import router as pipelines_router
from backend.api.predictions import router as predictions_router

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO").upper())
logger = logging.getLogger("pipelinex.api")


def local_cors_origins() -> list[str]:
    """Return configured localhost origins; reject wildcard and remote origins."""
    configured = os.getenv(
        "BACKEND_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    origins = [origin.strip().rstrip("/") for origin in configured.split(",") if origin.strip()]
    allowed_hosts = {"localhost", "127.0.0.1"}
    for origin in origins:
        if origin == "*":
            raise ValueError("Wildcard CORS origins are not allowed.")
        scheme, separator, authority = origin.partition("://")
        host = authority.split(":", 1)[0].strip("[]")
        if not separator or scheme not in {"http", "https"} or host not in allowed_hosts:
            raise ValueError(f"CORS origin must use localhost or 127.0.0.1: {origin}")
    return origins


app = FastAPI(
    title="PipelineX API",
    description="Local development API for PipelineX.",
    version="0.1.0",
)
app.add_middleware(CleaningBodyLimit)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])


@app.middleware("http")
async def restrict_cross_origin_writes(request: Request, call_next):
    origin = request.headers.get("origin")
    if (request.url.path.startswith("/api/datasets") and request.method in {"POST", "PATCH", "DELETE"}
            and origin is not None and origin not in local_cors_origins()):
        return JSONResponse({"detail": "Open PipelineX from the configured local address."}, status_code=403)
    return await call_next(request)


app.add_middleware(
    CORSMiddleware,
    allow_origins=local_cors_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Accept", "Content-Type"],
)


@app.get("/api/health", tags=["health"])
def health_check() -> dict[str, str]:
    """Report that the API process is responding."""
    return {"status": "ok", "service": "PipelineX API"}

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
