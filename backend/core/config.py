import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def limit(name: str, default: int) -> int:
    value = int(os.getenv(name, str(default)))
    if value < 1:
        raise ValueError(f"{name} must be positive")
    return value

UPLOAD_BYTES = limit("DATASET_UPLOAD_BYTES", 25_000_000)
MAX_ROWS = limit("DATASET_MAX_ROWS", 100_000)
MAX_COLUMNS = limit("DATASET_MAX_COLUMNS", 150)
MAX_CELLS = limit("DATASET_MAX_CELLS", 1_000_000)
ARCHIVE_BYTES = limit("DATASET_ARCHIVE_BYTES", 100_000_000)
STORAGE = Path(os.getenv("DATASET_STORAGE", str(ROOT / "storage" / "datasets")))


MAX_VERSIONS = limit("DATASET_MAX_VERSIONS", 10)
MAX_CLEANING_EVENTS = limit("DATASET_MAX_CLEANING_EVENTS", 200)
