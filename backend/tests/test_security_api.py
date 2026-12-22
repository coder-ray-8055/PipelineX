"""Security regression checks using two independent synthetic accounts."""
import asyncio
from datetime import timedelta
from hashlib import sha256
import json
import re
from uuid import uuid4

import pytest

from backend.core import config, security
from backend.database.repository import now
from backend.engines.data_intelligence.loader import DatasetError
from backend.main import app
from backend.services import auth_service, dataset_service, evaluation_service
from backend.tests.conftest import make_actor
from backend.tests.test_datasets_api import request, upload


def send(method, path, headers, body=None):
    return request(method, path, auth_headers=headers,
                   body=b"" if body is None else json.dumps(body).encode(),
                   content_type="application/json")


def test_api_inventory_access_boundaries(isolated_database, tmp_path, monkeypatch):
    from backend.tests import test_datasets_api as helper

    monkeypatch.setattr(config, "STORAGE", tmp_path)
    monkeypatch.setattr(security, "rates", security.RequestRates())
    owner, project, first = make_actor(isolated_database)
    _, rival_project, second = make_actor(isolated_database)
    helper.AUTH_HEADERS[:] = first
    helper.PROJECT_ID = project
    raw = b"x,z,answer\n" + b"".join(f"{i},{i%7},{i*2+5}\n".encode() for i in range(1, 24))
    code, dataset, _ = upload("security.csv", raw)
    assert code == 201
    root = "/api/datasets/" + dataset["id"]
    version = send("GET", root + "/versions", first)[1]["active"]
    code, prep, _ = send("POST", root + "/versions/" + version + "/preprocessing", first,
                         {"target": "answer", "task": "regression", "confirmed": True,
                          "features": [{"column": "x"}, {"column": "z"}]})
    assert code == 201, prep
    job_body = {"dataset_id": dataset["id"], "version_id": version, "approved": True,
                "request_id": uuid4().hex, "operation": {"kind": "automl", "settings": {
                    "preparation_id": prep["id"], "candidates": ["dummy"], "folds": 3}}}
    code, job, _ = send("POST", "/api/jobs", first, job_body)
    assert code == 202, job
    code, conversation, _ = send("POST", f"/api/projects/{project}/assistant/conversations", first,
                                  {"dataset_id": dataset["id"]})
    assert code == 201, conversation

    replacements = {"dataset_id": dataset["id"], "version_id": version, "project_id": project,
                    "job_id": job["id"], "key": conversation["id"]}
    public = {("GET", "/api/health"), ("POST", "/api/auth/register"), ("POST", "/api/auth/login")}
    anonymous_count = dataset_count = scoped_count = 0
    for template, methods in app.openapi()["paths"].items():
        if not template.startswith("/api/"):
            continue
        path = re.sub(r"\{([^}]+)\}", lambda match: replacements.get(match[1], "0"*32), template)
        for verb in methods:
            method = verb.upper()
            if (method, template) in public:
                continue
            assert send(method, path, [], {})[0] == 401, (method, template)
            anonymous_count += 1
            if template.startswith("/api/datasets/{dataset_id}"):
                assert send(method, path, second, {})[0] == 404, (method, template)
                assert send(method, path.replace(dataset["id"], "invalid"), first, {})[0] == 404
                dataset_count += 1
            elif "{project_id}" in template or "{job_id}" in template or "/assistant/conversations/{key}" in template:
                body = (job_body if template.endswith("/jobs") and method == "POST" else
                        {"name": "Unauthorized edit"} if method == "PATCH" else
                        {"confirmed": True} if method == "DELETE" and "{project_id}" in template else
                        {"ids": ["0"*32, "1"*32]} if template.endswith("/compare") else
                        {"dataset_id": dataset["id"]} if template.endswith("/conversations") and method == "POST" else
                        {"approved": True} if template.endswith("/retry") else
                        {"text": "Read private results", "request_id": uuid4().hex} if template.endswith("/messages") else None)
                assert send(method, path, second, body)[0] == 404, (method, template)
                scoped_count += 1

    assert anonymous_count == 115
    assert dataset_count > 75 and scoped_count >= 15
    assert send("POST", "/api/jobs", second, job_body)[0] == 404
    assert send("GET", "/api/assistant/context?dataset_id=" + dataset["id"], second)[0] == 404
    helper.AUTH_HEADERS[:] = second
    assert upload("denied.csv", raw)[0] == 404
    helper.AUTH_HEADERS[:] = first
    assert send("GET", "/api/jobs", second)[1] == []
    assert send("GET", "/api/projects", second)[1][0]["id"] == rival_project
    assert send("GET", root, first)[0] == 200
    assert send("GET", "/api/jobs/" + job["id"], first)[1]["status"] == "queued"
    assert send("POST", "/api/jobs/" + job["id"] + "/cancel", first)[1]["status"] == "cancelled"
    assert (tmp_path / dataset["id"] / "original").read_bytes() == raw


