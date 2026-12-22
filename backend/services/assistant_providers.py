"""Optional external provider with a deliberately constrained evidence-selection contract."""
import json
import os
from typing import Protocol
from urllib.request import Request, build_opener, HTTPRedirectHandler
from pydantic import BaseModel, ConfigDict, Field


class Choice(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    evidence_ids:list[str]=Field(min_length=1,max_length=8)


class Provider(Protocol):
    def select(self,topic:str,facts:list[dict])->Choice: ...


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def configuration():
    enabled=os.getenv("ASSISTANT_EXTERNAL_ENABLED","false").lower()=="true"
    provider=os.getenv("ASSISTANT_PROVIDER","none")
    model=os.getenv("ASSISTANT_MODEL","").strip()
    key=os.getenv("ASSISTANT_API_KEY","").strip()
    return enabled and provider=="openai" and bool(model and key),model,key


def status():
    available,_,_=configuration()
    return {"local_available":True,"external_available":available,"provider":"openai" if available else None}


def minimized(topic,facts):
    # Aliases are generated here. No user message, labels, source IDs, cell values,
    # record-level SHAP statistics or selective evaluation labels leave the app.
    return {"topic":topic,"evidence":[{"id":f"e{i}","topic":fact["topic"],"has_number":fact["value"] is not None}
                                      for i,fact in enumerate(facts[:8])]}


class OpenAIProvider:
    def __init__(self,model,key):
        self.model=model
        self.key=key

    def select(self,topic,facts):
        data=minimized(topic,facts)
        ids=[item["id"] for item in data["evidence"]]
        payload={"model":self.model,"store":False,"max_output_tokens":512,
            "instructions":"Choose and order evidence identifiers relevant to the given statistical topic. Return only identifiers from the list. Never generate statements or values.",
            "input":json.dumps(data,separators=(",",":")),"text":{"format":{"type":"json_schema","name":"evidence_selection","strict":True,
            "schema":{"type":"object","properties":{"evidence_ids":{"type":"array","items":{"type":"string","enum":ids}}},
                      "required":["evidence_ids"],"additionalProperties":False}}}}
        request=Request("https://api.openai.com/v1/responses",data=json.dumps(payload).encode(),method="POST",
            headers={"Authorization":"Bearer "+self.key,"Content-Type":"application/json"})
        with build_opener(NoRedirect()).open(request,timeout=20) as response:
            raw=response.read(32769)
        if len(raw)>32768:
            raise ValueError("Provider response exceeded the supported limit")
        output=json.loads(raw)
        if output.get("status")!="completed": raise ValueError("Provider response incomplete")
        content=[part["text"] for item in output.get("output",[]) if item.get("type")=="message"
                 for part in item.get("content",[]) if part.get("type")=="output_text"]
        if len(content)!=1: raise ValueError("Provider output unavailable")
        return Choice.model_validate_json(content[0])


def adapter():
    available,model,key=configuration()
    return OpenAIProvider(model,key) if available else None


def assist(local,topic,provider):
    facts=local["evidence"]
    if not facts: return local
    try:
        choice=Choice.model_validate(provider.select(topic or "overview",facts))
        ids=choice.evidence_ids
        valid={f"e{i}":fact for i,fact in enumerate(facts)}
        if len(set(ids))!=len(ids) or any(key not in valid for key in ids):
            raise ValueError("Unknown evidence")
        # Provider output cannot introduce new factual or numerical prose.
        # All claims, values and limitations are rendered from the same local records.
        ordered=[valid[key] for key in ids]+[fact for key,fact in valid.items() if key not in ids]
        return local|{"mode":"provider_assisted","provider":"openai","evidence":ordered,
                     "text":"The configured assistant helped organize the verified evidence below. Values and explanations come from your saved records."}
    except Exception:
        return local|{"provider_notice":"External assistance was unavailable. Showing verified local guidance."}
