"""Bounded, provenance-bound private new-record predictions."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
import json

from backend.core import config
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.data_intelligence.profiler import scalar
from backend.engines.evaluation_identity import identity
from backend.engines.prediction import validation
from . import automl_service, dataset_service as datasets, model_artifact_service as models
from . import optimization_worker, prediction_worker, version_service

MAX_RUNS=config.limit("PREDICTION_MAX_RUNS",20)
MAX_PREVIEWS=config.limit("PREDICTION_MAX_PREVIEWS",10)
MAX_BYTES=config.limit("PREDICTION_MAX_RESULT_BYTES",20_000_000)
MAX_RECEIPTS=config.limit("PREDICTION_MAX_RECEIPTS",1000)
DEADLINE=config.limit("PREDICTION_DEADLINE_SECONDS",45)


def path_for(dataset,kind,key=None):
    folder=datasets.directory(dataset)/kind
    return datasets.private_path(folder/(key+".json") if key else folder)


def bind(dataset,version,sheet,body):
    source=models.source(dataset,version,sheet,body.auto_id,body.optimization_id)
    if getattr(body,"schema_identity",source[2]["identity"])!=source[2]["identity"]:
        raise DatasetError("The model input schema changed. Open it again.",409)
    return source


def contract(dataset,version,sheet,selection):
    with datasets.LOCK:
        return bind(dataset,version,sheet,selection)[2]


def read(dataset,version,sheet,kind,key):
    import re
    if not re.fullmatch(r"[0-9a-f]{32}",key):
        raise DatasetError("This saved result was not found.",404)
    from . import feature_service
    context=feature_service.scoped(dataset,version,sheet)
    value=datasets.read_json(path_for(dataset,kind,key),"This saved result was not found.")
    result=value["report"]
    scope=result["selection"]
    if value["checksum"]!=identity(result) or (scope["dataset_id"],scope["version_id"],scope["sheet"])!=(dataset,version,context[2]):
        raise DatasetError("This saved result is incompatible with the selected worksheet.",409)
    return result


def save(dataset,kind,key,report,limit):
    folder=path_for(dataset,kind)
    if sum(1 for _ in folder.glob("*.json"))>=limit:
        raise DatasetError("Saved result limit reached. Remove an older result before continuing.",409)
    package={"checksum":identity(report),"report":report}
    if len(json.dumps(package,ensure_ascii=False,allow_nan=False).encode())>MAX_BYTES:
        raise DatasetError("This result exceeds the private storage limit.",413)
    folder.mkdir(exist_ok=True,mode=0o700)
    datasets.write_json(path_for(dataset,kind,key),package)


def deleted_receipts(dataset,kind):
    path=datasets.directory(dataset)/(kind+"-deleted.json")
    return datasets.read_json(path,"Deleted result receipts are unavailable.") if path.exists() else {}


def ensure_unused(dataset,kind,key):
    receipts=deleted_receipts(dataset,kind)
    if key in receipts:
        raise DatasetError("This request ID belongs to a deleted result. Start a new request.",409)
    if len(receipts)>=MAX_RECEIPTS:
        raise DatasetError("This dataset reached its retained request-history limit. Use a separate dataset workspace.",409)


def reserve_request(dataset,kind,key,request):
    """Persist the identity before dispatch, even if execution later fails."""
    path=datasets.directory(dataset)/(kind+"-requests.json")
    receipts=datasets.read_json(path,"Request history is unavailable.") if path.exists() else {}
    if key in receipts:
        if receipts[key]!=request:
            raise DatasetError("This request ID was already used for different inputs or model settings.",409)
        return
    if len(receipts)>=MAX_RECEIPTS:
        raise DatasetError("This dataset reached its retained request-history limit. Use a separate dataset workspace.",409)
    receipts[key]=request
    datasets.write_json(path,receipts)


def preview(dataset,version,sheet,selection,payload,types):
    with datasets.LOCK:
        _,selected,schema,*_=bind(dataset,version,sheet,selection)
        rows=validation.csv_records(payload,[field["name"] for field in schema["fields"]])
        frame,warnings=validation.validate(rows,schema,types,batch=True)
        value={"id":uuid4().hex,"selection":selected,"schema_identity":schema["identity"],
               "input_checksum":sha256(payload).hexdigest(),"types":types,"rows":rows,
               "count":len(frame),"warnings":warnings,"created_at":version_service.now()}
        value["preview_identity"]=identity(value)
        save(dataset,"prediction-previews",value["id"],value,MAX_PREVIEWS)
        return {key:value[key] for key in ("id","selection","schema_identity","preview_identity","count","warnings")} | {
            "rows":rows[:10]}


def execute_worker(payload,frame,schema,package=None):
    with TemporaryDirectory(prefix=".predict-",dir=config.STORAGE) as temp:
        working=datasets.private_path(Path(temp))
        timeout,code=optimization_worker.isolated(prediction_worker.run,(working,payload,frame,schema,package),DEADLINE)
        if timeout:
            raise DatasetError(f"Prediction exceeded the {DEADLINE}-second processing limit.",408)
        if code!=0:
            raise DatasetError("The prediction worker stopped. No result was saved.",500)
        response=datasets.read_json(working/"result.json","The prediction worker did not return a result.")
        if "error" in response:
            raise DatasetError(response["error"],422)
        return response["predictions"]


def create(dataset,version,sheet,body,batch=False):
    if not automl_service.TRAINING.acquire(blocking=False):
        raise DatasetError("A model operation is running. Wait for it to finish and retry.",409)
    try:
        with datasets.LOCK:
            _,selected,schema,payload,*_=bind(dataset,version,sheet,body)
            if batch:
                if not body.approved:
                    raise DatasetError("Approve the exact batch preview first.",409)
                saved=read(dataset,version,sheet,"prediction-previews",body.preview_id)
                if (saved["preview_identity"]!=body.preview_identity or saved["selection"]!=selected
                        or saved["schema_identity"]!=schema["identity"]):
                    raise DatasetError("The batch preview changed. Review it again.",409)
                rows,types=saved["rows"],saved["types"]
                checksum=saved["input_checksum"]
            else:
                rows,types=[body.inputs],{}
                try:
                    checksum=identity(rows)
                except (ValueError,TypeError):
                    raise DatasetError("Prediction inputs must contain finite, supported values.") from None
            request=identity({"selection":selected,"schema":schema["identity"],"input":checksum,"types":types,
                              "mode":"batch" if batch else "single"})
            key=body.request_id
            target=path_for(dataset,"predictions",key)
            if target.is_file():
                report=read(dataset,version,sheet,"predictions",key)
                if report["request_identity"]!=request:
                    raise DatasetError("This request ID already belongs to different prediction inputs.",409)
                return report
            ensure_unused(dataset,"predictions",key)
            if sum(1 for _ in target.parent.glob("*.json"))>=MAX_RUNS:
                raise DatasetError("Remove an older prediction result before making another.",409)
            frame,warnings=validation.validate(rows,schema,types,batch=batch)
            reserve_request(dataset,"predictions",key,request)
        result=execute_worker(payload,frame,schema)
        report={"id":key,"selection":selected,"schema_identity":schema["identity"],"request_identity":request,
                "input_checksum":checksum,"created_at":version_service.now(),"task":schema["task"],"target":schema["target"],
                "classes":schema["classes"],"count":len(result),"fields":[item["name"] for item in schema["fields"]],
                "warnings":warnings,"rows":result,"inputs":rows,"input_types":types,
                "preview_identity":body.preview_identity if batch else None}
        with datasets.LOCK:
            if bind(dataset,version,sheet,body)[1]!=selected:
                raise DatasetError("The selected model changed before publication.",409)
            if batch and read(dataset,version,sheet,"prediction-previews",body.preview_id)["preview_identity"]!=body.preview_identity:
                raise DatasetError("The approved input preview changed before publication.",409)
            save(dataset,"predictions",key,report,MAX_RUNS)
        return report
    finally:
        automl_service.TRAINING.release()


def list_reports(dataset,version,sheet,kind="predictions"):
    with datasets.LOCK:
        from . import feature_service
        context=feature_service.scoped(dataset,version,sheet)
        result=[]
        for path in path_for(dataset,kind).glob("*.json"):
            entry=datasets.read_json(path,"Saved history is unreadable.")["report"]
            if (entry["selection"]["version_id"],entry["selection"]["sheet"])==(version,context[2]):
                result.append({key:value for key,value in entry.items() if key not in {"rows","inputs"}})
        return sorted(result,key=lambda item:item["created_at"],reverse=True)


def get(dataset,version,sheet,key,kind="predictions",delete=False):
    with datasets.LOCK:
        report=read(dataset,version,sheet,kind,key)
        if delete:
            if kind in {"predictions","exports"}:
                receipts=deleted_receipts(dataset,kind)
                receipts[key]=report["request_identity"] if kind=="predictions" else report["checksum"]
                datasets.write_json(datasets.directory(dataset)/(kind+"-deleted.json"),receipts)
            path_for(dataset,kind,key).unlink()
        return report


def summary(report):
    return {key:value for key,value in report.items() if key not in {"rows","inputs"}}
