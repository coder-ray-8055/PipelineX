"""Private workflow storage and journaled, one-stage-at-a-time execution."""
from uuid import uuid4
import re

from backend.engines.data_intelligence.loader import DatasetError
from backend.pipeline import graph, registry, runner
from . import dataset_service as datasets, version_service as versions
from . import evaluation_service as evaluation

ACTIVE = set()
MAX_WORKFLOWS = 20
MAX_RUNS = 40
MAX_DEFINITION_BYTES = 128_000
MAX_ATTEMPTS = 8


def compatible_evaluations(dataset, version, sheet, auto_id, optimization_id):
    with datasets.LOCK:
        model = registry.fitted(dataset,sheet,{"version_id":version,"auto_id":auto_id,
                                               "optimization_id":optimization_id})
        matches = []
        for report in evaluation.list_reports(dataset,version,sheet):
            try:
                registry.resolve(dataset,sheet,"evaluate",version,report["id"],{"model":model})
            except DatasetError:
                continue
            matches.append(report)
        return matches


def root(dataset):
    datasets.metadata(dataset)
    return datasets.directory(dataset)/"pipelines"


def load(path):
    return datasets.read_json(path,"This workflow or run could not be found.")


def config(body):
    if len(body.model_dump_json().encode()) > MAX_DEFINITION_BYTES:
        raise DatasetError("This workflow is too large. Reduce its stage settings.",413)
    allowed={"predict":{"schema_identity","request_id","preview_id","preview_identity","approved"},
             "export":{"request_id","approved"}}
    for node in body.nodes:
        if node.stage in allowed:
            if set(node.config)-allowed[node.stage] or any(
                type(value) is not bool if key=="approved" else
                not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{64}" if key.endswith("identity") else r"[0-9a-f]{32}",value)
                for key,value in node.config.items()
            ):
                raise DatasetError("Prediction and export stages accept only saved artifact references and approval settings.")
    return body.model_dump(exclude={"revision"})


def list_pipelines(dataset):
    with datasets.LOCK:
        return [load(path) for path in sorted(root(dataset).glob("*/definition.json"))]


def save(dataset, body, key=None):
    definition = config(body)
    graph.inspect(definition)
    with datasets.LOCK:
        directory = root(dataset)
        registry.worksheet(dataset,definition["sheet"],definition["version_id"])
        if key:
            old = load(directory/key/"definition.json")
            if body.revision != old["revision"]:
                raise DatasetError("The workflow changed in another tab. Reload before saving.",409)
            revision = old["revision"]+1
        else:
            if sum(1 for _ in directory.glob("*/definition.json"))>=MAX_WORKFLOWS:
                raise DatasetError("Remove an older workflow before saving another.",409)
            key,revision = uuid4().hex,1
        value = {"id":key,"revision":revision,"definition":definition}
        path = directory/key/"definition.json"
        path.parent.mkdir(parents=True,exist_ok=True)
        datasets.write_json(path,value)
        return value


def get(dataset,key):
    with datasets.LOCK:
        return load(root(dataset)/key/"definition.json")


def delete(dataset,key):
    with datasets.LOCK:
        directory = root(dataset)/key
        load(directory/"definition.json")
        # Keep the execution journal, including uncertain fits, available for deduplication.
        (directory/"definition.json").unlink()


def preview(dataset,key,body):
    with datasets.LOCK:
        pipeline = get(dataset,key)
        if pipeline["revision"] != body.revision:
            raise DatasetError("Save or reload this workflow revision before running it.",409)
        return runner.preview(dataset,pipeline,body.targets)


