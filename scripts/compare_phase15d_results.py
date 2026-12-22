"""Verify before/after synthetic artifact equivalence and print benchmark comparisons."""
import argparse
import json
from pathlib import Path
from statistics import median


def read(path):
    value=json.loads(path.read_text(encoding="utf-8"))
    return value.get("report",value) if isinstance(value,dict) else value


def without(record,*keys):
    return {name:value for name,value in record.items() if name not in keys}


def datasets(root):
    return {read(path/"metadata.json")["rows"]:path for path in root.iterdir() if (path/"metadata.json").is_file()}


def only(folder,pattern):
    matches=list(folder.glob(pattern))
    if len(matches)!=1:
        raise ValueError(f"Expected one synthetic artifact for {pattern}, got {len(matches)}")
    return read(matches[0])


def verify_artifacts(before,after):
    original,optimized=datasets(before),datasets(after)
    assert set(original)==set(optimized)
    results={}
    for rows,left in sorted(original.items()):
        right=optimized[rows]
        assert (left/"original").read_bytes()==(right/"original").read_bytes()
        clean1,clean2=only(left,"versions/*.json"),only(right,"versions/*.json")
        assert without(clean1,"profile")==without(clean2,"profile")
        assert without(clean1["profile"],"dataset")==without(clean2["profile"],"dataset")
        assert without(clean1["profile"]["dataset"],"id")==without(clean2["profile"]["dataset"],"id")
        eda1,eda2=only(left,"eda/*.json"),only(right,"eda/*.json")
        assert without(eda1,"id","dataset_id","created_at")==without(eda2,"id","dataset_id","created_at")
        checked=["source bytes","cleaned version","EDA"]
        if rows<=10000:
            assert only(left,"preprocessing/*/partition.json")==only(right,"preprocessing/*/partition.json")
            feature1,feature2=only(left,"feature-engineering/*/preview.json"),only(right,"feature-engineering/*/preview.json")
            for field in ("lineage","selection","correlations","pca","train_preview","test_preview","split"):
                assert feature1[field]==feature2[field],field
            model1,model2=only(left,"automl/*/run.json"),only(right,"automl/*/run.json")
            assert [without(c,"duration_seconds") for c in model1["candidates"]]==[without(c,"duration_seconds") for c in model2["candidates"]]
            for field in ("folds","training_records","training_groups","leader","lineage"):
                assert model1[field]==model2[field],field
            opt1,opt2=only(left,"automl/*/optimization/*/run.json"),only(right,"automl/*/optimization/*/run.json")
            assert [without(t,"duration_seconds") for t in opt1["trials"]]==[without(t,"duration_seconds") for t in opt2["trials"]]
            for field in ("best_parameters","optimized_score","folds","lineage"):
                assert opt1[field]==opt2[field],field
            evaluation1,evaluation2=only(left,"evaluations/[0-9a-f]*.json"),only(right,"evaluations/[0-9a-f]*.json")
            for field in ("metrics","predictions","heldout_groups","previous_exposures","exploratory"):
                assert evaluation1[field]==evaluation2[field],field
            explanation1,explanation2=only(left,"explanations/*.json"),only(right,"explanations/*.json")
            for field in ("transformed","grouped","leading","reference_output","model_output","reconstructed","max_additivity_error"):
                assert explanation1[field]==explanation2[field],field
            assert explanation1["selection"]["reference_records"]==explanation2["selection"]["reference_records"]
            prediction1,prediction2=only(left,"predictions/*.json"),only(right,"predictions/*.json")
            assert prediction1["rows"]==prediction2["rows"]
            assert only(left,"exports/*.json")["reload_verified"] and only(right,"exports/*.json")["reload_verified"]
            checked += ["partition/groups","feature lineage and previews","CV folds/scores","optimization trials/scores","held-out metrics/rows","training-only SHAP","prediction rows","export reload"]
        results[rows]=checked
    return results


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before_storage",type=Path)
    parser.add_argument("after_storage",type=Path)
    options=parser.parse_args()
    root=(Path(__file__).resolve().parents[1]/"storage"/"datasets"/"phase15d").resolve()
    for folder in (options.before_storage,options.after_storage):
        if not folder.resolve().is_relative_to(root):
            raise ValueError("Choose synthetic benchmark storage under phase15d.")
    results=verify_artifacts(options.before_storage,options.after_storage)
    profile1,profile2=read(root/"profile-before.json")["measurements"],read(root/"profile-final.json")["measurements"]
    for rows in results:
        for operation in ("parse","profile"):
            before=[r for r in profile1 if r["rows"]==rows and r["operation"]==operation]
            after=[r for r in profile2 if r["rows"]==rows and r["operation"]==operation]
            assert len(before)==len(after)==3
            assert len({r["checksum"] for r in before+after})==1
            print(rows,operation,round(median(r["seconds"] for r in before),4),round(median(r["seconds"] for r in after),4))
    print(json.dumps(results,indent=2))


if __name__=="__main__":
    main()
