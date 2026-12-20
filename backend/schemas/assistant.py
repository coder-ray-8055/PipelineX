"""Bounded assistant context and conversation contracts."""
from typing import Literal
from pydantic import Field, StrictBool
from .feature_engineering import RunId
from .jobs import VersionId
from .preprocessing import Input


class ConversationRequest(Input):
    dataset_id: RunId
    version_id: VersionId | None = None
    sheet: str | None = Field(None,max_length=31)


class Question(Input):
    text: str = Field(min_length=1,max_length=2000)
    external_consent: StrictBool = False
    request_id: RunId


class Evidence(Input):
    id: str
    topic: Literal["data","exploration","preparation","features","models","optimization","evaluation","explanation"]
    title: str
    value: int | float | None = None
    unit: str | None = None
    explanation: str
    limitation: str
    source_id: str
    source_kind: str
