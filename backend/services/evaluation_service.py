"""Predict-only evaluation with atomic exposure and durable report history."""
from hashlib import sha256
from io import BytesIO
from threading import Lock
from uuid import uuid4

import joblib
from threadpoolctl import threadpool_limits

from backend.engines import evaluation as engine
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.evaluation_identity import holdout_identity, identity
from backend.engines.preprocessing.categories import category_name
from backend.engines.preprocessing.engine import valid_labels
from backend.engines.training_identity import fingerprint
from backend.schemas.automl import AutoMLRequest
from backend.schemas.preprocessing import PreparationPlan
from . import automl_service as baseline, dataset_service as datasets, evaluation_provenance as provenance
from . import feature_service, optimization_service, preprocessing_service, version_service

ACTIVE = Lock()
MAX_REPORTS = 10
MAX_BYTES = 20_000_000
MAX_CONFIRMATIONS = 100
PROVENANCE_ERROR = "The original evaluation provenance is missing or has changed. Create a fresh preparation and fitted model."


def private(context):
    return context[0] / "evaluations"


def ledger(context):
    path = private(context) / "ledger.json"
    return datasets.read_json(path, "Evaluation history is unavailable.") if path.exists() else {"entries": {}, "confirmations": {}}


def save_ledger(context, data):
    private(context).mkdir(mode=0o700, exist_ok=True)
    datasets.write_json(private(context) / "ledger.json", data)


def model_path(context, auto_id, optimization_id):
    folder = baseline.root(context) / auto_id
    return folder / "optimization" / optimization_id if optimization_id else folder


def model(context, dataset_id, version_id, auto_id, optimization_id):
    base = baseline.get(dataset_id, version_id, context[2], auto_id)
    run = (optimization_service.get(dataset_id, version_id, context[2], auto_id, optimization_id)
           if optimization_id else base)
    folder = model_path(context, auto_id, optimization_id)
    manifest = folder / "evaluation.json"
    if not run["artifact_ready"] or not manifest.is_file():
        raise DatasetError(PROVENANCE_ERROR,409)
    meta = datasets.read_json(manifest, PROVENANCE_ERROR)
    artifact = folder / "model.joblib"
    if (meta.get("schema") != provenance.VERSION or meta.get("scope") != provenance.scope(base)
            or meta.get("kind") != ("optimized" if optimization_id else "baseline")
            or meta.get("run_id") != run["id"] or meta.get("run") != identity(run)
            or meta.get("dependencies") != baseline.dependencies() or not artifact.is_file()):
        raise DatasetError(PROVENANCE_ERROR,409)
    return base, run, folder, meta


def exposed(data, sheet, records):
    return sum(len(set(entry["records"]) & records) > 0 for entry in data["entries"].values()
               if entry["sheet"] == sheet)


def training_provenance(context, dataset_id, version_id, auto_id, optimization_id):
    base, run, folder, meta = model(context,dataset_id,version_id,auto_id,optimization_id)
    request = AutoMLRequest(preparation_id=base["preparation_id"],feature_id=base["feature_id"],candidates=["dummy"])
    current, spec, train, y, groups = baseline.training_source(dataset_id,version_id,context[2],request)
    seal = provenance.original_preparation(current,request.preparation_id)
    partition = datasets.read_json(preprocessing_service.artifact_root(context) / request.preparation_id / "partition.json",
                                   PROVENANCE_ERROR)
    saved_spec = datasets.read_json(folder / "spec.json",PROVENANCE_ERROR)
    if (not seal or seal.get("schema") != provenance.VERSION or seal.get("kind") != "preparation"
            or seal.get("scope") != provenance.scope(base) or seal.get("preparation_id") != request.preparation_id
            or meta.get("preparation_manifest") != identity(seal)
            or meta.get("preparation_id") != request.preparation_id or meta.get("feature_id") != request.feature_id
            or seal.get("partition") != identity(partition) or seal.get("plan") != identity(spec["preparation"])
            or saved_spec != spec | {"engine_version":1} or meta.get("source_spec") != identity(spec)
            or meta.get("training_fingerprint") != fingerprint(train,y,groups,spec)):
        raise DatasetError(PROVENANCE_ERROR,409)
    return base,run,folder,meta,seal,partition,spec,train


def verified_artifact(folder, meta):
    artifact = datasets.private_path(folder / "model.joblib")
    if artifact.stat().st_size > MAX_BYTES:
        raise DatasetError("The saved fitted pipeline exceeds the supported size limit.",413)
    with artifact.open("rb") as stream:
        payload = stream.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise DatasetError("The saved fitted pipeline exceeds the supported size limit.",413)
    if sha256(payload).hexdigest() != meta["artifact"]:
        raise DatasetError("The fitted model failed its original checksum. Create a fresh fitted model.",409)
    return payload


