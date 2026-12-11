import json

import joblib
import pytest
from sklearn.exceptions import NotFittedError
from sklearn.utils.validation import check_is_fitted

from backend.core import config
from backend.engines.preprocessing.pipeline import build_pipeline
from backend.tests.test_cleaning_api import approval, fixture_file, post, prepare
from backend.tests.test_datasets_api import request


@pytest.fixture(autouse=True)
def private_storage(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "STORAGE", tmp_path)


def payload(column="amount", **opts):
    return {"target": "revenue", "task": "regression", "confirmed": True,
            "features": [{"column": column, "scaling": "standard"}], **opts}


def fixture():
    return fixture_file(data=b"record_id,amount,revenue,area\n001,10,20,A\n002,20,40,B\n003,30,60,A\n004,40,80,B\n005,50,100,C\n006,60,120,B\n007,70,140,A\n008,80,160,C\n")


def endpoint(path, version):
    return path + "/versions/" + version + "/preprocessing"


def test_private_artifacts_version_scope_and_cleanup():
    path, folder, raw = fixture()
    source = request("GET", path + "/versions")[1]["active"]
    root = endpoint(path, source)
    status, guidance, _ = request("GET", root + "/recommendations")
    assert status == 200 and guidance["audit"]["eligible"]
    assert next(x for x in guidance["recommendations"] if x["column"] == "record_id")["include"] is False
    status, report, _ = post(root, payload())
    assert status == 201 and report["split"]["train_rows"] == 6 and report["split"]["test_rows"] == 2
    assert report["feature_lineage"][0]["original_column"] == "amount"
    local = folder / "preprocessing" / report["id"]
    spec = json.loads((local / "spec.json").read_text(encoding="utf-8"))
    with pytest.raises(NotFittedError):
        check_is_fitted(build_pipeline(spec["plan"]["features"]))
    artifact = joblib.load(local / "fitted.joblib")  # Test-created artifact only.
    assert len(artifact["partition"]["train_indices"]) == 6
    assert request("GET", root + "/" + report["id"])[1] == report
    assert request("GET", root)[1][0]["id"] == report["id"]
    assert request("GET", root + "/invalid")[0] == 404
    assert request("POST", root, body=b"{}", content_type="application/json")[0] == 422
    assert (folder / "original").read_bytes() == raw
    assert request("DELETE", path)[0] == 204 and not folder.exists()


def test_cleaning_audit_rejects_globally_learned_and_row_changing_ancestors():
    path, folder, original = fixture_file(data=b"amount,revenue\n1,2\n,4\n3,6\n4,8\n5,10\n6,12\n")
    plan, preview = prepare(path, [{"method": "fill_mean", "columns": ["amount"]}])
    status, filled, _ = post(path + "/cleaning/apply", approval(plan, preview))
    assert status == 201
    plan, preview = prepare(path, [{"method": "rename", "columns": ["amount"], "name": "input"}])
    _, renamed, _ = post(path + "/cleaning/apply", approval(plan, preview))
    root = endpoint(path, renamed["id"])
    audit = request("GET", root + "/recommendations")[1]["audit"]
    assert not audit["eligible"] and audit["lineage"]["input"] == "amount"
    assert [item["method"] for item in audit["operations"]] == ["fill_mean", "rename"]
    assert post(root, payload("input", mode="clean"))[0] == 409
    assert not (folder / "preprocessing").exists()
    assert (folder / "original").read_bytes() == original


def test_structural_versions_and_deferred_rules_remain_unfitted():
    path, folder, _ = fixture()
    original = request("GET", path + "/versions")[1]["active"]
    assert post(path + "/cleaning/target", {"source_version": original, "column": "revenue", "goal": "number"})[0] == 200
    plan, preview = prepare(path, [{"method": "fill_mean", "columns": ["amount"]},
                                   {"method": "rename", "columns": ["area"], "name": "region"}])
    _, saved, _ = post(path + "/cleaning/apply", approval(plan, preview))
    root = endpoint(path, saved["id"])
    snapshot = folder / "versions" / (saved["id"] + ".json")
    exact = snapshot.read_bytes()
    status, preview, _ = post(root, payload("amount", mode="custom"))
    assert status == 201
    assert preview["audit"]["deferred"][0]["method"] == "fill_mean"
    assert preview["transformations"][0]["imputation"] == "median"
    assert preview["audit"]["lineage"]["region"] == "area" and exact == snapshot.read_bytes()
    run_id = preview["id"]
    assert request("GET", endpoint(path, original) + "/" + run_id)[0] == 404
    assert request("DELETE", root + "/" + run_id)[0] == 204
    assert request("GET", root)[1] == []
    assert post(root, payload())[0] == 422



def test_preparation_target_protects_eda_even_after_preview_removal():
    path, _, _ = fixture()
    version = request("GET", path + "/versions")[1]["active"]
    route = endpoint(path, version)
    eda = path + "/versions/" + version + "/eda"
    _, before, _ = post(eda, {})
    assert "revenue" not in before["protected_columns"]
    status, preview, _ = post(route, payload())
    assert status == 201
    assert request("DELETE", route + "/" + preview["id"])[0] == 204
    assert request("GET", eda + "?analysis_id=" + before["id"])[0] == 409
    _, after, _ = post(eda, {})
    assert "revenue" in after["protected_columns"]
    status, result, _ = post(eda + "/charts?analysis_id=" + after["id"], {
        "kind": "scatter", "columns": ["amount", "revenue"]})
    assert status == 403 and "future prediction" in result["detail"]
