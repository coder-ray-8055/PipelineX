"""Contracts for development-only baseline comparison."""
from typing import Literal

from pydantic import Field, field_validator

from .feature_engineering import RunId
from .preprocessing import Input

CandidateId = Literal["dummy", "linear", "forest"]


class AutoMLRequest(Input):
    preparation_id: RunId
    feature_id: RunId | None = None
    candidates: list[CandidateId] = Field(min_length=1, max_length=3)
    folds: int = Field(3, strict=True, ge=2, le=5)

    @field_validator("candidates")
    @classmethod
    def distinct(cls, values):
        if len(set(values)) != len(values):
            raise ValueError("Choose each model only once.")
        return values


class Candidate(Input):
    id: CandidateId
    name: str
    parameters: dict
    fold_scores: list[float]
    mean: float | None
    stddev: float | None
    rank: int | None
    status: Literal["complete", "failed"]
    error: str | None
    duration_seconds: float


class Fold(Input):
    fold: int
    train_count: int
    validation_records: list[int]


class SavedRun(Input):
    id: RunId
    target: str
    task: Literal["classification", "regression"]
    created_at: str
    leader: CandidateId | None
    artifact_ready: bool


class AutoMLRun(SavedRun):
    evaluation_ready: bool = False
    dataset_id: RunId
    version_id: str
    sheet: str | None
    preparation_id: RunId
    feature_id: RunId | None
    seed: int
    dependencies: dict[str, str]
    metric: Literal["balanced_accuracy", "mean_absolute_error"]
    direction: Literal["higher", "lower"]
    strategy: str
    folds: list[Fold]
    training_records: list[int]
    training_groups: list[int]
    candidates: list[Candidate]
    refit_error: str | None
    refit_seconds: float | None
    lineage: list[dict]
    rationale: str
    training_fingerprint: str | None = None
