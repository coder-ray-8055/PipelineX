"""Small owner-qualified repository functions; no client-supplied query operators."""
from datetime import datetime, timezone
from pymongo.errors import PyMongoError
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from typing import Literal

from backend.engines.data_intelligence.loader import DatasetError
from .connection import database


class OwnedResource(BaseModel):
    model_config = ConfigDict(extra="allow", strict=True)
    id: str = Field(alias="_id", pattern=r"^[0-9a-f]{32}$")
    owner_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    status: Literal["active", "publishing", "deleting", "deleted", "quarantined"]


class ProjectRecord(OwnedResource):
    name: str
    created_at: datetime


class DatasetRecord(OwnedResource):
    project_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    created_at: datetime


def now():
    return datetime.now(timezone.utc)


def owned(collection, key, owner, *, active=True, db=None, session=None):
    db = db if db is not None else database()
    query = {"_id": key, "owner_id": owner}
    if active:
        query["status"] = "active"
    try:
        value = db[collection].find_one(query, session=session)
    except PyMongoError:
        raise DatasetError("The workspace database is unavailable.",503) from None
    if value is None:
        raise DatasetError("This resource was not found.",404)
    try:
        schema = {"projects": ProjectRecord, "datasets": DatasetRecord}[collection]
        return schema.model_validate(value).model_dump(by_alias=True)
    except (KeyError, ValidationError):
        raise DatasetError("The saved resource metadata is invalid.",503) from None
