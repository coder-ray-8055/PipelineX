"""Validate new records without learning or guessing category representations."""
import csv
import io
from math import isfinite

import pandas as pd

from backend.core import config
from backend.engines.data_intelligence.loader import DatasetError, csv_rows
from backend.engines.data_intelligence.type_detector import number
from backend.engines.features.derivation import date_value
from backend.engines.preprocessing.categories import category_token
from .schema import parse_typed, typed_key

MAX_ROWS=config.limit("PREDICTION_MAX_ROWS",10_000)
MAX_CELLS=config.limit("PREDICTION_MAX_CELLS",500_000)
MAX_UPLOAD=config.limit("PREDICTION_MAX_UPLOAD_BYTES",10_000_000)


def csv_records(payload, fields):
    if not payload or len(payload)>MAX_UPLOAD:
        raise DatasetError(f"Choose a nonempty CSV under {MAX_UPLOAD:,} bytes.",413)
    reader, _ = csv_rows(payload)
    try:
        header=next(reader, [])
        if len(set(header))!=len(header) or any(not item or item!=item.strip() for item in header):
            raise DatasetError("CSV headers must be unique, nonempty and match the input template exactly.")
        if set(header)!=set(fields):
            raise DatasetError("CSV columns must exactly match the input template. Missing: "+", ".join(sorted(set(fields)-set(header)))+
                               ". Unexpected: "+", ".join(sorted(set(header)-set(fields)))+".")
        rows=[]
        for row in reader:
            if len(row)!=len(header):
                raise DatasetError(f"Record {len(rows)+1} has the wrong number of entries.")
            if len(rows)>=min(MAX_ROWS,MAX_CELLS//len(header)):
                raise DatasetError("This prediction file exceeds the record or cell limit.",413)
            rows.append(dict(zip(header,row)))
    except (csv.Error, UnicodeError):
        raise DatasetError("The CSV could not be read. Check its format.") from None
    if not rows:
        raise DatasetError("Add at least one record below the header.")
    return rows


def validate(rows, contract, types=None, *, batch=False):
    fields=contract["fields"]
    names=[field["name"] for field in fields]
    if not rows or len(rows)>min(MAX_ROWS,MAX_CELLS//len(names)):
        raise DatasetError("The prediction record or cell limit was exceeded.",413)
    types=types or {}
    if set(types)-set(names):
        raise DatasetError("Choose types only for required input columns.")
    if any(name in types and types[name] not in field["types"] for field in fields for name in [field["name"]]):
        raise DatasetError("Choose only a category type supported by the fitted model.")
    result=[]
    warnings={}
    for index,row in enumerate(rows,1):
        if set(row)!=set(names):
            raise DatasetError(f"Record {index} must contain exactly the required input columns.")
        values=[]
        for field in fields:
            name=field["name"]
            value=row[name]
            if isinstance(value,str) and len(value)>16_384:
                raise DatasetError(f"Record {index}, {name}: the value is too long.")
            try:
                if value is None or batch and value=="":
                    if not field["allows_missing"]:
                        raise ValueError("Fill the missing information.")
                    value=None
                elif field["kind"]=="number":
                    explicit_kind=None
                    if isinstance(value,dict) and set(value)=={"type","value"}:
                        explicit_kind,value=value["type"],value["value"]
                        if explicit_kind not in field["types"]:
                            raise ValueError("Choose a type supported by the fitted model.")
                    if number(value) is None:
                        raise ValueError("Enter a readable finite number.")
                    # A numeric source can also feed a fitted categorical encoder.
                    if field["categories"]:
                        kind=explicit_kind or types.get(name)
                        if not kind and len(field["types"])==1:
                            kind=field["types"][0]
                        if kind:
                            value=parse_typed(value,kind)
                        else:
                            raise ValueError("Choose the original category type for this column.")
                    else:
                        value=number(value)
                elif field["kind"]=="date":
                    explicit_kind=None
                    if isinstance(value,dict) and set(value)=={"type","value"}:
                        explicit_kind,value=value["type"],value["value"]
                        if explicit_kind not in field["types"]:
                            raise ValueError("Choose a type supported by the fitted model.")
                    if not isinstance(value,str) or any(date_value(value,mode) is None for mode in field["dates"]):
                        raise ValueError("Enter a valid date matching the saved format.")
                    if field["categories"]:
                        kind=explicit_kind or types.get(name) or (field["types"][0] if len(field["types"])==1 else None)
                        if kind is None:
                            raise ValueError("Choose the original date category type.")
                        value=parse_typed(value,kind)
                else:
                    if isinstance(value,dict) and set(value)=={"category_key"}:
                        if value["category_key"] not in {item["key"] for item in field["categories"]}:
                            raise ValueError("Choose a category supplied by the fitted model.")
                        value=typed_key(value["category_key"])
                    elif isinstance(value,dict) and set(value)=={"type","value"}:
                        if value["type"] not in field["types"]:
                            raise ValueError("Choose a type supported by the fitted model.")
                        value=parse_typed(value["value"],value["type"])
                    elif batch:
                        kind=types.get(name) or (field["types"][0] if len(field["types"])==1 else None)
                        if kind is None:
                            raise ValueError("Choose which original type this CSV column represents.")
                        value=parse_typed(value,kind)
                    elif type(value).__name__ not in field["types"]:
                        raise ValueError("Choose the original category type or a known category.")
                if value is not None and field["categories"]:
                    key=category_token(value,field["trim"],field["case"])
                    if key not in {item["key"] for item in field["categories"]}:
                        warnings[name]=warnings.get(name,0)+1
                for op in field["operations"]:
                    if value is None:
                        continue
                    if op["method"]=="log" and number(value)<0:
                        raise ValueError("Log transformation requires a nonnegative number.")
                    if op["method"]=="divide" and name==op["other"] and number(value)==0:
                        raise ValueError("This saved division requires a nonzero divisor.")
                values.append(value)
            except (ValueError, TypeError, OverflowError, KeyError) as error:
                message=str(error) if isinstance(error,ValueError) and str(error) else "Choose a compatible typed value."
                raise DatasetError(f"Record {index}, {name}: {message}") from None
        result.append(values)
    return pd.DataFrame(result,columns=names,dtype=object), [
        f"{name}: {count} new categories will use the fitted encoder's existing unknown-category handling."
        for name,count in warnings.items()]
