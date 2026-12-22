"""Attested training projections, bounded SHAP computation, and private reports."""
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

from backend.core import config
from backend.engines import explainability as engine
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.evaluation_identity import file_identity, identity
from backend.engines.preprocessing.categories import category_name
from backend.schemas.explainability import ExplainRequest
from . import automl_service, dataset_service as datasets, evaluation_service, explanation_worker
from . import feature_service, optimization_worker, version_service

MAX_RUNS = 10
MAX_BYTES = 8_000_000
DEADLINE = 45


def root(context):
    return context[0]/"explanations"


def dependencies():
    return automl_service.dependencies() | {name:version(name) for name in ("shap","slicer","tqdm","packaging","cloudpickle")}


def model_option(context, dataset_id, version_id, auto_id, opt_id):
    base,run,_,meta = evaluation_service.model(context,dataset_id,version_id,auto_id,opt_id)
    name = run["candidate_name"] if opt_id else next(
        candidate["name"] for candidate in base["candidates"] if candidate["id"]==base["leader"])
    return {"auto_id":auto_id,"optimization_id":opt_id,"name":name,"target":base["target"],"task":base["task"],
            "created_at":run["created_at"],"classes":[{"id":value,"name":category_name(value)} for value in meta["classes"]]}


def options(dataset_id, version_id, sheet, auto_id, opt_id, offset, limit):
    with datasets.LOCK:
        context = feature_service.scoped(dataset_id,version_id,sheet)
        if auto_id:
            base,_,_,_,_,_,_,train = evaluation_service.training_provenance(context,dataset_id,version_id,auto_id,opt_id)
            records = [int(i)+1 for i in train.index]
            return {"records":records[offset:offset+limit],"total":len(records),"offset":offset,
                    "model":model_option(context,dataset_id,version_id,base["id"],opt_id)}
        models = []
        for base in automl_service.list_runs(dataset_id,version_id,context[2]):
            try:
                models.append(model_option(context,dataset_id,version_id,base["id"],None))
            except DatasetError:
                pass
            folder = automl_service.root(context)/base["id"]/"optimization"
            for path in folder.glob("*/evaluation.json"):
                if path.parent.name.startswith("."):
                    continue
                try:
                    models.append(model_option(context,dataset_id,version_id,base["id"],path.parent.name))
                except DatasetError:
                    continue
        return {"models":models}


def read_report(path):
    record = datasets.read_json(path,"This saved explanation was not found.")
    report = record.get("report")
    if not report or report.get("id") != path.stem or record.get("checksum") != identity(report):
        raise DatasetError("This saved explanation failed its integrity check. Remove it and try again.",409)
    return report


def prepared_source(context,dataset_id,version_id,request):
    base,run,folder,meta,seal,_,spec,train = evaluation_service.training_provenance(
        context,dataset_id,version_id,request.auto_id,request.optimization_id)
    if (meta["classes"] and request.selected_class not in meta["classes"]) or (
            not meta["classes"] and request.selected_class is not None):
        raise DatasetError("Choose one of the fitted model's answer categories for classification only.")
    records = [int(i)+1 for i in train.index]
    if request.record is not None and request.record not in records:
        raise DatasetError("Choose an original training record. Held-out or new records cannot be explained here.")
    lineage = run["lineage"]
    seed = base["seed"]
    reference = engine.sample(records,engine.REFERENCE_ROWS,seed)
    explained = [request.record] if request.scope=="local" else engine.sample(records,engine.GLOBAL_ROWS,seed+1)
    if not lineage or len(lineage)>engine.MAX_FEATURES or (len(reference)+len(explained))*len(lineage)>engine.MAX_CELLS:
        raise DatasetError("The fitted model exceeds the explanation input limit. Use a compatible narrower fitted model.",413)
    settings = {"version":engine.VERSION,"scope":request.scope,"class":request.selected_class,"record":request.record,
                "auto_id":request.auto_id,"optimization_id":request.optimization_id,
                "artifact":meta["artifact"],"manifest":identity(meta),"training_fingerprint":meta["training_fingerprint"],
                "partition":seal["partition"],"reference_records":reference,"explained_records":explained,
                "sampling":{"algorithm":"uniform_without_replacement_source_order","reference_seed":seed,
                            "explanation_seed":seed+1 if request.scope=="global" else None},"dependencies":dependencies()}
    frame = train.drop(columns=[base["target"]])
    return settings,folder,meta,spec,lineage,frame.loc[[i-1 for i in reference]],frame.loc[[i-1 for i in explained]]


