"""Request contracts for previewed, user-approved dataset changes."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, StrictStr

from .dataset import Goal, Profile, Value

Name = Annotated[str, Field(min_length=1, max_length=16_384)]
Scalar = Annotated[StrictStr, Field(max_length=16_384)] | StrictBool | Annotated[StrictInt, Field(ge=-(2**53 - 1), le=2**53 - 1)] | StrictFloat
Method = Literal[
    "fill_constant", "fill_mean", "fill_median", "fill_mode", "drop_incomplete",
    "duplicate_first", "duplicate_last", "duplicate_selected",
    "trim", "collapse_spaces", "lower", "upper", "title", "replace_categories",
    "to_number", "to_text", "to_boolean", "parse_date", "format_date",
    "replace_unusual", "drop_unusual", "fixed_limits", "clip_iqr",
    "rename", "drop_columns", "reorder",
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Replacement(Input):
    source: Scalar
    value: Scalar


class Operation(Input):
    method: Method
    columns: list[Name] = Field(default_factory=list, max_length=150)
    rows: list[Annotated[int, Field(strict=True, ge=1)]] = Field(default_factory=list, max_length=1000)
    value: Scalar | None = None
    replacements: list[Replacement] = Field(default_factory=list, max_length=100)
    name: Name | None = None
    input_format: str | None = Field(default=None, max_length=32)
    output_format: str | None = Field(default=None, max_length=32)
    minimum: StrictFloat | None = None
    maximum: StrictFloat | None = None


class Plan(Input):
    source_version: str = Field(min_length=1, max_length=40)
    sheet: str | None = Field(default=None, max_length=31)
    goal: Goal = "understand"
    operations: list[Operation] = Field(min_length=1, max_length=20)


class Approval(Plan):
    preview_token: str = Field(max_length=256)
    approved: StrictBool
    confirm_removal: StrictBool = False
    confirm_target: StrictBool = False


class Context(Input):
    sheet: str | None = Field(default=None, max_length=31)
    source_version: str = Field(max_length=40)


class TargetChange(Context):
    column: Name | None
    goal: Literal["number", "category"]


class Summary(BaseModel):
    rows: int
    columns: int
    quality: float
    missing: int
    repeated: int
    issues: int
    dimensions: dict[str, float]


class Example(BaseModel):
    row: int
    column: str
    before: Value
    after: Value


class Effect(BaseModel):
    method: Method
    columns: list[str]
    parameters: dict
    before_rows: int
    after_rows: int
    before_columns: int
    after_columns: int
    changed_cells: int
    removed_rows: int
    failed: int
    failed_rows: list[int]
    repeated_groups: list[list[int]] = Field(default_factory=list)
    warnings: list[str]


class Comparison(BaseModel):
    before: Summary
    after: Summary
    changed_cells: int
    removed_rows: int
    removed_columns: list[str]
    removed_record_examples: list[int] = Field(default_factory=list)
    examples: list[Example]
    effects: list[Effect]
    deferred: list[Operation]
    warnings: list[str]
    requires_removal: bool
    requires_target: bool
    reordered: bool
    renamed_columns: dict[str, str]


class PreviewResult(Comparison):
    source_version: str
    sheet: str | None
    dataset_id: str
    preview_token: str


class Version(BaseModel):
    id: str
    parent: str | None
    created_at: str
    sheet: str | None
    active: bool
    target: str | None
    goal: Goal
    summary: Summary
    comparison: Comparison | None


class VersionList(BaseModel):
    active: str
    revision: str
    versions: list[Version]


class HistoryEvent(BaseModel):
    action: Literal["apply", "restore", "target"]
    timestamp: str
    source: str
    result: str
    target: str | None = None
    comparison: Comparison | None = None


class Recommendation(BaseModel):
    id: str
    issue: str
    columns: list[str]
    reason: str
    action: str
    count: int
    unit: Literal["records", "entries"]
    suggested: Method | None
    alternatives: list[Method]
    parameters: dict
    method_parameters: dict[str, list[str]]
    consequences: str
    removes_information: bool
    requires_confirmation: bool
    deferred: bool
    deferred_methods: list[Method]


class Review(BaseModel):
    dataset_id: str
    sheet: str | None
    active: str
    target: str | None
    target_goal: Goal | None
    profile: Profile
    recommendations: list[Recommendation]
    duplicate_groups: list[list[int]]
    unusual_rows: dict[str, list[int]]
    unusual_values: dict[str, list[tuple[int, Value]]]



