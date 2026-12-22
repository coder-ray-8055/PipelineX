"""Persistent owner-scoped projects and dataset publication."""
from uuid import uuid4
from hashlib import sha256

from backend.database.connection import database, transaction
from backend.database.repository import owned, now
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.evaluation_identity import file_identity
from . import dataset_service as files

MAX_PROJECTS=50
MAX_DATASETS=50
MAX_USER_BYTES=500_000_000


def expose(value):
    return {"id":value["_id"],**{key:item for key,item in value.items() if key not in {"_id","owner_id"}}}


def list_projects(owner):
    return [expose(value) for value in database().projects.find({"owner_id":owner,"status":{"$in":["active","deleting"]}}).sort("created_at",-1)]


def create(owner,body):
    name=body.name.strip()
    if not name:
        raise DatasetError("Enter a project name.")
    project={"_id":uuid4().hex,"owner_id":owner,"name":name,"description":body.description.strip(),
             "status":"active","created_at":now(),"updated_at":now()}
    def save(db,session):
        db.users.update_one({"_id":owner},{"$inc":{"resource_revision":1}},session=session)
        if db.projects.count_documents({"owner_id":owner,"status":"active"},session=session)>=MAX_PROJECTS:
            raise DatasetError("You have reached your saved project limit.",409)
        db.projects.insert_one(project,session=session)
    transaction(save)
    return expose(project)


def get(owner,key):
    value=owned("projects",key,owner,active=False)
    if value["status"] not in {"active","deleting"}:
        raise DatasetError("This project was not found.",404)
    return expose(value)


def update(owner,key,body):
    name=body.name.strip()
    if not name:
        raise DatasetError("Enter a project name.")
    value=database().projects.find_one_and_update({"_id":key,"owner_id":owner,"status":"active"},
            {"$set":{"name":name,"description":body.description.strip(),"updated_at":now()}},return_document=True)
    if value is None:
        raise DatasetError("This project was not found.",404)
    return expose(value)


def list_datasets(owner,key):
    get(owner,key)
    return [expose(value) for value in database().datasets.find({"owner_id":owner,"project_id":key,
             "status":"active"}).sort("created_at",-1)]


def authorize_dataset(owner,key):
    value=owned("datasets",key,owner)
    owned("projects",value["project_id"],owner)
    return value


def upload(owner,project_id,filename,payload,sheet):
    key=uuid4().hex
    size=len(payload)
    owned("projects",project_id,owner)
    files.storage_admission(size)
    from .experiment_service import size_of_owner
    if size_of_owner(owner)+size>MAX_USER_BYTES:
        raise DatasetError("Your account has reached its dataset storage limit.",413)
    def reserve(db,session):
        project=owned("projects",project_id,owner,db=db,session=session)
        db.users.update_one({"_id":owner},{"$inc":{"resource_revision":1}},session=session)
        db.projects.update_one({"_id":project["_id"]},{"$inc":{"resource_revision":1}},session=session)
        existing=list(db.datasets.find({"owner_id":owner,"status":{"$in":["active","publishing","deleting"]}},
                                       session=session))
        if len(existing)>=MAX_DATASETS or sum(item.get("size_bytes",0) for item in existing)+size>MAX_USER_BYTES:
            raise DatasetError("Your account has reached its dataset storage limit.",413)
        db.datasets.insert_one({"_id":key,"owner_id":owner,"project_id":project_id,"filename":filename,
              "size_bytes":size,"expected_sha256":sha256(payload).hexdigest(),"status":"publishing","created_at":now()},session=session)
    transaction(reserve)
    try:
        metadata=files.upload(filename,payload,sheet,dataset_id=key)
    except BaseException:
        database().datasets.delete_one({"_id":key,"owner_id":owner,"status":"publishing"})
        raise
    finalize_upload(owner,key,metadata)
    return metadata


def finalize_upload(owner,key,metadata):
    checksum=file_identity(files.private_path(files.directory(key)/"original"))
    def publish(db,session):
        record=db.datasets.find_one({"_id":key,"owner_id":owner,"status":"publishing"},session=session)
        if not record:
            raise DatasetError("The dataset publication changed. Reopen your project.",409)
        if record.get("expected_sha256") and record["expected_sha256"]!=checksum:
            raise DatasetError("The stored source failed its integrity check.",409)
        owned("projects",record["project_id"],owner,db=db,session=session)
        db.datasets.update_one({"_id":key,"status":"publishing"},{"$set":{"status":"active","filename":metadata["filename"],
              "size_bytes":metadata["size_bytes"],"sha256":checksum,"sheets":metadata["sheets"]}},session=session)
    transaction(publish)


def remove_files(owner,key):
    with files.LOCK:
        folder=files.directory(key)
        ledger=folder/"evaluations"/"ledger.json"
        if ledger.is_file():
            database().datasets.update_one({"_id":key,"owner_id":owner},{"$set":{"evaluation_tombstone":files.read_json(ledger,"Evaluation history unavailable.")}})
        if folder.is_dir():
            files.delete(key)
    def finish(db,session):
        for collection in ("experiments","runs","metrics","artifacts","pipelines","worksheet_versions","jobs","assistant_conversations","assistant_messages"):
            db[collection].delete_many({"owner_id":owner,"dataset_id":key},session=session)
        db.datasets.update_one({"_id":key,"owner_id":owner,"status":"deleting"},
            {"$set":{"status":"deleted","deleted_at":now()}},session=session)
    transaction(finish)


def delete_dataset(owner,key):
    value=owned("datasets",key,owner,active=False)
    owned("projects",value["project_id"],owner)
    if value["status"] not in {"active","deleting"}:
        raise DatasetError("This dataset was not found.",404)
    def reserve(db,session):
        record=owned("datasets",key,owner,active=False,db=db,session=session)
        if record["status"] not in {"active","deleting"}:
            raise DatasetError("This dataset was not found.",404)
        if db.operations.find_one({"dataset_id":key,"status":"running"},session=session):
            raise DatasetError("Wait for the active operation before removing this dataset.",409)
        db.datasets.update_one({"_id":key},{"$set":{"status":"deleting"}},session=session)
    transaction(reserve)
    remove_files(owner,key)


def delete_project(owner,key,confirmed):
    if not confirmed:
        raise DatasetError("Confirm removal of this project and its results.")
    def reserve(db,session):
        project=owned("projects",key,owner,active=False,db=db,session=session)
        if project["status"] not in {"active","deleting"}:
            raise DatasetError("This project was not found.",404)
        if db.operations.find_one({"project_id":key,"owner_id":owner,"status":"running"},session=session) or db.datasets.find_one({"project_id":key,"status":"publishing"},session=session):
            raise DatasetError("Wait for active project operations before removing it.",409)
        db.projects.update_one({"_id":key},{"$set":{"status":"deleting"}},session=session)
        db.datasets.update_many({"project_id":key,"owner_id":owner,"status":"active"},{"$set":{"status":"deleting"}},session=session)
    transaction(reserve)
    for record in database().datasets.find({"owner_id":owner,"project_id":key,"status":"deleting"}):
        remove_files(owner,record["_id"])
    database().projects.update_one({"_id":key,"owner_id":owner,"status":"deleting"},{"$set":{"status":"deleted","deleted_at":now()}})