def start(dataset,key,body):
    with datasets.LOCK:
        directory = root(dataset)/key/"runs"
        path = directory/(body.request_id+".json")
        if path.is_file():
            existing = load(path)
            if existing["preview_identity"]!=body.preview_identity or existing["authorize_fitting"]!=body.authorize_fitting:
                raise DatasetError("This request ID already belongs to a different run.",409)
            return view(dataset,key,existing)
        result = preview(dataset,key,body)
        if result["identity"] != body.preview_identity:
            raise DatasetError("The execution preview changed. Review it again before running.",409)
        if any(stage["error"] for stage in result["stages"]):
            raise DatasetError("Resolve the highlighted stage settings before starting.",409)
        if sum(1 for _ in root(dataset).glob("*/runs/*.json"))>=MAX_RUNS:
            raise DatasetError(f"This dataset has reached its limit of {MAX_RUNS} saved runs. "
                               "Reopen an existing run to continue, or start a separate dataset workspace. "
                               "Run history is retained.",409)
        run = {"id":body.request_id,"preview_identity":result["identity"],"snapshot":result["snapshot"],
               "authorize_fitting":body.authorize_fitting,"created_at":versions.now(),
               "states":{node:{"status":"pending","attempts":{}} for node in result["snapshot"]["order"]}}
        directory.mkdir(parents=True,exist_ok=True)
        datasets.write_json(path,run)
        return view(dataset,key,run)


def view(dataset,key,run,verify=False):
    pipeline = get(dataset,key)
    nodes,parents,order,_,fingerprints = graph.inspect(run["snapshot"]["definition"])
    current = graph.inspect(pipeline["definition"])[-1]
    states = {name:dict(state) for name,state in run["states"].items()}
    for name in order:
        if name not in states:
            continue
        state = states[name]
        if state["status"] in {"completed","skipped"} and current.get(name)!=fingerprints[name]:
            state.update(status="stale",message="This stage or an upstream setting changed.")
        elif verify and state.get("artifact") and any(states[p]["status"]=="stale" for p in parents[name]):
            state.update(status="stale",message="An upstream artifact is stale.")
        elif verify and state.get("artifact"):
            try:
                registry.verify(dataset,run["snapshot"]["definition"],nodes[name],state["artifact"],
                                runner.input_refs(nodes,parents,states,name))
            except (DatasetError, OSError):
                state.update(status="stale",message="The saved artifact is missing or incompatible.")
        elif state["status"]=="running" and (dataset,key,run["id"],name) not in ACTIVE:
            state.update(status="blocked",message="The previous attempt ended without a receipt. Check its standalone workspace before starting another fit.")
        elif state["status"]=="pending" and any(states[p]["status"] not in {"completed","skipped"} for p in parents[name]):
            state.update(status="blocked",message="Complete the connected stages first.")
    return {**run,"states":states}


def get_run(dataset,key,run_id):
    with datasets.LOCK:
        return view(dataset,key,load(root(dataset)/key/"runs"/(run_id+".json")),verify=True)


def list_runs(dataset,key):
    with datasets.LOCK:
        get(dataset,key)
        return sorted([view(dataset,key,load(path)) for path in (root(dataset)/key/"runs").glob("*.json")],
                      key=lambda run:run["created_at"],reverse=True)


def prior_fit(dataset, digest):
    for path in root(dataset).glob("*/runs/*.json"):
        for state in load(path)["states"].values():
            if state.get("operation")==digest and state["status"] in {"completed","running","blocked"}:
                return state
    return None


