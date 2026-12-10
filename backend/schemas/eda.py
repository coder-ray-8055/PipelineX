"""Version-scoped requests and chart data contracts."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .dataset import Goal, Value

ChartType = Literal["histogram", "bar", "scatter", "box", "heatmap", "group", "time", "missing"]
Name = Annotated[str, Field(min_length=1, max_length=16384)]
Method = Literal["pearson", "spearman"]
Aggregation = Literal["count", "mean", "median", "sum", "min", "max", "std"]
Interval = Literal["day", "week", "month", "year"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Settings(Input):
    goal: Goal = "understand"
    min_pairs: int = Field(4, strict=True, ge=3, le=100_000)


class ChartConfig(Input):
    kind: ChartType
    columns: list[Name] = Field(default_factory=list, max_length=50)
    method: Method | None = None
    aggregation: Aggregation | None = None
    interval: Interval | None = None
    top_n: int | None = Field(None, strict=True, ge=1)
    bins: int | None = Field(None, strict=True, ge=1)
    date_format: Literal["iso", "dmy", "mdy"] | None = None


class Recommendation(BaseModel):
    id: str
    config: ChartConfig
    reason: str
    required: str
    limitations: list[str]


class Insight(BaseModel):
    id: str
    title: str
    explanation: str
    evidence: dict[str, Value]
    columns: list[str]
    chart_id: str | None
    observations: int
    limitation: str


class Chart(BaseModel):
    id: str
    config: ChartConfig
    title: str
    x_label: str
    y_label: str
    observations: int
    omitted: int
    sampled: bool
    data: list[dict[str, Value]]
    details: dict[str, Value]
    limitations: list[str]


class Exploration(BaseModel):
    id: str
    engine_version: str
    dataset_id: str
    dataset_name: str
    sheet: str | None
    version_id: str
    created_at: str
    settings: Settings
    limits: dict[str, int]
    protected_columns: list[str]
    rows: int
    columns: int
    column_names: list[str]
    types: dict[str, int]
    numerical: list[str]
    categorical: list[str]
    identifiers: list[str]
    dates: list[str]
    missing_records: int
    issue_count: int
    recommendations: list[Recommendation]
    insights: list[Insight]
    limitations: list[str]
    charts: list[Chart]


