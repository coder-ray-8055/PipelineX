"""Spawn-safe worker with atomic checkpoints and a hard parent deadline."""
from multiprocessing import get_context
from time import monotonic

import joblib
import numpy as np
from threadpoolctl import threadpool_limits

from backend.engines import automl, optimization
from backend.engines.data_intelligence.loader import DatasetError
from .dataset_service import read_json, write_json
from backend.workers import progress

DEADLINE_SECONDS = 120


def run_worker(folder, frame, labels, source, folds, candidate, configurations, direction):
    """Only this worker creates and round-trip loads the optimized model."""
    sequence = 0
    state = {"baseline_replayed": False, "trials": [], "active": None,
             "done": False, "artifact_ready": False, "refit_error": None, "lineage": []}
    plan = source["preparation"]

    def checkpoint():
        nonlocal sequence
        sequence += 1
        # Immutable checkpoints avoid replacing a recently published file on Windows.
        write_json(folder / f"checkpoint-{sequence:03}.json", state, root=folder)

    def model(parameters):
        return automl.estimator(plan["task"], candidate["id"], plan["seed"]).set_params(**parameters)

    with threadpool_limits(limits=1):
        baseline = automl.score_configuration(frame, labels, source, folds, lambda: model(candidate["parameters"]))
        if (baseline["status"] != "complete"
                or len(candidate["fold_scores"]) != len(baseline["fold_scores"])
                or not all(optimization.matches(a, b) for a, b in zip(candidate["fold_scores"], baseline["fold_scores"]))
                or not optimization.matches(candidate["mean"], baseline["mean"])):
            state["incompatible"] = ("The original candidate's scores could not be reproduced. "
                                     "Create a fresh AutoML comparison before optimizing.")
            checkpoint()
            return
        state["baseline_replayed"] = True
        checkpoint()
        for number, parameters in enumerate(configurations, 1):
            state["active"] = {"number": number, "parameters": parameters}
            checkpoint()
            result = automl.score_configuration(frame, labels, source, folds,
                                                lambda: model(candidate["parameters"] | parameters))
            state["trials"].append({**state["active"], **result})
            state["active"] = None
            checkpoint()
        best, _, _ = optimization.rank(state["trials"], direction, candidate["mean"])
        if best:
            artifact = folder / "model.joblib"
            try:
                fitted = automl.composite(source, model(candidate["parameters"] | best["parameters"])).fit(frame, labels)
                check = frame.iloc[:8]
                expected = fitted.predict(check)
                if plan["task"] == "regression" and not np.isfinite(expected).all():
                    raise DatasetError("The refitted model returned a non-finite result.")
                state["lineage"] = automl.fitted_lineage(fitted, source)
            except automl.FIT_ERRORS as error:
                state["refit_error"] = automl.failure_message(error)
            else:
                try:
                    joblib.dump(fitted, artifact, compress=3)
                    if not np.array_equal(expected, joblib.load(artifact).predict(check)):
                        raise ValueError("Round-trip predictions differed")
                except Exception:
                    artifact.unlink(missing_ok=True)
                    state["refit_error"] = "The refitted pipeline could not be saved and verified. No model was published."
                else:
                    state["artifact_ready"] = True
                    state["classes"] = getattr(fitted, "classes_", np.asarray([])).tolist()
        state["done"] = True
        checkpoint()


def isolated(target, args, timeout=DEADLINE_SECONDS):
    """Use spawn on every platform and reap the child before returning."""
    process = get_context("spawn").Process(target=target, args=args, daemon=True)
    started = monotonic()
    process.start()
    try:
        if progress.cancel_check.get() is not None or (target is run_worker and progress.sink.get() is not None):
            last=None
            while process.is_alive() and (remaining:=timeout-(monotonic()-started))>0:
                process.join(min(.25,remaining))
                if process.is_alive() and progress.cancelled():
                    raise progress.JobCancelled()
                checkpoint=max(args[0].glob("checkpoint-*.json"),default=None) if target is run_worker else None
                if checkpoint and checkpoint!=last:
                    state=read_json(checkpoint,"Optimization checkpoint unavailable.")
                    progress.report(len(state.get("trials",[])),len(args[6]),"Completed optimization trials")
                    last=checkpoint
        else:
            process.join(max(0, timeout - (monotonic() - started)))
        return process.is_alive(), process.exitcode
    finally:
        if process.is_alive():
            process.terminate()
            process.join(1)
            if process.is_alive():
                process.kill()
                process.join()
        process.close()


def execute(folder, *args, timeout=DEADLINE_SECONDS):
    timed_out, code = isolated(run_worker, (folder, *args), timeout)
    checkpoint = max(folder.glob("checkpoint-*.json"), default=None)
    state = read_json(checkpoint, "The optimizer did not return a result.") if checkpoint else {}
    if state.get("incompatible") and not timed_out:
        raise DatasetError(state["incompatible"], 409)
    if not timed_out and (code != 0 or not state.get("done")):
        raise DatasetError("Optimization stopped unexpectedly. Try a smaller search.", 500)
    if timed_out:
        state["artifact_ready"] = False
        state["refit_error"] = "The search reached the time limit. No optimized model was saved."
        state.setdefault("trials", [])
        if active := state.get("active"):
            state["trials"].append({**active, "status": "interrupted", "error": "The time limit was reached.",
                                    "fold_scores": [], "mean": None, "stddev": None, "rank": None,
                                    "duration_seconds": None})
    return timed_out, state
