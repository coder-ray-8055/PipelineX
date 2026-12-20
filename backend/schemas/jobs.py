"""Typed configuration for durable, explicitly approved background jobs."""
from typing import Annotated, Literal

from pydantic import Field, StrictBool

from .automl import AutoMLRequest
from .evaluation import Execution
from .explainability import ExplainRequest
from .feature_engineering import RunId
from .optimization import SearchRequest
from .pipeline import NodeId
from .prediction import Batch, Export
from .preprocessing import Input

VersionId = Annotated[str, Field(pattern=r"^(original-[0-9a-f]{24}|[0-9a-f]{32})$")]


class AutoMLJob(Input):
    kind: Literal["automl"]
    settings: AutoMLRequest


class OptimizationJob(Input):
    kind: Literal["optimization"]
    source_id: RunId
    settings: SearchRequest


class EvaluationJob(Input):
    kind: Literal["evaluation"]
    settings: Execution


class ExplanationJob(Input):
    kind: Literal["explanation"]
    settings: ExplainRequest


class PredictionJob(Input):
    kind: Literal["prediction"]
    settings: Batch


class ExportJob(Input):
    kind: Literal["export"]
    settings: Export


class WorkflowJob(Input):
    kind: Literal["workflow"]
    pipeline_id: RunId
    run_id: RunId
    node: NodeId | None = None
    retry: StrictBool = False
    pause_after_stage: StrictBool = False


Operation = Annotated[AutoMLJob | OptimizationJob | EvaluationJob | ExplanationJob | PredictionJob | ExportJob | WorkflowJob,
                      Field(discriminator="kind")]


class JobRequest(Input):
    dataset_id: RunId
    version_id: VersionId
    sheet: str | None = Field(None, max_length=31)
    request_id: RunId
    approved: StrictBool
    operation: Operation


class Approve(Input):
    approved: StrictBool
