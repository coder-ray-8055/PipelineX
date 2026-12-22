"""Owner-scoped durable job records and atomic transitions."""
from uuid import uuid4
from pymongo import ReturnDocument

from backend.database.connection import database, transaction
from backend.database.repository import owned, now
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.evaluation_identity import identity
from backend.schemas.jobs import JobRequest
from . import experiment_service as experiments, project_service as projects, feature_service

ACTIVE = ("queued", "running", "cancel_requested", "publishing", "awaiting_approval")
TERMINAL = ("succeeded", "failed", "cancelled", "interrupted", "timed_out")
MAX_JOBS = 2000
MAX_QUEUED = 8
PUBLIC = {"project_id", "dataset_id", "version_id", "sheet", "kind", "request_id", "status", "progress",
          "created_at", "started_at", "finished_at", "attempt_count", "result_reference", "error", "retryable"}


def public(record):
    return {"id": record["_id"], **{name:value for name,value in record.items() if name in PUBLIC}}


def record(owner, key):
    item = database().jobs.find_one({"_id":key,"owner_id":owner})
    if not item:
        raise DatasetError("This job was not found.",404)
    projects.authorize_dataset(owner,item["dataset_id"])
    return item


def get(owner,key):
    return public(record(owner,key))


def list_jobs(owner,project=None,limit=50):
    query={"owner_id":owner}
    if project:
        owned("projects",project,owner)
        query["project_id"]=project
    db=database()
    # Limit the history before filtering, as before. Fetch only public fields,
    # and check all referenced active datasets in one owner-qualified query.
    items=list(db.jobs.find(query, {name:1 for name in PUBLIC | {"_id"}}).sort("created_at",-1).limit(limit))
    if not items:
        return []
    active={item["_id"] for item in db.datasets.find({"_id":{"$in":list({item["dataset_id"] for item in items})},
           "owner_id":owner,"status":"active"},{"_id":1})}
    return [public(item) for item in items if item["dataset_id"] in active]


def submit(owner, body:JobRequest, project=None, source_references=None):
    if not body.approved:
        raise DatasetError("Confirm the operation before starting.",409)
    source=projects.authorize_dataset(owner,body.dataset_id)
    if project and source["project_id"]!=project:
        raise DatasetError("This dataset was not found.",404)
    context=feature_service.scoped(body.dataset_id,body.version_id,body.sheet)
    settings=body.model_dump(mode="json")
    settings["sheet"]=context[2]
    fingerprint=identity(settings)
    execution_fingerprint=identity({name:value for name,value in settings.items() if name!="request_id"})
    key=experiments.stable(owner,"job",body.request_id)
    existing=database().jobs.find_one({"owner_id":owner,"request_aliases":body.request_id})
    if existing:
        if existing["execution_fingerprint"]!=execution_fingerprint:
            raise DatasetError("This request identity belongs to different settings.",409)
        return public(existing)
    if source_references is None:
        from backend.workers.job_registry import references
        source_references=references(JobRequest.model_validate(settings))
    if experiments.size_of_owner(owner)>=projects.MAX_USER_BYTES:
        raise DatasetError("Your private storage limit has been reached.",413)
    def save(db,session):
        existing=db.jobs.find_one({"owner_id":owner,"request_aliases":body.request_id},session=session)
        if existing:
            if existing["execution_fingerprint"]!=execution_fingerprint:
                raise DatasetError("This request identity belongs to different settings.",409)
            return existing
        owned("datasets",body.dataset_id,owner,db=db,session=session)
        owned("projects",source["project_id"],owner,db=db,session=session)
        db.users.update_one({"_id":owner},{"$inc":{"job_revision":1}},session=session)
        duplicate=db.jobs.find_one({"owner_id":owner,"execution_fingerprint":execution_fingerprint,"status":{"$in":list(ACTIVE)}},session=session)
        if duplicate:
            if len(duplicate.get("request_aliases",[]))>=32:
                raise DatasetError("This active job reached its duplicate request limit.",409)
            db.jobs.update_one({"_id":duplicate["_id"]},{"$addToSet":{"request_aliases":body.request_id}},session=session)
            return duplicate
        if db.jobs.count_documents({"owner_id":owner,"status":{"$in":list(ACTIVE)}},session=session)>=MAX_QUEUED:
            raise DatasetError("Too many jobs are waiting or running.",409)
        if db.jobs.count_documents({"owner_id":owner},session=session)>=MAX_JOBS:
            raise DatasetError("Your saved job limit has been reached.",409)
        if body.operation.kind=="workflow" and db.jobs.find_one({"dataset_id":body.dataset_id,"kind":"workflow","status":{"$in":list(ACTIVE)}},session=session):
            raise DatasetError("This dataset already has an active workflow job.",409)
        operation=experiments.reserve(owner,body.dataset_id,"POST","/api/jobs",key,job_id=key,db_session=(db,session))
        item={"_id":key,"owner_id":owner,"project_id":source["project_id"],"dataset_id":body.dataset_id,
              "version_id":body.version_id,"sheet":context[2],"kind":body.operation.kind,"request_id":body.request_id,"request_aliases":[body.request_id],
              "configuration":settings,"fingerprint":fingerprint,"execution_fingerprint":execution_fingerprint,"source_references":source_references or {},
              "operation_id":operation,"status":"queued","progress":{"message":"Waiting to start","completed":None,"total":None},
              "created_at":now(),"attempt_count":0,"retryable":False}
        db.jobs.insert_one(item,session=session)
        return item
    return public(transaction(save))


