"""Run backend regression tests against a disposable local Mongo replica set."""
import os
import socket
import subprocess
import sys
import tempfile
from pathlib import Path

from pymongo import MongoClient
from scripts.verify_phase15f_local import MONGO, poll


def main():
    with tempfile.TemporaryDirectory(prefix="pipelinex-ci-") as directory:
        folder = Path(directory)
        dbpath = folder / "mongo"
        dbpath.mkdir()
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
        address = f"127.0.0.1:{port}"
        process = subprocess.Popen([MONGO, "--dbpath", str(dbpath), "--bind_ip", "127.0.0.1", "--port", str(port), "--replSet", "pipelinexci", "--logpath", str(folder / "mongo.log")])
        try:
            with MongoClient(address, directConnection=True, serverSelectionTimeoutMS=1000) as client:
                poll(lambda: client.admin.command("ping").get("ok"))
                client.admin.command("replSetInitiate", {"_id": "pipelinexci", "members": [{"_id": 0, "host": address}]})
                poll(lambda: client.admin.command("hello").get("isWritablePrimary"))
            environment = dict(os.environ, PIPELINEX_ENV="development", PIPELINEX_DATABASE="pipelinex_ci", PIPELINEX_MONGO_URI=f"mongodb://{address}/?replicaSet=pipelinexci", DATASET_STORAGE=str(folder / "private"), PIPELINEX_LOCAL_HTTP="1", ASSISTANT_EXTERNAL_ENABLED="false")
            environment.pop("PIPELINEX_MONGO_PASSWORD_FILE", None)
            return subprocess.call([sys.executable, "-m", "pytest", "backend/tests", *sys.argv[1:]], env=environment)
        finally:
            process.terminate()
            process.wait(timeout=30)


if __name__ == "__main__":
    raise SystemExit(main())
