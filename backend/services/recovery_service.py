"""Reconcile interrupted metadata publication without executing a data or ML stage."""
import logging
from backend.database.connection import database
from backend.database.repository import now
from backend.services import dataset_service as files, project_service as projects, experiment_service as experiments

logger=logging.getLogger(__name__)


def recover_interrupted():
    db=database()
    for item in db.datasets.find({"status":"publishing"}):
        key,owner=item["_id"],item["owner_id"]
        try:
            folder=files.directory(key)
            metadata=files.read_json(folder/"metadata.json","Publication incomplete.")
            if metadata["id"]!=key or (folder/"original").stat().st_size!=item["size_bytes"]:
                raise ValueError("Incomplete original publication")
            projects.finalize_upload(owner,key,metadata)
        except Exception:
            logger.warning("Dataset publication remains quarantined: %s",key)
            db.datasets.update_one({"_id":key,"status":"publishing"},{"$set":{"status":"quarantined"}})
    for item in db.operations.find({"status":"running","job_id":{"$exists":False}}):
        try:
            experiments.projection(item["owner_id"],item["dataset_id"])
        except Exception:
            logger.warning("Could not reconcile published metadata: %s",item["_id"])
            continue
        db.operations.update_one({"_id":item["_id"],"status":"running"},{"$set":{
            "status":"interrupted","finished_at":now(),"reconciled":True}})
    for record in db.datasets.find({"status":"deleting"}):
        try:
            projects.remove_files(record["owner_id"],record["_id"])
        except Exception:
            logger.warning("Dataset removal requires retry: %s",record["_id"])
    for record in db.projects.find({"status":"deleting"}):
        try:
            projects.delete_project(record["owner_id"],record["_id"],True)
        except Exception:
            logger.warning("Project removal requires retry: %s",record["_id"])