def claim(worker):
    def take(db,session):
        db.runtime.update_one({"_id":"job-claims"},{"$inc":{"revision":1},"$setOnInsert":{"owner":"queue","scope":"queue"}},upsert=True,session=session)
        if db.jobs.find_one({"status":{"$in":["running","cancel_requested","publishing"]}},session=session):
            return None
        return db.jobs.find_one_and_update({"status":"queued"},
            {"$set":{"status":"running","worker":worker,"attempt_id":uuid4().hex,"started_at":now(),
                     "progress":{"message":"Starting operation","completed":None,"total":None}},"$inc":{"attempt_count":1}},
            sort=[("created_at",1),("_id",1)],return_document=ReturnDocument.AFTER,session=session)
    return transaction(take)


def transition(item,states,**values):
    """A stale attempt cannot alter a newer attempt or a terminal record."""
    updated=database().jobs.find_one_and_update({"_id":item["_id"],"attempt_id":item["attempt_id"],"status":{"$in":list(states)}},
        {"$set":values},return_document=ReturnDocument.AFTER)
    if updated is None:
        raise DatasetError("The job state changed.",409)
    return updated


def cancel(owner,key):
    item=record(owner,key)
    def stop(db,session):
        current=db.jobs.find_one({"_id":item["_id"],"owner_id":owner},session=session)
        if current is None:
            raise DatasetError("This job was not found.",404)
        if current["status"] in ("queued","awaiting_approval"):
            db.jobs.update_one({"_id":key,"status":current["status"]},{"$set":{"status":"cancelled","finished_at":now(),"error":None,"retryable":False}},session=session)
            db.operations.update_one({"_id":current["operation_id"]},{"$set":{"status":"failed","finished_at":now()}},session=session)
        elif current["status"]=="running":
            db.jobs.update_one({"_id":key,"status":"running"},{"$set":{"status":"cancel_requested"}},session=session)
        return db.jobs.find_one({"_id":key},session=session)
    return public(transaction(stop))



