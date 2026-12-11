"""Validated, serializable contracts for prediction preparation."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StrictBool

Name = Annotated[str, Field(min_length=1, max_length=16384)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class FeatureRule(Input):
    column: Name
    kind: Literal["auto", "numeric", "category"] = "auto"
    imputation: Literal["auto", "median", "mean", "most_frequent", "constant", "none"] = "auto"
    encoding: Literal["onehot", "ordinal"] = "onehot"
    scaling: Literal["none", "standard", "minmax", "robust"] = "none"
    constant: str | float | None = None
    trim_categories: StrictBool = False
    category_case: Literal["none", "lower", "upper"] = "none"


class PreparationPlan(Input):
    task: Literal["classification", "regression"]
    target: Name
    confirmed: StrictBool
    mode: Literal["raw", "clean", "custom"] = "raw"
    test_fraction: float = Field(.25, ge=.1, le=.5, strict=True)
    seed: int = Field(42, ge=0, le=4294967295, strict=True)
    stratify: Literal["auto", "yes", "no"] = "auto"
    group_column: Name | None = None
    exclude_missing_target: StrictBool = False
    allow_high_cardinality: StrictBool = False
    features: list[FeatureRule] = Field(min_length=1, max_length=150)


class Audit(BaseModel):
    eligible: bool
    versions: list[str]
    operations: list[dict]
    deferred: list[dict]
    warnings: list[str]
    lineage: dict[str, str]


class Guidance(BaseModel):
    dataset_id: str
    filename: str
    sheet: str | None
    version_id: str
    rows: int
    columns: list[str]
    audit: Audit
    recommendations: list[dict]


class Preview(BaseModel):
    id: str
    dataset_id: str
    filename: str
    sheet: str | None
    version_id: str
    created_at: str
    spec: PreparationPlan
    audit: Audit
    feature_count: int
    feature_lineage: list[dict[str, str]]
    transformations: list[dict]
    split: dict
    target_extremes: dict | None = None
    warnings: list[str]



class SavedPreview(BaseModel):
    id: str
    target: str
    created_at: str

