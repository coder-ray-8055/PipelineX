import io
import json
import zipfile
from pathlib import Path

import pytest
from openpyxl import Workbook

from backend.core import config
from backend.engines.data_intelligence.loader import DatasetError, load
from backend.engines.data_intelligence.profiler import analyze
from backend.engines.data_intelligence.quality import score

SAMPLE = Path(__file__).resolve().parents[2] / "examples/sample-sales.csv"


def workbook_bytes():
    book = Workbook()
    book.active.title = "Numbers"
    book.active.append(["ID", "Value", "Formula"])
    book.active.append([7, 1, "=2+2"])
    book.active["A2"].number_format = "0000"
    book.active.append([8, 3, None])
    book.active["A3"].number_format = "0000"
    other = book.create_sheet("Labels")
    other.append(["label"])
    other.append(["Café"])
    stream = io.BytesIO()
    book.save(stream)
    return stream.getvalue()


def test_sample_metrics_and_findings():
    frame, _, _ = load(SAMPLE.read_bytes(), ".csv")
    result = analyze(frame, "number")
    assert (result["rows"], result["column_count"], result["total_cells"]) == (12, 8, 96)
    assert (result["missing_cells"], result["repeated_rows"]) == (2, 1)
    assert result["quality"]["overall"] == 95.42
    columns = {col["name"]: col for col in result["columns"]}
    assert columns["record_id"]["role"] == "identifier"
    assert columns["record_id"]["parsed_type"] == "str"
    assert columns["record_id"]["examples"][0] == "0001"
    assert columns["revenue"]["numeric"]["mean"] == pytest.approx(3120 / 12)
    assert columns["revenue"]["numeric"]["median"] == 155
    assert columns["units"]["role"] == "unknown"
    assert columns["check_date"]["role"] == "date"
    assert columns["source"]["constant"]
    issue_types = {item["type"] for item in result["issues"]}
    assert {"missing", "repeated", "constant", "identifier", "mixed", "whitespace", "category_format", "date_format", "unusual"} <= issue_types
    assert next(item for item in result["issues"] if item["type"] == "unusual")["count"] == 1
    assert {item["issue"] for item in result["recommendations"]} == issue_types
    assert result["suggestions"][0]["column"] == "revenue"
    assert "record_id" not in {item["column"] for item in result["suggestions"]}
    assert analyze(frame, "understand")["suggestions"] == []
    assert "status" in {item["column"] for item in analyze(frame, "category")["suggestions"]}
    json.dumps(result, allow_nan=False)


def test_numerical_and_serialization():
    frame, _, _ = load(b"x,empty,constant,big,one\n1,,X,1e308,7\n3,,X,1e308,\n5,,X,1e308,\n", ".csv")
    result = analyze(frame, "number")
    numerical, empty, constant, large, one = result["columns"]
    assert numerical["role"] == "number"  # Unique numbers alone do not imply identifiers.
    assert numerical["numeric"] == dict(minimum=1, maximum=5, mean=3, median=3, standard_deviation=2, q1=2, q3=4, skewness=0)
    assert empty["missing"] == 3 and empty["unique"] == 0 and not empty["constant"]
    assert constant["constant"] and constant["frequent"] == [{"value": "X", "count": 3}]
    assert large["numeric"]["mean"] is None
    assert one["numeric"]["standard_deviation"] is None
    json.dumps(result, allow_nan=False)
    clean, _, _ = load(b"x,y\n1,2\n2,3\n", ".csv")
    assert analyze(clean, "understand")["quality"]["overall"] == 100


