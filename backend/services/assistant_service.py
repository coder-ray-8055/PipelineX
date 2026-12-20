"""Bounded owner-qualified persistent conversations and message reservations."""
from datetime import timedelta
from uuid import uuid4
from backend.database.connection import database,transaction
from backend.database.repository import owned,now
from backend.engines.data_intelligence.loader import DatasetError
from backend.engines.evaluation_identity import identity
from . import assistant_context as ctx, project_service as projects, assistant_providers

MAX_CONVERSATIONS=50
MAX_MESSAGES=40


def public(item):
    return {"id":item["_id"],"project_id":item["project_id"],"context":item["context"],"created_at":item["created_at"],"updated_at":item["updated_at"]}


def record(owner,key):
    item=database().assistant_conversations.find_one({"_id":key,"owner_id":owner})
    if not item: raise DatasetError("This conversation was not found.",404)
    projects.authorize_dataset(owner,item["dataset_id"])
    return item


def create(owner,project,body):
    context=ctx.context(owner,project,body.dataset_id,body.version_id,body.sheet)
    item={"_id":uuid4().hex,"owner_id":owner,"project_id":project,"dataset_id":body.dataset_id,"context":context,"created_at":now(),"updated_at":now()}
    def save(db,session):
        owned("projects",project,owner,db=db,session=session)
        owned("datasets",body.dataset_id,owner,db=db,session=session)
        db.users.update_one({"_id":owner},{"$inc":{"conversation_revision":1}},session=session)
        db.datasets.update_one({"_id":body.dataset_id},{"$inc":{"conversation_revision":1}},session=session)
        if db.assistant_conversations.count_documents({"owner_id":owner},session=session)>=MAX_CONVERSATIONS:
            raise DatasetError("Remove old conversations before creating another.",409)
        db.assistant_conversations.insert_one(item,session=session)
    transaction(save)
    return public(item)


def listing(owner,project):
    owned("projects",project,owner)
    return [public(item) for item in database().assistant_conversations.find({"owner_id":owner,"project_id":project}).sort("updated_at",-1).limit(MAX_CONVERSATIONS)]


def get(owner,key):
    item=record(owner,key)
    messages=[{"id":message["_id"],"text":message["question"],"answer":message.get("answer"),"status":message["status"],"created_at":message["created_at"]}
              for message in database().assistant_messages.find({"owner_id":owner,"conversation_id":key}).sort("created_at",1).limit(MAX_MESSAGES)]
    current=ctx.context(owner,item["project_id"],item["dataset_id"],item["context"]["version_id"],item["context"]["sheet"])
    if current["checksum"]!=item["context"]["checksum"]:
        raise DatasetError("The conversation source changed. Start a new conversation.",409)
    if not current["active"]:
        for message in messages:
            if message.get("answer"): message["answer"]["historical"]=True
    return public(item)|{"context":current,"messages":messages}


def suggestions(owner,key):
    item=record(owner,key)
    _,facts=ctx.collect(owner,item["project_id"],item["context"])
    return [question for topic,question in ctx.TOPICS.items() if any(fact["topic"]==topic for fact in facts)]


def remove(owner,key):
    item=record(owner,key)
    def delete(db,session):
        db.assistant_conversations.delete_one({"_id":key,"owner_id":owner},session=session)
        db.assistant_messages.delete_many({"conversation_id":key,"owner_id":owner},session=session)
    transaction(delete)


def ask(owner,key,body):
    if not body.text.strip(): raise DatasetError("Enter a question.")
    item=record(owner,key)
    message_id=identity([owner,key,body.request_id])[:32]
    fingerprint=identity(body.model_dump())
    def reserve(db,session):
        existing=db.assistant_messages.find_one({"_id":message_id},session=session)
        if existing:
            if existing["fingerprint"]!=fingerprint: raise DatasetError("This message identity already belongs to another question.",409)
            return existing
        if not db.assistant_conversations.update_one({"_id":key,"owner_id":owner},{"$set":{"updated_at":now()}},session=session).matched_count:
            raise DatasetError("This conversation was removed.",404)
        owned("datasets",item["dataset_id"],owner,db=db,session=session)
        db.users.update_one({"_id":owner},{"$inc":{"assistant_revision":1}},session=session)
        if db.assistant_messages.count_documents({"owner_id":owner,"conversation_id":key},session=session)>=MAX_MESSAGES:
            raise DatasetError("This conversation reached its message limit. Start another conversation.",409)
        if db.assistant_messages.count_documents({"owner_id":owner,"created_at":{"$gt":now()-timedelta(minutes=15)}},session=session)>=20:
            raise DatasetError("Too many questions. Wait before trying again.",429)
        if db.assistant_messages.find_one({"owner_id":owner,"status":"pending"},session=session):
            raise DatasetError("Another assistant response is pending.",409)
        db.assistant_messages.insert_one({"_id":message_id,"owner_id":owner,"project_id":item["project_id"],"dataset_id":item["dataset_id"],
            "conversation_id":key,"question":body.text,"fingerprint":fingerprint,"status":"pending","created_at":now()},session=session)
        return None
    prior=transaction(reserve)
    if prior:
        if prior["status"]!="complete": raise DatasetError("This message is pending or was interrupted. Start a new question.",409)
        return prior["answer"]
    try:
        current,facts=ctx.collect(owner,item["project_id"],item["context"])
        # Use the most recent explicit topic for follow-up questions.
        question=body.text
        if ctx.topic(question) is None:
            previous=database().assistant_messages.find_one({"conversation_id":key,"owner_id":owner,"status":"complete"},sort=[("created_at",-1)])
            if previous: question=previous["question"]+" "+question
        answer=ctx.answer(question,facts)
        if body.external_consent and answer["evidence"]:
            provider=assistant_providers.adapter()
            if provider is not None:
                stamp=now()
                bucket=identity(["assistant-provider",owner,stamp.date().isoformat()])
                receipt=database().rate_limits.find_one_and_update({"_id":bucket},{"$inc":{"count":1},
                    "$setOnInsert":{"expires_at":stamp+timedelta(days=2)}},upsert=True,return_document=True)
                if receipt["count"]<=20:
                    answer=assistant_providers.assist(answer,ctx.topic(question),provider)
                else:
                    answer["provider_notice"]="The daily external assistance limit was reached. Showing local guidance."
            else:
                answer["provider_notice"]="External assistance is not configured. Showing local guidance."
        answer["historical"]=not current["active"]
        if not database().assistant_messages.update_one({"_id":message_id,"owner_id":owner,"status":"pending"},
                {"$set":{"answer":answer,"status":"complete","finished_at":now()}}).matched_count:
            raise DatasetError("This conversation was removed.",404)
        return answer
    except BaseException:
        database().assistant_messages.update_one({"_id":message_id,"status":"pending"},{"$set":{"status":"interrupted","finished_at":now()}})
        raise
