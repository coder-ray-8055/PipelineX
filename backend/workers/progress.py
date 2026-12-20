"""Optional context-local progress sink; synchronous calls retain existing behavior."""
from contextvars import ContextVar

sink=ContextVar("pipelinex_job_progress",default=None)
cancel_check=ContextVar("pipelinex_job_cancel_check",default=None)


class JobCancelled(Exception):
    """A compute child was stopped before the publication boundary."""

def cancelled():
    callback=cancel_check.get()
    return bool(callback and callback())


def report(completed,total,message):
    callback=sink.get()
    if callback is not None:
        callback({"completed":completed,"total":total,"message":message})
