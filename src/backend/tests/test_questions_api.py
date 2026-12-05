from fastapi.testclient import TestClient

from app import qlog
from app.main import app


def test_question_log_feedback_and_export(tmp_path, monkeypatch):
    monkeypatch.setenv("SFS_INDEX_DIR", str(tmp_path))
    monkeypatch.setenv("ADMIN_TOKEN", "t0k")
    client = TestClient(app)
    lid = qlog.record("What is the price of ZZ-6,1?", {"status": "no_answer", "reason": "webshop_or_sap", "language": "en", "answer": "x", "sources": [], "latency_ms": 900})
    qlog.record("Question two", {"status": "answer", "language": "de", "answer": "y", "latency_ms": 100, "timings_ms": {"total": 300}, "sources": [{"chunk_id": "a-0", "title": "T", "locator": "p. 1"}]}, "photo")
    assert client.post("/api/feedback", json={"log_id": "nope", "rating": "up"}).status_code == 404
    assert client.post("/api/feedback", json={"log_id": lid, "rating": "down", "comment": "c"}).json()["ok"]
    assert client.get("/api/questions").status_code == 401
    assert client.get("/api/insights").status_code == 404
    adm = {"X-Admin-Token": "t0k"}
    q = client.get("/api/questions?rating=down&source=all", headers=adm).json()
    assert q["matching"] == 1 and q["stats"]["feedback"]["down"] == 1
    assert client.get("/api/questions?status=answer&source=all", headers=adm).json()["items"][0]["input"] == "photo"
    assert client.get("/api/questions/export.csv").status_code == 401
    csv_text = client.get("/api/questions/export.csv", headers=adm).text
    assert "price of ZZ-6,1" in csv_text and "webshop_or_sap" in csv_text
    assert "127.0.0.1" not in (tmp_path / "qlog.jsonl").read_text(encoding="utf-8")
