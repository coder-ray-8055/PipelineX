"""Bounded version-scoped new-data predictions and export routes."""
import csv
import io
import json
import asyncio
from time import monotonic

from fastapi import APIRouter, HTTPException, Query, Request, Response
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.formparsers import MultiPartException
from starlette.requests import ClientDisconnect
from starlette.exceptions import HTTPException as StarletteHTTPException
from backend.core import config

from backend.schemas.prediction import Batch, Export, ModelSelection, Single
from backend.schemas.feature_engineering import RunId
from backend.services import prediction_service as service, export_service as exports, model_artifact_service as models
from backend.services.dataset_exports import csv_value
from backend.engines.prediction.validation import MAX_UPLOAD
from .datasets import execute
from .features import Sheet

router=APIRouter(prefix="/api/datasets/{dataset_id}/versions/{version_id}",tags=["predictions and exports"])


@router.get("/predictions/options")
@router.get("/exports/options")
def options(dataset_id:str,version_id:str,sheet:Sheet=None):
    return execute(models.options,dataset_id,version_id,sheet)


@router.get("/predictions/schema")
def schema(dataset_id:str,version_id:str,auto_id:RunId,optimization_id:RunId|None=None,sheet:Sheet=None):
    return execute(service.contract,dataset_id,version_id,sheet,ModelSelection(auto_id=auto_id,optimization_id=optimization_id))


def csv_response(rows,filename):
    buffer=io.StringIO(newline="")
    writer=csv.writer(buffer)
    for row in rows:
        writer.writerow([csv_value(value) for value in row])
        if buffer.tell()>service.MAX_BYTES:
            raise HTTPException(413,"The CSV output exceeds the download size limit.")
    data=buffer.getvalue().encode("utf-8-sig")
    if len(data)>service.MAX_BYTES:
        raise HTTPException(413,"The CSV output exceeds the download size limit.")
    return Response(data,media_type="text/csv",
                    headers={"Content-Disposition":f'attachment; filename="{filename}"'})


@router.get("/predictions/template")
def template(dataset_id:str,version_id:str,auto_id:RunId,optimization_id:RunId|None=None,sheet:Sheet=None):
    contract=schema(dataset_id,version_id,auto_id,optimization_id,sheet)
    # A template is input, so headers are exact. Reject formula-like column names
    # rather than silently changing them for spreadsheet execution.
    names=[field["name"] for field in contract["fields"]]
    if any(csv_value(name)!=name for name in names):
        raise HTTPException(422,"This model has spreadsheet-unsafe input headers. Use the individual form.")
    return csv_response([names],"prediction-template.csv")


@router.post("/predictions/single")
def single(dataset_id:str,version_id:str,body:Single,sheet:Sheet=None):
    return execute(service.create,dataset_id,version_id,sheet,body)


@router.post("/predictions/batch/preview")
async def preview(dataset_id:str,version_id:str,request:Request,sheet:Sheet=None):
    if not request.headers.get("content-type","").lower().startswith("multipart/form-data;"):
        raise HTTPException(415,"Choose a CSV file.")
    consumed=0
    expired=False
    deadline=monotonic()+config.limit("API_UPLOAD_TIMEOUT_SECONDS",120)
    async def receive():
        nonlocal consumed,expired
        try:
            message=await asyncio.wait_for(request.receive(),max(0,deadline-monotonic()))
        except TimeoutError:
            expired=True
            raise MultiPartException("The upload took too long.") from None
        consumed+=len(message.get("body",b""))
        if consumed>MAX_UPLOAD+65536:
            raise MultiPartException("The prediction upload exceeds the supported size.")
        return message
    bounded=Request(request.scope,receive)
    try:
        async with bounded.form(max_files=1,max_fields=3,max_part_size=32768) as form:
            file=form.get("file")
            if not isinstance(file,UploadFile) or not (file.filename or "").lower().endswith(".csv"):
                raise HTTPException(415,"Choose a CSV file.")
            selection=ModelSelection(auto_id=form.get("auto_id"),optimization_id=form.get("optimization_id") or None)
            types=json.loads(form.get("types") or "{}")
            if not isinstance(types,dict) or any(not isinstance(key,str) or not isinstance(value,str) for key,value in types.items()):
                raise ValueError
            data=await file.read(MAX_UPLOAD+1)
            return await run_in_threadpool(execute,service.preview,dataset_id,version_id,sheet,selection,data,types)
    except StarletteHTTPException:
        if expired:
            raise HTTPException(408,"The upload took too long.") from None
        if consumed>MAX_UPLOAD+65536:
            raise HTTPException(413,"The prediction upload exceeds the supported size.") from None
        raise
    except ClientDisconnect:
        raise HTTPException(400,"The upload was interrupted.") from None
    except (MultiPartException,ValueError,TypeError):
        if expired:
            raise HTTPException(408,"The upload took too long.") from None
        if consumed>MAX_UPLOAD+65536:
            raise HTTPException(413,"The prediction upload exceeds the supported size.") from None
        raise HTTPException(422,"Check the CSV upload, model and column type choices.") from None


