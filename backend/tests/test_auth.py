"""Real MongoDB authentication contract tests."""
import json
from uuid import uuid4
from datetime import timedelta

from backend.database.connection import database
from backend.database.repository import now
from backend.tests.test_datasets_api import request


def post(url,body,headers=()):
    return request("POST",url,body=json.dumps(body).encode(),content_type="application/json",auth_headers=headers)


def account():
    email=uuid4().hex+"@example.test"
    password="a-long-test-password"
    status,user,_=post("/api/auth/register",{"email":email,"password":password,"display_name":"Test user"})
    assert status==201,user
    assert post("/api/auth/login",{"email":email,"password":"wrong"})[0]==401
    status,session,headers=post("/api/auth/login",{"email":email,"password":password})
    assert status==200,session
    cookie=headers[b"set-cookie"].split(b";")[0]
    auth_headers=[(b"cookie",cookie),(b"x-csrf-token",session["csrf"].encode())]
    return user,password,auth_headers


def test_account_session_expiration_and_revocation():
    user,password,headers=account()
    assert request("GET","/api/auth/me",auth_headers=headers)[1]["user"]==user
    assert request("GET","/api/datasets/limits",auth_headers=[])[0]==401
    assert post("/api/auth/logout",{},headers[:1])[0]==403
    assert post("/api/auth/logout",{},headers)[0]==204
    assert request("GET","/api/auth/me",auth_headers=headers)[0]==401
    assert post("/api/auth/register",{"email":user["email"],"password":password,"display_name":"Duplicate"})[0]==409
    stored=database().users.find_one({"_id":user["id"]})
    assert stored["password_hash"].startswith("$argon2id$")
    assert stored["password_hash"]!=password


def test_password_change_and_expiry():
    user,password,headers=account()
    assert post("/api/auth/change-password",{"current_password":password,"new_password":"different-long-password"},headers)[0]==204
    assert request("GET","/api/auth/me",auth_headers=headers)[0]==401
    status,body,head=post("/api/auth/login",{"email":user["email"],"password":"different-long-password"})
    assert status==200,body
    cookie=head[b"set-cookie"].split(b";")[0]
    database().sessions.update_many({"user_id":user["id"]},{"$set":{"last_seen":now()-timedelta(hours=3)}})
    assert request("GET","/api/auth/me",auth_headers=[(b"cookie",cookie)])[0]==401
