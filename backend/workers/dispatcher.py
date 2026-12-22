"""Single-runtime ownership and one bounded durable job dispatcher."""
import os
import socket
from contextlib import contextmanager
from threading import Event, Thread
from uuid import uuid4
from backend.engines.evaluation_identity import identity
from backend.services import automl_service

from backend.core import config
from backend.database.connection import database
from backend.database.repository import now
from backend.engines.data_intelligence.loader import DatasetError
from backend.services import job_service as jobs, recovery_service, experiment_service as experiments, project_service as projects
from . import job_registry, progress
import logging

logger=logging.getLogger(__name__)


@contextmanager
def ownership():
    """An OS lock prevents same-storage process overlap; Mongo rejects another storage/host."""
    directory=config.STORAGE.resolve()
    directory.mkdir(parents=True,exist_ok=True)
    scope=socket.gethostname()+":"+str(directory)
    stream=(directory/".pipelinex-runtime.lock").open("a+b")
    locked=False
    worker=uuid4().hex
    try:
        stream.seek(0,os.SEEK_END)
        if not stream.tell(): stream.write(b"0");stream.flush()
        stream.seek(0)
        try:
            if os.name=="nt":
                import msvcrt
                msvcrt.locking(stream.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(stream.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            locked=True
        except OSError:
            raise DatasetError("Another PipelineX runtime already owns this storage.",503) from None
        db=database()
        current=db.runtime.find_one({"_id":"dispatcher"})
        if current and current["scope"]!=scope:
            raise DatasetError("A different runtime owns this database. Review its configuration before starting.",503)
        # A same-scope stale record can only be replaced after obtaining the exclusive OS lock.
        db.runtime.replace_one({"_id":"dispatcher","scope":scope},
            {"_id":"dispatcher","scope":scope,"owner":worker,"started_at":now()},upsert=True)
        yield worker
    finally:
        if locked:
            try:
                database().runtime.delete_one({"_id":"dispatcher","owner":worker})
            finally:
                stream.close()
        else:
            stream.close()


def finish(item,status,**values):
    # Reconcile metadata even for an ambiguous interruption, without calling the engine.
    experiments.projection(item["owner_id"],item["dataset_id"])
    return jobs.complete(item,status,**values)


def dispatch(item):
    try:
        projects.authorize_dataset(item["owner_id"],item["dataset_id"])
        if experiments.size_of_owner(item["owner_id"])>=projects.MAX_USER_BYTES:
            return finish(item,"failed",error="The account storage limit has been reached.",retryable=True)
        current=jobs.record(item["owner_id"],item["_id"])
        if current["status"]=="cancel_requested":
            return finish(item,"cancelled")
        if automl_service.TRAINING.locked():
            return finish(item,"failed",error="Another ML operation is active. Retry when it finishes.",retryable=True)
        token=progress.sink.set(lambda value: jobs.transition(item,["running","cancel_requested"],progress=value))
        cancellation=progress.cancel_check.set(lambda: jobs.record(item["owner_id"],item["_id"])["status"]=="cancel_requested")
        try:
            report=job_registry.run(item)
        finally:
            progress.cancel_check.reset(cancellation)
            progress.sink.reset(token)
    except progress.JobCancelled:
        return finish(item,"cancelled",error=None)
    except DatasetError as error:
        return finish(item,"timed_out" if error.status==408 else "failed",error=str(error),retryable=False)
    except Exception:
        return finish(item,"interrupted",error="The outcome is uncertain. Review existing results before starting again.")
    reference={"id":report["id"],"kind":item["kind"],"checksum":identity(report["snapshot"]) if item["kind"]=="workflow" else identity(report)}
    outcome="succeeded"
    message=None
    if item["kind"]=="workflow":
        states=[state["status"] for state in report["states"].values()]
        current=jobs.record(item["owner_id"],item["_id"])
        if current["status"]=="cancel_requested" and any(state not in {"completed","skipped"} for state in states):
            outcome="cancelled"
        elif "failed" in states:
            outcome="failed";message="A workflow stage failed. Open the saved workflow to review it."
        elif item["configuration"]["operation"].get("node") and report["states"][item["configuration"]["operation"]["node"]]["status"] in {"completed","skipped"}:
            outcome="succeeded"
        elif any(state not in {"completed","skipped"} for state in states):
            outcome="awaiting_approval";message="Review the remaining workflow stages before continuing."
    elif item["kind"]=="optimization" and report.get("status")=="timeout":
        outcome="timed_out"
    if item["kind"]=="automl" and not report.get("artifact_ready"):
        message="The comparison finished, but no usable fitted model was saved."
    jobs.transition(item,["running","cancel_requested"],status="publishing",result_reference=reference,pending_outcome=outcome,error=message)
    return finish(item,outcome,result_reference=reference,error=message)


def recover_jobs():
    """Only recover under exclusive runtime ownership. Never invoke a computation."""
    for item in database().jobs.find({"status":{"$in":["running","cancel_requested","publishing"]}}):
        try:
            ref=item.get("result_reference")
            if item["status"]=="publishing" and ref:
                report=job_registry.result(item,ref["id"])
                expected=identity(report["snapshot"]) if item["kind"]=="workflow" else identity(report)
                if expected==ref["checksum"]:
                    finish(item,item.get("pending_outcome","succeeded"),result_reference=ref)
                    continue
            finish(item,"interrupted",error="Execution was interrupted. Review saved results before starting another operation.",retryable=False)
        except Exception:
            # Retain unresolved receipts and prevent new work until an administrator can reconcile them.
            raise DatasetError("A background operation could not be reconciled. Review private storage before restarting.",503) from None


class Dispatcher:
    def __init__(self,worker):
        self.worker=worker
        self.stop=Event()
        self.thread=Thread(target=self.loop,name="pipelinex-dispatcher",daemon=False)

    def loop(self):
        while not self.stop.is_set():
            try:
                if automl_service.TRAINING.locked():
                    self.stop.wait(.5)
                    continue
                item=jobs.claim(self.worker)
                if item:
                    dispatch(item)
                    continue
            except Exception as error:
                # A database outage or failed receipt publication stops dispatch. Startup reconciliation handles ambiguity.
                logger.error("Background dispatcher stopped (%s); restart after reviewing the operation ledger.", type(error).__name__)
                self.stop.set()
                return
            self.stop.wait(.5)

    def start(self):
        self.thread.start()

    def close(self):
        self.stop.set()
        self.thread.join()
