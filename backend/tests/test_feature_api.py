import json

import pytest
from sklearn.base import clone

from backend.core import config
from backend.engines.features.engine import build_feature_pipeline
from backend.tests.test_cleaning_api import approval, fixture_file, post, prepare
from backend.tests.test_datasets_api import request


@pytest.fixture(autouse=True)
def private_storage(monkeypatch,tmp_path):
    monkeypatch.setattr(config,"STORAGE",tmp_path)


def setup():
    raw = ("account,value,other,order_date,revenue\n"+
           "".join(f"A{i},{i},{i*i},2026-01-{i:02},{i*4+1}\n" for i in range(1,21))+
           "A1,1,1,2026-01-01,5\n").encode()
    path,folder,_ = fixture_file(data=raw)
    version = request("GET",path+"/versions")[1]["active"]
    routes = path+"/versions/"+version
    status,prep,_ = post(routes+"/preprocessing", {"confirmed":True,"task":"regression","target":"revenue",
        "group_column":"account","features":[{"column":"value","scaling":"standard"},{"column":"other"}]})
    assert status==201,prep
    return path,folder,raw,routes,prep


def test_saved_feature_run_scope_split_and_reproducibility():
    path,folder,raw,routes,prep = setup()
    endpoint=routes+"/features"
    status,guidance,_=request("GET",endpoint+"/recommendations?preparation_id="+prep["id"])
    assert status==200 and guidance["training_count"]==prep["split"]["train_rows"]
    assert any(item["kind"]=="date" and item["columns"]==["order_date"] for item in guidance["recommendations"])
    body={"preparation_id":prep["id"],"approved":False,"transformations":[{"method":"date","column":"order_date","components":["month","day"]}],
          "selection":{"variance":0.0},"pca":{"components":1}}
    assert post(endpoint,body)[0]==422
    body["approved"]=True
    status,result,_=post(endpoint,body)
    assert status==201,result
    assert result["before_count"]==2 and result["prepared_count"]==4 and result["selected_count"]==3 and result["final_count"]==1
    assert result["train_preview"]["records"]==prep["split"]["train_preview"]["records"]
    assert result["test_preview"]["records"]==prep["split"]["test_preview"]["records"]
    assert result["lineage"][2]["original_columns"]==["order_date"]
    run=folder/"feature-engineering"/result["id"]
    old=folder/"preprocessing"/prep["id"]
    a=json.loads((old/"partition.json").read_text(encoding="utf-8"))
    b=json.loads((run/"partition.json").read_text(encoding="utf-8"))
    assert all(a[k]==b[k] for k in ("train_indices","test_indices","groups"))
    assert (0 in b["train_indices"]) == (20 in b["train_indices"])
    assert (run/"fitted.joblib").is_file()
    fitted=clone(build_feature_pipeline(json.loads((run/"spec.json").read_text(encoding="utf-8"))))
    assert not hasattr(fitted.named_steps["derive"],"edges_")
    assert request("GET",endpoint+"/"+result["id"])[1]==result
    repeat=post(endpoint,body)[1]
    assert repeat["pca"]==result["pca"] and repeat["train_preview"]==result["train_preview"]
    assert request("DELETE",endpoint+"/"+result["id"])[0]==204 and not run.exists()
    assert (folder/"original").read_bytes()==raw
    assert request("DELETE",path)[0]==204 and not folder.exists()


def test_feature_api_rechecks_upstream_and_missing_preparation():
    path,_,_,routes,prep=setup()
    operation,preview=prepare(path,[{"method":"fill_constant","columns":["value"],"value":0}])
    status,version,_=post(path+"/cleaning/apply",approval(operation,preview))
    assert status==201
    blocked=path+"/versions/"+version["id"]+"/features"
    assert post(blocked,{"preparation_id":prep["id"],"approved":True})[0]==409
    assert post(routes+"/features",{"preparation_id":"0"*32,"approved":True})[0]==404


def test_missing_exact_partition_requires_fresh_preparation():
    _, folder, _, routes, prep = setup()
    partition = folder / "preprocessing" / prep["id"] / "partition.json"
    partition.unlink()
    status, result, _ = post(routes + "/features", {"preparation_id":prep["id"],"approved":True})
    assert status == 409 and "fresh preparation preview" in result["detail"]
    assert not (folder / "feature-engineering").exists()


def test_excessive_bins_return_validation_error_without_new_run():
    _, folder, _, routes, prep = setup()
    status, result, _ = post(routes + "/features", {"preparation_id":prep["id"],"approved":True,
        "transformations":[{"method":"bin","column":"value","bins":21}]})
    assert status == 422 and "detail" in result
    assert not (folder / "feature-engineering").exists()

