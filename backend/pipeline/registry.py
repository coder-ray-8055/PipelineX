"""Adapters to existing workspace services and typed request contracts."""
from pydantic import ValidationError

from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.evaluation_identity import file_identity, identity
from backend.schemas.automl import AutoMLRequest
from backend.schemas.cleaning import Approval
from backend.schemas.eda import Settings
from backend.schemas.explainability import ExplainRequest
from backend.schemas.feature_engineering import FeatureRequest
from backend.schemas.optimization import SearchRequest
from backend.schemas.preprocessing import PreparationPlan
from backend.schemas.prediction import Batch, Export
from backend.services import prediction_service as predictions, export_service as exports
from backend.services import (automl_service as auto, cleaning_service as cleaning, eda_service as eda,
    evaluation_service as evaluation, explanation_service as explanation, feature_service as features,
    optimization_service as optimization, preprocessing_service as preparation, version_service as versions)

FITTING = {"compare", "optimize"}
OPTIONAL = {"profile","clean","explore","engineer","optimize","evaluate","explain","predict","export"}
ADAPTERS = {"explore": (Settings,eda.compute), "prepare": (PreparationPlan,preparation.create),
            "engineer": (FeatureRequest,features.create), "compare": (AutoMLRequest,auto.create),
            "optimize": (SearchRequest,optimization.create), "explain": (ExplainRequest,explanation.create),
            "predict": (Batch,lambda dataset,version,sheet,body: predictions.summary(predictions.create(dataset,version,sheet,body,True))),
            "export": (Export,exports.create)}


def request(schema, config):
    try:
        return schema.model_validate(config)
    except ValidationError as error:
        issue = error.errors(include_input=False,include_context=False)[0]
        where = ".".join(map(str,issue["loc"]))
        raise DatasetError(f"Check stage settings ({where}). {issue['msg']}") from None


def validate(node, definition):
    stage = node["stage"]
    config = node["config"]
    if node["skip"]:
        if stage not in OPTIONAL:
            raise DatasetError("This stage is required and cannot be skipped.")
        return
    if node["artifact_id"]:
        if stage in {"source","profile","model"} or config:
            raise DatasetError("Choose either a saved artifact or editable settings.")
        return
    if stage in {"source","profile","model","evaluate"}:
        if config:
            raise DatasetError("This stage uses only its connected input or an approved report.")
        return
    placeholder = "0"*32
    supplied = {"clean":{"source_version":definition["version_id"],"sheet":definition["sheet"]},
                "engineer":{"preparation_id":placeholder},
                "compare":{"preparation_id":placeholder,"feature_id":None},
                "explain":{"auto_id":placeholder,"optimization_id":None},
                "predict":{"auto_id":placeholder,"optimization_id":None},
                "export":{"auto_id":placeholder,"optimization_id":None}}.get(stage,{})
    if set(config) & supplied.keys():
        raise DatasetError("Source identifiers come from connected stages.")
    request(Approval if stage=="clean" else ADAPTERS[stage][0], config | supplied)


def verify(dataset, definition, node, ref, inputs):
    stage, sheet = node["stage"], definition["sheet"]
    if ref["kind"]=="worksheet":
        current = worksheet(dataset,sheet,ref["id"])
    elif stage=="model":
        current = fitted(dataset,sheet,ref)
    elif stage=="profile":
        current,_ = execute(dataset,definition,node,inputs)
    else:
        current = resolve(dataset,sheet,stage,ref["version_id"],ref["id"],inputs)
    if current!=ref:
        raise DatasetError("An upstream artifact changed. Start a new run with compatible inputs.",409)


def worksheet(dataset, sheet, version):
    context = features.scoped(dataset,version,sheet)
    path = context[0]/"original" if version == context[3] else versions.stored_path(context[0],version)
    info = versions.version_info(dataset,context,version,"understand")
    return {"kind":"worksheet","id":version,"version_id":version,"checksum":file_identity(path),
            "parent":info["parent"]}


def fitted(dataset, sheet, ref):
    version = ref["version_id"]
    context = features.scoped(dataset,version,sheet)
    base,run,folder,meta,*_ = evaluation.training_provenance(
        context,dataset,version,ref["auto_id"],ref.get("optimization_id"))
    if file_identity(folder/"model.joblib") != meta["artifact"]:
        raise DatasetError("The saved fitted model failed its original checksum.",409)
    return {"kind":"model","id":run["id"],"version_id":version,"auto_id":base["id"],
            "optimization_id":ref.get("optimization_id"),"checksum":meta["artifact"]}