def source(context, dataset_id, version_id, auto_id, optimization_id):
    base,run,folder,meta,seal,partition,spec,_ = training_provenance(
        context,dataset_id,version_id,auto_id,optimization_id)
    if len(partition["test_indices"]) > engine.MAX_RECORDS:
        raise DatasetError("This holdout exceeds 10,000 records. Prepare a smaller worksheet.",413)
    _, all_rows, _ = preprocessing_service.source(dataset_id,version_id,context[2])
    held = all_rows.loc[partition["test_indices"]]
    if seal["holdout"] != holdout_identity(held,base["target"]):
        raise DatasetError("Held-out records no longer match the original preparation. " + PROVENANCE_ERROR,409)
    test, labels, excluded = valid_labels(held,PreparationPlan.model_validate(spec["preparation"]), evaluation=True)
    if excluded:
        raise DatasetError("Some original held-out answers are missing. No records were skipped.",409)
    assignments = dict(zip(sorted(partition["train_indices"]+partition["test_indices"]),partition["groups"]))
    return base,run,folder,meta,seal,test,labels,[assignments[i] for i in test.index]


def options(dataset_id, version_id, sheet):
    with datasets.LOCK:
        context = feature_service.scoped(dataset_id,version_id,sheet)
        available = []
        for base in baseline.list_runs(dataset_id,version_id,context[2]):
            auto_id = base["id"]
            descendants = optimization_service.list_runs(dataset_id,version_id,context[2],auto_id)
            for optimization_id in [None, *(run["id"] for run in descendants)]:
                try:
                    current, run, _, meta = model(context,dataset_id,version_id,auto_id,optimization_id)
                    partition = datasets.read_json(preprocessing_service.artifact_root(context) /
                                                   meta["preparation_id"] / "partition.json",PROVENANCE_ERROR)
                except DatasetError:
                    continue
                count = exposed(ledger(context),context[2],{i+1 for i in partition["test_indices"]})
                name = run["candidate_name"] if optimization_id else next(
                    item["name"] for item in current["candidates"] if item["id"] == current["leader"])
                available.append({"auto_id":auto_id,"optimization_id":optimization_id,"target":current["target"],
                                  "name":name,"task":current["task"],"created_at":run["created_at"],
                                  "classes":[{"id":c,"name":category_name(c)} for c in meta["classes"]],
                                  "records":len(partition["test_indices"]),"previous_exposures":count,
                                  "development_score":development_score(current,run,optimization_id)})
        return available


def confirm(dataset_id, version_id, sheet, selection):
    if not selection.confirmed:
        raise DatasetError("Confirm your final model before viewing held-out results.")
    with datasets.LOCK:
        context = feature_service.scoped(dataset_id,version_id,sheet)
        _,_,_,meta,seal,test,_,_ = source(context,dataset_id,version_id,selection.auto_id,selection.optimization_id)
        classes = meta["classes"]
        if (len(classes)==2 and selection.positive not in classes) or (len(classes)!=2 and selection.positive is not None):
            raise DatasetError("Confirm a positive class for a two-category model only.")
        data = ledger(context)
        selected = selection.model_dump(exclude={"confirmed","acknowledge_reuse"})
        statement = {"scope":{"dataset_id":dataset_id,"version_id":version_id,"sheet":context[2]},
                     **selected,"artifact":meta["artifact"],"manifest":identity(meta),"partition":seal["partition"],
                     "holdout":seal["holdout"],"settings_version":1}
        key = identity(statement)[:32]
        if key in data["entries"]:
            if data["entries"][key]["state"] == "deleted":
                raise DatasetError("This report was deleted. Its holdout exposure remains recorded.",410)
            return {"confirmation_id":key}
        if exposed(data,context[2],{int(i)+1 for i in test.index}) and not selection.acknowledge_reuse:
            raise DatasetError("Some held-out records have already been evaluated. Acknowledge that this run is exploratory.",409)
        pending = data["confirmations"]
        if len(pending) >= MAX_CONFIRMATIONS and key not in pending:
            oldest = min(pending,key=lambda item:pending[item]["created_at"])
            pending.pop(oldest)
        pending[key] = {"statement":statement,"reuse":selection.acknowledge_reuse,"created_at":version_service.now()}
        save_ledger(context,data)
        return {"confirmation_id":key}


def development_score(base, run, opt_id):
    return run["optimized_score"] if opt_id else next(
        item["mean"] for item in base["candidates"] if item["id"]==base["leader"])


def get_report(context, version_id, key, data):
    entry = data["entries"].get(key)
    if not entry or (entry["version_id"],entry["sheet"]) != (version_id,context[2]):
        raise DatasetError("This evaluation was not found for this worksheet version.",404)
    if entry["state"] != "saved":
        raise DatasetError("This report was deleted. Its holdout exposure remains recorded.",410)
    report = datasets.read_json(private(context)/(key+".json"),"This evaluation report is unavailable.")
    if entry["report_identity"] != identity(report):
        raise DatasetError("The saved evaluation report failed its integrity check.",409)
    return report


