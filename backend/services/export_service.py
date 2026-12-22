"""Export exact internally verified fitted bytes and compatible source requirements."""
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED
import json

from backend.core import config
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.evaluation_identity import identity
from . import automl_service, dataset_service as datasets, prediction_service as predictions
from . import version_service

MAX_EXPORTS=config.limit("MODEL_EXPORT_MAX_RUNS",10)
MAX_PACKAGE=config.limit("MODEL_EXPORT_MAX_BYTES",32_000_000)


def files(payload,contract,meta,spec,run):
    def encoded(value):
        return json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2).encode()
    source={path.relative_to(config.ROOT).as_posix():sha256(path.read_bytes()).hexdigest()
            for directory in ("engines","schemas") for path in (config.ROOT/"backend"/directory).rglob("*.py")}
    dependencies=meta["dependencies"] | {name:version(name) for name in (
        "openpyxl","et-xmlfile","pydantic","pydantic-core","annotated-types","typing-extensions",
        "typing-inspection","python-dateutil","pytz","tzdata","six")}
    contents={
        "model.joblib":payload,
        "input-schema.json":encoded(contract),
        "training-specification.json":encoded(spec),
        "feature-lineage.json":encoded(run["lineage"]),
        "requirements.txt":("\n".join(f"{name}=={value}" for name,value in dependencies.items()
                                       if name!="python")+"\n").encode(),
        "README.md":("PipelineX fitted model export\n\nUse only trusted Joblib files: deserialization can execute code. "
                     "The model requires the compatible PipelineX Python engine modules and dependency versions listed "
                     "in manifest.json. The source checkout may contain uncommitted changes; use the recorded source "
                     "hashes to identify matching modules. No standalone or ONNX compatibility is promised. "
                     "Supply raw inputs in the order and representation described in input-schema.json. "
                     "Do not fit the pipeline again to make predictions.\n").encode(),
    }
    manifest={"schema":1,"artifact":meta["artifact"],"manifest_identity":identity(meta),
              "scope":meta["scope"],"preparation_id":meta["preparation_id"],"feature_id":meta["feature_id"],
              "run_id":meta["run_id"],"parameters":meta["parameters"],"classes":meta["classes"],
              "dependencies":dependencies,"training_dependencies":meta["dependencies"],"source_requirements":source,
              "source_revision_note":"Working tree may include uncommitted changes; source hashes are authoritative.",
              "checksums":{name:sha256(data).hexdigest() for name,data in contents.items()}}
    contents["manifest.json"]=encoded(manifest)
    return contents


def create(dataset,version,sheet,body):
    if not body.approved:
        raise DatasetError("Confirm the selected fitted model before exporting.",409)
    if not automl_service.TRAINING.acquire(blocking=False):
        raise DatasetError("A model operation is running. Wait and retry.",409)
    try:
        with datasets.LOCK:
            _,selection,contract,payload,meta,spec,run,train=predictions.bind(dataset,version,sheet,body)
            key=body.request_id
            destination=predictions.path_for(dataset,"exports",key)
            if destination.exists():
                report=predictions.read(dataset,version,sheet,"exports",key)
                if report["selection"]!=selection:
                    raise DatasetError("This export request ID belongs to another model.",409)
                return report
            predictions.ensure_unused(dataset,"exports",key)
            if sum(1 for _ in destination.parent.glob("*.json"))>=MAX_EXPORTS:
                raise DatasetError("Remove an older export before creating another.",409)
            predictions.reserve_request(dataset,"exports",key,identity(selection))
            # Use only the attested original training projection to verify the package.
            frame=train[[field["name"] for field in contract["fields"]]].iloc[:8].copy()
        with TemporaryDirectory(prefix=".export-",dir=config.STORAGE) as temp:
            package=datasets.private_path(Path(temp)/"model.zip")
            with ZipFile(package,"w",compression=ZIP_DEFLATED) as archive:
                for name,data in files(payload,contract,meta,spec,run).items():
                    archive.writestr(name,data)
            if package.stat().st_size>MAX_PACKAGE:
                raise DatasetError(f"The resulting export exceeds the {MAX_PACKAGE:,}-byte limit.",413)
            predictions.execute_worker(payload,frame,contract,package)
            data=package.read_bytes()
            report={"id":key,"selection":selection,"created_at":version_service.now(),
                    "schema_identity":contract["identity"],"checksum":sha256(data).hexdigest(),
                    "bytes":len(data),"reload_verified":True}
            with datasets.LOCK:
                if predictions.bind(dataset,version,sheet,body)[1]!=selection:
                    raise DatasetError("The fitted source changed before export publication.",409)
                destination.parent.mkdir(exist_ok=True,mode=0o700)
                zip_path=destination.with_suffix(".zip")
                package.replace(zip_path)
                try:
                    predictions.save(dataset,"exports",key,report,MAX_EXPORTS)
                except BaseException:
                    zip_path.unlink(missing_ok=True)
                    raise
        return report
    finally:
        automl_service.TRAINING.release()


def download(dataset,version,sheet,key):
    with datasets.LOCK:
        report=predictions.read(dataset,version,sheet,"exports",key)
        data=datasets.private_path(predictions.path_for(dataset,"exports",key).with_suffix(".zip")).read_bytes()
        if sha256(data).hexdigest()!=report["checksum"]:
            raise DatasetError("The export checksum does not match.",409)
        return data


def get(dataset,version,sheet,key,delete=False):
    with datasets.LOCK:
        report=predictions.get(dataset,version,sheet,key,"exports",delete)
        if delete:
            predictions.path_for(dataset,"exports",key).with_suffix(".zip").unlink(missing_ok=True)
        return report