def step(dataset,key,run_id,body):
    active = (dataset,key,run_id,body.node)
    with datasets.LOCK:
        pipeline = get(dataset,key)
        path = root(dataset)/key/"runs"/(run_id+".json")
        run = load(path)
        state = run["states"].get(body.node)
        if state is None:
            raise DatasetError("Choose a stage in this run.",404)
        if body.attempt_id in state["attempts"] or state["status"] in {"completed","skipped"}:
            return view(dataset,key,run)
        if state["status"] in {"running","blocked"}:
            raise DatasetError("This attempt is active or its outcome is uncertain. Check its standalone workspace.",409)
        if state["status"]=="failed" and not body.retry:
            raise DatasetError("Use Retry for this failed stage.",409)
        if len(state["attempts"])>=MAX_ATTEMPTS:
            raise DatasetError("This stage has reached its retry limit.",409)
        snapshot = run["snapshot"]
        if graph.inspect(pipeline["definition"])[-1].get(body.node)!=snapshot["fingerprints"][body.node]:
            raise DatasetError("This stage has changed. Preview a new run.",409)
        node,inputs = runner.verified_inputs(dataset,snapshot,run["states"],body.node)
        if node["stage"]=="evaluate" and not node["skip"] and not node["artifact_id"]:
            raise DatasetError("Confirm the held-out evaluation in the model workspace, then attach its saved report.",409)
        if node["stage"]=="source" and registry.worksheet(dataset,snapshot["definition"]["sheet"],
                snapshot["definition"]["version_id"])!=snapshot["source"]:
            raise DatasetError("The pinned worksheet changed. Review a new execution preview.",409)
        attempt = {"started_at":versions.now(),"inputs":inputs}
        digest = runner.operation_identity(dataset,snapshot,node,inputs)
        fitting = node["stage"] in registry.FITTING and not node["artifact_id"] and not node["skip"]
        if not node["skip"] and node["stage"] not in {"source","profile","model"}:
            existing = prior_fit(dataset,digest)
            if existing and (fitting or existing["status"]=="completed"):
                if existing["status"]!="completed":
                    raise DatasetError("An equivalent fit may already have run. Check its workspace and attach the saved artifact.",409)
                artifact = existing["artifact"]
                try:
                    registry.verify(dataset,snapshot["definition"],node,artifact,inputs)
                except DatasetError:
                    if fitting:
                        raise DatasetError("The previous fit is unavailable. Attach a verified artifact or change the fitting settings.",409) from None
                else:
                    state["attempts"][body.attempt_id] = attempt|{"status":"completed","finished_at":versions.now()}
                    state.update(status="completed",artifact=artifact,disposition="reused",message=None)
                    datasets.write_json(path,run)
                    return view(dataset,key,run)
        if fitting and not run["authorize_fitting"]:
            raise DatasetError("Review this exact run and authorize model fitting before starting.",409)
        state["attempts"][body.attempt_id] = attempt
        state.update(status="running",operation=digest,message=None)
        datasets.write_json(path,run)
        ACTIVE.add(active)
    try:
        if node["skip"]:
            outcome = {"status":"skipped","disposition":"skipped","artifact":inputs.get("worksheet") if node["stage"]=="clean" else None}
        elif node["stage"]=="source":
            outcome = {"status":"completed","disposition":"reused","artifact":snapshot["source"]}
        else:
            artifact,disposition = registry.execute(dataset,snapshot["definition"],node,inputs)
            expected = snapshot["resolved_artifacts"].get(body.node)
            if expected is not None and artifact != expected:
                raise DatasetError("The selected artifact changed after review. Preview a new run.",409)
            outcome = {"status":"completed","artifact":artifact,"disposition":disposition}
    except DatasetError as error:
        outcome = {"status":"failed","message":str(error),"disposition":"failed"}
    except Exception:
        outcome = {"status":"blocked","message":"The stage could have published an artifact. Check its workspace before attaching the result.",
                   "disposition":"uncertain"}
    finally:
        with datasets.LOCK:
            ACTIVE.discard(active)
            if path.is_file() and "outcome" in locals():
                run = load(path)
                state = run["states"][body.node]
                if outcome["status"]=="completed":
                    try:
                        runner.verified_inputs(dataset,snapshot,run["states"],body.node)
                    except (DatasetError, OSError):
                        outcome.update(status="blocked",disposition="uncertain",
                                       message="A source changed during execution. Check the standalone result before continuing.")
                state.update(outcome)
                state["attempts"][body.attempt_id].update(status=outcome["status"],finished_at=versions.now())
                datasets.write_json(path,run)
    return get_run(dataset,key,run_id)
