"""Measure real ASGI requests and persisted workflows on an isolated Mongo replica set."""
import argparse
import asyncio
from hashlib import sha256
import json
import os
from pathlib import Path
from uuid import uuid4

from scripts.benchmark_phase15d import Meter, environment, fingerprint, synthetic


class Benchmark:
    def __init__(self, db, output):
        from backend.tests.conftest import make_actor
        self.db, self.output = db, output
        self.make_actor = make_actor
        self.measurements = []

    def save(self):
        self.output.write_text(json.dumps({"environment": environment(), "measurements": self.measurements}, indent=2), encoding="utf-8")

    def disk_bytes(self):
        from backend.core import config
        return sum(p.stat().st_size for p in config.STORAGE.rglob("*") if p.is_file() and not p.is_symlink())

    def measure(self, name, action):
        before = self.disk_bytes()
        with Meter() as meter:
            result = action()
        record = {"operation": name, "rows": self.rows, "task": self.task, **meter.result(),
                  "storage_delta_bytes": self.disk_bytes() - before}
        self.measurements.append(record)
        self.save()
        print(f"{self.rows} {self.task} {name}: {record['seconds']:.3f}s", flush=True)
        return result

    def request(self, method, path, body=None, expected=200, name=None, raw=None, content_type="application/json"):
        from backend.main import app

        async def exchange():
            messages = []
            delivered = False

            async def receive():
                nonlocal delivered
                if delivered:
                    await asyncio.Future()
                delivered = True
                return {"type": "http.request", "body": raw if raw is not None else json.dumps(body).encode() if body is not None else b"", "more_body": False}

            async def send(message):
                messages.append(message)

            address, _, query = path.partition("?")
            scope = {"type": "http", "http_version": "1.1", "method": method, "path": address,
                     "query_string": query.encode(), "scheme": "http", "client": ("127.0.0.1", 1000),
                     "server": ("localhost", 8000), "headers": [(b"host", b"localhost:8000"),
                     (b"origin", b"http://127.0.0.1:5173"), (b"content-type", content_type.encode()), *self.headers]}
            await asyncio.wait_for(app(scope, receive, send), timeout=180)
            return messages[0]["status"], b"".join(item.get("body", b"") for item in messages if item["type"] == "http.response.body")

        def execute():
            return asyncio.run(exchange())

        code, data = self.measure(name, execute) if name else execute()
        if name:
            self.measurements[-1].update(status=code, response_bytes=len(data))
            self.save()
        value = json.loads(data) if data else None
        if code != expected:
            raise RuntimeError(f"{name or path}: expected {expected}, got {code}: {value}")
        return value

    def post(self, path, body, expected=200, name=None):
        return self.request("POST", path, body, expected, name)

    def run(self, rows, task, ml):
        from backend.core import config
        from backend.services import job_service
        from backend.workers.dispatcher import dispatch
        self.rows, self.task = rows, task
        owner, project, self.headers = self.make_actor(self.db)
        payload = synthetic(rows, task)
        raw = b'--phase15d\r\nContent-Disposition: form-data; name="file"; filename="fixture.csv"\r\nContent-Type: text/csv\r\n\r\n'+payload+b'\r\n--phase15d--\r\n'
        uploaded = self.request("POST", "/api/datasets?project_id="+project, expected=201, name="upload", raw=raw, content_type="multipart/form-data; boundary=phase15d")
        key = uploaded["id"]
        root = "/api/datasets/"+key
        report = self.post(root+"/profile", {"goal":"understand"}, name="profile_api")
        assert report["rows"] == rows and report["column_count"] == 10
        self.measurements[-1]["checksum"] = fingerprint({k:v for k,v in report.items() if k != "dataset"})
        self.post(root+"/profile", {"goal":"understand"}, name="profile_api_repeat")
        review = self.request("GET", root+"/cleaning/recommendations", name="clean_review")
        version = review["active"]
        plan = {"source_version":version,"sheet":review["sheet"],"operations":[{"method":"rename","columns":["segment"],"name":"sales_channel"}]}
        preview = self.post(root+"/cleaning/preview", plan, name="clean_preview")
        self.post(root+"/cleaning/apply", plan|{"approved":True,"preview_token":preview["preview_token"]},201,"clean_apply")
        scope = root+"/versions/"+version
        exploration = self.post(scope+"/eda", {}, name="eda_cold")
        assert exploration["rows"] == rows
        assert self.post(scope+"/eda", {}, name="eda_warm") == exploration
        assert sha256((config.STORAGE/key/"original").read_bytes()).digest()==sha256(payload).digest()
        if not ml:
            self.save()
            return
        prep = self.post(scope+"/preprocessing", {"task":task,"target":"answer","confirmed":True,
            "features":[{"column":"x","scaling":"standard"},{"column":"z"},{"column":"region"}]},201,"prepare")
        feature = self.post(scope+"/features", {"preparation_id":prep["id"],"approved":True,
            "transformations":[{"method":"log","column":"z"}]},201,"features")
        model = self.post(scope+"/automl", {"preparation_id":prep["id"],"feature_id":feature["id"],
            "candidates":["dummy","linear","forest"],"folds":3},201,"automl")
        assert model["artifact_ready"]
        self.measurements[-1]["numerical"] = {"folds":model["folds"],"scores": [c["fold_scores"] for c in model["candidates"]],"leader":model["leader"]}
        parameter = "alpha" if task=="regression" else "C"
        optimized = self.post(scope+"/automl/"+model["id"]+"/optimization", {"candidate":"linear","strategy":"grid" if task=="regression" else "random",
            "space":{parameter:[0.1,1.0]}, **({"trials":2} if task=="classification" else {})},201,"optimization")
        assert optimized["artifact_ready"] and optimized["folds"]==model["folds"]
        choice = {"auto_id":model["id"],"optimization_id":optimized["id"]}
        classes = next(item["classes"] for item in self.request("GET",scope+"/evaluations/options") if item["optimization_id"]==optimized["id"])
        confirmation = self.post(scope+"/evaluations/confirmations",choice|{"confirmed":True,**({"positive":classes[0]["id"]} if task=="classification" else {})},name="evaluation_confirm")
        evaluation=self.post(scope+"/evaluations",confirmation,name="evaluation")
        self.measurements[-1]["numerical"]=evaluation["metrics"]
        global_report=self.post(scope+"/explanations", choice|{"scope":"global",**({"selected_class":classes[0]["id"]} if task=="classification" else {})},201,"shap_global")
        assert global_report["max_additivity_error"]<1e-5
        schema=self.request("GET",scope+"/predictions/schema?auto_id="+model["id"]+"&optimization_id="+optimized["id"],name="prediction_schema")
        # Category inputs are optional where the schema permits missing data.
        self.post(scope+"/predictions/single",choice|{"schema_identity":schema["identity"],"request_id":uuid4().hex,
            "inputs":{"x":50,"z":2,"region":"north"}},name="prediction")
        exported=self.post(scope+"/exports",choice|{"request_id":uuid4().hex,"approved":True},201,"export")
        assert exported["reload_verified"]
        definition=self.post(root+"/pipelines",{"name":"Benchmark workflow","version_id":version,
            "nodes":[{"id":"source","stage":"source"},{"id":"profile","stage":"profile"}],"edges":[{"source":"source","target":"profile"}]},201,"workflow_create")
        pipeline=root+"/pipelines/"+definition["id"]
        review=self.post(pipeline+"/validate",{"revision":1},name="workflow_validate")
        workflow=self.post(pipeline+"/runs",{"revision":1,"preview_identity":review["identity"],"authorize_fitting":False,"request_id":uuid4().hex},201,"workflow_begin")
        job=self.post("/api/jobs",{"dataset_id":key,"version_id":version,"approved":True,"request_id":uuid4().hex,
            "operation":{"kind":"workflow","pipeline_id":definition["id"],"run_id":workflow["id"],"pause_after_stage":True}},202,"job_submit")
        result=self.measure("job_dispatch",lambda:dispatch(job_service.claim("benchmark")))
        assert result["status"]=="awaiting_approval",result["status"]
        self.post("/api/jobs/"+job["id"]+"/cancel",{},name="job_cancel")
        self.save()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    parser.add_argument("--sizes",type=int,nargs="+",default=[1000,10000,50000,100000])
    options=parser.parse_args()
    root=(Path(__file__).resolve().parents[1]/"storage"/"datasets"/"phase15d").resolve()
    output=options.output.resolve()
    if not output.is_relative_to(root) or not os.environ.get("PIPELINEX_DATABASE", "").startswith("pipelinex_15d_"):
        raise ValueError("Use a dedicated phase15d database and private output directory.")
    from backend.core import config
    from backend.database.connection import database,close
    from backend.database.migrations import migrate
    if not config.STORAGE.resolve().is_relative_to(root):
        raise ValueError("Use isolated phase15d private storage.")
    config.STORAGE.mkdir(parents=True,exist_ok=True)
    output.parent.mkdir(parents=True,exist_ok=True)
    db=database()
    migrate(db)
    benchmark=Benchmark(db,output)
    try:
        for count in options.sizes:
            benchmark.run(count,"classification" if count==10000 else "regression",count<=10000)
    finally:
        benchmark.save()
        close()


if __name__=="__main__":
    main()
