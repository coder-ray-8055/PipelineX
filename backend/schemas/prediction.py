"""Model selection and immutable request identities for prediction and export."""
from typing import Annotated

from pydantic import Field, StrictBool, StrictStr
from .feature_engineering import RunId
from .preprocessing import Input

Hash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class ModelSelection(Input):
    auto_id: RunId
    optimization_id: RunId | None = None


class Single(ModelSelection):
    schema_identity: Hash
    request_id: RunId
    inputs: dict = Field(min_length=1,max_length=150)


class Batch(ModelSelection):
    schema_identity: Hash
    request_id: RunId
    preview_id: RunId
    preview_identity: Hash
    approved: StrictBool


class Export(ModelSelection):
    request_id: RunId
    approved: StrictBool
