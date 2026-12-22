"""Durable request reservation and read-only projection of published ML receipts."""
from datetime import datetime, timezone
from hashlib import sha256
from uuid import uuid4
import json
import re

from backend.database.connection import database, transaction
from backend.database.repository import owned, now
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.evaluation_identity import identity, file_identity
from . import dataset_service as files, project_service

MAX_ACTIVE=8
MAX_OPERATIONS=2000

# The detailed existing artifact remains authoritative. Never index raw data, held-out
# prediction rows, or new prediction inputs in account history.
PATTERNS={
    "preparation":"preprocessing/*/preview.json",
    "features":"feature-engineering/*/preview.json",
    "automl":"automl/*/run.json",
    "optimization":"automl/*/optimization/*/run.json",
    "evaluation":"evaluations/*.json",
    "explanation":"explanations/*.json",
    "prediction":"predictions/*.json",
    "export":"exports/*.json",
    "workflow":"pipelines/*/runs/*.json",
}
COMMON={"id","version_id","sheet","created_at","target","task","seed","preparation_id","feature_id",
        "training_fingerprint","dependencies","metric","direction","strategy","folds","leader","artifact_ready",
        "evaluation_ready","status","refit_error","refit_seconds","source_run_id","candidate","candidate_name",
        "best_parameters","optimized_score","baseline_score","baseline_fold_scores","improvement","outcome",
        "rationale","lineage","method","units","count","schema_identity","input_checksum","checksum","bytes",
        "reload_verified","exploratory","previous_exposures","development_score","gap","parameters","classes",
        "feature_count","final_count","training_records","training_groups","exact_identity_verified","baseline_replayed","space","requested_trials","executed_trials","spec","specification","selection","selected","metrics","accuracy"}
CANDIDATE_FIELDS={"id","name","number","parameters","fold_scores","mean","stddev","rank","status","error","duration_seconds"}


def stable(*parts):
    return identity(list(parts))[:32]


def reserve(owner,dataset,method,path,request_id=None, *, job_id=None, db_session=None):
    if request_id and not re.fullmatch(r"[0-9a-f]{32}",request_id):
        raise DatasetError("The operation identity is invalid.")
    key=stable(owner,request_id) if request_id else uuid4().hex
    def begin(db,session):
        source=owned("datasets",dataset,owner,db=db,session=session)
        owned("projects",source["project_id"],owner,db=db,session=session)
        if method!="DELETE":
            files.storage_admission()
        db.users.update_one({"_id":owner},{"$inc":{"operation_revision":1}},session=session)
        db.datasets.update_one({"_id":dataset,"status":"active"},{"$inc":{"operation_revision":1}},session=session)
        db.projects.update_one({"_id":source["project_id"],"status":"active"},{"$inc":{"operation_revision":1}},session=session)
        if db.operations.find_one({"_id":key},session=session):
            raise DatasetError("This operation was already requested. Reopen the project history before trying again.",409)
        if db.operations.count_documents({"owner_id":owner,"status":"running"},session=session)>=MAX_ACTIVE:
            raise DatasetError("Too many operations are active. Wait for them to finish.",409)
        if db.operations.count_documents({"owner_id":owner},session=session)>=MAX_OPERATIONS:
            raise DatasetError("This account has reached its retained operation limit.",409)
        db.operations.insert_one({"_id":key,"owner_id":owner,"project_id":source["project_id"],"dataset_id":dataset,
            "method":method,"path":path,"status":"running","created_at":now(),
            **({"job_id":job_id} if job_id else {})},session=session)
    if db_session is None:
        transaction(begin)
    else:
        begin(*db_session)
    return key


def size_of_owner(owner):
    records=database().datasets.find({"owner_id":owner,"status":"active"},{"_id":1})
    total=0
    for item in records:
        folder=files.directory(item["_id"])
        with files.LOCK:
            total+=sum(path.stat().st_size for path in folder.rglob("*") if path.is_file() and not path.is_symlink())
    return total


def timestamp(raw,path):
    value=raw.get("created_at")
    if isinstance(value,str):
        return datetime.fromisoformat(value)
    return datetime.fromtimestamp(path.stat().st_mtime,timezone.utc)


