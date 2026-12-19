"""Real isolated database fixtures for authenticated API regressions."""
import os
from secrets import token_urlsafe
from uuid import uuid4
from datetime import timedelta

import pytest

from backend.database.connection import database, close
from backend.database.migrations import migrate
from backend.database.repository import now
from backend.services import auth_service


@pytest.fixture(scope="session",autouse=True)
def isolated_database():
    before=os.environ.get("PIPELINEX_DATABASE")
    os.environ["PIPELINEX_DATABASE"]="pipelinex13_test_"+uuid4().hex[:12]
    db=database()
    migrate(db)
    yield db
    close()
    if before is None:
        os.environ.pop("PIPELINEX_DATABASE",None)
    else:
        os.environ["PIPELINEX_DATABASE"]=before


def make_actor(db):
    owner=uuid4().hex
    project=uuid4().hex
    token=token_urlsafe(32)
    stamp=now()
    db.users.insert_one({"_id":owner,"email":owner+"@example.test","password_hash":auth_service.DUMMY,
                         "display_name":"Regression account","created_at":stamp,"status":"active"})
    db.sessions.insert_one({"_id":auth_service.digest(token),"user_id":owner,"csrf_hash":auth_service.digest(auth_service.csrf(token)),
                           "created_at":stamp,"last_seen":stamp,"expires_at":stamp+timedelta(hours=24)})
    db.projects.insert_one({"_id":project,"owner_id":owner,"name":"Regression project","description":"",
                           "status":"active","created_at":stamp,"updated_at":stamp})
    return owner,project,[(b"cookie",("pipelinex_session="+token).encode()),(b"x-csrf-token",auth_service.csrf(token).encode())]


@pytest.fixture(autouse=True)
def authenticated_api(request,isolated_database):
    from backend.tests import test_datasets_api as helper
    if request.node.path.stem.endswith("_api"):
        _,project,headers=make_actor(isolated_database)
        helper.AUTH_HEADERS[:]=headers
        helper.PROJECT_ID=project
    yield
    helper.AUTH_HEADERS.clear()
    helper.PROJECT_ID=None
