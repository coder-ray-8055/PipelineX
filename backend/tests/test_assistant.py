import json
from backend.services import assistant_providers as providers

FACT={"id":"private-id","topic":"data","title":"SECRET COLUMN","value":42,"unit":"records","explanation":"PRIVATE ROW","source_id":"private-worksheet","limitation":"private detail"}


def test_suggested_questions_select_their_own_evidence():
    from backend.services.assistant_context import TOPICS,topic,answer
    facts=[FACT|{"topic":key} for key in TOPICS]
    for key,question in TOPICS.items():
        assert topic(question)==key
        assert [fact["topic"] for fact in answer(question,facts)["evidence"]]==[key]


def test_minimized_payload_and_untrusted_choice(monkeypatch):
    sent=[]
    class Response:
        def __enter__(self): return self
        def __exit__(self,*args): pass
        def read(self,size):
            return json.dumps({"status":"completed","output":[{"type":"message","content":[{"type":"output_text","text":"{\"evidence_ids\":[\"e0\"]}"}]}]}).encode()
    class Opener:
        def open(self,request,timeout):
            sent.append(json.loads(request.data))
            assert timeout==20
            return Response()
    monkeypatch.setattr(providers,"build_opener",lambda *args:Opener())
    local={"mode":"local","text":"Verified local results","evidence":[FACT]}
    result=providers.assist(local,"data",providers.OpenAIProvider("configured-model","fake-test-key"))
    assert result["mode"]=="provider_assisted" and result["evidence"]==[FACT]
    encoded=json.dumps(sent[0])
    for private in ("SECRET COLUMN","PRIVATE ROW","private-id","private-worksheet","fake-test-key","42"):
        assert private not in encoded
    assert sent[0]["store"] is False and sent[0]["max_output_tokens"]==512
    class Invalid:
        def select(self,*args): return {"evidence_ids":["e0"],"claim":"Invented accuracy 99%"}
    fallback=providers.assist(local,"data",Invalid())
    assert fallback["mode"]=="local" and fallback["evidence"]==[FACT]


def test_disabled_without_key_and_provider_failure(monkeypatch):
    monkeypatch.setenv("ASSISTANT_EXTERNAL_ENABLED","true")
    monkeypatch.setenv("ASSISTANT_PROVIDER","openai")
    monkeypatch.setenv("ASSISTANT_MODEL","configured-model")
    monkeypatch.delenv("ASSISTANT_API_KEY",raising=False)
    assert providers.adapter() is None
    class Failure:
        def select(self,*args): raise TimeoutError("private exception")
    response=providers.assist({"mode":"local","text":"Local","evidence":[FACT]},"data",Failure())
    assert response["mode"]=="local" and "private exception" not in response["provider_notice"]


def test_oversized_external_response_falls_back(monkeypatch):
    class Response:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def read(self, size):
            assert size == 32769
            return b" " * size

    class Opener:
        def open(self, *args, **kwargs): return Response()

    monkeypatch.setattr(providers, "build_opener", lambda *args: Opener())
    local = {"mode": "local", "text": "Verified local results", "evidence": [FACT]}
    result = providers.assist(local, "data", providers.OpenAIProvider("configured-model", "synthetic-key"))
    assert result["mode"] == "local" and result["evidence"] == [FACT]
    assert "provider_notice" in result
