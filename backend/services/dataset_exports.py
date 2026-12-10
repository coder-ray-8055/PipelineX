"""Export a copy without spreadsheet formula execution."""
import csv
import io
import re

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from backend.engines.data_intelligence.profiler import scalar

from . import version_service as versions
from .dataset_service import LOCK


def csv_value(value):
    value = scalar(value)
    if isinstance(value, str) and (re.match(r"^[\s\ufeff]*[=+\-@]", value) or value.startswith(("\r", "\n", "\t"))):
        return "'" + value
    return value


def export_frame(frame, kind):
    if kind == "csv":
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer)
        writer.writerow(map(csv_value, frame.columns))
        for row in frame.itertuples(index=False, name=None):
            writer.writerow(map(csv_value, row))
        return buffer.getvalue().encode("utf-8-sig")
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Data")

    def cells(row):
        for raw in row:
            value = scalar(raw)
            if isinstance(value, str):
                # XLSX forbids certain XML characters. Preserve all other Unicode.
                value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]", "\ufffd", value)
                cell = WriteOnlyCell(sheet, value=value)
                cell.data_type = "s"
                yield cell
            else:
                yield value

    sheet.append(list(cells(frame.columns)))
    for row in frame.itertuples(index=False, name=None):
        sheet.append(list(cells(row)))
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def download(dataset_id, sheet, version_id, kind):
    with LOCK:
        frame, _ = versions.payload(dataset_id, versions.scope(dataset_id, sheet), version_id)
        return export_frame(frame, kind)

