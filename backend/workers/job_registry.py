"""Typed adapters to existing services. A job never runs arbitrary code or paths."""
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.evaluation_identity import identity, file_identity
from backend.pipeline import registry, graph
from backend.schemas.jobs import JobRequest
from backend.schemas.pipeline import Step
from backend.services import (automl_service as auto, optimization_service as optimization, evaluation_service as evaluation,
    explanation_service as explanation, prediction_service as prediction, export_service as export, pipeline_service as pipeline, version_service as versions,
    dataset_service as files, preprocessing_service as preparation, feature_service as features)


def scope(body):
    return body.dataset_id,body.version_id,body.sheet


def references(body):
    dataset,version,sheet=scope(body)
    op=body.operation
    with files.LOCK:
        context=features.scoped(dataset,version,sheet)
        worksheet_path=context[0]/"original" if version==context[3] else versions.stored_path(context[0],version)
        refs={"worksheet":{"version_id":version,"sheet":context[2],"checksum":file_identity(worksheet_path)}}
        if op.kind=="automl":
            refs["preparation"]=identity(preparation.get(dataset,version,sheet,op.settings.preparation_id))
            root=context[0]/"preprocessing"/op.settings.preparation_id
            refs["partition"]=file_identity(root/"partition.json")
            if op.settings.feature_id:
                refs["features"]=identity(features.get(dataset,version,sheet,op.settings.feature_id))
        elif op.kind=="optimization":
            baseline=auto.get(dataset,version,sheet,op.source_id)
            refs["baseline"]=identity(baseline)
            refs["preparation"]=identity(preparation.get(dataset,version,sheet,baseline["preparation_id"]))
            refs["partition"]=file_identity(context[0]/"preprocessing"/baseline["preparation_id"]/"partition.json")
            if baseline.get("feature_id"):
                refs["features"]=identity(features.get(dataset,version,sheet,baseline["feature_id"]))
        elif op.kind=="evaluation":
            data=evaluation.ledger(context)
            key=op.settings.confirmation_id
            if key in data["entries"]:
                report=evaluation.get(dataset,version,sheet,key)
                refs["confirmation"]=identity(report["selected"])
            else:
                receipt=data["confirmations"].get(key)
                if not receipt or receipt["statement"]["scope"]!={"dataset_id":dataset,"version_id":version,"sheet":context[2]}:
                    raise DatasetError("Confirm the exact held-out evaluation before submitting.",409)
                refs["confirmation"]=identity(receipt["statement"])
        elif op.kind in {"explanation","prediction","export"}:
            refs["model"]=registry.fitted(dataset,sheet,{"version_id":version,"auto_id":op.settings.auto_id,
                                                        "optimization_id":op.settings.optimization_id})
            if op.kind=="prediction":
                preview=prediction.read(dataset,version,sheet,"prediction-previews",op.settings.preview_id)
                if not op.settings.approved or preview["preview_identity"]!=op.settings.preview_identity:
                    raise DatasetError("Review and approve the matching prediction preview.",409)
                refs["preview"]=identity(preview)
            if op.kind=="export" and not op.settings.approved:
                raise DatasetError("Confirm the exact fitted model export.",409)
        elif op.kind=="workflow":
            run=pipeline.get_run(dataset,op.pipeline_id,op.run_id)
            definition=run["snapshot"]["definition"]
            if (definition["version_id"],definition["sheet"])!=(version,context[2]):
                raise DatasetError("This workflow uses another worksheet.",409)
            refs["snapshot"]=identity(run["snapshot"])
            refs["revision"]=run["snapshot"]["revision"]
            fingerprints=graph.inspect(pipeline.get(dataset,op.pipeline_id)["definition"])[-1]
            if any(fingerprints.get(node)!=run["snapshot"]["fingerprints"][node] for node in run["snapshot"]["order"]):
                raise DatasetError("Review a new preview for the changed workflow stages.",409)
            if op.node is not None and op.node not in run["states"]:
                raise DatasetError("Choose a stage in this saved run.",404)
        return refs


def run(item):
    body=JobRequest.model_validate(item["configuration"])
    op=body.operation
    args=scope(body)
    if references(body)!=item["source_references"]:
        raise DatasetError("The approved inputs changed. Review and submit a new request.",409)
    if op.kind=="automl": return auto.create(*args,op.settings)
    if op.kind=="optimization": return optimization.create(*args,op.source_id,op.settings)
    if op.kind=="evaluation": return evaluation.create(*args,op.settings.confirmation_id)
    if op.kind=="explanation": return explanation.create(*args,op.settings)
    if op.kind=="prediction": return prediction.create(*args,op.settings,True)
    if op.kind=="export": return export.create(*args,op.settings)
    return workflow(item,body)


def workflow(item,body):
    from backend.services import job_service as jobs
    op=body.operation
    current=pipeline.get_run(body.dataset_id,op.pipeline_id,op.run_id)
    nodes={node["id"]:node for node in current["snapshot"]["definition"]["nodes"]}
    completed={"completed","skipped"}
    for key in current["snapshot"]["order"]:
        if current["states"][key]["status"] in completed:
            continue
        if op.node is not None and key!=op.node:
            continue
        if jobs.record(item["owner_id"],item["_id"])["status"]=="cancel_requested":
            break
        node=nodes[key]
        if node["stage"]=="evaluate" and not node["artifact_id"] and not node["skip"]:
            break
        if current["states"][key]["status"]!="pending" and not (op.retry and current["states"][key]["status"]=="failed"):
            break
        attempt=jobs.experiments.stable(item["_id"],item["attempt_id"],key)
        current=pipeline.step(body.dataset_id,op.pipeline_id,op.run_id,Step(node=key,attempt_id=attempt,retry=op.retry))
        done=sum(state["status"] in completed for state in current["states"].values())
        jobs.transition(item,["running","cancel_requested"],progress={"completed":done,"total":len(current["states"]),"message":"Workflow stages completed"})
        if current["states"][key]["status"] not in completed or op.pause_after_stage or op.node:
            break
    return current


def result(item,key):
    body=JobRequest.model_validate(item["configuration"])
    args=scope(body)
    op=body.operation
    if op.kind=="automl": return auto.get(*args,key)
    if op.kind=="optimization": return optimization.get(*args,op.source_id,key)
    if op.kind=="evaluation": return evaluation.get(*args,key)
    if op.kind=="explanation": return explanation.get(*args,key)
    if op.kind=="prediction": return prediction.get(*args,key)
    if op.kind=="export": return export.get(*args,key)
    return pipeline.get_run(body.dataset_id,op.pipeline_id,op.run_id)


def exposed_result(item,report):
    if item["kind"]=="prediction": return prediction.summary(report)
    if item["kind"]=="evaluation": return {name:value for name,value in report.items() if name!="predictions"}
    if item["kind"]=="workflow": return report|{"pipeline_id":item["configuration"]["operation"]["pipeline_id"]}
    return report
