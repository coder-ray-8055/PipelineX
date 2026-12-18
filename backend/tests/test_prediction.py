import pytest
from backend.engines.prediction.validation import validate
from backend.engines.data_intelligence.loader import DatasetError


def test_explicit_category_types_and_invalid_numbers():
    contract={"fields":[{"name":"category","kind":"category","types":["str","int"],"categories":[
        {"key":'["str", "001"]',"label":"001"},{"key":'["int", 1]',"label":"1"}],
        "allows_missing":True,"trim":False,"case":"none","operations":[]}]}
    with pytest.raises(DatasetError,match="original type"):
        validate([{"category":"001"}],contract,batch=True)
    frame,warnings=validate([{"category":"001"},{"category":"new"}],contract,{"category":"str"},batch=True)
    assert frame.iloc[0,0]=="001" and len(warnings)==1
    frame,_=validate([{"category":{"category_key":'["int", 1]'}}],contract)
    assert type(frame.iloc[0,0]) is int
    with pytest.raises(DatasetError):
        validate([{"category":"001"}],contract,{"category":"int"},batch=True)

import numpy as np
import pandas as pd
from backend.engines.prediction.inference import predict
from backend.engines.prediction.schema import schema
from backend.engines.automl import composite,estimator
from backend.schemas.preprocessing import PreparationPlan


def test_fitted_derived_inputs_and_pca_need_no_refitting(monkeypatch):
    plan=PreparationPlan(task="regression",target="answer",confirmed=True,features=[
        {"column":"x","kind":"numeric","imputation":"median","scaling":"standard"},
        {"column":"z","kind":"numeric","imputation":"median"}]).model_dump()
    columns=["x","z","extra","answer"]
    engineering={"preparation":plan,"columns":columns,"options":{"excluded":[],
        "transformations":[{"method":"add","column":"x","other":"extra"}],
        "selection":{"variance":0,"correlation":None,"method":"none","count":None},
        "pca":{"components":2,"variance":None},"allow_risky":False}}
    spec={"preparation":plan,"columns":columns,"engineering":engineering,
          "protected_columns":[],"source_lineage":{name:name for name in columns}}
    train=pd.DataFrame({"x":[1,2,4,8,16,32,64,128],"z":[2,3,5,7,11,13,17,19],
                        "extra":[3,7,2,11,4,9,6,18],"answer":[4,11,5,14,9,7,22,18]},dtype=object)
    fitted=composite(spec,estimator("regression","linear",42)).fit(train,np.asarray(train.answer,dtype=float))
    contract=schema(fitted,spec,train,{"classes":[],"artifact":"fixture"})
    assert [field["name"] for field in contract["fields"]]==["x","z","extra"]
    frame,_=validate([{"x":3,"z":4,"extra":5}],contract)
    expected=float(fitted.predict(frame)[0])
    def forbidden(*args,**kwargs):
        raise AssertionError("Prediction must not refit")
    monkeypatch.setattr(type(fitted),"fit",forbidden)
    monkeypatch.setattr(type(fitted.named_steps["derive"]),"fit",forbidden)
    assert predict(fitted,frame,contract)[0]["prediction"]==pytest.approx(expected)

class NoProbabilityModel:
    classes_=['["str", "a"]','["str", "b"]']
    def predict(self,frame):
        return np.array([self.classes_[0]]*len(frame))


def test_unsupported_probabilities_are_unavailable():
    rows=predict(NoProbabilityModel(),pd.DataFrame({"x":[1]}),{
        "task":"classification","classes":[{"key":value} for value in NoProbabilityModel.classes_]})
    assert rows==[{"record":1,"prediction":"a","class_key":NoProbabilityModel.classes_[0],"probabilities":None}]


def test_invalid_dates_missing_and_resource_limit(monkeypatch):
    from backend.engines.prediction import validation
    field={"name":"when","kind":"date","types":["str"],"categories":[],"dates":["iso"],
           "allows_missing":True,"operations":[]}
    frame,_=validate([{"when":None},{"when":"2026-01-01"}],{"fields":[field]})
    assert frame.iloc[0,0] is None and frame.iloc[1,0]=="2026-01-01"
    with pytest.raises(DatasetError,match="valid date"):
        validate([{"when":"31/02/2026"}],{"fields":[field]})
    monkeypatch.setattr(validation,"MAX_ROWS",1)
    with pytest.raises(DatasetError,match="limit"):
        validation.csv_records(b"when\n1\n2\n",["when"])
