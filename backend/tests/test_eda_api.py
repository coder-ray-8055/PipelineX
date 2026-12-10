import hashlib
import io
import json
import re
from xml.etree import ElementTree

from PIL import Image
import pytest

from backend.core import config
from backend.services import eda_service
from backend.tests.test_cleaning_api import approval, fixture_file, post, prepare
from backend.tests.test_data_intelligence import workbook_bytes
from backend.tests.test_datasets_api import profile, request


@pytest.fixture(autouse=True)
def private_storage(monkeypatch, tmp_path):
    monkeypatch.setattr(config, "STORAGE", tmp_path)


def test_versions_cache_downloads_and_cleanup():
    path, folder, original = fixture_file()
    plan, preview = prepare(path, [{"method": "duplicate_first"}])
    status, cleaned, _ = post(path + "/cleaning/apply", approval(plan, preview, confirm_removal=True))
    assert status == 201
    original_route = path + "/versions/" + plan["source_version"] + "/eda"
    clean_route = path + "/versions/" + cleaned["id"] + "/eda"
    _, first, _ = post(original_route, {})
    _, second, _ = post(clean_route, {})
    assert first["rows"] == 12 and second["rows"] == 11 and first["id"] != second["id"]
    assert post(original_route, {})[1] == first
    assert request("GET", original_route + "?analysis_id=" + first["id"])[1] == first
    assert request("GET", clean_route + "?analysis_id=" + first["id"])[0] == 409
    assert post(original_route, {"min_pairs": 9})[1]["id"] != first["id"]
    query = "?analysis_id=" + first["id"]
    chart = post(original_route + "/charts" + query, {"kind": "histogram", "columns": ["revenue"], "bins": 5})[1]
    assert chart["details"]["mean"] == pytest.approx(260)
    assert sum(row["value"] for row in chart["data"]) == 12
    download = original_route + "/charts/" + chart["id"] + "/download" + query
    status, bitmap, headers = request("GET", download + "&format=png", raw=True)
    assert status == 200 and headers[b"content-type"] == b"image/png"
    assert Image.open(io.BytesIO(bitmap)).size == (1260, 728)
    status, vector, headers = request("GET", download + "&format=svg", raw=True)
    assert status == 200 and ElementTree.fromstring(vector).tag.endswith("svg")
    assert b"<!DOCTYPE" not in vector and not re.search(rb"<script|javascript:", vector, re.I)
    assert request("GET", original_route + "/charts/invalid" + query)[0] == 404
    assert (folder / "original").read_bytes() == original
    assert (folder / "eda").exists()
    assert request("DELETE", path)[0] == 204 and not folder.exists()


def test_target_changes_invalidate_cache_and_deferred_rules_are_never_run():
    raw = b"a,b\n1,2\n2,4\n3,\n4,8\n5,10\n"
    path, folder, original = fixture_file(data=raw)
    active = request("GET", path + "/versions")[1]["active"]
    route = path + "/versions/" + active + "/eda"
    before = post(route, {})[1]
    assert post(path + "/cleaning/target", {"source_version": active, "column": "a", "goal": "number"})[0] == 200
    assert request("GET", route + "?analysis_id=" + before["id"])[0] == 409
    new = post(route, {})[1]
    assert new["protected_columns"] == ["a"]
    assert post(route + "/charts?analysis_id=" + new["id"], {"kind": "scatter", "columns": ["a","b"]})[0] == 403
    plan, preview = prepare(path, [{"method": "fill_mean", "columns": ["b"]}])
    status, version, _ = post(path + "/cleaning/apply", approval(plan, preview))
    assert status == 201
    snapshot = folder / "versions" / (version["id"] + ".json")
    digest = hashlib.sha256(snapshot.read_bytes()).digest()
    explored = post(path + "/versions/" + version["id"] + "/eda", {"goal": "number"})[1]
    assert explored["missing_records"] == 1
    assert hashlib.sha256(snapshot.read_bytes()).digest() == digest
    assert json.loads(snapshot.read_bytes())["deferred"][0]["method"] == "fill_mean"
    assert (folder / "original").read_bytes() == original


def test_workbook_scope_and_cache_eviction(monkeypatch):
    path, folder, _ = fixture_file("example.xlsx", workbook_bytes())
    assert profile(path, sheet="Labels")[0] == 200
    label_version = request("GET", path + "/versions?sheet=Labels")[1]["active"]
    number_version = request("GET", path + "/versions?sheet=Numbers")[1]["active"]
    route = path + "/versions/" + label_version + "/eda"
    first = post(route + "?sheet=Labels", {})[1]
    assert first["rows"] == 1 and first["sheet"] == "Labels"
    assert post(route + "?sheet=Numbers", {})[0] == 404
    monkeypatch.setattr(eda_service, "CACHE_COUNT", 1)
    second = post(path + "/versions/" + number_version + "/eda?sheet=Numbers", {})[1]
    assert second["rows"] == 2 and second["sheet"] == "Numbers"
    assert len(list((folder / "eda").glob("*.json"))) == 1
    assert request("GET", route + "?sheet=Labels&analysis_id=" + first["id"])[0] == 404


def test_historical_target_aliases_are_also_protected():
    path, _, _ = fixture_file(data=b"a,b\n1,2\n2,4\n3,6\n4,8\n5,10\n")
    source = request("GET", path + "/versions")[1]["active"]
    assert post(path + "/cleaning/target", {"source_version": source, "column": "a", "goal": "number"})[0] == 200
    plan, preview = prepare(path, [{"method": "rename", "columns": ["a"], "name": "label"}])
    status, version, _ = post(path + "/cleaning/apply", approval(plan, preview, confirm_target=True))
    assert status == 201 and version["target"] == "label"
    for version_id, target in ((source, "a"), (version["id"], "label")):
        route = path + "/versions/" + version_id + "/eda"
        result = post(route, {})[1]
        assert target in result["protected_columns"]
        assert post(route + "/charts?analysis_id=" + result["id"], {"kind": "scatter", "columns": [target, "b"]})[0] == 403


def test_large_scatter_and_exported_svg_text_is_escaped():
    raw = ("x,y\n" + "".join(f"{i},{i * 3}\n" for i in range(1500))).encode()
    path, _, _ = fixture_file(data=raw)
    source = request("GET", path + "/versions")[1]["active"]
    result = post(path + "/versions/" + source + "/eda", {})[1]
    scatter = next(chart for chart in result["charts"] if chart["config"]["kind"] == "scatter")
    assert scatter["sampled"] and len(scatter["data"]) == 600
    assert scatter["observations"] == 1500 and scatter["details"]["coefficient"] == pytest.approx(1)

    from backend.engines.eda.chart_exporter import export
    vector = export({**scatter, "title": '<script>& "test"</script>'}, "svg")
    tree = ElementTree.fromstring(vector)
    assert not any(element.tag.endswith("}script") for element in tree.iter())
    assert "&lt;script&gt;&amp;" in vector.decode()
