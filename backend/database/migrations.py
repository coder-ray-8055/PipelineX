"""Versioned, idempotent metadata collection migration."""
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import CollectionInvalid, PyMongoError

from backend.engines.data_intelligence.loader import DatasetError
from .connection import database

VERSION = 4
# User-facing documents are validated in Pydantic as well as at this boundary.
REQUIRED = {
    "users": {"email": "string", "password_hash": "string", "display_name": "string", "created_at": "date"},
    "sessions": {"user_id": "string", "csrf_hash": "string", "created_at": "date", "expires_at": "date", "last_seen": "date"},
    "projects": {"owner_id": "string", "name": "string", "status": "string", "created_at": "date"},
    "datasets": {"owner_id": "string", "project_id": "string", "status": "string", "created_at": "date"},
    "operations": {"owner_id": "string", "dataset_id": "string", "status": "string", "created_at": "date"},
    "experiments": {"owner_id": "string", "project_id": "string", "dataset_id": "string", "kind": "string", "created_at": "date"},
    "runs": {"owner_id": "string", "project_id": "string", "dataset_id": "string", "kind": "string", "created_at": "date"},
    "metrics": {"owner_id": "string", "dataset_id": "string", "run_id": "string"},
    "artifacts": {"owner_id": "string", "dataset_id": "string", "run_id": "string", "checksum": "string"},
    "pipelines": {"owner_id": "string", "dataset_id": "string", "project_id": "string"},
    "worksheet_versions": {"owner_id": "string", "dataset_id": "string", "project_id": "string"},
    "rate_limits": {"count": "int", "expires_at": "date"},
    "jobs": {"owner_id": "string", "project_id": "string", "dataset_id": "string", "status": "string", "request_id": "string", "created_at": "date"},
    "assistant_conversations": {"owner_id":"string","project_id":"string","dataset_id":"string","created_at":"date"},
    "assistant_messages": {"owner_id":"string","dataset_id":"string","conversation_id":"string","created_at":"date","status":"string"},
    "runtime": {"owner": "string", "scope": "string"},
    "migrations": {"applied_at": "date"},
}


def migrate(db=None):
    from datetime import datetime, timezone
    db = db if db is not None else database()
    try:
        present = set(db.list_collection_names())
        for name, fields in REQUIRED.items():
            validator = {"$jsonSchema": {"bsonType": "object",
                "required": ["_id", *fields], "properties": {"_id": {"bsonType": ["string", "int"]},
                    **{key: {"bsonType": kind} for key, kind in fields.items()}}}}
            if name not in present:
                try:
                    db.create_collection(name, validator=validator, validationLevel="strict", validationAction="error")
                except CollectionInvalid:
                    db.command("collMod", name, validator=validator, validationLevel="strict", validationAction="error")
            else:
                db.command("collMod", name, validator=validator, validationLevel="strict", validationAction="error")
        db.users.create_index("email", unique=True)
        db.sessions.create_index("expires_at", expireAfterSeconds=0)
        db.sessions.create_index("user_id")
        db.projects.create_index([("owner_id", ASCENDING), ("created_at", DESCENDING)])
        db.datasets.create_index([("owner_id", ASCENDING), ("project_id", ASCENDING)])
        db.operations.create_index([("dataset_id", ASCENDING), ("status", ASCENDING)])
        db.operations.create_index([("owner_id", ASCENDING), ("created_at", DESCENDING)])
        db.experiments.create_index([("owner_id", ASCENDING), ("project_id", ASCENDING), ("created_at", DESCENDING)])
        db.experiments.create_index([("dataset_id", ASCENDING), ("kind", ASCENDING)])
        for name in ("runs","metrics","artifacts","pipelines","worksheet_versions"):
            db[name].create_index([("owner_id",ASCENDING),("dataset_id",ASCENDING)])
        db.metrics.create_index("run_id")
        db.artifacts.create_index("run_id")
        db.assistant_conversations.create_index([("owner_id",ASCENDING),("project_id",ASCENDING),("updated_at",DESCENDING)])
        db.assistant_messages.create_index([("owner_id",ASCENDING),("conversation_id",ASCENDING),("created_at",ASCENDING)])
        db.assistant_messages.create_index([("owner_id",ASCENDING),("created_at",DESCENDING)])
        db.jobs.create_index([("owner_id", ASCENDING), ("request_id", ASCENDING)], unique=True)
        db.jobs.create_index([("owner_id", ASCENDING), ("request_aliases", ASCENDING)], unique=True, partialFilterExpression={"request_aliases":{"$exists":True}})
        db.jobs.create_index([("status", ASCENDING), ("created_at", ASCENDING)])
        db.jobs.create_index([("owner_id", ASCENDING), ("execution_fingerprint", ASCENDING), ("status", ASCENDING)])
        db.jobs.create_index([("owner_id", ASCENDING), ("project_id", ASCENDING), ("created_at", DESCENDING)])
        db.jobs.create_index([("owner_id", ASCENDING), ("created_at", DESCENDING)])
        db.jobs.create_index([("dataset_id", ASCENDING), ("status", ASCENDING)])
        db.rate_limits.create_index("expires_at", expireAfterSeconds=0)
        for version in range(1, VERSION+1):
            db.migrations.update_one({"_id": version}, {"$setOnInsert": {"applied_at": datetime.now(timezone.utc)}}, upsert=True)
    except PyMongoError:
        raise DatasetError("The database schema could not be prepared.", 503) from None
