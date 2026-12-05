import json

import pytest
from fastapi.testclient import TestClient

from app import lang, main
from app.textnorm import detect_lang, detect_lang_detail

from .conftest import FakeLLM

SAMPLES = {
    "de": ["Wie lang ist die BS-6,1 Schraube und welche Materialnummer hat sie?"],
    "en": ["Which fasteners suit insulation on a trapezoidal steel deck?"],
    "fr": ["Quelle est la longueur maximale de la vis BS-6,1 ?"],
    "it": ["Qual è la lunghezza massima della vite BS-6,1 e quale materiale ha?"],
    "rm": [
        "Tge lunghezza ha la BS-6,1 e tge numer da material ha ella?",
        "Nua chat jau la fegl da product da la BS-6,1 e quant lunga è ella?",
    ],
}


@pytest.mark.parametrize("code", SAMPLES)
def test_detects_each_language(code):
    for q in SAMPLES[code]:
        assert detect_lang(q) == code


def test_swiss_german_is_german_with_dialect_flag():
    d = detect_lang_detail("Wie lang isch die BS-6,1 und gits sie au i 300 mm?")
    assert d["code"] == "de" and d["dialect"] == "gsw" and d["confident"]
    assert detect_lang_detail("Wie lang ist die BS-6,1?")["dialect"] is None


def test_unsure_text_asks_the_small_model_once():
    class Word(FakeLLM):
        def chat(self, messages, model=None, **kw):
            self.model_used = model
            return super().chat(messages, model, **kw)

    llm = Word("Romansh")
    r = lang.resolve("BS-6,1", llm)
    assert r["code"] == "rm" and r["source"] == "llm" and llm.model_used is None
    assert lang.resolve("BS-6,1", llm)["source"] == "llm" and llm.calls == 1
    assert lang.resolve("Wie lang ist die BS-6,1 Schraube?", llm)["source"] == "heuristic"


def test_llm_failure_keeps_heuristic():
    class Boom(FakeLLM):
        def chat(self, *a, **k):
            raise RuntimeError("down")

    assert lang.resolve("300 mm", Boom(""))["code"] == "en"


ANSWER = json.dumps({"status": "answer", "answer": "300 mm [P1]", "cited": ["P1"]})


def _client(monkeypatch, index, llm):
    out, _, _ = index
    monkeypatch.setenv("SFS_INDEX_DIR", str(out))
    monkeypatch.setattr(main, "_state", {"retriever": None, "translator": None})
    monkeypatch.setattr(main, "get_llm", lambda: llm)
    return TestClient(main.app)


def test_debug_has_no_secrets_and_models_cannot_be_overridden(monkeypatch, index):
    seen = []

    class Rec(FakeLLM):
        def chat(self, messages, model=None, **kw):
            seen.append(model)
            return super().chat(messages, model, **kw)

    llm = Rec(ANSWER)
    llm.key = "sk-secret-key-123"
    c = _client(monkeypatch, index, llm)
    r = c.post("/api/ask", json={"question": "Which length has WX-6,1 with 2656413?", "model": "apertus-v1-5-8b"})
    assert r.status_code == 200
    body = r.json()
    assert set(seen) == {None}
    dbg = body["debug"]
    assert dbg["apertus_calls"] >= 1 and dbg["passages_sent"] >= 1
    assert {c_["name"] for c_ in dbg["checks"]} >= {"Citations valid", "Quote verified", "Version rule"}
    assert dbg["language"]["answer"] == "en" and dbg["retrieval"][0]["doc_type"]
    assert "sk-secret-key-123" not in r.text and "api_key" not in r.text.lower()
    assert c.post("/api/compare", json={"message": "x"}).status_code in (404, 405)


def test_ask_response_has_debug_and_romansh_canned_text(monkeypatch, index):
    c = _client(monkeypatch, index, FakeLLM("not json"))
    r = c.post("/api/ask", json={"question": "Tge lunghezza ha la BS-6,1 e tge numer da material ha ella?"}).json()
    assert r["language"] == "rm" and r["status"] == "no_answer"
    assert "documents da SFS" in r["answer"]
    assert r["debug"]["language"]["answer"] == "rm"
