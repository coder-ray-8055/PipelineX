"""Read-only allowlisted evidence from the exact owned worksheet and saved reports."""
from math import isfinite
from backend.database.connection import database
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.evaluation_identity import file_identity, identity
from backend.schemas.assistant import Evidence
from backend.services import (dataset_service as files, version_service as versions, project_service as projects,
    experiment_service as experiments, eda_service as eda, feature_service as features, preprocessing_service as preparation,
    explanation_service as explanation, evaluation_service as evaluation, automl_service as auto, optimization_service as optimization)
from backend.pipeline import registry

TOPICS={"data":"What problems should I review?","exploration":"What patterns have been found?",
        "preparation":"How were my inputs prepared?","features":"How did my inputs change?","models":"Which model led the comparison?",
        "optimization":"Did model improvement help?","evaluation":"How did the independent check perform?",
        "explanation":"What influences the saved predictions?"}


def context(owner,project,dataset,version=None,sheet=None):
    source=projects.authorize_dataset(owner,dataset)
    if source["project_id"]!=project:
        raise DatasetError("This dataset was not found.",404)
    with files.LOCK:
        scope=versions.scope(dataset,sheet)
        version=version or scope[-1]["active"]
        if version!=scope[3] and version not in scope[-1]["versions"]:
            raise DatasetError("This worksheet version was not found.",404)
        path=scope[0]/"original" if version==scope[3] else versions.stored_path(scope[0],version)
        checksum=file_identity(path)
        if version==scope[3] and checksum!=source["sha256"]:
            raise DatasetError("The original worksheet integrity check failed.",409)
        return {"dataset_id":dataset,"version_id":version,"sheet":scope[2],"checksum":checksum,"active":version==scope[-1]["active"],"filename":source["filename"]}


def collect(owner,project,pinned):
    current=context(owner,project,pinned["dataset_id"],pinned["version_id"],pinned["sheet"])
    if current["checksum"]!=pinned["checksum"]:
        raise DatasetError("The conversation source changed. Start a new conversation.",409)
    dataset,version,sheet=(current[key] for key in ("dataset_id","version_id","sheet"))
    facts=[]
    def add(topic,title,value,unit,description,limitation,source_id,source_kind):
        if value is not None and (type(value) not in (int,float) or not isfinite(value)):
            return
        facts.append(Evidence(id=identity([topic,title,source_id,value])[:24],topic=topic,title=title,value=value,unit=unit,
            explanation=description,limitation=limitation,source_id=source_id,source_kind=source_kind).model_dump())
    with files.LOCK:
        scope=features.scoped(dataset,version,sheet)
        profile=None
        try:
            if version==scope[3]:
                candidate=files.saved_profile(dataset)
                if candidate["dataset"]["sheet"]==sheet and candidate["dataset"]["id"]==dataset: profile=candidate
            else:
                profile=files.read_json(versions.stored_path(scope[0],version),"Worksheet unavailable.")["profile"]
        except DatasetError:
            pass
        if profile:
            for key,title,unit,description in (("rows","Records","records","The saved worksheet profile counted these records."),
                    ("column_count","Columns","columns","The saved worksheet profile counted these columns."),
                    ("missing_percent","Missing information","percent","Review empty information before choosing input preparation."),
                    ("repeated_rows","Repeated records","records","Review whether repeated records are intentional.")):
                add("data",title,profile[key],unit,description,"Descriptive information; check the source before modifying it.",version,"profile")
            add("data","Issues to review",len(profile["issues"]),"issues","These findings come from the saved quality checks.",
                "Review the suggestions before changing the spreadsheet.",version,"profile")
            add("data","Data quality estimate",profile["quality"]["overall"],"out of 100","This estimate combines available quality dimensions.",
                "It does not establish correctness or model performance.",version,"profile")
        else:
            for key,title,unit in (("rows","Records","records"),("column_count","Columns","columns")):
                if scope[1].get("sheet")==sheet and version==scope[3] and scope[1].get(key) is not None:
                    add("data",title,scope[1][key],unit,"Count recorded when the spreadsheet was loaded.",
                        "Analyze the worksheet to obtain quality findings.",version,"profile")
        for path in sorted((scope[0]/"eda").glob("*.json"),key=lambda p:p.stat().st_mtime,reverse=True)[:12]:
            try:
                _,_,report,_=eda.load_existing(dataset,version,sheet,path.stem)
                if (report["dataset_id"],report["version_id"],report["sheet"])!=(dataset,version,sheet): continue
                for finding in report["insights"][:6]:
                    add("exploration",finding["title"],finding["observations"],"observations",finding["explanation"],finding["limitation"],report["id"],"eda")
                break
            except DatasetError: continue
        records=database().experiments.find({"owner_id":owner,"project_id":project,"dataset_id":dataset,"version_id":version,
            "sheet":sheet,"status":{"$ne":"removed"}}).sort("created_at",-1).limit(50)
        seen=set()
        for saved in records:
            kind=saved["kind"]
            if kind in seen or kind not in {"preparation","features","automl","optimization","evaluation","explanation"}: continue
            try:
                detail=experiments.detail(owner,project,saved["_id"])
                ref=detail["artifact_id"]
                args=(dataset,version,sheet)
                if kind=="preparation":
                    report=preparation.get(*args,ref)
                    for name,title in (("train_rows","Training records"),("test_rows","Held-out records")):
                        add("preparation",title,report["split"][name],"records","Learned preparation belongs inside training and validation folds.",
                            "This is the saved partition; it is not a model evaluation.",ref,kind)
                elif kind=="features":
                    report=features.get(*args,ref)
                    add("features","Selected inputs",report["selected_count"],"features","The saved feature configuration selected these prepared inputs.",
                        "Selection scores do not measure independent predictive performance.",ref,kind)
                elif kind=="automl":
                    report=auto.get(*args,ref)
                    for candidate in report["candidates"]:
                        if candidate["status"]!="complete" or candidate["mean"] is None: continue
                        add("models",candidate["name"],candidate["mean"],report["metric"],
                            "Leading development candidate." if candidate["id"]==report["leader"] else "Completed development candidate.",
                            "Validation only; "+("higher is better." if report["direction"]=="higher" else "lower is better."),ref,kind)
                elif kind=="optimization":
                    report=optimization.get(*args,detail["details"]["source_run_id"],ref)
                    for metric,title in (("baseline_score","Baseline validation score"),("optimized_score","Optimized validation score")):
                        if report[metric] is not None:
                            add("optimization",title,report[metric],report["metric"],"Measured on the saved development folds.",
                                "This is not an independent held-out result.",ref,kind)
                elif kind=="evaluation":
                    report=evaluation.get(*args,ref)
                    selection=report["selected"]
                    model=registry.fitted(dataset,sheet,{"version_id":version,"auto_id":selection["auto_id"],"optimization_id":selection.get("optimization_id")})
                    if model["checksum"]!=selection["artifact"]: continue
                    for metric,value in report["metrics"].items():
                        if type(value) in (float,int):
                            add("evaluation",metric,value,None,"Measured in the saved held-out report.",
                                "Previously exposed holdout; exploratory only." if report["exploratory"] else "Do not choose or improve a model using the held-out results.",ref,kind)
                elif kind=="explanation":
                    report=explanation.get(*args,ref)
                    selection=report["selection"]
                    model=registry.fitted(dataset,sheet,{"version_id":version,"auto_id":selection["auto_id"],"optimization_id":selection.get("optimization_id")})
                    if model["checksum"]!=selection["artifact"]: continue
                    for contribution in report["leading"][:5]:
                        add("explanation",contribution["name"],contribution["value"],report["units"],"Saved "+selection["scope"]+" contribution from training records.",
                            "Model behavior does not establish causation.",ref,kind)
                seen.add(kind)
            except (DatasetError,KeyError,OSError,ValueError):
                continue
    return current,facts[:40]


