import json

from fastapi.testclient import TestClient

from app import answer as A
from app import main
from app.retrieval import Translator
from app.textnorm import tokenize

from .conftest import FakeLLM

def test_ingest_stats(index):
    out, stats, _ = index
    assert stats["files_total"] == 4
    assert stats["files_indexed"] == 2
    assert stats["skipped_by_kind"] == {"image": 1}
    assert [f["file"] for f in stats["files_failed"]] == ["empty.pdf"]
    assert (out / "chunks.jsonl").exists()

def test_xlsx_row_chunks(index):
    _, _, r = index
    rows = [c for c in r.chunks if c["kind"] == "xlsx"]
    assert rows[0]["locator"] == "sheet 'Values', row 2"
    assert "Pull-through: 540 N" in rows[0]["text"]

def test_tokenize_product_codes():
    assert "bs-6.1" in tokenize("BS-6,1x300")  or "bs-6.1x300" in tokenize("BS-6,1x300")
    assert "bs-6.1" in tokenize("Die BS-6,1 hat")

def test_retrieval_exact_number(index):
    _, _, r = index
    top = r.search("material number 2656413", 1)[0][0]
    assert top["file"] == "Product Sheet_X.txt"

def test_answer_with_valid_citation(index):
    _, _, r = index
    llm = FakeLLM(json.dumps({"status": "answer", "answer": "From 35 mm to 300 mm [P1].", "cited": ["P1"]}))
    res = A.ask("What lengths does WX-6,1 have?", r, llm)
    assert res["status"] == "answer"
    assert res["sources"][0]["id"] == "P1" and res["sources"][0]["file"] == "Product Sheet_X.txt"
    assert res["tokens"] == {"input": 100, "output": 20}

def test_invalid_citation_downgrades(index):
    _, _, r = index
    llm = FakeLLM(json.dumps({"status": "answer", "answer": "Yes.", "cited": ["P99"]}))
    res = A.ask("What lengths does WX-6,1 have?", r, llm)
    assert res["status"] == "no_answer" and res["sources"] == []

def test_invented_number_downgrades(index):
    _, _, r = index
    llm = FakeLLM(json.dumps({"status": "answer", "answer": "Up to 400 mm.", "cited": ["P1"]}))
    res = A.ask("What lengths does WX-6,1 have?", r, llm)
    assert res["status"] == "no_answer"

def test_price_question_skips_llm(index):
    _, _, r = index
    llm = FakeLLM("{}")
    res = A.ask("Was kostet die WX-6,1 pro 100 Stück?", r, llm)
    assert (res["status"], res["reason"], llm.calls) == ("no_answer", "webshop_or_sap", 0)
    assert "Webshop" in res["answer"]

def test_clarify_and_null_answer(index):
    _, _, r = index
    llm = FakeLLM(json.dumps({"status": "clarify", "answer": "Which sleeve?", "cited": []}))
    assert A.ask("Does it fit?", r, llm)["status"] == "clarify"
    llm = FakeLLM(json.dumps({"status": "no_answer", "answer": None, "reason": "out_of_scope"}))
    res = A.ask("Wind load at 24 m?", r, llm)
    assert res["reason"] == "out_of_scope" and res["answer"]

def test_translation_cached(tmp_path):
    llm = FakeLLM("What is the speed?")
    t = Translator(llm, tmp_path / "t.json")
    assert t.to_english("Welche Drehzahl wird empfohlen?")[0] == "What is the speed?"
    t.to_english("Welche Drehzahl wird empfohlen?")
    assert llm.calls == 1

def test_api(index, monkeypatch):
    out, _, r = index
    monkeypatch.setenv("SFS_INDEX_DIR", str(out))
    monkeypatch.setattr(main, "_state", {"retriever": None, "translator": None})
    c = TestClient(main.app)
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.setattr(main, "get_llm", lambda: __import__("app.llm", fromlist=["LLM"]).LLM("http://x", "m", ""))
    resp = c.post("/api/ask", json={"question": "hello"})
    assert resp.status_code == 503 and "LLM_API_KEY" in resp.json()["detail"]
    h = c.get("/api/health").json()
    assert h["index_loaded"] and h["chunks"] == len(r.chunks) and not h["llm_configured"]
    assert c.get("/api/stats").json()["files_indexed"] == 2
    llm = FakeLLM(json.dumps({"status": "answer", "answer": "300 mm [P1]", "cited": ["P1"]}))
    monkeypatch.setattr(main, "get_llm", lambda: llm)
    ok = c.post("/api/ask", json={"question": "Which length has WX-6,1 with 2656413?"}).json()
    assert ok["status"] == "answer" and ok["sources"]
