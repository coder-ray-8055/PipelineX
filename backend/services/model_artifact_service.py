"""Resolve exclusively server-owned fitted artifacts with existing provenance checks."""
from io import BytesIO

import joblib
from backend.engines.evaluation_identity import identity
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.prediction.schema import schema
from . import evaluation_service as evaluation, feature_service, explanation_service


def source(dataset, version, sheet, auto_id, optimization_id):
    context=feature_service.scoped(dataset,version,sheet)
    base,run,folder,meta,seal,partition,spec,train=evaluation.training_provenance(
        context,dataset,version,auto_id,optimization_id)
    payload=evaluation.verified_artifact(folder,meta)
    pipeline=joblib.load(BytesIO(payload))
    contract=schema(pipeline,spec,train,meta)
    selection={"dataset_id":dataset,"version_id":version,"sheet":context[2],
               "auto_id":auto_id,"optimization_id":optimization_id,
               "artifact":meta["artifact"],"manifest":identity(meta),
               "preparation_id":meta["preparation_id"],"feature_id":meta["feature_id"]}
    return context,selection,contract,payload,meta,spec,run,train


def options(dataset,version,sheet):
    from . import dataset_service
    with dataset_service.LOCK:
        items=explanation_service.options(dataset,version,sheet,None,None,0,25)["models"]
        available=[]
        for item in items:
            try:
                source(dataset,version,sheet,item["auto_id"],item["optimization_id"])
            except (DatasetError,OSError,ValueError,AttributeError):
                continue
            available.append(item)
        return available
