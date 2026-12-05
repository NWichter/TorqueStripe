import json

from fastapi.testclient import TestClient

from app import conversation, main

from .conftest import FakeLLM


class SeqLLM(FakeLLM):
    def __init__(self, replies):
        super().__init__("")
        self.replies = list(replies)
        self.prompts = []

    def chat(self, messages, model=None, **kw):
        self.prompts.append(messages[-1]["content"])
        self.reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return super().chat(messages, model, **kw)


CLARIFY = {"question": "What is the length?", "status": "clarify", "answer": "Which board thickness do you mean?", "titles": []}


def test_followup_detection():
    assert not conversation.is_followup("What lengths does WX-6,1 have?", [])
    assert conversation.is_followup("the 12,5 mm board", [CLARIFY])
    done = {**CLARIFY, "status": "answer"}
    assert conversation.is_followup("and in 300 mm?", [done])
    assert not conversation.is_followup("Which installation speed applies to the WX-6,1 screw in wood please?", [done])


def test_rewrite_followup_and_fallback():
    llm = SeqLLM(['"What is the length for the 12,5 mm board?"'])
    out, _, _ = conversation.rewrite("the 12,5 mm board", [CLARIFY], llm)
    assert out == "What is the length for the 12,5 mm board?"
    assert "Which board thickness" in llm.prompts[0]

    class Boom(FakeLLM):
        def chat(self, *a, **k):
            raise RuntimeError("down")

    assert conversation.rewrite("the 12,5 mm board", [CLARIFY], Boom(""))[0] == "the 12,5 mm board"


def _client(monkeypatch, index, llm):
    out, _, _ = index
    monkeypatch.setenv("SFS_INDEX_DIR", str(out))
    monkeypatch.setattr(main, "_state", {"retriever": None, "translator": None})
    monkeypatch.setattr(main, "get_llm", lambda: llm)
    return TestClient(main.app)


def _events(text):
    out = []
    for block in text.split("\n\n"):
        lines = [l for l in block.splitlines() if not l.startswith(":")]
        if lines:
            out.append((lines[0][7:], json.loads(lines[1][6:])))
    return out


ANSWER = json.dumps({"status": "answer", "answer": "300 mm [P1]", "cited": ["P1"]})


def test_stream_stages_then_result(monkeypatch, index):
    c = _client(monkeypatch, index, SeqLLM([ANSWER]))
    with c.stream("POST", "/api/chat/stream", json={"message": "Which length has WX-6,1 with 2656413?", "history": []}) as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        assert r.headers["x-accel-buffering"] == "no"
        body = "".join(r.iter_text())
    ev = _events(body)
    names = [d["stage"] for e, d in ev if e == "stage"]
    assert names[:4] == ["translate", "retrieve", "answer", "check"] and names[-1] == "done"
    assert ev[-1][0] == "result"
    res = ev[-1][1]
    assert res["status"] == "answer" and res["log_id"] and res["standalone_question"] is None


def test_stream_followup_and_fallback(monkeypatch, index):
    llm = SeqLLM(["Which length has WX-6,1 with 2656413?", ANSWER])
    c = _client(monkeypatch, index, llm)
    hist = [{"question": "length?", "status": "clarify", "answer": "Which product?", "titles": []}]
    body = c.post("/api/chat/stream", json={"message": "WX-6,1 with 2656413", "history": hist}).text
    ev = _events(body)
    assert ev[0][1]["stage"] == "understand"
    assert ev[-1][1]["standalone_question"] == "Which length has WX-6,1 with 2656413?"
    c2 = _client(monkeypatch, index, SeqLLM([ANSWER]))
    r = c2.post("/api/chat", json={"message": "Which length has WX-6,1 with 2656413?"}).json()
    assert r["status"] == "answer" and r["log_id"]
    assert c2.post("/api/chat", json={"message": " "}).status_code == 422


def test_answer_stage_carries_found_documents(monkeypatch, index):
    c = _client(monkeypatch, index, SeqLLM([ANSWER]))
    body = c.post("/api/chat/stream", json={"message": "Which length has WX-6,1 with 2656413?", "history": []}).text
    stages = {d["stage"]: d for e, d in _events(body) if e == "stage"}
    found = stages["answer"]["found"]
    assert 1 <= len(found) <= 3 and {"title", "locator"} <= set(found[0])
    assert "found" not in stages["done"]


