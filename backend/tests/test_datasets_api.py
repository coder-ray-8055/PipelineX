import asyncio
import json

import pytest

from backend.core import config
from backend.main import app
from backend.tests.test_data_intelligence import SAMPLE, workbook_bytes


AUTH_HEADERS = []
PROJECT_ID = None


def request(method, path, *, body=b"", content_type=None, origin=b"http://127.0.0.1:5173", raw=False, auth_headers=None):
    """Exercise FastAPI through ASGI, including real multipart parsing."""
    async def exchange():
        from backend.tests import test_datasets_api as shared
        messages = []
        delivered = False

        async def receive():
            nonlocal delivered
            if delivered:
                await asyncio.Future()
            delivered = True
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message):
            messages.append(message)

        address, _, query = path.partition("?")
        headers = [(b"origin", origin), (b"host", b"localhost:8000")]
        headers.extend(shared.AUTH_HEADERS if auth_headers is None else auth_headers)
        if content_type:
            headers.append((b"content-type", content_type.encode()))
        scope = {"type": "http", "http_version": "1.1", "method": method, "path": address,
                 "query_string": query.encode(), "scheme": "http", "headers": headers,
                 "server": ("localhost", 8000), "client": ("localhost", 1000)}
        await asyncio.wait_for(app(scope, receive, send), timeout=12)
        data = b"".join(item.get("body", b"") for item in messages if item["type"] == "http.response.body")
        return messages[0]["status"], data if raw else (json.loads(data) if data else None), dict(messages[0]["headers"])

    return asyncio.run(exchange())


def upload(name, payload):
    from backend.tests import test_datasets_api as shared
    body = (f'--sample\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\n'
            'Content-Type: application/octet-stream\r\n\r\n').encode() + payload + b'\r\n--sample--\r\n'
    return request("POST", "/api/datasets?project_id="+str(shared.PROJECT_ID), body=body, content_type="multipart/form-data; boundary=sample")


def profile(path, **options):
    return request("POST", path + "/profile", body=json.dumps(options).encode(), content_type="application/json")


@pytest.fixture(autouse=True)
def private_storage(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "STORAGE", tmp_path)


def test_csv_end_to_end_and_delete():
    raw = SAMPLE.read_bytes()
    status, dataset, headers = upload("sales.csv", raw)
    assert status == 201
    assert headers[b"access-control-allow-origin"] == b"http://127.0.0.1:5173"
    folder = config.STORAGE / dataset["id"]
    path = "/api/datasets/" + dataset["id"]
    assert dataset["rows"] == 12 and dataset["size_bytes"] == len(raw)
    assert request("GET", path)[1] == dataset
    assert request("GET", path + "/profile")[0] == 404
    status, report, _ = profile(path, goal="number")
    assert status == 200 and report["quality"]["overall"] == 95.42
    assert request("GET", path + "/profile")[1] == report
    page = request("GET", path + "/preview?offset=2&limit=2")[1]
    assert page["total"] == 12 and [row[0] for row in page["rows"]] == ["0003", "0004"]
    assert page["rows"][0][5] is None
    assert request("GET", path + "/preview?limit=200")[0] == 422
    assert (folder / "original").read_bytes() == raw
    assert request("DELETE", path)[0] == 204
    assert request("GET", path)[0] == 404 and not folder.exists()


def test_excel_needs_sheet_and_can_switch():
    raw = workbook_bytes()
    status, dataset, _ = upload("sales.xlsx", raw)
    assert status == 201 and dataset["sheets"] == ["Numbers", "Labels"] and dataset["rows"] is None
    path = "/api/datasets/" + dataset["id"]
    assert profile(path)[0] == 422
    assert profile(path, sheet="missing")[0] == 422
    report = profile(path, sheet="Numbers")[1]
    assert report["rows"] == 2 and report["preview"]["rows"][0] == ["0007", 1, None]
    report = profile(path, sheet="Labels")[1]
    assert report["preview"]["rows"] == [["Café"]]
    assert request("GET", path)[1]["sheet"] == "Labels"
    assert (config.STORAGE / dataset["id"] / "original").read_bytes() == raw


def test_invalid_requests_leave_no_files(monkeypatch):
    assert upload("note.txt", b"anything")[0] == 415
    assert upload("../unsafe.csv", b"a\n1\n")[0] == 422
    assert upload("empty.csv", b"")[0] == 422
    assert upload("bad.csv", b'a,b\n"unclosed,1')[0] == 422
    assert upload("fake.xlsx", b"a\n1\n")[0] == 422
    monkeypatch.setattr(config, "UPLOAD_BYTES", 4)
    assert upload("large.csv", b"a\n1234\n")[0] == 413
    assert upload("huge.csv", b"x" * 70_000)[0] == 413
    assert request("GET", "/api/datasets/invalid")[0] == 404
    assert request("DELETE", "/api/datasets/invalid")[0] == 404
    assert list(config.STORAGE.iterdir()) == []



def test_cross_origin_writes_are_rejected():
    status, detail, headers = request("POST", "/api/datasets", origin=b"https://example.org")
    assert status == 403
    assert "configured local address" in detail["detail"]
    assert b"access-control-allow-origin" not in headers
    assert list(config.STORAGE.iterdir()) == []