def test_validation_errors_do_not_echo_secrets_and_cookie_limits(isolated_database):
    secret = "synthetic-password-marker"
    status, value, headers = send("POST", "/api/auth/login", [],
                                 {"email": {"$ne": None}, "password": secret, "unexpected": secret})
    assert status == 422 and secret not in json.dumps(value)
    assert b"no-store" == headers[b"cache-control"]
    assert headers[b"x-content-type-options"] == b"nosniff"
    assert headers[b"x-frame-options"] == b"DENY"
    for token in ("bad-token", "A"*43, "a.b.c"):
        status, _, headers = send("GET", "/api/auth/me", [(b"cookie", f"pipelinex_session={token}".encode())])
        assert status == 401 and headers[b"cache-control"] == b"no-store"
    owner, _, session = make_actor(isolated_database)
    isolated_database.sessions.update_many({"user_id": owner}, {"$set": {"expires_at": now()-timedelta(seconds=1)}})
    assert send("GET", "/api/auth/me", session)[0] == 401
    source, account = uuid4().hex, uuid4().hex+"@example.test"
    for _ in range(8):
        auth_service.limit(source, account, "login")
    with pytest.raises(DatasetError) as caught:
        auth_service.limit(source, account, "login")
    assert caught.value.status == 429


def test_common_request_limit_and_account_admission(monkeypatch, isolated_database):
    monkeypatch.setattr(security, "rates", security.RequestRates())
    monkeypatch.setenv("API_JSON_MAX_BYTES", "32")
    _, project, headers = make_actor(isolated_database)
    for path in ("/api/projects/"+project, "/api/datasets/"+"0"*32+"/profile",
                 "/api/datasets/"+"0"*32+"/versions/original-"+"0"*24+"/automl"):
        status, _, response_headers = request("POST", path, body=b"x"*33, content_type="application/json", auth_headers=headers)
        assert status == 413 and response_headers[b"cache-control"] == b"no-store"
        assert response_headers[b"access-control-allow-origin"] == b"http://127.0.0.1:5173"
    monkeypatch.setenv("API_ACCOUNT_READ_PER_MINUTE", "2")
    assert send("GET", "/api/auth/me", headers)[0] == 200
    assert send("GET", "/api/auth/me", headers)[0] == 200
    status, _, response_headers = send("GET", "/api/auth/me", headers)
    assert status == 429 and response_headers[b"retry-after"] == b"60"
    _, _, other = make_actor(isolated_database)
    assert send("GET", "/api/auth/me", other)[0] == 200


def test_chunked_body_rejected_before_application(monkeypatch):
    monkeypatch.setattr(security, "rates", security.RequestRates())
    monkeypatch.setenv("API_JSON_MAX_BYTES", "5")
    called = []
    messages = []

    async def application(scope, receive, send):
        called.append(True)

    chunks = iter([{"type": "http.request", "body": b"123", "more_body": True},
                   {"type": "http.request", "body": b"456", "more_body": False}])

    async def receive():
        return next(chunks)

    async def transmit(message):
        messages.append(message)

    asyncio.run(security.RequestSecurity(application)({"type": "http", "method": "POST",
        "path": "/api/anything", "headers": [], "client": ("test", 1)}, receive, transmit))
    assert not called and messages[0]["status"] == 413


