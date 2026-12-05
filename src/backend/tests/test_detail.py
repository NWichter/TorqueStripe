import json

from fastapi.testclient import TestClient

from app import main

from .conftest import FakeLLM

ANSWER = json.dumps({"status": "answer", "answer": "300 mm [P1]", "cited": ["P1"]})
Q = "Which length has WX-6,1 with 2656413?"


class Rec(FakeLLM):
    def __init__(self, reply):
        super().__init__(reply)
        self.users = []

    def chat(self, messages, model=None, **kw):
        self.users.append(str(messages[-1]["content"]))
        return super().chat(messages, model, **kw)


def _client(monkeypatch, index, llm):
    out, _, _ = index
    monkeypatch.setenv("SFS_INDEX_DIR", str(out))
    monkeypatch.setattr(main, "_state", {"retriever": None, "translator": None})
    monkeypatch.setattr(main, "get_llm", lambda: llm)
    return TestClient(main.app)


def _answer_prompt(llm):
    return [u for u in llm.users if "Passages:" in u][-1]


def test_detail_changes_only_the_instruction(monkeypatch, index):
    prompts, results = {}, {}
    for d in ("short", "normal", "detailed"):
        llm = Rec(ANSWER)
        c = _client(monkeypatch, index, llm)
        r = c.post("/api/ask", json={"question": Q, "detail": d}).json()
        prompts[d], results[d] = _answer_prompt(llm), r
    assert "one or two short sentences" in prompts["short"]
    assert "detailed" in prompts["detailed"] and "Answer length" not in prompts["normal"]
    assert len({prompts["short"], prompts["normal"], prompts["detailed"]}) == 3
    for r in results.values():
        assert r["status"] == "answer" and r["sources"]
        assert {c_["name"] for c_ in r["debug"]["checks"]} >= {"Citations valid", "Quote verified"}


def test_detail_reaches_chat_and_is_validated(monkeypatch, index):
    llm = Rec(ANSWER)
    c = _client(monkeypatch, index, llm)
    assert c.post("/api/chat", json={"message": Q, "detail": "short"}).status_code == 200
    assert "one or two short sentences" in _answer_prompt(llm)
    assert c.post("/api/chat/stream", json={"message": Q, "detail": "detailed"}).status_code == 200
    assert c.post("/api/ask", json={"question": Q, "detail": "huge"}).status_code == 422