def topic(text):
    lowered=text.casefold()
    for category,question in TOPICS.items():
        if lowered.strip()==question.casefold():
            return category
    for category,words in (("explanation",("shap","explain prediction","influence","contribution")),("evaluation",("held-out","accuracy","evaluation","independent","test score")),
        ("optimization",("optimi","improvement","tuning")),("models",("model","candidate","compare")),("features",("feature","input change","inputs change","pca")),
        ("preparation",("prepar","split","scal","encoding","imput")),("exploration",("pattern","relationship","chart","correlation")),
        ("data",("quality","missing","duplicate","repeat","problem","data","record"))):
        if any(word in lowered for word in words): return category
    return None


def answer(text,facts):
    selected_topic=topic(text)
    selected=[fact for fact in facts if not selected_topic or fact["topic"]==selected_topic][:8]
    if not selected:
        return {"mode":"local","text":"There is no verified saved result for this question yet. Open the relevant workspace and review its results first.","evidence":[]}
    guidance={
        "data":"Review missing information and repeated records where the measured counts are above zero. Check whether the values are intentional before modifying any data.",
        "exploration":"Use observed patterns to guide further investigation. A relationship alone does not establish cause or predictive value.",
        "preparation":"Review the saved split and choose preparation methods appropriate for the input types. Learned values must come from training records and be fitted again within validation folds.",
        "features":"Review the selected inputs and their source lineage. Retain useful inputs and examine redundant or identifier-like columns before approving changes.",
        "models":"The leading development candidate is identified in the saved comparison below. Review its fold scores and metric direction before independently evaluating a final model.",
        "optimization":"Compare the baseline and improved scores measured on the same saved validation folds. Retain the original model when the measured improvement does not justify a change.",
        "evaluation":"Review these saved held-out metrics and the exposure label. Keep this partition separate from model selection and tuning.",
        "explanation":"Review the magnitude and units of the saved model contributions. These values describe model behavior on its recorded training reference, rather than a causal effect."
    }
    return {"mode":"local","text":guidance.get(selected_topic,"Here are the verified results saved for this worksheet. Review their limitations before choosing your next step."),"evidence":selected}
