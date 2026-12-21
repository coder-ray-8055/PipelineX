"""Summarize V8 block coverage across completed isolated browser scenarios."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit


def executed_ranges(entry):
    """Nested V8 zero-count blocks override broader executed ranges."""
    length = entry["length"]
    ranges = []
    for function in entry["functions"]:
        for block in function["ranges"]:
            start = min(length, block["startOffset"])
            end = min(length, block["endOffset"])
            if start < end:
                ranges.append((start, end, block["count"]))
    boundaries = sorted({point for start, end, _ in ranges for point in (start, end)})
    for start, end in zip(boundaries, boundaries[1:]):
        covering = [(hi-lo, count) for lo, hi, count in ranges if lo <= start and hi >= end]
        if covering and min(covering)[1] > 0:
            yield start, end


def union_length(ranges):
    total = last = 0
    for start, end in sorted(ranges):
        if end > last:
            total += end - max(start, last)
            last = end
    return total


def summarize(folder):
    observations = defaultdict(list)
    files = sorted(folder.rglob("browser-coverage.json"))
    if not files:
        raise ValueError("No browser coverage reports found.")
    for file in files:
        for entry in json.loads(file.read_text(encoding="utf-8")):
            key = (urlsplit(entry["url"]).path, entry["identity"], entry["length"])
            observations[key].extend(executed_ranges(entry))
    modules = [{"path": path, "identity": identity, "characters": length,
                "executed": union_length(ranges)}
               for (path, identity, length), ranges in sorted(observations.items())]
    denominator = sum(module["characters"] for module in modules)
    numerator = sum(module["executed"] for module in modules)
    if not denominator:
        raise ValueError("No measurable application source was returned.")
    return {"scenarios": len(files), "distinct_paths": len({m['path'] for m in modules}),
            "source_revisions": len(modules), "executed": numerator, "characters": denominator,
            "percent": 100 * numerator / denominator, "modules": modules}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    summary = summarize(arguments.results)
    arguments.output.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print({key: value for key, value in summary.items() if key != "modules"})