def create(dataset_id,version_id,sheet,request):
    if not automl_service.TRAINING.acquire(blocking=False):
        raise DatasetError("A model operation is already running. Wait for it to finish and retry.",409)
    try:
        with datasets.LOCK:
            context = feature_service.scoped(dataset_id,version_id,sheet)
            settings,folder,meta,spec,lineage,reference,rows = prepared_source(context,dataset_id,version_id,request)
            payload = evaluation_service.verified_artifact(folder,meta)
            key = identity(settings)[:32]
            path = root(context)/(key+".json")
            if path.is_file():
                cached = read_report(path)
                if cached["selection"] != settings:
                    raise DatasetError("This cached explanation no longer matches the selected model.",409)
                return cached
            if sum(1 for _ in root(context).glob("*.json"))>=MAX_RUNS:
                raise DatasetError("Remove an older saved explanation before creating another.",409)
        with TemporaryDirectory(prefix=".shap-",dir=config.STORAGE) as temporary:
            working = datasets.private_path(Path(temporary))
            timeout,code = optimization_worker.isolated(explanation_worker.run,(working,payload,reference,rows,spec,lineage,
                       request.selected_class,meta["classes"],request.scope=="local"),DEADLINE)
            if timeout:
                raise DatasetError("Explanation exceeded the 45-second limit. No partial explanation was saved.",408)
            if code!=0:
                raise DatasetError("The explanation worker stopped. No explanation was saved.",500)
            response = datasets.read_json(working/"result.json","The explanation worker did not return a result.")
            if "error" in response:
                raise DatasetError(response["error"])
            report = {"id":key,"created_at":version_service.now(),"dataset_id":dataset_id,"version_id":version_id,
                      "sheet":context[2],"selection":settings,
                      "class_name":category_name(request.selected_class) if request.selected_class else None,
                      **response["result"]}
            output = working/"report.json"
            datasets.write_json(output,{"checksum":identity(report),"report":report})
            if output.stat().st_size>MAX_BYTES:
                raise DatasetError("This explanation exceeds the 8 MB storage limit.",413)
            with datasets.LOCK:
                latest = feature_service.scoped(dataset_id,version_id,context[2])
                current,latest_folder,verified,_,_,_,_ = prepared_source(latest,dataset_id,version_id,request)
                if current!=settings or file_identity(latest_folder/"model.joblib")!=verified["artifact"]:
                    raise DatasetError("The fitted source changed during explanation. No report was saved.",409)
                path.parent.mkdir(mode=0o700,exist_ok=True)
                output.replace(path)
        return report
    finally:
        automl_service.TRAINING.release()


def list_reports(dataset_id,version_id,sheet):
    with datasets.LOCK:
        context = feature_service.scoped(dataset_id,version_id,sheet)
        reports = [read_report(path) for path in root(context).glob("*.json")]
        return [{"id":r["id"],"created_at":r["created_at"],"scope":r["selection"]["scope"],"class_name":r["class_name"],
                 "record":r["selection"]["record"]} for r in sorted(reports,key=lambda r:r["created_at"],reverse=True)
                if (r["version_id"],r["sheet"])==(version_id,context[2])]


def get(dataset_id,version_id,sheet,report_id,delete=False):
    with datasets.LOCK:
        context = feature_service.scoped(dataset_id,version_id,sheet)
        if len(report_id)!=32 or any(char not in "0123456789abcdef" for char in report_id):
            raise DatasetError("This saved explanation was not found.",404)
        path = root(context)/(report_id+".json")
        if delete:
            # Scope checking still works when the payload is readable but its checksum fails.
            report = datasets.read_json(path,"This saved explanation was not found.")["report"]
        else:
            report = read_report(path)
        if (report["version_id"],report["sheet"])!=(version_id,context[2]):
            raise DatasetError("This explanation was not found for this worksheet version.",404)
        if delete:
            path.unlink()
        else:
            selected = report["selection"]
            request = ExplainRequest.model_validate({"auto_id":selected["auto_id"],"optimization_id":selected["optimization_id"],
                "scope":selected["scope"],"selected_class":selected["class"],"record":selected["record"]})
            current,folder,meta,_,_,_,_ = prepared_source(context,dataset_id,version_id,request)
            if current!=selected or file_identity(folder/"model.joblib")!=meta["artifact"]:
                raise DatasetError("This explanation no longer matches the fitted model or dependencies. Generate a new one.",409)
        return report
