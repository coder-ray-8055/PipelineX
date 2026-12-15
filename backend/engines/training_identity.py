"""Stable identity of the development rows and unfitted training contract."""
import hashlib
import json

from backend.engines.preprocessing.categories import token


def fingerprint(frame, labels, groups, source):
    """Hash only the ordered training projection, with explicitly typed cell values."""
    digest = hashlib.sha256()

    def add(value):
        digest.update(json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                                 separators=(",", ":")).encode("ascii") + b"\n")

    add(["pipelinex-training-v1", list(frame.columns), list(map(str, frame.dtypes)),
         {**source, "protected_columns": sorted(source["protected_columns"])}])
    for record, row, label, group in zip(frame.index, frame.itertuples(index=False, name=None), labels, groups):
        add([int(record) + 1, [token(value) for value in row], token(label), int(group)])
    return digest.hexdigest()
