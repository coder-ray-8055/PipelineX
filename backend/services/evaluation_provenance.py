"""Publication-time provenance for internally generated model artifacts."""
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.evaluation_identity import file_identity, holdout_identity, identity
from . import dataset_service as datasets

VERSION = 1


def bind_preparation(staged, report, frame, partition):
    holdout = frame.loc[partition["test_indices"]]
    datasets.write_json(staged / "evaluation.json", {
        "schema": VERSION, "kind": "preparation", "scope": scope(report),
        "preparation_id": report["id"], "partition": identity(partition),
        "holdout": holdout_identity(holdout, report["spec"]["target"]), "plan": identity(report["spec"]),
    })


def scope(report):
    return {key: report[key] for key in ("dataset_id", "version_id", "sheet")}


def original_preparation(context, preparation_id):
    path = context[0] / "preprocessing" / preparation_id / "evaluation.json"
    return datasets.read_json(path, "Create a fresh preparation preview for evaluation.") if path.is_file() else None


def model_manifest(folder, report, preparation_manifest, parameters, classes, source, kind):
    if preparation_manifest is None:
        return
    datasets.write_json(folder / "evaluation.json", {
        "schema": VERSION, "kind": kind, "scope": scope(report), "run_id": report["id"],
        "preparation_id": report["preparation_id"], "feature_id": report["feature_id"],
        "preparation_manifest": identity(preparation_manifest), "source_spec": identity(source),
        "training_fingerprint": report["training_fingerprint"], "dependencies": report["dependencies"],
        "parameters": parameters, "classes": classes, "artifact": file_identity(folder / "model.joblib"),
        "run": identity(report),
    })


def protect_source(folder, key, value):
    ledger = folder / "evaluations" / "ledger.json"
    if ledger.exists():
        entries = datasets.read_json(ledger, "Evaluation history is unavailable.")["entries"]
        if any(entry["state"] == "saved" and entry.get(key) == value for entry in entries.values()):
            raise DatasetError("Remove the saved evaluation report before removing its source.", 409)
    for path in (folder/"explanations").glob("*.json"):
        record = datasets.read_json(path,"Explanation history is unavailable.")
        if record["report"]["selection"].get(key)==value:
            raise DatasetError("Remove the saved explanation before removing its model.",409)
    for kind in ("predictions", "exports", "prediction-previews"):
        for path in (folder/kind).glob("*.json"):
            record = datasets.read_json(path,"Prediction or export history is unavailable.")
            if record["report"]["selection"].get(key)==value:
                raise DatasetError("Remove the saved prediction, batch preview or export before removing its source model.",409)
