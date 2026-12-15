"""Request and response contracts for optimization runs."""
from typing import Annotated, Literal

from pydantic import Field, StrictFloat, StrictInt, StrictStr

from .automl import Fold
from .feature_engineering import RunId
from .preprocessing import Input

Parameter = StrictInt | StrictFloat | StrictStr | None
Space = dict[str, Annotated[list[Parameter], Field(min_length=1, max_length=5)]]


class SearchRequest(Input):
    candidate: Literal["linear", "forest"]
    strategy: Literal["grid", "random"]
    space: Space = Field(min_length=1, max_length=6)
    trials: int | None = Field(None, ge=1, le=12, strict=True)


class CandidateOptions(Input):
    id: str
    name: str
    space: Space


class Options(Input):
    folds: int
    max_trials: int
    max_fits: int
    candidates: list[CandidateOptions]


class Trial(Input):
    number: int
    parameters: dict[str, Parameter]
    status: Literal["complete", "failed", "interrupted"]
    fold_scores: list[float]
    mean: float | None
    stddev: float | None
    rank: int | None
    error: str | None
    duration_seconds: float | None


class Summary(Input):
    id: RunId
    created_at: str
    candidate: str
    candidate_name: str
    strategy: Literal["grid", "random"]
    status: Literal["complete", "timeout"]
    artifact_ready: bool


class OptimizationRun(Summary):
    evaluation_ready: bool = False
    dataset_id: RunId
    version_id: str
    sheet: str | None
    source_run_id: RunId
    preparation_id: RunId
    feature_id: RunId | None
    training_fingerprint: str
    exact_identity_verified: bool
    baseline_replayed: bool
    baseline_score: float
    baseline_fold_scores: list[float]
    metric: Literal["balanced_accuracy", "mean_absolute_error"]
    direction: Literal["higher", "lower"]
    folds: list[Fold]
    training_groups: list[int]
    training_records: list[int]
    seed: int
    dependencies: dict[str, str]
    space: Space
    requested_trials: int
    executed_trials: int
    estimated_fits: int
    trials: list[Trial]
    best_parameters: dict | None
    optimized_score: float | None
    improvement: float | None
    outcome: Literal["improved", "matched", "degraded"] | None
    refit_error: str | None
    lineage: list[dict]
    rationale: str
