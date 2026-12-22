"""Spawn-safe prediction and exported model reload verification."""
from io import BytesIO
from zipfile import ZipFile

import joblib
from threadpoolctl import threadpool_limits

from backend.engines.prediction.inference import predict
from backend.engines.data_intelligence.loader import DatasetError
from .dataset_service import write_json


def run(directory,payload,frame,contract,package=None):
    try:
        with threadpool_limits(limits=1):
            pipeline=joblib.load(BytesIO(payload))
            result=predict(pipeline,frame,contract)
            if package is not None:
                with ZipFile(package) as archive:
                    exported=archive.read("model.joblib")
                if exported!=payload or predict(joblib.load(BytesIO(exported)),frame,contract)!=result:
                    raise DatasetError("The exported pipeline did not reproduce its predictions.",409)
        write_json(directory/"result.json",{"predictions":result},root=directory)
    except (ValueError,TypeError,KeyError,AttributeError,RuntimeError,OverflowError) as error:
        write_json(directory/"result.json",{"error":str(error) if isinstance(error,DatasetError)
                   else "The fitted model could not predict these inputs. Review the input schema."},root=directory)