def execute(dataset, definition, node, inputs):
    stage, attached = node["stage"],node["artifact_id"]
    config = node["config"].copy()
    sheet = definition["sheet"]
    if stage == "source":
        return worksheet(dataset,sheet,definition["version_id"]),"reused"
    version = next(iter(inputs.values()))["version_id"]
    if any(ref["version_id"]!=version for ref in inputs.values()):
        raise DatasetError("Connected artifacts come from different worksheet versions.",409)
    scope = (dataset,version,sheet)
    if stage == "clean":
        if attached:
            out = worksheet(dataset,sheet,attached)
            if out["parent"] != version:
                raise DatasetError("The cleaned version must directly descend from the connected worksheet.",409)
            return out,"reused"
        result = cleaning.apply_plan(dataset,request(Approval,config|{"source_version":version,"sheet":sheet}))
        return worksheet(dataset,sheet,result["id"]),"generated"
    if stage == "profile":
        profile = cleaning.get_profile(dataset,sheet,version,"understand")
        return {"kind":stage,"id":version,"version_id":version,"checksum":identity(profile)},"reused"
    if stage == "model":
        upstream = next(iter(inputs.values()))
        return fitted(dataset,sheet,upstream),"reused"
    if stage == "evaluate" and not attached:
        raise DatasetError("Open the evaluation workspace, confirm the model and holdout, then attach its saved report.",409)
    fill = {}
    if stage in {"engineer","compare"}:
        fill["preparation_id"] = inputs["prepare"]["id"]
    if stage == "compare":
        engineering = inputs.get("engineer")
        if engineering and engineering.get("preparation_id") != fill["preparation_id"]:
            raise DatasetError("Feature plan and preparation do not match.",409)
        fill["feature_id"] = engineering["id"] if engineering else None
    if stage in {"explain","predict","export"}:
        fill.update({key:inputs["model"].get(key) for key in ("auto_id","optimization_id")})
    if attached:
        return resolve(dataset,sheet,stage,version,attached,inputs),"reused"
    schema, handler = ADAPTERS[stage]
    settings = request(schema,config|fill)
    args = (*scope,inputs["compare"]["id"]) if stage=="optimize" else scope
    result = handler(*args,settings)
    return reference(stage,version,result,inputs),"generated"


def reference(stage, version, result, inputs):
    ref = {"kind":stage,"id":result["id"],"version_id":version,"checksum":identity(result)}
    if stage=="engineer":
        ref["preparation_id"] = result["preparation_id"]
    if stage=="compare":
        ref["auto_id"] = result["id"]
    if stage=="optimize":
        ref.update(auto_id=inputs["compare"]["id"],optimization_id=result["id"])
    if stage in {"predict","export"}:
        ref.update(auto_id=result["selection"]["auto_id"],optimization_id=result["selection"]["optimization_id"])
    return ref


def resolve(dataset,sheet,stage,version,identifier,inputs):
    scope = (dataset,version,sheet)
    if stage=="optimize":
        result = optimization.get(*scope,inputs["compare"]["id"],identifier)
    else:
        readers = {"explore":eda.get,"prepare":preparation.get,"engineer":features.get,"compare":auto.get,
                   "evaluate":evaluation.get,"explain":explanation.get,
                   "predict":lambda *args: predictions.summary(predictions.get(*args)),"export":exports.get}
        result = readers[stage](*scope,identifier)
    if stage in {"engineer","compare"} and result["preparation_id"]!=inputs["prepare"]["id"]:
        raise DatasetError("This artifact uses a different preparation.",409)
    if stage=="compare" and result.get("feature_id")!=inputs.get("engineer",{}).get("id"):
        raise DatasetError("This comparison uses a different feature plan.",409)
    if stage in {"evaluate","explain"}:
        selected = result["selected"] if stage=="evaluate" else result["selection"]
        model = inputs["model"]
        if any(selected.get(key)!=model.get(key) for key in ("auto_id","optimization_id")) or selected.get("artifact")!=model["checksum"]:
            raise DatasetError("This report belongs to a different fitted model.",409)
    if stage in {"predict","export"}:
        selected=result["selection"]
        model=inputs["model"]
        if any(selected.get(key)!=model.get(key) for key in ("auto_id","optimization_id")) or selected["artifact"]!=model["checksum"]:
            raise DatasetError("This result belongs to a different fitted model.",409)
    return reference(stage,version,result,inputs)
