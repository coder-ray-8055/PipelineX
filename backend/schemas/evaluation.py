"""Inputs for explicitly selecting a fixed model and revealing its report."""
from typing import Literal

from pydantic import StrictBool

from .feature_engineering import RunId
from .preprocessing import Input, Name


class Selection(Input):
    auto_id: RunId
    optimization_id: RunId | None = None
    positive: Name | None = None
    confirmed: StrictBool
    acknowledge_reuse: StrictBool = False


class Execution(Input):
    confirmation_id: RunId


class Category(Input):
    id: str
    name: str


class ModelOption(Input):
    auto_id: RunId
    optimization_id: RunId | None
    target: str
    name: str
    task: Literal["classification","regression"]
    created_at: str
    classes: list[Category]
    records: int
    previous_exposures: int
    development_score: float


class Summary(Input):
    id: RunId
    task: Literal["classification","regression"]
    target: str
    created_at: str
    exploratory: bool


class Prediction(Input):
    record: int
    actual: str | float
    predicted: str | float
    probabilities: list[float] | None = None


class PredictionPage(Input):
    offset: int
    total: int
    rows: list[Prediction]