def create(dataset_id, version_id, sheet, key):
    with datasets.LOCK:
        context = feature_service.scoped(dataset_id,version_id,sheet)
        data = ledger(context)
        if key in data["entries"]:
            return get_report(context,version_id,key,data)
    if not ACTIVE.acquire(blocking=False):
        raise DatasetError("An evaluation is running. Wait for it to finish and retry.",409)
    acquired_training = baseline.TRAINING.acquire(blocking=False)
    try:
        if not acquired_training:
            raise DatasetError("A training operation is running. Wait for it to finish before evaluating.",409)
        with datasets.LOCK:
            context = feature_service.scoped(dataset_id,version_id,sheet)
            data = ledger(context)
            if key in data["entries"]:
                return get_report(context,version_id,key,data)
            confirmation = data["confirmations"].get(key)
            if not confirmation or confirmation["statement"]["scope"] != {
                    "dataset_id":dataset_id,"version_id":version_id,"sheet":context[2]}:
                raise DatasetError("Confirm your final model and evaluation settings first.",409)
            if sum(entry["state"]=="saved" for entry in data["entries"].values()) >= MAX_REPORTS:
                raise DatasetError("Remove an older evaluation report before saving another.",409)
            statement = confirmation["statement"]
            auto_id,opt_id = statement["auto_id"],statement["optimization_id"]
            base,run,folder,meta,seal,test,labels,groups = source(context,dataset_id,version_id,auto_id,opt_id)
            if statement["manifest"] != identity(meta) or statement["partition"] != seal["partition"]:
                raise DatasetError("The confirmed model or partition changed. Confirm it again.",409)
            records = [int(i)+1 for i in test.index]
            count = exposed(data,context[2],set(records))
            if count and not confirmation["reuse"]:
                raise DatasetError("Some held-out records were evaluated after confirmation. Confirm again and acknowledge reuse.",409)
            payload = verified_artifact(folder,meta)
        try:
            with threadpool_limits(limits=1):
                pipeline = joblib.load(BytesIO(payload))
                before = joblib.hash(pipeline)
                result = engine.evaluate(pipeline,test.drop(columns=[base["target"]]),labels,base["task"],
                                         meta["classes"],statement["positive"])
                if before != joblib.hash(pipeline):
                    raise DatasetError("The fitted pipeline changed during evaluation. No evaluation was published.",409)
        except DatasetError:
            raise
        except Exception as error:
            raise DatasetError("The saved fitted model could not evaluate these records. Check model compatibility and data.",409) from error
        score = development_score(base,run,opt_id)
        classification = base["task"]=="classification"
        primary = result["metrics"]["balanced_accuracy" if classification else "mae"]
        gap = (score-primary if classification else primary-score) if result.get("coverage_complete",True) else None
        report = {**result, "schema":1,"id":key,"created_at":version_service.now(),"selected":statement,
                  "preparation_id":meta["preparation_id"],"feature_id":meta["feature_id"],
                  "target":base["target"],"task":base["task"],"parameters":meta["parameters"],"classes":meta["classes"],
                  "development_score":score,"gap":gap,"records":len(records),"exploratory":bool(count),
                  "heldout_groups":groups,
                  "previous_exposures":count,"dependencies":meta["dependencies"],
                  "training_fingerprint":meta["training_fingerprint"]}
        with datasets.LOCK:
            current = feature_service.scoped(dataset_id,version_id,context[2])
            _,_,latest_folder,latest,latest_seal,_,_,_ = source(current,dataset_id,version_id,auto_id,opt_id)
            if (identity(latest)!=identity(meta) or latest_seal!=seal
                    or provenance.file_identity(latest_folder/"model.joblib")!=meta["artifact"]):
                raise DatasetError("The source changed before publication. No results were released.",409)
            data = ledger(current)
            if exposed(data,current[2],set(records)) != count:
                raise DatasetError("Holdout exposure changed. Confirm the model again.",409)
            path = private(current)/(key+".json")
            datasets.write_json(path,report)
            try:
                if path.stat().st_size > MAX_BYTES:
                    raise DatasetError("This report is too large to save. No results were released.",413)
                data["confirmations"].pop(key,None)
                data["entries"][key] = {**{name:statement[name] for name in ("auto_id","optimization_id")},
                    "state":"saved","sheet":current[2],"version_id":version_id,"records":records,
                    "target":base["target"],"task":base["task"],"created_at":report["created_at"],
                    "exploratory":bool(count),"report_identity":identity(report)}
                save_ledger(current,data)
            except BaseException:
                path.unlink(missing_ok=True)
                raise
        return report
    finally:
        if acquired_training:
            baseline.TRAINING.release()
        ACTIVE.release()


def list_reports(dataset_id, version_id, sheet):
    with datasets.LOCK:
        context = feature_service.scoped(dataset_id,version_id,sheet)
        return [{"id":key, **{name:entry[name] for name in ("task","target","created_at","exploratory")}}
                for key,entry in reversed(list(ledger(context)["entries"].items()))
                if entry["state"]=="saved" and (entry["sheet"],entry["version_id"])==(context[2],version_id)]


def get(dataset_id, version_id, sheet, key, delete=False):
    with datasets.LOCK:
        context = feature_service.scoped(dataset_id,version_id,sheet)
        data = ledger(context)
        report = get_report(context,version_id,key,data)
        if delete:
            data["entries"][key]["state"] = "deleted"
            save_ledger(context,data)
            (private(context)/(key+".json")).unlink(missing_ok=True)
        return report
