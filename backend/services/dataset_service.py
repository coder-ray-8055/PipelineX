"""Private single-process storage and spreadsheet operations."""
import json
import os
import re
import shutil
from pathlib import Path
from threading import RLock
from uuid import uuid4

from backend.core import config
from backend.engines.data_intelligence import loader, profiler
from backend.engines.data_intelligence.loader import DatasetError

LOCK = RLock()


def directory(dataset_id: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", dataset_id):
        raise DatasetError("This dataset was not found.", 404)
    return config.STORAGE / dataset_id


def write_json(path: Path, value: dict) -> None:
    temporary = path.with_suffix(".tmp")
    try:
        temporary.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False), encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def read_json(path: Path, message: str) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise DatasetError(message, 404) from None


def upload(name: str, data: bytes, sheet: str | None = None, *, dataset_id: str | None = None) -> dict:
    extension = loader.file_extension(name)
    if len(data) > config.UPLOAD_BYTES:
        raise DatasetError("This file exceeds the upload limit.", 413)
    with LOCK:
        frame, sheets, parser = loader.load(data, extension, sheet, discover=True)
        dataset_id = dataset_id or uuid4().hex
        target = directory(dataset_id)
        metadata = {
            "id": dataset_id, "filename": name, "size_bytes": len(data), "sheets": sheets,
            "sheet": parser.get("sheet"), "parser": parser,
            "rows": len(frame) if frame is not None else None,
            "column_count": len(frame.columns) if frame is not None else None,
        }
        target.mkdir(mode=0o700, parents=True)
        try:
            (target / "original").write_bytes(data)
            write_json(target / "metadata.json", metadata)
        except BaseException:
            shutil.rmtree(target, ignore_errors=True)
            raise
        return metadata


def metadata(dataset_id: str) -> dict:
    with LOCK:
        target = directory(dataset_id)
        base = read_json(target / "metadata.json", "This dataset was not found.")
        profile = target / "profile.json"
        return read_json(profile, "This dataset was not found.")["dataset"] if profile.exists() else base


def table(dataset_id: str, info: dict, sheet: str | None):
    return loader.load((directory(dataset_id) / "original").read_bytes(),
                       loader.file_extension(info["filename"]), sheet)


def build_profile(dataset_id: str, sheet: str | None, goal: str) -> dict:
    with LOCK:
        info = metadata(dataset_id)
        selected = sheet if sheet is not None else info["sheet"]
        if len(info["sheets"]) > 1 and selected is None:
            raise DatasetError("Choose a worksheet to analyze.")
        frame, _, parser = table(dataset_id, info, selected)
        weights = {"completeness": float(os.getenv("DATASET_COMPLETENESS_WEIGHT", "0.6")),
                   "uniqueness": float(os.getenv("DATASET_UNIQUENESS_WEIGHT", "0.4"))}
        result = profiler.analyze(frame, goal, weights)
        info.update(sheet=parser.get("sheet"), parser=parser, rows=len(frame), column_count=len(frame.columns))
        result["dataset"] = info
        write_json(directory(dataset_id) / "profile.json", result)
        return result


def saved_profile(dataset_id: str) -> dict:
    with LOCK:
        return read_json(directory(dataset_id) / "profile.json", "No saved overview was found.")


def preview(dataset_id: str, offset: int, limit: int) -> dict:
    with LOCK:
        info = metadata(dataset_id)
        if len(info["sheets"]) > 1 and info["sheet"] is None:
            raise DatasetError("Choose and analyze a worksheet before previewing it.")
        frame, _, _ = table(dataset_id, info, info["sheet"])
        return profiler.preview(frame, offset, limit)


def delete(dataset_id: str) -> None:
    with LOCK:
        target = directory(dataset_id)
        if not target.is_dir():
            raise DatasetError("This dataset was not found.", 404)
        shutil.rmtree(target)


