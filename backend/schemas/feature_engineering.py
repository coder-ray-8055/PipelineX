"""Public contracts for approved feature engineering plans."""
from typing import Annotated, Literal
from pydantic import Field, StrictBool

from .preprocessing import Input, Name

Component = Literal["year", "month", "day", "weekday", "quarter", "weekend"]
RunId = Annotated[str, Field(pattern="^[0-9a-f]{32}$")]


class Derivation(Input):
    method: Literal["date", "log", "bin", "add", "subtract", "multiply", "divide"]
    column: Name
    other: Name | None = None
    components: list[Component] = Field(default_factory=list, max_length=6)
    date_format: Literal["iso", "dmy", "mdy"] = "iso"
    bins: int = Field(5, ge=2, le=20, strict=True)
    strategy: Literal["uniform", "quantile"] = "quantile"


class Selection(Input):
    variance: float | None = Field(None, ge=0, strict=True)
    correlation: float | None = Field(None, gt=0, le=1, strict=True)
    method: Literal["none", "f", "mutual_info", "model"] = "none"
    count: int | None = Field(None, ge=1, le=2000, strict=True)


class Reduction(Input):
    components: int | None = Field(None, ge=1, le=100, strict=True)
    variance: float | None = Field(None, gt=0, lt=1, strict=True)


class FeatureOptions(Input):
    transformations: list[Derivation] = Field(default_factory=list, max_length=20)
    excluded: list[Name] = Field(default_factory=list, max_length=150)
    selection: Selection = Field(default_factory=Selection)
    pca: Reduction | None = None
    allow_risky: StrictBool = False


class FeatureRequest(FeatureOptions):
    preparation_id: RunId
    approved: StrictBool


class SavedRun(Input):
    id: RunId
    preparation_id: RunId
    created_at: str
    final_count: int


class FeatureGuide(Input):
    preparation_id: RunId
    target: Name
    task: Literal["classification", "regression"]
    original_inputs: list[str]
    candidate_columns: list[str]
    training_count: int
    held_out_count: int
    recommendations: list[dict]
    correlations: list[dict]
    warnings: list[str]


class FeaturePreview(SavedRun):
    dataset_id: RunId
    version_id: str
    sheet: str | None
    specification: dict
    split: dict
    before_count: int
    prepared_count: int
    selected_count: int
    lineage: list[dict]
    selection: list[dict]
    correlations: list[dict]
    pca: dict | None
    warnings: list[str]
    train_preview: dict
    test_preview: dict

