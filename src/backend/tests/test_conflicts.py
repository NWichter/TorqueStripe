import json

import pytest

from app import conflicts, evidence
from app.ingest import build
from tests.conftest import FakeLLM

FILLER = " ".join(f"word{i}" for i in range(120))


def w(d, name, text):
    p = d / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


@pytest.fixture
def corpus(tmp_path, monkeypatch):
    d = tmp_path / "docs"
    monkeypatch.setenv("SFS_DOCS_DIR", str(d))
    monkeypatch.setenv("SFS_UPLOAD_DIR", str(tmp_path / "up"))
    w(d, "Product Sheets/ZZ-6,1_Product Sheet_EN_V3.01.txt",
      "ZZ-6,1–35 length 35 mm material no. 2654925\nZZ-6,1–50 length 50 mm material no. 2654926\n"
      "ZZ-6,1–60 length 60 mm material no. 2654928\nApproval ETA-23/0859\n" + FILLER)
    w(d, "Other/Price list.txt", "ZZ-6,1–35 length 35 mm material no. 2999999\n" + FILLER[::-1] + " other")
    w(d, "Product Sheets/QQ-4,8_Product Sheet_EN_V3.01.txt", "QQ-4,8–50 material no. 2111111\n" + FILLER + " qq")
    out = tmp_path / "index"
    build(d, out, workers=1)
    monkeypatch.setenv("SFS_INDEX_DIR", str(out))
    return out


def test_conflict_is_found_verified_and_cached(corpus):
    llm = FakeLLM('{"conflict": true, "explanation": "values differ"}')
    data = conflicts.build_conflicts(corpus, llm)
    assert (corpus / "insights.json").exists()
    c = [f for f in data["sections"]["conflicts"] if f["attribute"] == "material number"]
    assert len(c) == 1 and c[0]["status"] == "confirmed"
    assert {loc["value"] for loc in c[0]["locations"]} == {"2654925", "2999999"}
    assert data["summary"]["conflicts"] >= 1 and llm.calls >= 1
    calls = llm.calls
    conflicts.build_conflicts(corpus, llm)
    assert llm.calls == calls


def test_conflict_rejected_by_llm(corpus):
    data = conflicts.build_conflicts(corpus, FakeLLM('{"conflict": false, "explanation": "different variants"}'))
    assert not [f for f in data["sections"]["conflicts"] if f["attribute"] == "material number"]
    assert data["summary"]["checked_no_conflict"] >= 1


def test_without_llm_candidates_stay_unverified(corpus):
    data = conflicts.build_conflicts(corpus, None)
    c = [f for f in data["sections"]["conflicts"] if f["attribute"] == "material number"]
    assert c and c[0]["status"] == "candidate"


def test_evidence_reads_the_built_conflicts(corpus):
    conflicts.build_conflicts(corpus, FakeLLM('{"conflict": true, "explanation": "x"}'))
    found = evidence.load_conflicts()
    assert found and found[0]["attribute"] == "material number"
    ids = [loc["chunk_id"] for loc in found[0]["locations"]]
    reasons = evidence.find_conflicts([{"id": ids[0], "text": "", "table": False}])
    assert any("Documents disagree on material number" in r for r in reasons)
    assert json.loads((corpus / "insights.json").read_text(encoding="utf-8"))["sections"]["conflicts"]
