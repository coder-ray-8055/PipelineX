"""Validated requests for training-only explanations."""
from typing import Literal

from pydantic import Field, model_validator

from .feature_engineering import RunId
from .preprocessing import Input, Name


class ExplainRequest(Input):
    auto_id: RunId
    optimization_id: RunId | None = None
    selected_class: Name | None = None
    scope: Literal["global","local"]
    record: int | None = Field(None,ge=1,strict=True)

    @model_validator(mode="after")
    def record_required(self):
        if (self.scope=="local") != (self.record is not None):
            raise ValueError("Choose one original training record for a local explanation only.")
        return self


class Contribution(Input):
    name: str
    kind: Literal["original","encoded","derived","component"]
    original_columns: list[str]
    value: float
    group: str | None = None
    input_features: list[str] | None = None
    loadings: list[float] | None = None


class ExplanationReport(Input):
    id: RunId
    created_at: str
    dataset_id: RunId
    version_id: str
    sheet: str | None
    selection: dict
    class_name: str | None
    method: Literal["linear_shap","tree_shap","input_independent"]
    units: Literal["target_units","probability","log_odds","decision_score"]
    grouped: list[Contribution]
    leading: list[Contribution]
    transformed: list[Contribution]
    other: float | None
    reference_output: float
    model_output: float | None
    reconstructed: float | None
    probability: float | None
    max_additivity_error: float
