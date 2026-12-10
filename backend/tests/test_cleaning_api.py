import json

import pytest

from backend.core import config
from backend.services import dataset_service
from backend.tests.test_data_intelligence import SAMPLE, workbook_bytes
from backend.tests.test_datasets_api import profile, request, upload


@pytest.fixture(autouse=True)
def private_storage(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "STORAGE", tmp_path)


def post(path, body):
    return request("POST", path, body=json.dumps(body).encode(), content_type="application/json")


def fixture_file(name="sales.csv", data=None):
    raw = SAMPLE.read_bytes() if data is None else data
    status, item, _ = upload(name, raw)
    assert status == 201
    return "/api/datasets/" + item["id"], config.STORAGE / item["id"], raw


def prepare(path, operations, **context):
    review = request("GET", path + "/cleaning/recommendations")[1]
    plan = {"source_version": review["active"], "sheet": review["sheet"], "operations": operations, **context}
    status, preview, _ = post(path + "/cleaning/preview", plan)
    assert status == 200, preview
    return plan, preview


def approval(plan, preview, **fields):
    return {**plan, "approved": True, "preview_token": preview["preview_token"], **fields}


def test_apply_approval_stale_preview_restore_and_delete():
    path, folder, raw = fixture_file()
    operations = [{"method": "duplicate_first"}, {"method": "fill_constant", "columns": ["note"], "value": "Not recorded"},
                  {"method": "trim", "columns": ["status"]}]
    plan, preview = prepare(path, operations)
    assert sorted(p.name for p in folder.iterdir()) == ["metadata.json", "original"]
    assert preview["after"]["quality"] == 99.32 and preview["before"]["quality"] == 95.42
    assert preview["requires_removal"] and any(example["before"] is None for example in preview["examples"])
    assert post(path + "/cleaning/apply", approval(plan, preview, approved=False))[0] == 422
    assert post(path + "/cleaning/apply", approval(plan, preview))[0] == 422
    changed = {**plan, "operations": operations[:-1]}
    assert post(path + "/cleaning/apply", approval(changed, preview, confirm_removal=True))[0] == 409
    status, version, _ = post(path + "/cleaning/apply", approval(plan, preview, confirm_removal=True))
    assert status == 201 and version["summary"]["quality"] == 99.32
    assert version["parent"] == plan["source_version"] and version["comparison"]["examples"] == []
    assert post(path + "/cleaning/apply", approval(plan, preview, confirm_removal=True))[0] == 409
    version_path = path + "/versions/" + version["id"]
    assert request("GET", version_path + "/preview?offset=2&limit=1")[1]["rows"][0][5] == "Not recorded"
    assert request("GET", version_path + "/profile")[1]["rows"] == 11
    assert request("GET", path + "/versions/bad")[0] == 404
    assert request("GET", "/api/datasets/bad/versions")[0] == 404
    restored = post(path + "/versions/" + version["parent"] + "/restore", {"source_version": version["id"]})[1]
    assert restored["active"] and restored["summary"]["rows"] == 12
    assert len(request("GET", path + "/versions")[1]["versions"]) == 2
    assert post(path + "/cleaning/apply", approval(plan, preview, confirm_removal=True))[0] == 409
    events = request("GET", path + "/history")[1]
    assert [event["action"] for event in events] == ["restore", "apply"]
    assert "Not recorded" not in json.dumps(events)
    assert (folder / "original").read_bytes() == raw
    assert request("DELETE", path)[0] == 204 and not folder.exists()


def test_atomic_manifest_failure_and_version_limit(monkeypatch):
    path, folder, raw = fixture_file()
    plan, preview = prepare(path, [{"method": "trim", "columns": ["status"]}])
    original_write = dataset_service.write_json

    def fail_manifest(path, data):
        if path.name.startswith("cleaning-"):
            raise OSError("simulated atomic write failure")
        original_write(path, data)

    with monkeypatch.context() as patch:
        patch.setattr(dataset_service, "write_json", fail_manifest)
        assert post(path + "/cleaning/apply", approval(plan, preview))[0] == 500
    assert list((folder / "versions").glob("*.json")) == []
    assert request("GET", path + "/versions")[1]["active"] == plan["source_version"]
    assert (folder / "original").read_bytes() == raw
    assert post(path + "/cleaning/apply", approval(plan, preview))[0] == 201
    monkeypatch.setattr(config, "MAX_VERSIONS", 1)
    second, second_preview = prepare(path, [{"method": "lower", "columns": ["status"]}])
    assert post(path + "/cleaning/apply", approval(second, second_preview))[0] == 409
    assert len(request("GET", path + "/versions")[1]["versions"]) == 2


def test_prediction_label_is_protected_and_rules_are_deferred():
    path, _, _ = fixture_file(data=b"revenue,units\n100,1\n200,\n300,3\n")
    review = request("GET", path + "/cleaning/recommendations?goal=number")[1]
    assert post(path + "/cleaning/target", {"source_version": review["active"], "column": "revenue", "goal": "number"})[0] == 200
    plan, preview = prepare(path, [{"method": "fill_mean", "columns": ["units"]}])
    assert preview["deferred"] == [{"method": "fill_mean", "columns": ["units"], "rows": [], "value": None,
        "replacements": [], "name": None, "input_format": None, "output_format": None, "minimum": None, "maximum": None}]
    assert preview["before"] == preview["after"] and preview["changed_cells"] == 0
    status, result, _ = post(path + "/cleaning/apply", approval(plan, preview))
    assert status == 201 and result["summary"]["missing"] == 1
    rename, change = prepare(path, [{"method": "rename", "columns": ["revenue"], "name": "outcome"}])
    assert change["requires_target"]
    assert post(path + "/cleaning/apply", approval(rename, change))[0] == 422
    status, version, _ = post(path + "/cleaning/apply", approval(rename, change, confirm_target=True))
    assert status == 201 and version["target"] == "outcome"


def test_workbook_versions_are_isolated_by_sheet():
    path, folder, raw = fixture_file("sample.xlsx", workbook_bytes())
    assert profile(path, sheet="Labels")[0] == 200
    plan, preview = prepare(path, [{"method": "upper", "columns": ["label"]}])
    status, version, _ = post(path + "/cleaning/apply", approval(plan, preview))
    assert status == 201
    route = path + "/versions/" + version["id"]
    assert request("GET", route + "/preview?sheet=Labels")[1]["rows"] == [["CAFÉ"]]
    assert request("GET", route + "?sheet=Numbers")[0] == 404
    assert request("GET", path + "/versions?sheet=Numbers")[1]["versions"][0]["summary"]["rows"] == 2
    assert (folder / "original").read_bytes() == raw



def test_cleaning_plan_body_is_bounded():
    path, folder, _ = fixture_file()
    status, error, _ = request("POST", path + "/cleaning/preview", body=b" " * 1_000_001,
                               content_type="application/json")
    assert status == 413 and "too large" in error["detail"]
    assert sorted(p.name for p in folder.iterdir()) == ["metadata.json", "original"]
