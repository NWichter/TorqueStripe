import json

import pytest
from fastapi.testclient import TestClient

from app import cases, drafts, engineer, main, projects, qlog

TOKEN = {"X-Admin-Token": "secret"}
URL = "/api/admin/demo-reset"


@pytest.fixture
def c(monkeypatch, tmp_path):
    monkeypatch.setenv("SFS_INDEX_DIR", str(tmp_path))
    monkeypatch.setenv("ADMIN_TOKEN", "secret")
    return TestClient(main.app)


def _dirty():
    projects.all_projects()
    p = projects.get("buero-chur")
    p["team_notes"].append(
        {"id": "x1", "text": "test", "author": "Admin", "created": "2026-12-04"}
    )
    projects._write(p)
    b = projects.get("logistik-pratteln")
    b["team_notes"] = []
    projects._write(b)
    qlog._append(
        "qlog.jsonl",
        {
            "id": "q1",
            "ts": 1,
            "question": "q",
            "status": "answer",
            "project_id": "buero-chur",
        },
    )
    qlog._append(
        "qlog.jsonl",
        {"id": "q2", "ts": 2, "question": "q", "status": "answer", "project_id": None},
    )
    qlog._append(
        "feedback.jsonl",
        {"log_id": "q1", "ts": 3, "rating": "up", "comment": "", "correct_answer": ""},
    )
    qlog._append(
        cases.FILE, {"id": "q1", "ts": 4, "status": "reported", "question": "q"}
    )
    qlog._append(
        cases.FILE, {"id": "q2", "ts": 5, "status": "confirmed", "question": "q"}
    )
    qlog._append(drafts.FILE, {"id": "q1", "ts": 6, "status": "draft"})
    qlog._append(engineer.FILE, {"id": "m1", "ts": 7, "status": "prepared"})
    qlog._append(
        engineer.FILE, {"id": "r1", "ts": 8, "status": "simulated_reply", "ref": "m1"}
    )
    qlog._append(engineer.FILE, {"id": "m2", "ts": 9, "status": "sent"})


def test_needs_token(c):
    assert c.post(URL).status_code == 401
    assert c.post(URL, headers={"X-Admin-Token": "bad"}).status_code == 401


def test_dry_run_changes_nothing(c, tmp_path):
    _dirty()
    r = c.post(URL, headers=TOKEN)
    assert r.status_code == 200
    d = r.json()
    assert d["dry_run"] is True
    assert d["counts"] == {
        "projects": 2,
        "notes": 1,
        "cases": 1,
        "drafts": 1,
        "engineer_records": 2,
    }
    assert len(projects.get("buero-chur")["team_notes"]) == 1
    assert len(qlog._read(drafts.FILE)) == 1
    assert not (tmp_path / "backups").exists()
    assert not any(a["kind"] == "demo_reset" for a in qlog._read("audit.jsonl"))


def test_apply_resets_and_backs_up(c, tmp_path):
    _dirty()
    d = c.post(URL, headers=TOKEN, json={"dry_run": False}).json()
    assert d["dry_run"] is False
    assert projects.get("buero-chur") == next(
        s for s in projects.SEEDS if s["id"] == "buero-chur"
    )
    beat = projects.get("logistik-pratteln")
    assert beat["team_notes"][0]["author"] == "Beat"
    assert [r["id"] for r in qlog._read(cases.FILE)] == ["q2"]
    assert qlog._read(drafts.FILE) == []
    assert [r["id"] for r in qlog._read(engineer.FILE)] == ["m2"]
    audit = [a for a in qlog._read("audit.jsonl") if a["kind"] == "demo_reset"]
    assert len(audit) == 1 and audit[0]["text"].startswith("demo reset by admin")
    files = list((tmp_path / "backups").glob("demo-reset-*.json"))
    assert len(files) == 1
    b = json.loads(files[0].read_text(encoding="utf-8"))
    assert [x["id"] for x in b["draft_rows"]] == ["q1"]
    assert any(n["id"] == "x1" for n in b["projects"]["buero-chur"]["team_notes"])
    again = c.post(URL, headers=TOKEN).json()
    assert all(v == 0 for v in again["counts"].values())


def test_question_log_and_feedback_untouched(c, tmp_path):
    _dirty()
    before = {n: (tmp_path / n).read_bytes() for n in ("qlog.jsonl", "feedback.jsonl")}
    c.post(URL, headers=TOKEN, json={"dry_run": False})
    for n, data in before.items():
        assert (tmp_path / n).read_bytes() == data
