"""Generate synthetic, deterministic test inputs in a new private storage directory."""

import argparse
import csv
import hashlib
import json
import random
from datetime import datetime
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from openpyxl import Workbook


ROOT = Path(__file__).resolve().parents[1]
SEED = 42


def write_csv(output, name, header, rows):
    with (output / name).open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(rows)


def write_workbook(output):
    book = Workbook()
    book.remove(book.active)
    book.properties.created = book.properties.modified = datetime(2020, 1, 1)
    numbers = book.create_sheet("Numbers")
    numbers.append(["x", "answer"])
    for x in range(1, 17):
        numbers.append([x, 3 * x + 5])
    labels = book.create_sheet("Labels")
    labels.append(["x", "category", "answer"])
    for x in range(16):
        labels.append([x, "Café" if x % 2 else "東京", "high" if x >= 8 else "low"])
    temporary = output / "workbook.tmp"
    book.save(temporary)
    book.close()
    try:
        with ZipFile(temporary) as source, ZipFile(output / "multi-sheet.xlsx", "x") as target:
            for name in sorted(source.namelist()):
                data = source.read(name)
                if name == "docProps/core.xml":
                    # openpyxl can update the modified property during save.
                    from xml.etree import ElementTree as ET
                    root = ET.fromstring(data)
                    for item in root:
                        if item.tag.endswith(("}created", "}modified")):
                            item.text = "2020-01-01T00:00:00Z"
                    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
                entry = ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
                entry.compress_type = ZIP_DEFLATED
                target.writestr(entry, data)
    finally:
        temporary.unlink()


def generate(output):
    storage = (ROOT / "storage" / "datasets" / "phase15a-baseline").resolve()
    output = output.resolve()
    if output == storage or not output.is_relative_to(storage):
        raise ValueError("Choose a new directory inside storage/datasets/phase15a-baseline.")
    output.mkdir(parents=True, exist_ok=False)
    rng = random.Random(SEED)
    write_csv(output, "regression.csv", ["x", "z", "segment", "answer"],
              ((i, i % 7, ("retail", "online", "partner")[i % 3], 3 * i + 2 * (i % 7) + 5)
               for i in range(1, 65)))
    write_csv(output, "classification.csv", ["x", "z", "region", "answer"],
              ((i, (i * 7) % 19, ("north", "south")[i % 2], "high" if i > 32 else "low")
               for i in range(1, 65)))
    mixed = [("0001", 0, "Café", "2024-01-01", False), ("0002", None, "東京", "2024-01-02", True),
             ("0003", -2, " Café ", None, False), ("0004", 8, "rare", "invalid", True),
             ("0005", 5, None, "2024-01-04", False), ("0006", 500, "north", "2024-01-05", True)]
    write_csv(output, "mixed-problems.csv", ["id", "value", "category", "date", "flag", "empty", "constant"],
              [(*row, None, 7) for row in [*mixed, mixed[0], mixed[1]]])
    write_csv(output, "duplicates-groups.csv", ["group", "x", "z", "answer"],
              ((f"g{i:02}", i, i % 4, 2 * i + 1) for i in range(1, 33) for _ in range(2)))
    write_csv(output, "leakage-proxies.csv", ["quantity", "unit_price", "post_event_total", "answer"],
              ((i, i % 7 + 2, i * (i % 7 + 2), i * (i % 7 + 2)) for i in range(1, 65)))
    write_csv(output, "missing-target.csv", ["x", "answer"], ((i, None if i in (4, 8) else 3 * i) for i in range(1, 17)))
    write_csv(output, "wide.csv", [*(f"field_{i:03}" for i in range(149)), "answer"],
              ((*(rng.randrange(0, 100) for _ in range(149)), i % 2) for i in range(120)))
    write_csv(output, "high-cardinality.csv", ["id", "category", "amount"],
              ((f"{i:04}", f"segment-{i % 90:03}", i % 13) for i in range(1, 121)))
    write_csv(output, "large-profile.csv", [f"value_{i}" for i in range(10)],
              ((i + j for j in range(10)) for i in range(100_000)))
    write_csv(output, "large-model.csv", [*(f"x{i}" for i in range(49)), "answer"],
              ((*(rng.randrange(0, 1000) for _ in range(49)), i % 2) for i in range(10_000)))
    write_csv(output, "too-wide.csv", [f"x{i}" for i in range(151)], [range(151)])
    for name, data in {"empty.csv": b"", "ragged.csv": b"x,y\n1,2\n3,4,5\n", "malformed.xlsx": b"not-an-xlsx",
                       "unsupported.txt": b"x,y\n1,2\n"}.items():
        (output / name).write_bytes(data)
    write_workbook(output)

    expected = {
        "regression.csv": {"rows": 64, "columns": 4, "target": "3*x + 2*z + 5", "first_answer": 10, "last_answer": 199},
        "classification.csv": {"rows": 64, "columns": 4, "classes": {"high": 32, "low": 32}},
        "mixed-problems.csv": {"rows": 8, "columns": 7, "repeated_rows": 2, "missing_cells": 12, "constant": 7},
        "duplicates-groups.csv": {"rows": 64, "columns": 4, "groups": 32, "repeated_rows": 32},
        "leakage-proxies.csv": {"rows": 64, "columns": 4, "target": "quantity * unit_price = post_event_total"},
        "missing-target.csv": {"rows": 16, "columns": 2, "missing_target": 2},
        "wide.csv": {"rows": 120, "columns": 150},
        "high-cardinality.csv": {"rows": 120, "columns": 3, "distinct_categories": 90, "leading_zero_ids": True},
        "large-profile.csv": {"rows": 100_000, "columns": 10, "cells": 1_000_000, "value_0_mean": 49999.5},
        "large-model.csv": {"rows": 10_000, "columns": 50, "cells": 500_000, "classes": {"0": 5000, "1": 5000}},
        "multi-sheet.xlsx": {"sheets": {"Numbers": 16, "Labels": 16}},
        "too-wide.csv": {"reject": "column limit"}, "empty.csv": {"reject": "empty input"},
        "ragged.csv": {"reject": "nonrectangular records"}, "malformed.xlsx": {"reject": "invalid workbook"},
        "unsupported.txt": {"reject": "unsupported extension"},
    }
    manifest = {"seed": SEED, "files": {path.name: {"bytes": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "expected": expected[path.name]}
                for path in sorted(output.iterdir())}}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New directory under storage/datasets/phase15a-baseline")
    args = parser.parse_args()
    print(f"Generated {len(generate(args.output)['files'])} deterministic fixture files.")
