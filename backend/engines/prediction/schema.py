"""Inference input contract derived from the actual fitted pipeline."""
import json
from datetime import date, datetime, time

import pandas as pd

from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.preprocessing.categories import category_name, token
from backend.engines.evaluation_identity import identity


def schema(pipeline, spec, train, meta):
    raw = pipeline.named_steps["derive"]
    prep = pipeline.named_steps["prepare"].named_steps["prepare"]
    rules = {rule["column"]: rule for rule in prep.resolved_}
    needed = set(raw.retained)
    for item in raw.definitions_:
        needed.update(item["sources"])
    fields = []
    for name in spec["columns"]:
        if name not in needed:
            continue
        rule = rules.get(name)
        operations = [item["config"] for item in raw.definitions_ if name in item["sources"]]
        types = sorted({type(value).__name__ for value in train[name].dropna()})
        numeric = (rule and rule["kind"] == "numeric") or any(op["method"] != "date" for op in operations)
        dates = sorted({op["date_format"] for op in operations if op["method"] == "date"})
        kind = "number" if numeric else "date" if dates else "category"
        categories = []
        if rule and rule["kind"] == "category":
            encoder = prep.transformer_.named_transformers_[rule["step"]].named_steps["encode"]
            categories = [{"key":str(value),"label":category_name(value)} for value in encoder.categories_[0]
                          if isinstance(value,str)]
        fields.append({"name":name,"kind":kind,"types":types,"categories":categories,
                       "dates":dates,"trim":bool(rule and rule["trim_categories"]),
                       "case":rule["category_case"] if rule else "none",
                       "allows_missing":not rule or rule["imputation"]!="none" or rule["kind"]=="category",
                       "operations":operations})
    if not fields or any(field["name"] in {spec["preparation"]["target"],spec["preparation"]["group_column"]}
                         for field in fields):
        raise DatasetError("The saved model does not have a valid new-data input schema.",409)
    result = {"schema":1,"task":spec["preparation"]["task"],"target":spec["preparation"]["target"],
              "fields":fields,"classes":[{"key":value,"label":category_name(value)} for value in meta["classes"]],
              "artifact":meta["artifact"],"manifest":identity(meta)}
    return result | {"identity":identity(result)}


def parse_typed(value, kind):
    if kind=="str":
        if not isinstance(value,str):
            raise ValueError
        return value
    if kind=="bool":
        if type(value) is bool:
            return value
        if isinstance(value,str) and value.casefold() in {"true","false"}:
            return value.casefold()=="true"
        raise ValueError
    if kind=="int":
        if type(value) is int:
            return value
        if isinstance(value,str) and str(int(value))==value:
            return int(value)
        raise ValueError
    if kind=="float":
        from backend.engines.data_intelligence.type_detector import number
        result=number(value)
        if result is None:
            raise ValueError
        return result
    parsers={"date":date.fromisoformat,"datetime":datetime.fromisoformat,"time":time.fromisoformat}
    if kind in parsers and isinstance(value,str):
        return parsers[kind](value)
    raise ValueError


def typed_key(value):
    kind, raw = json.loads(value)
    result = parse_typed(raw,kind)
    if token(result)!=value:
        raise ValueError
    return result
