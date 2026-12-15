"""Canonical identities for evaluation provenance."""
from hashlib import sha256
import json

from backend.engines.preprocessing.categories import token


def identity(value):
    return sha256(json.dumps(value, sort_keys=True, ensure_ascii=True, allow_nan=False,
                             separators=(",", ":")).encode("ascii")).hexdigest()


def file_identity(path):
    with path.open("rb") as stream:
        digest = sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def holdout_identity(frame, target):
    digest = sha256(identity(["pipelinex-holdout-v1", target, list(frame.columns),
                              list(map(str, frame.dtypes))]).encode("ascii"))
    for index, row in zip(frame.index, frame.itertuples(index=False, name=None)):
        digest.update(identity([int(index) + 1, [token(value) for value in row]]).encode("ascii"))
    return digest.hexdigest()
