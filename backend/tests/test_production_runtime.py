"""Production configuration and lightweight readiness checks."""
from types import SimpleNamespace

import pytest

from backend.core import config
from backend.database.connection import settings
from backend.engines.data_intelligence.loader import DatasetError
from backend.main import readiness_check


def test_secret_file_connection(monkeypatch, tmp_path):
    secret = tmp_path / "credential"
    secret.write_text("synthetic-strong-password+with@symbols", encoding="utf-8")
    monkeypatch.setenv("PIPELINEX_ENV", "production")
    monkeypatch.setenv("PIPELINEX_DATABASE", "pipelinex_production_test")
    monkeypatch.setenv("PIPELINEX_MONGO_PASSWORD_FILE", str(secret))
    uri, name = settings()
    assert name == "pipelinex_production_test"
    assert "%2Bwith%40symbols@mongo:27017" in uri
    assert "replicaSet=pipelinex" in uri
    secret.write_text("change-me")
    with pytest.raises(DatasetError, match="strong database credential"):
        settings()
    secret.unlink()
    with pytest.raises(DatasetError, match="credential file is unavailable"):
        settings()


def test_production_database_requires_explicit_name_and_rejects_placeholder(monkeypatch):
    monkeypatch.setenv("PIPELINEX_ENV", "production")
    monkeypatch.delenv("PIPELINEX_MONGO_PASSWORD_FILE", raising=False)
    monkeypatch.delenv("PIPELINEX_DATABASE")
    monkeypatch.setenv("PIPELINEX_MONGO_URI", "mongodb://synthetic:change-me@localhost:27017")
    with pytest.raises(DatasetError, match="strong database credential"):
        settings()
    monkeypatch.setenv("PIPELINEX_MONGO_URI", "mongodb://synthetic:synthetic-not-a-real-secret@localhost:27017")
    with pytest.raises(DatasetError, match="explicit production database"):
        settings()


def test_readiness_requires_dispatcher_and_private_writable_storage(monkeypatch, tmp_path):
    from threading import Event
    import backend.main as main

    dispatcher = SimpleNamespace(thread=SimpleNamespace(is_alive=lambda: True), stop=Event())
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(dispatcher=dispatcher)))
    monkeypatch.setattr(config, "STORAGE", tmp_path)
    monkeypatch.setattr(main, "database", lambda: SimpleNamespace(
        client=SimpleNamespace(admin=SimpleNamespace(command=lambda _: {"isWritablePrimary": True}))))
    assert readiness_check(request).status_code == 200
    assert not list(tmp_path.iterdir())
    monkeypatch.setattr(config, "STORAGE", tmp_path / "missing")
    assert readiness_check(request).status_code == 503
    dispatcher.stop.set()
    assert readiness_check(request).status_code == 503