def retry(owner,key,approved):
    if not approved:
        raise DatasetError("Confirm this retry before continuing.",409)
    item=record(owner,key)
    if item["attempt_count"]>=8:
        raise DatasetError("This job reached its retry limit.",409)
    if item["status"]!="awaiting_approval" and not (item["status"]=="failed" and item.get("retryable")):
        raise DatasetError("This operation cannot safely be retried. Review its saved results.",409)
    if item["status"]=="awaiting_approval" and item["kind"]=="workflow":
        from backend.workers import job_registry
        report=job_registry.result(item,item["configuration"]["operation"]["run_id"])
        first=next((node_id for node_id in report["snapshot"]["order"] if report["states"][node_id]["status"] not in {"completed","skipped"}),None)
        pending=next((node for node in report["snapshot"]["definition"]["nodes"] if node["id"]==first),None)
        if pending and pending["stage"]=="evaluate" and not pending["artifact_id"] and not pending["skip"]:
            raise DatasetError("Cancel this paused job and attach a separately confirmed evaluation in a new workflow preview.",409)
    def resume(db,session):
        owned("datasets",item["dataset_id"],owner,db=db,session=session)
        owned("projects",item["project_id"],owner,db=db,session=session)
        db.users.update_one({"_id":owner},{"$inc":{"job_revision":1}},session=session)
        db.datasets.update_one({"_id":item["dataset_id"]},{"$inc":{"operation_revision":1}},session=session)
        db.projects.update_one({"_id":item["project_id"]},{"$inc":{"operation_revision":1}},session=session)
        if item["status"] != "awaiting_approval":
            if db.jobs.find_one({"owner_id":owner,"execution_fingerprint":item["execution_fingerprint"],
                                 "status":{"$in":list(ACTIVE)}},session=session):
                raise DatasetError("An equivalent job is already waiting or running. Open Activity to follow it.",409)
            if item["kind"]=="workflow" and db.jobs.find_one({"dataset_id":item["dataset_id"],"kind":"workflow",
                                                               "status":{"$in":list(ACTIVE)}},session=session):
                raise DatasetError("This dataset already has an active workflow job.",409)
        if db.operations.count_documents({"owner_id":owner,"status":"running"},session=session)>=experiments.MAX_ACTIVE and item["status"]!="awaiting_approval":
            raise DatasetError("Too many operations are active.",409)
        updated=db.jobs.find_one_and_update({"_id":key,"status":item["status"],"attempt_count":item["attempt_count"]},
            {"$set":{"status":"queued","error":None,"retryable":False,"finished_at":None},"$unset":{"result_reference":"","attempt_id":""}},
            return_document=ReturnDocument.AFTER,session=session)
        if not updated: raise DatasetError("The job changed; refresh to continue.",409)
        db.operations.update_one({"_id":item["operation_id"]},{"$set":{"status":"running"}},session=session)
        return public(updated)
    return transaction(resume)


def complete(item,status,**values):
    """Commit the queue and existing operation receipt together after artifact indexing."""
    def commit(db,session):
        current=db.jobs.find_one_and_update({"_id":item["_id"],"attempt_id":item["attempt_id"],
            "status":{"$in":["running","cancel_requested","publishing"]}},
            {"$set":{"status":status,"finished_at":now(),**values}},return_document=ReturnDocument.AFTER,session=session)
        if not current: raise DatasetError("The job attempt changed.",409)
        receipt_status="running" if status=="awaiting_approval" else "completed" if status=="succeeded" else "interrupted" if status=="interrupted" else "failed"
        db.operations.update_one({"_id":item["operation_id"],"owner_id":item["owner_id"]},
            {"$set":{"status":receipt_status,"finished_at":now()}},session=session)
        return current
    return transaction(commit)


def result(owner,key):
    from backend.workers import job_registry
    item=record(owner,key)
    ref=item.get("result_reference")
    if not ref or item["status"] in ("queued","running","cancel_requested","publishing"):
        raise DatasetError("A verified result is not available yet.",409)
    report=job_registry.result(item,ref["id"])
    verification=identity(report["snapshot"]) if item["kind"]=="workflow" else identity(report)
    if verification!=ref["checksum"]:
        raise DatasetError("The saved result changed or is no longer available.",409)
    return job_registry.exposed_result(item,report)