@router.post("/predictions/batch")
def batch(dataset_id:str,version_id:str,body:Batch,sheet:Sheet=None):
    return service.summary(execute(service.create,dataset_id,version_id,sheet,body,True))


@router.get("/predictions")
def history(dataset_id:str,version_id:str,sheet:Sheet=None):
    return execute(service.list_reports,dataset_id,version_id,sheet)


@router.get("/predictions/batch/previews")
def previews(dataset_id:str,version_id:str,sheet:Sheet=None):
    return execute(service.list_reports,dataset_id,version_id,sheet,"prediction-previews")


@router.get("/predictions/{key}")
def report(dataset_id:str,version_id:str,key:RunId,sheet:Sheet=None):
    return service.summary(execute(service.get,dataset_id,version_id,sheet,key))


@router.get("/predictions/{key}/preview")
def result_rows(dataset_id:str,version_id:str,key:RunId,sheet:Sheet=None,offset:int=Query(0,ge=0),limit:int=Query(25,ge=1,le=100)):
    result=execute(service.get,dataset_id,version_id,sheet,key)
    return {"total":result["count"],"rows":result["rows"][offset:offset+limit],"offset":offset}


@router.get("/predictions/{key}/download")
def download(dataset_id:str,version_id:str,key:RunId,sheet:Sheet=None):
    result=execute(service.get,dataset_id,version_id,sheet,key)
    names=result["fields"]
    used=set(names)
    headers=[]
    for base in ["Prediction",*(f"Probability: {item['label']}" for item in result["classes"])]:
        name=base
        index=1
        while name in used:
            index+=1
            name=f"{base} ({index})"
        headers.append(name)
        used.add(name)
    def rows():
        yield names+headers
        for inputs,row in zip(result["inputs"],result["rows"]):
            ordered=[]
            for name in names:
                value=inputs[name]
                if isinstance(value,dict):
                    value=json.loads(value["category_key"])[1] if "category_key" in value else value["value"]
                ordered.append(value)
            yield ordered+[row["prediction"]]+(
                row.get("probabilities") or [None]*len(result["classes"]))
    return csv_response(rows(),"predictions.csv")


@router.delete("/predictions/{key}",status_code=204)
def delete(dataset_id:str,version_id:str,key:RunId,sheet:Sheet=None):
    execute(service.get,dataset_id,version_id,sheet,key,"predictions",True)
    return Response(status_code=204)


@router.delete("/predictions/batch/previews/{key}",status_code=204)
def delete_preview(dataset_id:str,version_id:str,key:RunId,sheet:Sheet=None):
    execute(service.get,dataset_id,version_id,sheet,key,"prediction-previews",True)
    return Response(status_code=204)


@router.post("/exports",status_code=201)
def export(dataset_id:str,version_id:str,body:Export,sheet:Sheet=None):
    return execute(exports.create,dataset_id,version_id,sheet,body)


@router.get("/exports")
def export_history(dataset_id:str,version_id:str,sheet:Sheet=None):
    return execute(service.list_reports,dataset_id,version_id,sheet,"exports")


@router.get("/exports/{key}")
def export_report(dataset_id:str,version_id:str,key:RunId,sheet:Sheet=None):
    return execute(exports.get,dataset_id,version_id,sheet,key)


@router.get("/exports/{key}/download")
def export_download(dataset_id:str,version_id:str,key:RunId,sheet:Sheet=None):
    return Response(execute(exports.download,dataset_id,version_id,sheet,key),media_type="application/zip",
                    headers={"Content-Disposition":'attachment; filename="pipelinex-model.zip"'})


@router.delete("/exports/{key}",status_code=204)
def delete_export(dataset_id:str,version_id:str,key:RunId,sheet:Sheet=None):
    execute(exports.get,dataset_id,version_id,sheet,key,True)
    return Response(status_code=204)