def test_gateway_429_carries_retry_after(monkeypatch, index):
    from app.llm import LLMError

    class Busy(FakeLLM):
        def chat(self, *a, **k):
            raise LLMError("LLM request failed (429: busy)", 429, 7)

    c = _client(monkeypatch, index, Busy(""))
    body = c.post("/api/chat/stream", json={"message": "Which length has WX-6,1 with 2656413?", "history": []}).text
    err = [d for e, d in _events(body) if e == "error"][0]
    assert err["status"] == 429 and err["retry_after"] == 7
    r = c.post("/api/chat", json={"message": "Which length has WX-6,1 with 2656413?"})
    assert r.status_code == 429 and r.headers["Retry-After"] == "7"


def test_smalltalk_is_detected_in_all_languages():
    for msg, lang in [
        ("Bonjour", "fr"), ("Merci beaucoup !", "fr"), ("Hallo zusammen", "de"), ("Danke!", "de"),
        ("Grüezi mitenand", "de"), ("Ciao", "it"), ("Grazie mille", "it"), ("Allegra", "rm"),
        ("Hello", "en"), ("thanks a lot", "en"),
    ]:
        assert conversation.smalltalk(msg) == lang, msg
    for msg in ["Bonjour, quelle est la longueur de la TS-6,0 ?", "Hallo, welche Drehzahl für BS-6,1?", "250 mm", "BS-6,1"]:
        assert conversation.smalltalk(msg) is None, msg


def test_followup_merge_only_for_fragments_and_references():
    answered = {"question": "Longueur maximale de la TS-6,0 ?", "status": "answer", "answer": "300 mm [P1]", "titles": []}
    assert not conversation.is_followup("Bonjour", [answered])
    assert not conversation.is_followup("Bonjour", [CLARIFY])
    assert not conversation.is_followup("Welche Tülle passt?", [answered])
    assert conversation.is_followup("und für 240 mm?", [answered])
    assert conversation.is_followup("the 12,5 mm board", [CLARIFY])
    greeted = {"question": "Bonjour", "status": "no_question", "answer": "Bonjour ! Comment puis-je vous aider ?", "titles": []}
    assert not conversation.is_followup("Welche Tülle passt?", [greeted])


def test_greeting_in_a_project_gets_a_reply_without_retrieval(monkeypatch, index):
    llm = SeqLLM([ANSWER])
    c = _client(monkeypatch, index, llm)
    hist = [{"question": "Longueur maximale de la TS-6,0 ?", "status": "answer", "answer": "300 mm [P1]", "titles": []}]
    r = c.post("/api/chat", json={"message": "Bonjour", "history": hist}).json()
    assert r["status"] == "no_question" and r["reason"] == "not_a_question"
    assert r["standalone_question"] is None and r["sources"] == [] and r["retrieval"] == []
    assert "Bonjour" in r["answer"] and "TS-6,0" not in r["answer"]


def test_non_stream_chat_with_a_clamping_question(monkeypatch, index):
    q = "Which screw length and sleeve for a 250 mm total insulation build-up on C20/25 concrete with a minimum embedment depth of 30 mm?"
    c = _client(monkeypatch, index, SeqLLM([ANSWER]))
    r = c.post("/api/chat", json={"message": q, "history": [], "detail": "auto"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] in ("answer", "no_answer", "clarify")


def test_not_a_question_is_its_own_outcome():
    for msg, lang in [
        ("Bonjour", "fr"), ("Hallo", "de"), ("Buongiorno", "it"), ("Allegra", "rm"), ("Hello", "en"),
        ("thanks", "en"), ("Merci beaucoup", "fr"),
    ]:
        assert conversation.not_a_question(msg) == (lang, "smalltalk"), msg
    for msg in ["asdf", "qwertz", "jjjjj", "🙂👍", "???", "asdf jklö"]:
        assert conversation.not_a_question(msg) == ("en", "noise"), msg
    for msg in ["BS-6,1 length?", "Länge BS-6,1", "BS-6,1", "TPR", "isotak", "RP50n", "Welche Tülle?", "TIA 250 mm"]:
        assert conversation.not_a_question(msg) is None, msg


def test_not_a_question_needs_no_retrieval_and_no_model_call(monkeypatch, index):
    llm = SeqLLM([ANSWER])
    c = _client(monkeypatch, index, llm)
    for msg in ["asdf", "🙂", "Grazie mille", "Danke"]:
        r = c.post("/api/chat", json={"message": msg, "history": []}).json()
        assert r["status"] == "no_question" and r["reason"] == "not_a_question", msg
        assert r["sources"] == [] and r["retrieval"] == []
    assert llm.prompts == []
    r = c.post("/api/chat", json={"message": "asdf", "history": []}).json()
    assert "SFS" in r["answer"]
    r = c.post("/api/chat", json={"message": "Danke", "history": []}).json()
    assert "Wobei kann ich helfen" in r["answer"]
