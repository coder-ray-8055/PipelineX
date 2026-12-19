from backend.core import config
from backend.tests.test_cleaning_api import fixture_file,post
from backend.tests.test_datasets_api import request
from backend.tests import test_datasets_api as helper


def test_real_experiment_tracking(tmp_path,monkeypatch):
    monkeypatch.setattr(config,"STORAGE",tmp_path)
    root,_,_=fixture_file(data=b"x,z,answer\n"+b"".join(f"{i},{i%7},{i*2+5}\n".encode() for i in range(1,40)))
    version=request("GET",root+"/versions")[1]["active"]
    scope=root+"/versions/"+version
    _,prep,_=post(scope+"/preprocessing",{"target":"answer","task":"regression","confirmed":True,
        "features":[{"column":"x","scaling":"standard"},{"column":"z"}]})
    status,model,_=post(scope+"/automl",{"preparation_id":prep["id"],"candidates":["linear"],"folds":3})
    assert status==201,model
    endpoint="/api/projects/"+helper.PROJECT_ID+"/experiments"
    status,history,_=request("GET",endpoint)
    assert status==200,history
    item=next(item for item in history if item["kind"]=="automl")
    record=request("GET",endpoint+"/"+item["id"])[1]
    assert record["details"]["candidates"]==model["candidates"]
    assert record["details"]["training_fingerprint"]==model["training_fingerprint"]
    assert record["details"]["folds"]==model["folds"]


def test_comparison_matches_folds_and_rejects_incompatible_context(tmp_path,monkeypatch):
    monkeypatch.setattr(config,'STORAGE',tmp_path)
    root,_,_=fixture_file(data=b'x,z,answer\n'+b''.join(f'{i},{i%7},{i*2+5}\n'.encode() for i in range(1,40)))
    version=request('GET',root+'/versions')[1]['active']
    scope=root+'/versions/'+version
    status,prep,_=post(scope+'/preprocessing',{'target':'answer','task':'regression','confirmed':True,
        'features':[{'column':'x','scaling':'standard'},{'column':'z'}]})
    assert status==201
    for folds in (3,3,4):
        status,_,_=post(scope+'/automl',{'preparation_id':prep['id'],'candidates':['linear'],'folds':folds})
        assert status==201
    endpoint='/api/projects/'+helper.PROJECT_ID+'/experiments'
    items=[item for item in request('GET',endpoint)[1] if item['kind']=='automl']
    assert len(items)==3
    assert post(endpoint+'/compare',{'ids':[items[1]['id'],items[2]['id']]})[1]['comparable'] is True
    assert post(endpoint+'/compare',{'ids':[items[0]['id'],items[1]['id']]})[1]['comparable'] is False
    assert request('GET',endpoint+'/operations')[0]==200