def filtered(raw,kind):
    result={key:value for key,value in raw.items() if key in COMMON}
    for key in ("candidates","trials"):
        if key in raw:
            result[key]=[{name:value for name,value in item.items() if name in CANDIDATE_FIELDS} for item in raw[key]]
    if kind=="workflow":
        result["snapshot"]=raw.get("snapshot",{})
        result["states"]=raw.get("states",{})
    if kind=="prediction":
        result["input_types"]=raw.get("input_types",{})
    return result


def projection(owner,dataset):
    source=project_service.authorize_dataset(owner,dataset)
    folder=files.directory(dataset)
    records=[]
    with files.LOCK:
        ledger=folder/"evaluations"/"ledger.json"
        entries=files.read_json(ledger,"Evaluation ledger unavailable.")["entries"] if ledger.exists() else {}
        for kind,pattern in PATTERNS.items():
            for path in folder.glob(pattern):
                if any(piece.startswith(".") for piece in path.relative_to(folder).parts):
                    continue
                if kind=="evaluation":
                    entry=entries.get(path.stem)
                    if not entry or entry.get("state")!="saved":
                        continue
                stored=files.read_json(path,"Saved artifact metadata unavailable.")
                raw=stored.get("report",stored)
                if not isinstance(raw,dict) or not raw.get("id"):
                    continue
                if kind in {"prediction","export","explanation"} and stored.get("checksum")!=identity(raw):
                    raise DatasetError("A saved artifact failed its integrity check.",409)
                if kind=="evaluation" and entries[path.stem]["report_identity"]!=identity(raw):
                    raise DatasetError("An evaluation report failed its integrity check.",409)
                detail=filtered(raw,kind)
                selection=raw.get("selection",raw.get("selected",{}))
                scope=selection if isinstance(selection,dict) else {}
                if isinstance(scope.get("scope"),dict):
                    scope=scope["scope"]
                version=raw.get("version_id",scope.get("version_id"))
                sheet=raw.get("sheet",scope.get("sheet"))
                if kind=="workflow":
                    definition=raw["snapshot"]["definition"]
                    version,sheet=definition["version_id"],definition["sheet"]
                key=stable(dataset,kind,path.relative_to(folder).as_posix())
                record={"_id":key,"owner_id":owner,"project_id":source["project_id"],"dataset_id":dataset,
                     "dataset_sha256":source.get("sha256"),"kind":kind,"artifact_id":raw["id"],
                     "version_id":version,"sheet":sheet,"created_at":timestamp(raw,path),
                     "status":raw.get("status","completed"),
                     "detail":json.dumps(detail,ensure_ascii=False,allow_nan=False),
                     "relative_path":path.relative_to(folder).as_posix(),"checksum":file_identity(path)}
                if kind=="optimization":
                    base=files.read_json(path.parents[2]/"run.json","Original comparison missing.")
                    record["detail"]=json.dumps(detail|{"task":base["task"],"target":base["target"]},ensure_ascii=False)
                records.append(record)
        from . import version_service
        version_records=[]
        for sheet in source.get("sheets") or [None]:
            _,info,_,original,_,state=version_service.scope(dataset,sheet)
            for version,item in [(original,{"sheet":sheet,"parent":None}),*state["versions"].items()]:
                version_records.append({"_id":stable(dataset,version),"dataset_id":dataset,"owner_id":owner,
                   "project_id":source["project_id"],"version_id":version,"parent":item.get("parent"),
                   "sheet":item.get("sheet"),"active":state["active"]==version})
        pipeline_records=[]
        for path in (folder/"pipelines").glob("*/definition.json"):
            item=files.read_json(path,"Workflow definition unavailable.")
            pipeline_records.append({"_id":stable(dataset,item["id"]),"dataset_id":dataset,"owner_id":owner,
                 "project_id":source["project_id"],"pipeline_id":item["id"],"revision":item["revision"],
                 "checksum":file_identity(path)})
        def publish(db,session):
            owned("datasets",dataset,owner,db=db,session=session)
            for item in records:
                # Project-scoped immutable artifacts, current status attached to separately saved metadata.
                for collection in ("experiments","runs"):
                    db[collection].replace_one({"_id":item["_id"]},item,upsert=True,session=session)
                db.artifacts.replace_one({"_id":item["_id"]},{"_id":item["_id"],"owner_id":owner,
                    "dataset_id":dataset,"run_id":item["_id"],"checksum":item["checksum"],
                    "relative_path":item["relative_path"]},upsert=True,session=session)
                detail=json.loads(item["detail"])
                metrics=detail.get("metrics",{})
                if item["kind"]=="automl":
                    metrics={candidate["id"]:candidate.get("mean") for candidate in detail.get("candidates",[])}
                elif item["kind"]=="optimization":
                    metrics={"optimized_score":detail.get("optimized_score"),"baseline_score":detail.get("baseline_score")}
                db.metrics.replace_one({"_id":item["_id"]},{"_id":item["_id"],"owner_id":owner,
                    "dataset_id":dataset,"run_id":item["_id"],"values":metrics},upsert=True,session=session)
            present=[record["_id"] for record in records]
            db.experiments.update_many({"owner_id":owner,"dataset_id":dataset,"_id":{"$nin":present}},
                                       {"$set":{"status":"removed"}},session=session)
            for name,items in (("worksheet_versions",version_records),("pipelines",pipeline_records)):
                db[name].delete_many({"owner_id":owner,"dataset_id":dataset},session=session)
                if items:
                    db[name].insert_many(items,session=session)
        transaction(publish)


