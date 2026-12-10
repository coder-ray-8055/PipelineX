import csv
import io

import pandas as pd
import pytest
from openpyxl import load_workbook

from backend.engines.cleaning.executor import execute
from backend.engines.data_intelligence.loader import DatasetError, load
from backend.schemas.cleaning import Plan
from backend.services.dataset_exports import export_frame


def apply(frame, *operations, goal="understand", target=None):
    return execute(frame, Plan(source_version="test", goal=goal, operations=list(operations)), target,
                   {"completeness": .6, "uniqueness": .4})


def typed(rows, columns):
    return pd.DataFrame(rows, columns=columns, dtype=object)


def test_fills_preserve_zero_false_empty_text_and_all_missing():
    frame = typed([[0, False, "", None], [4, True, "X", None], [None, None, None, None]], ["n", "b", "s", "empty"])
    output, _, comparison, _ = apply(
        frame, {"method": "fill_mean", "columns": ["n"]},
        {"method": "fill_constant", "columns": ["b"], "value": False},
        {"method": "fill_constant", "columns": ["s"], "value": "Y"},
        {"method": "fill_constant", "columns": ["empty"], "value": "X"})
    assert output.iloc[-1].tolist() == [2.0, False, "Y", "X"]
    assert output.iloc[0].tolist() == [0, False, "", "X"]
    assert comparison["changed_cells"] == 6
    assert frame.iloc[-1].tolist() == [None] * 4
    with pytest.raises(DatasetError, match="no values"):
        apply(frame, {"method": "fill_mode", "columns": ["empty"]})
    with pytest.raises(DatasetError, match="numerical"):
        apply(frame, {"method": "fill_median", "columns": ["s"]})
    with pytest.raises(DatasetError, match="number"):
        apply(frame, {"method": "fill_constant", "columns": ["n"], "value": "words"})


def test_duplicate_groups_and_selected_records():
    frame = typed([["001", "North"], ["001", "North"], ["001", "South"], ["002", "East"]], ["id", "region"])
    first, _, result, _ = apply(frame, {"method": "duplicate_first"})
    assert first.index.tolist() == [1, 3, 4] and result["removed_rows"] == 1
    last, _, _, _ = apply(frame, {"method": "duplicate_last"})
    assert last.index.tolist() == [2, 3, 4]
    selected, _, result, _ = apply(frame, {"method": "duplicate_selected", "columns": ["id"], "rows": [1, 3]})
    assert selected.index.tolist() == [2, 4] and result["requires_removal"]
    assert "other columns" in result["warnings"][0]
    with pytest.raises(DatasetError):
        apply(frame, {"method": "duplicate_selected", "rows": [1, 2]})


def test_order_and_combined_effects_are_net_changes():
    frame = typed([["  Café  ville ", "001"], ["CAFÉ VILLE", "002"]], ["city", "record_id"])
    output, _, result, _ = apply(frame,
        {"method": "trim", "columns": ["city"]}, {"method": "collapse_spaces", "columns": ["city"]},
        {"method": "upper", "columns": ["city"]}, {"method": "duplicate_first", "columns": ["city"]})
    assert output.iloc[0].tolist() == ["CAFÉ VILLE", "001"]
    assert result["changed_cells"] == 1 and sum(item["changed_cells"] for item in result["effects"]) == 3
    assert result["removed_rows"] == 1
    with pytest.raises(DatasetError, match="record identifier"):
        apply(frame, {"method": "to_number", "columns": ["record_id"]})


def test_mappings_and_failed_conversions():
    frame = typed([[" Café ", "yes", "02/03/2026", "12"], ["Café", "No", "31/02/2026", "oops"]], ["name", "active", "date", "value"])
    output, _, result, _ = apply(frame,
        {"method": "trim", "columns": ["name"]},
        {"method": "replace_categories", "columns": ["name"], "replacements": [{"source": "Café", "value": "Café Nord"}]},
        {"method": "to_boolean", "columns": ["active"], "replacements": [{"source": "yes", "value": True}, {"source": "No", "value": False}]},
        {"method": "format_date", "columns": ["date"], "input_format": "%d/%m/%Y", "output_format": "%Y-%m-%d"},
        {"method": "to_number", "columns": ["value"]})
    assert output.iloc[0].tolist() == ["Café Nord", True, "2026-03-02", 12]
    assert output.iloc[1].tolist() == ["Café Nord", False, "31/02/2026", "oops"]
    assert [item["failed"] for item in result["effects"]][-2:] == [1, 1]
    with pytest.raises(DatasetError):
        apply(frame, {"method": "parse_date", "columns": ["date"]})


