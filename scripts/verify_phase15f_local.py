"""Verify production auth, migrations and restart with an isolated native MongoDB."""
import asyncio
import base64
import os
import secrets
import socket
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote
from time import monotonic, sleep

from pymongo import MongoClient
from pymongo.errors import AutoReconnect, OperationFailure, PyMongoError


ROOT = Path(__file__).resolve().parents[1]
MONGO = os.getenv("PIPELINEX_E2E_MONGOD", "C:/Program Files/MongoDB/Server/8.2/bin/mongod.exe" if os.name == "nt" else "mongod")


def poll(check, seconds=40):
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        try:
            if check():
                return
        except PyMongoError:
            pass
        sleep(.25)
    raise RuntimeError("Isolated MongoDB readiness timed out; review the private runtime log.")


def run():
    parent = ROOT / "storage/datasets/phase15f"
    parent.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="auth-probe-", dir=parent))
    db_path = folder / "mongo"
    db_path.mkdir()
    artifacts = folder / "artifacts"
    artifacts.mkdir()
    key = folder / "keyfile"
    key.write_bytes(base64.b64encode(secrets.token_bytes(48)))
    key.chmod(0o400)
    root_password, app_password = secrets.token_hex(32), secrets.token_hex(32)
    name = "pipelinex_15f_probe"
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    address = f"127.0.0.1:{port}"
    root_uri = f"mongodb://pipelinex_root:{quote(root_password)}@{address}/admin?directConnection=true"
    app_uri = f"mongodb://pipelinex_app:{quote(app_password)}@{address}/{name}?replicaSet=pipelinex"
    process = None

    def start(*args):
        nonlocal process
        process = subprocess.Popen([MONGO, "--dbpath", str(db_path), "--bind_ip", "127.0.0.1",
                                    "--port", str(port), "--logpath", str(folder / "mongo.log"), "--logappend", *args],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def stop(client):
        nonlocal process
        if process is not None and process.poll() is None:
            try:
                client.admin.command("shutdown", force=True)
            except AutoReconnect:
                pass
            process.wait(timeout=30)

    try:
        start()
        with MongoClient(address, serverSelectionTimeoutMS=1000) as guest:
            poll(lambda: guest.admin.command("ping").get("ok"))
            guest.admin.command("createUser", "pipelinex_root", pwd=root_password, roles=["root"])
            stop(guest)
        start("--replSet", "pipelinex", "--keyFile", str(key))
        with MongoClient(root_uri, serverSelectionTimeoutMS=1000) as root:
            poll(lambda: root.admin.command("ping").get("ok"))
            root.admin.command("replSetInitiate", {"_id": "pipelinex", "members": [{"_id": 0, "host": address}]})
            poll(lambda: root.admin.command("hello").get("isWritablePrimary"))
            root[name].command("createUser", "pipelinex_app", pwd=app_password, roles=[
                {"role": "readWrite", "db": name}, {"role": "dbAdmin", "db": name}])
            os.environ.update(PIPELINEX_ENV="production", PIPELINEX_LOCAL_HTTP="0",
                              PIPELINEX_ALLOWED_HOSTS="localhost", BACKEND_CORS_ORIGINS="https://localhost:8443",
                              PIPELINEX_MONGO_URI=app_uri, PIPELINEX_DATABASE=name, DATASET_STORAGE=str(artifacts))
            from backend.main import app, lifespan, readiness_check
            from backend.database.connection import database
            from backend.database.repository import now

            async def cycle(first):
                async with lifespan(app):
                    assert readiness_check(SimpleNamespace(app=app)).status_code == 200
                    db = database()
                    assert db.migrations.count_documents({}) == 4
                    if first:
                        db.projects.insert_one({"_id": "synthetic", "owner_id": "owner", "name": "Synthetic",
                                                "status": "active", "created_at": now()})
                        (artifacts / "synthetic.txt").write_text("synthetic artifact", encoding="utf-8")
                    else:
                        assert db.projects.find_one({"_id": "synthetic"})["name"] == "Synthetic"
                        assert (artifacts / "synthetic.txt").read_text() == "synthetic artifact"
                    try:
                        db.client["other_database"].probe.find_one()
                    except OperationFailure as error:
                        assert error.code == 13
                    else:
                        raise AssertionError("Application credential accessed another database.")

            asyncio.run(cycle(True))
            stop(root)
        start("--replSet", "pipelinex", "--keyFile", str(key))
        with MongoClient(root_uri, serverSelectionTimeoutMS=1000) as root:
            poll(lambda: root.admin.command("hello").get("isWritablePrimary"))
            asyncio.run(cycle(False))
            stop(root)
        print("Native production authentication, scoped migrations, readiness, graceful restart and persisted synthetic records passed.")
    finally:
        if process is not None and process.poll() is None:
            process.terminate()
            process.wait(timeout=30)
        key.chmod(0o600)
        key.unlink(missing_ok=True)


if __name__ == "__main__":
    run()
