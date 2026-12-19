"""Opaque sessions, Argon2id credentials, and bounded authentication rate limits."""
from datetime import timedelta
from hashlib import sha256
from hmac import compare_digest
import os
import re
from secrets import token_urlsafe
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError
from pymongo.errors import DuplicateKeyError

from backend.database.connection import database, transaction
from backend.database.repository import now
from backend.engines.data_intelligence.loader import DatasetError

PASSWORDS = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
# A dummy hash gives nonexistent accounts the same expensive verification path.
DUMMY = PASSWORDS.hash(token_urlsafe(32))
ABSOLUTE = timedelta(hours=24)
IDLE = timedelta(hours=2)
COOKIE = "pipelinex_session"


def digest(value):
    return sha256(value.encode()).hexdigest()


def csrf(token):
    return digest("pipelinex-csrf-v1:" + token)


def normalize(email):
    email = email.strip().casefold()
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+",email):
        raise DatasetError("Enter a valid email address.")
    return email


def password_hash(password):
    if len(password)<12 or len(password)>256:
        raise DatasetError("Choose a password with 12 to 256 characters.")
    return PASSWORDS.hash(password)


def limit(ip,email,action):
    # Both account and source buckets are enforced, even for nonexistent accounts.
    stamp = now()
    window = int(stamp.timestamp())//900
    db = database()
    for identity in (ip, "account:"+email, ip+":"+email):
        key = digest(f"{action}:{identity}:{window}")
        result = db.rate_limits.find_one_and_update(
            {"_id":key}, {"$inc":{"count":1},"$setOnInsert":{"expires_at":stamp+timedelta(minutes=30)}},
            upsert=True, return_document=True)
        if result["count"]> (30 if identity==ip else 8):
            raise DatasetError("Too many account attempts. Wait before trying again.",429)


def public(user):
    return {"id":user["_id"],"email":user["email"],"display_name":user["display_name"]}


def register(body,ip):
    email=normalize(body.email)
    limit(ip,email,"register")
    name=body.display_name.strip()
    if not name:
        raise DatasetError("Enter your name.")
    user={"_id":uuid4().hex,"email":email,"display_name":name,
          "password_hash":password_hash(body.password),"created_at":now(),"status":"active"}
    try:
        database().users.insert_one(user)
    except DuplicateKeyError:
        raise DatasetError("An account could not be created with these details.",409) from None
    return public(user)


def verify_password(encoded,password):
    try:
        return PASSWORDS.verify(encoded,password)
    except (VerificationError,InvalidHashError):
        return False


def login(body,ip,previous=None):
    email=body.email.strip().casefold()
    limit(ip,email,"login")
    user=database().users.find_one({"email":email,"status":"active"})
    valid=verify_password(user["password_hash"] if user else DUMMY,body.password)
    if not valid or not user:
        raise DatasetError("The email or password is incorrect.",401)
    token=token_urlsafe(32)
    timestamp=now()
    session={"_id":digest(token),"user_id":user["_id"],"csrf_hash":digest(csrf(token)),
             "created_at":timestamp,"last_seen":timestamp,"expires_at":timestamp+ABSOLUTE}
    def insert(db,tx):
        if not db.users.update_one({"_id":user["_id"],"password_hash":user["password_hash"],"status":"active"},
                                   {"$inc":{"session_revision":1}},session=tx).matched_count:
            raise DatasetError("The email or password is incorrect.",401)
        if previous:
            db.sessions.delete_one({"_id":digest(previous)},session=tx)
        db.sessions.insert_one(session,session=tx)
    transaction(insert)
    return public(user),token


def current(token):
    if not token or not re.fullmatch(r"[A-Za-z0-9_-]{43}",token):
        raise DatasetError("Sign in to continue.",401)
    db=database()
    stamp=now()
    session=db.sessions.find_one({"_id":digest(token),"expires_at":{"$gt":stamp},
                                 "last_seen":{"$gt":stamp-IDLE}})
    if not session:
        raise DatasetError("Your session expired. Sign in again.",401)
    user=db.users.find_one({"_id":session["user_id"],"status":"active"})
    if not user:
        raise DatasetError("Sign in to continue.",401)
    if not db.sessions.update_one({"_id":session["_id"]},{"$max":{"last_seen":stamp}}).matched_count:
        raise DatasetError("Your session expired. Sign in again.",401)
    return public(user),session


def check_csrf(token,session,provided):
    if not provided or not compare_digest(digest(provided),session["csrf_hash"]):
        raise DatasetError("The security token is missing or expired. Refresh and try again.",403)


def logout(token):
    if token:
        database().sessions.delete_one({"_id":digest(token)})


def change_password(user_id,body):
    user=database().users.find_one({"_id":user_id})
    limit("password-change",user_id,"change-password")
    if not user or not verify_password(user["password_hash"],body.current_password):
        raise DatasetError("The current password is incorrect.",401)
    encoded=password_hash(body.new_password)
    def change(db,tx):
        updated=db.users.update_one({"_id":user_id,"password_hash":user["password_hash"]},
                                    {"$set":{"password_hash":encoded}},session=tx)
        if not updated.matched_count:
            raise DatasetError("The account changed. Sign in again.",409)
        db.sessions.delete_many({"user_id":user_id},session=tx)
    transaction(change)


def cookie_secure():
    return os.environ.get("PIPELINEX_LOCAL_HTTP","0")!="1"
