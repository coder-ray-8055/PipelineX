"""Lazy, process-local Mongo connection with explicit replica-set requirements."""
import os
import re
from threading import RLock

from pymongo import MongoClient
from pymongo.errors import PyMongoError

from backend.engines.data_intelligence.loader import DatasetError

_LOCK = RLock()
_client = None
_settings = None


def settings():
    uri = os.environ.get("PIPELINEX_MONGO_URI", "mongodb://127.0.0.1:27028/?replicaSet=pipelinex13")
    name = os.environ.get("PIPELINEX_DATABASE", "pipelinex13_dev")
    if os.environ.get("PIPELINEX_ENV", "development") == "production":
        authority = uri.split("://", 1)[-1].split("/", 1)[0]
        credentials, separator, host = authority.rpartition("@")
        if not separator or not host or not all(credentials.partition(":")[::2]):
            raise DatasetError("Configure an authenticated production database connection.", 503)
    if not re.fullmatch(r"pipelinex_[a-zA-Z0-9_-]{1,48}|pipelinex13_[a-zA-Z0-9_-]{1,48}", name):
        raise DatasetError("Configure a dedicated PipelineX database.", 503)
    return uri, name


def database():
    global _client, _settings
    chosen = settings()
    with _LOCK:
        if _client is None or _settings != chosen:
            close()
            client = MongoClient(chosen[0], serverSelectionTimeoutMS=3000, connectTimeoutMS=3000,
                                 tz_aware=True, appname="PipelineX")
            try:
                hello = client.admin.command("hello")
                if not hello.get("setName") or not hello.get("isWritablePrimary"):
                    raise DatasetError("PipelineX needs a writable MongoDB replica-set primary.", 503)
            except (PyMongoError, DatasetError):
                client.close()
                raise DatasetError("The PipelineX database is unavailable or lacks transaction support.", 503) from None
            _client, _settings = client, chosen
        return _client[chosen[1]]


def close():
    global _client, _settings
    with _LOCK:
        if _client is not None:
            _client.close()
        _client, _settings = None, None


def transaction(operation):
    db = database()
    try:
        with db.client.start_session() as session:
            return session.with_transaction(lambda active: operation(db, active))
    except PyMongoError:
        raise DatasetError("The database could not commit this operation. Try again.", 503) from None
