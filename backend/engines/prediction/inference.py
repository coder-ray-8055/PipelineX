"""Predict-only operations shared by local prediction and package verification."""
import numpy as np
import joblib

from backend.core import config
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.preprocessing.categories import category_name

MAX_PROBABILITIES=config.limit("PREDICTION_MAX_PROBABILITIES",500_000)


def predict(pipeline, frame, contract):
    before=joblib.hash(pipeline)
    predictions=np.asarray(pipeline.predict(frame))
    if predictions.shape!=(len(frame),):
        raise DatasetError("The fitted model returned an invalid prediction shape.",409)
    classes=[item["key"] for item in contract["classes"]]
    probabilities=None
    if contract["task"]=="classification":
        if list(pipeline.classes_)!=classes or not set(predictions)<=set(classes):
            raise DatasetError("The fitted model returned incompatible categories.",409)
        if hasattr(pipeline,"predict_proba") and len(frame)*len(classes)<=MAX_PROBABILITIES:
            probabilities=np.asarray(pipeline.predict_proba(frame),dtype=float)
            if (probabilities.shape!=(len(frame),len(classes)) or not np.isfinite(probabilities).all()
                    or (probabilities<0).any() or (probabilities>1).any()
                    or not np.allclose(probabilities.sum(axis=1),1,rtol=0,atol=1e-8)):
                raise DatasetError("The model returned invalid probabilities.",409)
        records=[{"record":i+1,"prediction":category_name(value),"class_key":str(value),
                  "probabilities":probabilities[i].tolist() if probabilities is not None else None}
                 for i,value in enumerate(predictions)]
    else:
        if not np.isfinite(predictions.astype(float)).all():
            raise DatasetError("The model returned a nonfinite numerical prediction.",409)
        records=[{"record":i+1,"prediction":float(value)} for i,value in enumerate(predictions)]
    if before!=joblib.hash(pipeline):
        raise DatasetError("The fitted pipeline changed during prediction.",409)
    return records