def finish(owner,dataset,key,status):
    # A receipt remains unresolved when publication/indexing fails. Recovery indexes
    # the existing files and never makes another model or evaluation.
    if status < 400:
        projection(owner,dataset)
    database().operations.update_one({"_id":key,"owner_id":owner},{"$set":{
        "status":"completed" if status<400 else "failed","http_status":status,"finished_at":now()}})


def summarize(item):
    return {"id":item["_id"],"dataset_id":item["dataset_id"],"kind":item["kind"],"artifact_id":item["artifact_id"],
            "version_id":item["version_id"],"sheet":item["sheet"],"created_at":item["created_at"],
            "status":item["status"],"dataset_sha256":item.get("dataset_sha256"),**{name:value for name,value in json.loads(item["detail"]).items()
                                     if name in {"target","task","metric","direction","leader","optimized_score","exploratory","artifact_ready"}}}


def history(owner,project,offset=0,limit=50):
    owned("projects",project,owner)
    return [summarize(item) for item in database().experiments.find({"owner_id":owner,"project_id":project,
             "status":{"$ne":"removed"}}).sort("created_at",-1).skip(offset).limit(limit)]


def detail(owner,project,key):
    owned("projects",project,owner)
    item=database().experiments.find_one({"_id":key,"owner_id":owner,"project_id":project,"status":{"$ne":"removed"}})
    if not item:
        raise DatasetError("This experiment was not found.",404)
    project_service.authorize_dataset(owner,item["dataset_id"])
    folder=files.directory(item["dataset_id"])
    path=files.private_path(folder/item["relative_path"])
    if not path.is_relative_to(folder):
        raise DatasetError("The saved result is unavailable or has changed.",409)
    if not path.is_file() or file_identity(path)!=item["checksum"]:
        raise DatasetError("The saved result is unavailable or has changed.",409)
    return summarize(item)|{"details":json.loads(item["detail"]),"checksum":item["checksum"]}


def compare(owner,project,keys):
    values=[detail(owner,project,key) for key in keys]
    def signature(item):
        record=item["details"]
        return (item["dataset_id"],item["sheet"],item["version_id"],record.get("task"),record.get("target"),
                record.get("preparation_id"),record.get("training_fingerprint"),identity(record.get("training_groups",[])),identity(record.get("folds",[])),record.get("metric"),
                record.get("direction"),"development" if item["kind"] in {"automl","optimization"} else item["kind"])
    comparable=all(item["kind"] in {"automl","optimization"} and item["details"].get("training_fingerprint") and item["details"].get("folds") for item in values) and len({signature(item) for item in values})==1
    return {"comparable":comparable,"experiments":values,
            "message":"These development scores share a recorded split and metric." if comparable else
                "These results have different tasks, splits, metrics or evaluation contexts. Review them separately."}


def operation_history(owner,project,offset=0,limit=50):
    owned("projects",project,owner)
    fields={"_id","dataset_id","method","path","status","created_at","finished_at","http_status","reconciled"}
    return [{"id":item["_id"],**{key:value for key,value in item.items() if key in fields-{"_id"}}}
            for item in database().operations.find({"owner_id":owner,"project_id":project}).sort("created_at",-1).skip(offset).limit(limit)]
