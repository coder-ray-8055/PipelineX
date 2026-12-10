from typing import Literal

from pydantic import BaseModel, Field

Goal = Literal["understand", "number", "category"]
Value = str | int | float | bool | None


class Dataset(BaseModel):
    id: str
    filename: str
    size_bytes: int
    sheets: list[str]
    sheet: str | None
    rows: int | None
    column_count: int | None
    parser: dict[str, str]


class Preview(BaseModel):
    columns: list[str]
    total: int
    offset: int
    limit: int
    rows: list[list[Value]]


class ProfileRequest(BaseModel):
    sheet: str | None = Field(default=None, max_length=31)
    goal: Goal = "understand"


class Issue(BaseModel):
    type: str
    columns: list[str]
    count: int
    severity: Literal["info", "review", "high"]
    explanation: str
    action: str
    details: dict


class Column(BaseModel):
    name: str
    role: str
    reason: str
    parsed_type: str
    missing: int
    missing_percent: float
    non_missing: int
    unique: int
    examples: list[Value]
    constant: bool
    high_cardinality: bool
    numeric: dict[str, float | None] | None
    frequent: list[dict[str, Value]]


class Quality(BaseModel):
    overall: float
    dimensions: dict[str, float]
    unavailable: dict[str, str]
    weights: dict[str, float]
    explanation: str


class Recommendation(BaseModel):
    issue: str
    columns: list[str]
    action: str


class Suggestion(BaseModel):
    column: str
    reason: str


class Profile(BaseModel):
    dataset: Dataset
    rows: int
    column_count: int
    total_cells: int
    missing_cells: int
    missing_percent: float
    repeated_rows: int
    memory_bytes: int
    type_counts: dict[str, int]
    columns: list[Column]
    issues: list[Issue]
    quality: Quality
    recommendations: list[Recommendation]
    suggestions: list[Suggestion]
    preview: Preview


class UploadLimits(BaseModel):
    max_bytes: int
    max_rows: int
    max_columns: int
    max_cells: int

