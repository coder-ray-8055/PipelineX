import json
from backend.core import config
from backend.tests.conftest import make_actor
from backend.tests.test_datasets_api import request, upload


def test_cross_account_all_dataset_route_families(isolated_database,tmp_path,monkeypatch):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    owner,project,first=make_actor(isolated_database)
    _,other_project,second=make_actor(isolated_database)
    from backend.tests import test_datasets_api as helper
    helper.AUTH_HEADERS[:]=first
    helper.PROJECT_ID=project
    status,dataset,_=upload("fixture.csv",b"x,y\n1,2\n3,4\n")
    assert status==201,dataset
    root="/api/datasets/"+dataset["id"]
    version="original-"+"0"*24
    scope=root+"/versions/"+version
    for suffix in ("","/profile","/preview","/history","/versions","/cleaning/recommendations","/pipelines",
                   "/versions/"+version+"/download","/versions/"+version+"/eda/recommendations",
                   "/versions/"+version+"/preprocessing","/versions/"+version+"/features",
                   "/versions/"+version+"/automl","/versions/"+version+"/automl/"+"0"*32+"/optimization",
                   "/versions/"+version+"/evaluations","/versions/"+version+"/explanations",
                   "/versions/"+version+"/predictions/options","/versions/"+version+"/exports"):
        assert request("GET",root+suffix,auth_headers=second)[0]==404,suffix
    for suffix in ("/profile","/cleaning/apply","/pipelines","/versions/"+version+"/preprocessing",
                   "/versions/"+version+"/features","/versions/"+version+"/automl",
                   "/versions/"+version+"/automl/"+"0"*32+"/optimization",
                   "/versions/"+version+"/evaluations","/versions/"+version+"/explanations",
                   "/versions/"+version+"/predictions/single","/versions/"+version+"/exports"):
        assert request("POST",root+suffix,body=b"{}",content_type="application/json",auth_headers=second)[0]==404,suffix
    for suffix in ("/predictions/","/exports/"):
        assert request("GET",scope+suffix+"0"*32+"/download",auth_headers=second)[0]==404
    assert request("DELETE",root,auth_headers=second)[0]==404
    assert request("GET","/api/projects/"+project,auth_headers=second)[0]==404
    assert request("GET",root,auth_headers=first)[0]==200
    assert request("GET","/api/projects/"+project+"/datasets",auth_headers=first)[1][0]["id"]==dataset["id"]
    assert request("GET","/api/projects/"+other_project,auth_headers=first)[0]==404
