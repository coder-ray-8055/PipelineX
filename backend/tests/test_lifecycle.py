import pytest
from backend.core import config
from backend.engines.data_intelligence.loader import DatasetError
from backend.services import dataset_service as files, project_service as projects, experiment_service as experiments, recovery_service, legacy_import_service
from backend.tests.conftest import make_actor


def test_reservation_duplicate_recovery_and_project_deletion(isolated_database,tmp_path,monkeypatch):
    monkeypatch.setattr(config,'STORAGE',tmp_path)
    owner,project,_=make_actor(isolated_database)
    metadata=projects.upload(owner,project,'test.csv',b'x,y\n1,2\n3,4\n',None)
    key=metadata['id']; request_id='a'*32
    receipt=experiments.reserve(owner,key,'POST','/profile',request_id)
    with pytest.raises(DatasetError,match='already requested'):
        experiments.reserve(owner,key,'POST','/profile',request_id)
    with pytest.raises(DatasetError,match='active operation'):
        projects.delete_dataset(owner,key)
    with pytest.raises(DatasetError,match='active project operations'):
        projects.delete_project(owner,project,True)
    recovery_service.recover_interrupted()
    assert isolated_database.operations.find_one({'_id':receipt})['status']=='interrupted'
    assert (tmp_path/key/'original').read_bytes()==b'x,y\n1,2\n3,4\n'
    projects.delete_project(owner,project,True)
    assert not (tmp_path/key).exists()
    assert isolated_database.projects.find_one({'_id':project})['status']=='deleted'


def test_explicit_legacy_import_and_quarantine(isolated_database,tmp_path,monkeypatch):
    monkeypatch.setattr(config,'STORAGE',tmp_path)
    owner,project,_=make_actor(isolated_database)
    other,other_project,_=make_actor(isolated_database)
    data=files.upload('legacy.csv',b'x,y\n1,2\n3,4\n')
    key=data['id']
    with pytest.raises(DatasetError): projects.authorize_dataset(owner,key)
    assert legacy_import_service.import_dataset(owner,project,key)['id']==key
    assert legacy_import_service.import_dataset(owner,project,key)['id']==key
    with pytest.raises(DatasetError): legacy_import_service.import_dataset(other,other_project,key)
    assert (tmp_path/key/'original').read_bytes()==b'x,y\n1,2\n3,4\n'


def test_failed_publication_can_reconcile(isolated_database,tmp_path,monkeypatch):
    monkeypatch.setattr(config,'STORAGE',tmp_path)
    owner,project,_=make_actor(isolated_database)
    finalize=projects.finalize_upload
    def outage(*args): raise DatasetError('Database unavailable',503)
    monkeypatch.setattr(projects,'finalize_upload',outage)
    with pytest.raises(DatasetError): projects.upload(owner,project,'test.csv',b'x,y\n1,2\n3,4\n',None)
    record=isolated_database.datasets.find_one({'project_id':project})
    assert record['status']=='publishing'
    monkeypatch.setattr(projects,'finalize_upload',finalize)
    recovery_service.recover_interrupted()
    assert projects.authorize_dataset(owner,record['_id'])['status']=='active'


def test_reservation_failure_and_artifact_write_failure(isolated_database,tmp_path,monkeypatch):
    monkeypatch.setattr(config,'STORAGE',tmp_path)
    owner,project,_=make_actor(isolated_database)
    original_transaction=projects.transaction
    def outage(*args): raise DatasetError('Database unavailable',503)
    monkeypatch.setattr(projects,'transaction',outage)
    with pytest.raises(DatasetError): projects.upload(owner,project,'test.csv',b'x,y\n1,2\n3,4\n',None)
    assert not list(tmp_path.iterdir())
    assert isolated_database.datasets.count_documents({'project_id':project})==0
    monkeypatch.setattr(projects,'transaction',original_transaction)
    def failed_write(*args): raise OSError('Synthetic disk failure')
    monkeypatch.setattr(files,'write_json',failed_write)
    with pytest.raises(OSError): projects.upload(owner,project,'test.csv',b'x,y\n1,2\n3,4\n',None)
    assert not list(tmp_path.iterdir())
    assert isolated_database.datasets.count_documents({'project_id':project})==0


def test_existing_artifact_recovery_without_refitting(isolated_database,tmp_path,monkeypatch):
    monkeypatch.setattr(config,'STORAGE',tmp_path)
    owner,project,_=make_actor(isolated_database)
    metadata=projects.upload(owner,project,'test.csv',b'x,y\n1,2\n3,4\n',None)
    key=metadata['id']
    operation=experiments.reserve(owner,key,'POST','/preprocessing','b'*32)
    artifact=tmp_path/key/'preprocessing'/('1'*32)
    artifact.mkdir(parents=True)
    report={'id':'1'*32,'version_id':'original','sheet':None,'target':'y','created_at':'2026-01-01T00:00:00+00:00'}
    files.write_json(artifact/'preview.json',report)
    before=(artifact/'preview.json').read_bytes()
    original_transaction=experiments.transaction
    def outage(*args): raise DatasetError('Database unavailable',503)
    monkeypatch.setattr(experiments,'transaction',outage)
    with pytest.raises(DatasetError): experiments.finish(owner,key,operation,201)
    assert isolated_database.operations.find_one({'_id':operation})['status']=='running'
    monkeypatch.setattr(experiments,'transaction',original_transaction)
    recovery_service.recover_interrupted()
    assert (artifact/'preview.json').read_bytes()==before
    assert isolated_database.operations.find_one({'_id':operation})['status']=='interrupted'
    assert experiments.history(owner,project)[0]['artifact_id']==report['id']


def test_recovery_quarantines_incomplete_publication_and_finishes_reserved_deletion(isolated_database,tmp_path,monkeypatch):
    monkeypatch.setattr(config,'STORAGE',tmp_path)
    owner,project,_=make_actor(isolated_database)
    original=b'x,y\n1,2\n3,4\n'
    invalid=projects.upload(owner,project,'incomplete.csv',original,None)['id']
    isolated_database.datasets.update_one({'_id':invalid},{'$set':{'status':'publishing','size_bytes':len(original)+1}})
    deleted=projects.upload(owner,project,'delete.csv',original,None)['id']
    with monkeypatch.context() as patch:
        def fail_removal(*args):
            raise OSError('Synthetic removal interruption')
        patch.setattr(projects,'remove_files',fail_removal)
        with pytest.raises(OSError):
            projects.delete_dataset(owner,deleted)
    assert isolated_database.datasets.find_one({'_id':deleted})['status']=='deleting'
    recovery_service.recover_interrupted()
    assert isolated_database.datasets.find_one({'_id':invalid})['status']=='quarantined'
    assert (tmp_path/invalid/'original').read_bytes()==original
    assert isolated_database.datasets.find_one({'_id':deleted})['status']=='deleted'
    assert not (tmp_path/deleted).exists()
