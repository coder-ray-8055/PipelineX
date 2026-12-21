"""Isolated test-only ASGI entry point with deterministic execution barriers.

Normal requests run the real application. Two marker files allow tests to hold a
real comparison at its fitting boundary or exercise the existing shared-slot
failure path. This module must not be used as a production entry point.
"""
import os
from pathlib import Path
from threading import Event
from time import monotonic

from backend.main import app
from backend.services import automl_service
from backend.workers import dispatcher


control = Path(os.environ["PIPELINEX_E2E_CONTROL"]).resolve()
storage = Path(os.environ["DATASET_STORAGE"]).resolve()
if (not os.environ["PIPELINEX_DATABASE"].startswith("pipelinex_15b_")
        or control.parent != storage.parent or control.parent.name.startswith("e2e-") is False):
    raise RuntimeError("The E2E runtime requires isolated synthetic storage and database.")

original_compare = automl_service.compare
original_dispatch = dispatcher.dispatch


def gated_compare(*args, **kwargs):
    if (control / "hold-fit").exists():
        (control / "fit-entered").touch()
        timer = monotonic() + 60
        while (control / "hold-fit").exists():
            if monotonic() > timer:
                raise RuntimeError("Synthetic test barrier timed out.")
            Event().wait(0.05)
    return original_compare(*args, **kwargs)


def claim_contention(item):
    marker = control / "fail-before"
    if marker.exists():
        marker.unlink()
        with automl_service.TRAINING:
            return original_dispatch(item)
    return original_dispatch(item)


automl_service.compare = gated_compare
dispatcher.dispatch = claim_contention