def test_request_admission_bounded_concurrency_and_source_budget(monkeypatch):
    monkeypatch.setattr(security, "rates", security.RequestRates())
    monkeypatch.setenv("API_MAX_CONCURRENT_REQUESTS", "1")
    monkeypatch.setenv("API_SOURCE_PER_MINUTE", "2")
    monkeypatch.setenv("API_QUERY_MAX_BYTES", "8")

    async def exercise():
        from starlette.responses import JSONResponse
        entered = asyncio.Event()
        release = asyncio.Event()

        async def application(scope, receive, send):
            entered.set()
            await release.wait()
            await JSONResponse({"ok": True})(scope, receive, send)

        wrapped = security.RequestSecurity(application)

        async def invoke(source="one", method="GET", query=b"", headers=()):
            events = []

            async def receive():
                return {"type": "http.request", "body": b"", "more_body": False}

            async def send(message):
                events.append(message)

            await wrapped({"type": "http", "method": method, "path": "/api/test", "query_string": query,
                           "headers": list(headers), "client": (source, 1)}, receive, send)
            return events[0]["status"], dict(events[0]["headers"])

        first = asyncio.create_task(invoke())
        await asyncio.wait_for(entered.wait(), 5)
        status, headers = await invoke("another")
        assert status == 429 and headers[b"retry-after"] == b"60"
        release.set()
        assert (await first)[0] == 200
        assert (await invoke())[0] == 200
        assert (await invoke())[0] == 429
        assert (await invoke("another", query=b"too-long-query"))[0] == 414
        assert (await invoke("another", "POST", headers=[(b"content-length", b"invalid")]))[0] == 400
        assert (await invoke("another"))[0] == 200
        monkeypatch.setattr(security, "rates", security.RequestRates())
        monkeypatch.setenv("API_GLOBAL_PER_MINUTE", "1")
        assert (await invoke("first"))[0] == 200
        assert (await invoke("second"))[0] == 429

    asyncio.run(exercise())


def test_upload_binary_encoding_and_path_boundaries(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "STORAGE", tmp_path / "private")
    config.STORAGE.mkdir()
    for filename, payload, expected in (("model.joblib", b"unsafe", 415),
                                         ("unknown.csv", b"header\n\x81\n", 422),
                                         ("../escape.csv", b"x\n1\n", 422)):
        assert upload(filename, payload)[0] == expected
    assert list(config.STORAGE.iterdir()) == []
    outside = tmp_path / "outside"
    outside.mkdir()
    payload = b"not a serialized model"
    (outside / "model.joblib").write_bytes(payload)
    with pytest.raises(DatasetError, match="trusted workspace"):
        evaluation_service.verified_artifact(outside, {"artifact": sha256(payload).hexdigest()})
    folder = config.STORAGE / "artifact"
    folder.mkdir()
    (folder / "model.joblib").write_bytes(payload)
    assert evaluation_service.verified_artifact(folder, {"artifact": sha256(payload).hexdigest()}) == payload
    with pytest.raises(DatasetError, match="checksum"):
        evaluation_service.verified_artifact(folder, {"artifact": "0"*64})


def test_storage_pressure_prevents_publication(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "STORAGE", tmp_path)
    monkeypatch.setenv("API_MIN_FREE_STORAGE_BYTES", str(10**18))
    status, _, _ = upload("valid.csv", b"x\n1\n")
    assert status == 507
    assert not list(tmp_path.iterdir())


def test_symlink_cannot_substitute_fitted_model(monkeypatch, tmp_path):
    private = tmp_path / "private"
    private.mkdir()
    monkeypatch.setattr(config, "STORAGE", private)
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"untrusted input")
    link = private / "model.joblib"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("Filesystem does not permit creating a test symbolic link.")
    with pytest.raises(DatasetError, match="trusted workspace"):
        evaluation_service.verified_artifact(private, {"artifact": sha256(outside.read_bytes()).hexdigest()})


def test_production_configuration_rejects_unsafe_defaults(monkeypatch):
    monkeypatch.setenv("PIPELINEX_ENV", "production")
    monkeypatch.setenv("BACKEND_CORS_ORIGINS", "http://example.test")
    with pytest.raises(ValueError):
        security.origins()
    monkeypatch.setenv("BACKEND_CORS_ORIGINS", "https://example.test")
    assert security.origins() == ["https://example.test"]
    monkeypatch.setenv("BACKEND_CORS_ORIGINS", "https://@example.test")
    with pytest.raises(ValueError):
        security.origins()
    monkeypatch.setenv("BACKEND_CORS_ORIGINS", "https://example.test")
    monkeypatch.setenv("PIPELINEX_ALLOWED_HOSTS", "*")
    with pytest.raises(ValueError):
        security.allowed_hosts()
    monkeypatch.setenv("PIPELINEX_ALLOWED_HOSTS", "api.example.test")
    monkeypatch.setenv("PIPELINEX_LOCAL_HTTP", "1")
    with pytest.raises(ValueError):
        security.allowed_hosts()
    monkeypatch.setenv("PIPELINEX_LOCAL_HTTP", "0")
    assert security.allowed_hosts() == ["api.example.test"]
    from backend.database.connection import settings
    monkeypatch.setenv("PIPELINEX_MONGO_URI", "mongodb://127.0.0.1:27017")
    with pytest.raises(DatasetError, match="authenticated production database"):
        settings()
