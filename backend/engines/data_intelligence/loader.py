"""Read bounded spreadsheet data without changing source bytes."""
import csv
import io
import re
import zipfile
from pathlib import PureWindowsPath
from xml.etree.ElementTree import ParseError

import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from backend.core import config


class DatasetError(ValueError):
    def __init__(self, message: str, status: int = 422):
        super().__init__(message)
        self.status = status


def file_extension(name: str) -> str:
    if (not name or len(name) > 200 or re.search(r'[<>:"/\\|?*\x00-\x1f\x7f]', name)
            or name != name.strip() or name.startswith(".")):
        raise DatasetError("Choose a file with a simple filename.")
    extension = PureWindowsPath(name).suffix.lower()
    if extension not in {".csv", ".xlsx"}:
        raise DatasetError("Choose a CSV or XLSX file.", 415)
    return extension


def csv_rows(data: bytes):
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encoding = "utf-16"
    else:
        encoding = "utf-8-sig"
    try:
        content = data.decode(encoding)
    except UnicodeDecodeError:
        if encoding == "utf-16":
            raise DatasetError("This UTF-16 file could not be read.") from None
        encoding = "cp1252"
        try:
            content = data.decode(encoding, errors="strict")
        except UnicodeDecodeError:
            raise DatasetError("This file uses an unsupported text encoding.") from None
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", content):
        raise DatasetError("This file does not look like CSV text.")
    if re.match(r"\s*<(?:!doctype|html|\?xml)\b", content, re.IGNORECASE):
        raise DatasetError("This file does not look like CSV text.")
    try:
        delimiter = csv.Sniffer().sniff(content[:8192], delimiters=",;\t|").delimiter
    except csv.Error:
        # A short first line also works when later lines contain malformed records.
        first_line = content.splitlines()[0] if content.splitlines() else ""
        try:
            delimiter = csv.Sniffer().sniff(first_line, delimiters=",;\t|").delimiter
        except csv.Error:
            delimiter = ","
    return csv.reader(io.StringIO(content, newline=""), delimiter=delimiter, strict=True), {
        "encoding": encoding, "delimiter": delimiter,
    }


def workbook(data: bytes):
    """Reject oversized, active, or unsafe XML archive members before parsing."""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        names = {item.filename for item in entries}
        if not {"[Content_Types].xml", "xl/workbook.xml"} <= names:
            raise DatasetError("This file is not an XLSX workbook.")
        if len(entries) > 500 or len(names) != len(entries) or sum(i.file_size for i in entries) > config.ARCHIVE_BYTES:
            raise DatasetError("This workbook expands beyond the processing limit.", 413)
        for item in entries:
            name = item.filename.lower()
            if item.flag_bits & 1 or any(part in name for part in ("vbaproject", "xl/embeddings/", "xl/activex/")):
                raise DatasetError("Encrypted workbooks, macros, and embedded objects are unsupported.")
            if item.file_size > max(1_000_000, 200 * item.compress_size):
                raise DatasetError("This workbook has unsafe compression.", 413)
            if name.endswith((".xml", ".rels")):
                xml = archive.read(item).decode("utf-8-sig")
                if "\x00" in xml or re.search(r"<!\s*(DOCTYPE|ENTITY)", xml, re.IGNORECASE):
                    raise DatasetError("This workbook contains unsupported XML declarations.")
    return load_workbook(io.BytesIO(data), read_only=True, data_only=True, keep_links=False)


def table(rows, *, rectangular: bool) -> pd.DataFrame:
    iterator = iter(rows)
    header = next((row for row in iterator if len(row)), ())
    if not header or not any(value is not None and str(value).strip() for value in header):
        raise DatasetError("Add a header row with at least one column name.")
    width = len(header)
    if width > config.MAX_COLUMNS:
        raise DatasetError("This spreadsheet has too many columns.", 413)
    names = []
    used = set()
    for index, value in enumerate(header, 1):
        base = str(value).strip() if value is not None else ""
        base = base or f"Column {index}"
        name, suffix = base, 2
        while name in used:
            name = f"{base} ({suffix})"
            suffix += 1
        used.add(name)
        names.append(name)
    records = []
    for row in iterator:
        if not row:
            continue
        if len(row) > width or (rectangular and len(row) != width):
            raise DatasetError("Some rows have a different number of entries than the header.")
        if len(records) >= min(config.MAX_ROWS, config.MAX_CELLS // width):
            raise DatasetError("This spreadsheet has too many records or cells to analyze.", 413)
        values = [None if isinstance(v, str) and v == "" else v for v in row]
        if any(isinstance(v, str) and len(v) > 16_384 for v in values):
            raise DatasetError("A cell contains more text than this workspace supports.", 413)
        records.append(values + [None] * (width - len(values)))
    if not records:
        raise DatasetError("Add at least one record below the header.")
    return pd.DataFrame(records, columns=names, dtype=object)


def load(data: bytes, extension: str, sheet: str | None = None, *, discover: bool = False):
    """Return the selected table, available sheets, and parser details."""
    if not data:
        raise DatasetError("This file is empty.")
    try:
        if extension == ".csv":
            if sheet is not None:
                raise DatasetError("CSV files do not have worksheets.")
            rows, details = csv_rows(data)
            return table(rows, rectangular=True), [], details
        with_workbook = workbook(data)
        try:
            sheets = [item.title for item in with_workbook.worksheets]
            if not sheets:
                raise DatasetError("This workbook has no worksheets.")
            if discover and len(sheets) > 1 and sheet is None:
                return None, sheets, {}
            selected = sheet if sheet is not None else sheets[0]
            if selected not in sheets:
                raise DatasetError("Choose an available worksheet.")
            grid = with_workbook[selected]
            if (grid.max_row or 0) > config.MAX_ROWS + 1 or (grid.max_column or 0) > config.MAX_COLUMNS:
                raise DatasetError("This worksheet exceeds the row or column limit.", 413)
            grid.reset_dimensions()

            def rows():
                for cells in grid.iter_rows(max_col=config.MAX_COLUMNS + 1):
                    values = [f"{cell.value:0{len(cell.number_format)}d}"
                              if type(cell.value) is int and re.fullmatch(r"0{2,32}", cell.number_format)
                              else cell.value for cell in cells]
                    while values and values[-1] is None:
                        values.pop()
                    yield values or [None]

            return table(rows(), rectangular=False), sheets, {"sheet": selected, "formula_handling": "Cached values only"}
        finally:
            with_workbook.close()
    except DatasetError:
        raise
    except (csv.Error, UnicodeError, zipfile.BadZipFile, ParseError, InvalidFileException,
            KeyError, ValueError, TypeError, IndexError, OverflowError, OSError, RuntimeError):
        raise DatasetError("This spreadsheet could not be read. Check its format and try again.") from None