def test_frequency_aggregation_preserves_exact_counts_types_and_statistics():
    import pandas as pd
    frame = pd.DataFrame({
        "category": [" Café ", "café", "A", "A", " Café ", "café", "B", None],
        "numeric": ["2", "4", "2", "4", "2", "4", "2", None],
        "date": ["2024-01-01"]*6+["2024-99-99", "01/02/2024"],
        "mixed": [True, 1, "1", False, 0, "0", True, 1],
    }, dtype=object)
    result = analyze(frame, "number")
    category, numeric, dates, mixed = result["columns"]
    assert category["examples"] == [" Café ", "café", "A", "B"]
    assert category["frequent"] == [{"value":" Café ","count":2},{"value":"café","count":2},
                                     {"value":"A","count":2},{"value":"B","count":1}]
    assert numeric["numeric"]["mean"] == pytest.approx(20/7)
    assert numeric["numeric"]["median"] == 2
    assert dates["role"] == "date" and dates["unique"] == 3
    assert mixed["unique"] == 6 and mixed["parsed_type"] == "bool, int, str"
    findings = {(item["columns"][0], item["type"]):item for item in result["issues"] if item["columns"]}
    assert findings[("category","whitespace")]["count"] == 2
    assert findings[("category","category_format")]["count"] == 4
    assert findings[("date","date_format")]["details"]["unreadable"] == 1
    assert findings[("date","date_format")]["details"]["formats"] == 2


def test_duplicate_count_keeps_exact_typed_row_identity():
    import pandas as pd
    rows = [["1", None], ["1", None], [1, None], [True, None],
            ["1", float("nan")], ["1", float("nan")], [1, None]]
    assert analyze(pd.DataFrame(rows, columns=["value", "missing"], dtype=object), "understand")["repeated_rows"] == 3


def test_scoring_weights_and_unavailable_dimensions():
    result = score(10, 40, 4, 2, {"completeness": 3, "uniqueness": 1})
    assert result["overall"] == 87.5
    assert result["dimensions"] == {"completeness": 90, "uniqueness": 80}
    assert result["weights"] == {"completeness": .75, "uniqueness": .25}
    assert set(result["unavailable"]) == {"validity", "consistency"}
    with pytest.raises(ValueError):
        score(10, 40, 4, 2, {"completeness": -1, "uniqueness": 1})


@pytest.mark.parametrize("encoding,expected", [("utf-8", "utf-8-sig"), ("cp1252", "cp1252"), ("utf-16", "utf-16")])
def test_delimiter_and_encodings(encoding, expected):
    table, _, parser = load("id;name\n0001;Café\n".encode(encoding), ".csv")
    assert parser == {"encoding": expected, "delimiter": ";"}
    assert table.iloc[0].tolist() == ["0001", "Café"]


@pytest.mark.parametrize("content", [b"", b"header\n", b"x,y\n1\n", b'x,y\n"unfinished,2', b"PK\x03\x04fake"])
def test_reject_bad_csv(content):
    with pytest.raises(DatasetError):
        load(content, ".csv")


def test_sheet_selection_and_cached_values():
    data = workbook_bytes()
    frame, names, _ = load(data, ".xlsx", discover=True)
    assert frame is None and names == ["Numbers", "Labels"]
    chosen, _, parser = load(data, ".xlsx", "Numbers")
    assert chosen.iloc[0].tolist() == ["0007", 1, None]
    assert parser["sheet"] == "Numbers"
    second, _, _ = load(data, ".xlsx", "Labels")
    assert second.iloc[0, 0] == "Café"
    with pytest.raises(DatasetError):
        load(data, ".xlsx", "Missing")


def test_archive_and_processing_bounds(monkeypatch):
    with pytest.raises(DatasetError):
        load(b"not excel", ".xlsx")
    archive_bytes = io.BytesIO()
    with zipfile.ZipFile(archive_bytes, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("xl/workbook.xml", "X" * 1_100_000)
    with pytest.raises(DatasetError) as error:
        load(archive_bytes.getvalue(), ".xlsx")
    assert error.value.status == 413
    monkeypatch.setattr(config, "MAX_CELLS", 2)
    with pytest.raises(DatasetError) as error:
        load(b"x,y\n1,2\n3,4\n", ".csv")
    assert error.value.status == 413


def test_high_cardinality_does_not_imply_identifier():
    raw = ("name\n" + "\n".join(f"Label {i}" for i in range(25))).encode()
    result = analyze(load(raw, ".csv")[0], "category")
    assert result["columns"][0]["role"] == "category"
    assert result["columns"][0]["high_cardinality"]
    assert result["suggestions"] == []


