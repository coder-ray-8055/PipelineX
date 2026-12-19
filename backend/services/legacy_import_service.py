"""Explicit local administrative import; never deserialize legacy model files."""
import argparse
from backend.database.connection import database, transaction
from backend.database.migrations import migrate
from backend.database.repository import owned, now
from backend.engines.evaluation_identity import file_identity, identity
from backend.engines.data_intelligence.loader import DatasetError
from backend.services import dataset_service as files, project_service as projects, experiment_service as experiments


def verify(key):
    folder=files.directory(key)
    if not folder.is_dir() or folder.is_symlink():
        raise DatasetError("The legacy dataset was not found.",404)
    for path in folder.rglob('*'):
        if path.is_symlink() or path.is_junction():
            raise DatasetError("Legacy links are not supported.",409)
    metadata=files.read_json(folder/"metadata.json","Legacy metadata is unavailable.")
    if metadata["id"]!=key or metadata["size_bytes"]!=(folder/"original").stat().st_size:
        raise DatasetError("The legacy source does not match its metadata.",409)
    for sheet in metadata.get("sheets") or [None]:
        files.table(key,metadata,sheet)
    for model in folder.rglob('model.joblib'):
        manifest=files.read_json(model.parent/'evaluation.json','Legacy model provenance is unavailable.')
        report=files.read_json(model.parent/'run.json','Legacy model report is unavailable.')
        if manifest.get('scope',{}).get('dataset_id')!=key or manifest.get('artifact')!=file_identity(model) or manifest.get('run')!=identity(report):
            raise DatasetError("Legacy model provenance does not match its artifact.",409)
    return metadata


def import_dataset(owner,project,key):
    owned('projects',project,owner)
    existing=database().datasets.find_one({'_id':key})
    if existing and (existing['owner_id']!=owner or existing['project_id']!=project):
        raise DatasetError('This dataset is already assigned.',409)
    with files.LOCK:
        metadata=verify(key)
        def reserve(db,session):
            owned('projects',project,owner,db=db,session=session)
            current=db.datasets.find_one({'_id':key},session=session)
            if current:
                if current['owner_id']!=owner or current['project_id']!=project or current['status'] not in {'active','publishing','quarantined'}:
                    raise DatasetError('The legacy dataset cannot be assigned.',409)
                if current['status']=='active': return False
                db.datasets.update_one({'_id':key},{'$set':{'status':'publishing'}},session=session)
            else:
                db.datasets.insert_one({'_id':key,'owner_id':owner,'project_id':project,'status':'publishing',
                    'filename':metadata['filename'],'size_bytes':metadata['size_bytes'],'expected_sha256':file_identity(files.directory(key)/'original'),'created_at':now(),'legacy':True},session=session)
            return True
        if transaction(reserve):
            projects.finalize_upload(owner,key,metadata)
        try:
            experiments.projection(owner,key)
        except Exception:
            database().datasets.update_one({'_id':key,'owner_id':owner},{'$set':{'status':'quarantined'}})
            raise
    return metadata


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--owner',required=True)
    parser.add_argument('--project',required=True)
    parser.add_argument('--dataset',required=True)
    parser.add_argument('--confirm',action='store_true',required=True)
    args=parser.parse_args()
    migrate()
    result=import_dataset(args.owner,args.project,args.dataset)
    print('Imported dataset',result['id'])
