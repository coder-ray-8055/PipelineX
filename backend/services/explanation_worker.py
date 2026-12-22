"""Spawn-safe explanation worker with no partial publication."""
from io import BytesIO

import joblib
from threadpoolctl import threadpool_limits

from backend.engines import explainability
from backend.engines.data_intelligence.loader import DatasetError
from .dataset_service import write_json


def run(folder, payload, reference, rows, source, recorded, selected, classes, local):
    try:
        with threadpool_limits(limits=1):
            pipeline = joblib.load(BytesIO(payload))
            before = joblib.hash(pipeline)
            result = explainability.explain(pipeline,reference,rows,source,recorded,selected,classes,local)
            if before != joblib.hash(pipeline):
                raise DatasetError("The fitted pipeline changed while generating the explanation.")
    except DatasetError as error:
        write_json(folder/"result.json",{"error":str(error)},root=folder)
    except (ValueError,TypeError,IndexError,AttributeError,RuntimeError,NotImplementedError):
        write_json(folder/"result.json",{"error":"SHAP could not verify this fitted model. Review its prepared inputs and fitted artifact."},root=folder)
    else:
        write_json(folder/"result.json",{"result":result},root=folder)
