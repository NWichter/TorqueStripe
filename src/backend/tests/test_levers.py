from app import levers
from app.llm import LLMResult

from .conftest import FakeLLM


class Script(FakeLLM):
    def __init__(self, *replies):
        super().__init__("")
        self.replies = list(replies)

    def chat(self, messages, model=None, **kw):
        self.calls += 1
        self.last_model = model
        return LLMResult(self.replies.pop(0), 10, 5)


def test_flag_defaults(monkeypatch):
    for f in ("GUARDS", "LANGFIX", "RETRY", "FACTS_REASK", "CLARIFY_CANDS", "CLARIFY5"):
        monkeypatch.delenv(f"APERTUS_{f}", raising=False)
        assert levers.on(f)
    for f in ("STREAM_DRAFT", "NOT_A_SWITCH"):
        monkeypatch.delenv(f"APERTUS_{f}", raising=False)
        assert not levers.on(f)
    monkeypatch.setenv("APERTUS_GUARDS", "0")
    assert not levers.on("GUARDS")
    monkeypatch.setenv("APERTUS_CLARIFY5", "0")
    assert not levers.on("CLARIFY5")


def test_cache_reuses_reply(monkeypatch):
    monkeypatch.setenv("APERTUS_CACHE", "1")
    levers.clear_cache()
    llm = Script("a", "b")
    m = levers.Meter()
    msg = [{"role": "user", "content": "x"}]
    assert levers.call(llm, m, msg).text == "a"
    assert levers.call(llm, m, msg).text == "a"
    assert llm.calls == 1
    levers.clear_cache()


def test_extract_json_accepts_tabs_and_newlines_inside_strings():
    from app.llm import extract_json

    obj = extract_json('{"status": "answer", "answer": "500 N [P1]", "cited": [{"id": "P1", "quote": "Plastic\t\t500 N\nBitumen\t500 N"}]}')
    assert obj and obj["status"] == "answer" and "500 N" in obj["cited"][0]["quote"]