def test_unusual_explicit_changes_and_fixed_limits():
    frame = typed([[n] for n in [1, 2, 3, 4, 5, 6, 7, 100]], ["value"])
    result, _, _, _ = apply(frame, {"method": "replace_unusual", "columns": ["value"], "rows": [8], "value": 10},
                           {"method": "fixed_limits", "columns": ["value"], "minimum": 2, "maximum": 8})
    assert result.value.tolist() == [2, 2, 3, 4, 5, 6, 7, 8]
    result, _, _, _ = apply(frame, {"method": "drop_unusual", "columns": ["value"], "rows": [8]})
    assert result.value.tolist() == list(range(1, 8))
    with pytest.raises(DatasetError):
        apply(frame, {"method": "drop_unusual", "columns": ["value"], "rows": [1]})


def test_column_operations_and_prediction_protection():
    frame = typed([[None, "yes", "x"], [2, None, "y"]], ["n", "label", "extra"])
    output, _, result, target = apply(frame, {"method": "rename", "columns": ["label"], "name": "outcome"},
        {"method": "drop_columns", "columns": ["extra"]}, {"method": "reorder", "columns": ["outcome", "n"]},
        {"method": "fill_median", "columns": ["n"]}, goal="category", target="label")
    assert list(output.columns) == ["outcome", "n"] and output.iloc[0, 1] is None
    assert target == "outcome" and result["requires_target"] and result["requires_removal"]
    assert result["deferred"] == [{"method": "fill_median", "columns": ["n"]}]
    assert result["renamed_columns"] == {"label": "outcome"}
    for method in ("fill_mode", "fill_mean", "clip_iqr"):
        with pytest.raises(DatasetError, match="prediction labels"):
            apply(frame, {"method": method, "columns": ["label"]}, goal="category", target="label")
    with pytest.raises(DatasetError, match="Confirm"):
        apply(frame, {"method": "fill_mean", "columns": ["n"]}, goal="number")
    with pytest.raises(DatasetError):
        apply(frame, {"method": "rename", "columns": ["n"], "name": "extra"})
    with pytest.raises(DatasetError):
        apply(frame, {"method": "drop_columns", "columns": list(frame.columns)})


def test_formula_safe_downloads_preserve_unicode_and_codes():
    frame = typed([["001", "Café", "=1+1"], ["002", None, "\t@SUM(A1)"]], ["ID", "nom", "@field"])
    csv_rows = list(csv.reader(io.StringIO(export_frame(frame, "csv").decode("utf-8-sig"))))
    assert csv_rows == [["ID", "nom", "'@field"], ["001", "Café", "'=1+1"], ["002", "", "'\t@SUM(A1)"]]
    with io.BytesIO(export_frame(frame, "xlsx")) as stream:
        workbook = load_workbook(stream, read_only=True)
        assert workbook.active["C2"].data_type == "s"
        assert workbook.active["C2"].value == "=1+1"
        assert workbook.active["A2"].value == "001"
        assert workbook.active["B2"].value == "Café"
        workbook.close()


def test_sample_before_after_matches_phase_two_profile():
    from backend.tests.test_data_intelligence import SAMPLE
    frame = load(SAMPLE.read_bytes(), ".csv")[0]
    final, profile, before_after, _ = apply(frame, {"method": "duplicate_first"},
                                            {"method": "fill_constant", "columns": ["note"], "value": "Not recorded"},
                                            {"method": "trim", "columns": ["status"]})
    assert before_after["before"]["quality"] == 95.42
    assert (before_after["after"]["rows"], before_after["after"]["missing"]) == (11, 1)
    assert profile["quality"]["overall"] == 99.32
    assert before_after["changed_cells"] == 2 and before_after["removed_rows"] == 1
    assert final.loc[3, "note"] == "Not recorded"

