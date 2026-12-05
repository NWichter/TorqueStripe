import os
import json

import pytest
from fastapi.testclient import TestClient

from app import main

from .conftest import FakeLLM
from .test_chat import ANSWER, SeqLLM

TOKEN = {"X-Admin-Token": "secret"}
NOANS = json.dumps(
    {
        "status": "no_answer",
        "reason": "not_in_documents",
        "answer": "Not in the documents.",
        "cited": [],
    }
)
Q_DOC = "Which length has WX-6,1 with 2656413?"
Q_NOTE = "How dense were the edge zones fastened after the wind-load check?"


@pytest.fixture
def client(monkeypatch, index):
    out, _, _ = index
    monkeypatch.setenv("SFS_INDEX_DIR", str(out))
    monkeypatch.setenv("ADMIN_TOKEN", "secret")
    monkeypatch.setattr(main, "_state", {"retriever": None, "translator": None})

    def make(llm):
        monkeypatch.setattr(main, "get_llm", lambda: llm)
        return TestClient(main.app)

    return make


def test_projects_crud_needs_token(client):
    c = client(FakeLLM(ANSWER))
    items = c.get("/api/projects").json()["items"]
    assert len(items) == 6 and all(p["demo"] for p in items)
    p = c.get("/api/projects/schule-bern").json()
    assert (
        p["roof"]["insulation"] == {"type": "EPS", "thickness_mm": 160}
        and "EPS 160 mm" in p["context"]
    )
    body = {
        "name": "Test hall Zug",
        "location": "Zug ZG",
        "roof": {"insulation": {"type": "PIR", "thickness_mm": 100}},
    }
    assert c.post("/api/projects", json=body).status_code == 401
    r = c.post("/api/projects", json=body, headers=TOKEN)
    assert (
        r.status_code == 200
        and r.json()["id"] == "test-hall-zug"
        and not r.json()["demo"]
    )
    assert len(c.get("/api/projects").json()["items"]) == 7
    assert c.get("/api/projects/nope").status_code == 404


def test_notes_text_only_with_token(client):
    c = client(FakeLLM(ANSWER))
    assert (
        c.post("/api/projects/schule-bern/notes", json={"text": "x"}).status_code == 401
    )
    n = c.post(
        "/api/projects/schule-bern/notes",
        json={"text": "Check the edge strip first."},
        headers=TOKEN,
    ).json()
    assert n["author"] == "Admin"
    assert c.get("/api/projects/schule-bern/notes").json()["items"][0]["id"] == n["id"]
    assert c.delete(f"/api/projects/schule-bern/notes/{n['id']}").status_code == 401
    assert (
        c.delete(
            f"/api/projects/schule-bern/notes/{n['id']}", headers=TOKEN
        ).status_code
        == 200
    )
    assert [x["author"] for x in c.get("/api/projects/schule-bern/notes").json()["items"]] == ["Lena Brunner"]
    assert len(c.get("/api/projects/logistik-pratteln/notes").json()["items"]) == 1


def test_project_context_reaches_the_model_not_the_understood_line(client):
    llm = SeqLLM([ANSWER])
    c = client(llm)
    r = c.post(
        "/api/chat", json={"message": Q_DOC, "project_id": "logistik-pratteln"}
    ).json()
    assert any(
        "PIR 200 mm" in p and "Steel trapezoidal deck 0.75 mm" in p for p in llm.prompts
    )
    assert (
        r["project"]["id"] == "logistik-pratteln" and "TPO" in r["project"]["context"]
    )
    assert r["standalone_question"] is None
    llm2 = SeqLLM([ANSWER])
    r2 = (
        client(llm2)
        .post("/api/ask", json={"question": Q_DOC, "project_id": "schule-bern"})
        .json()
    )
    assert (
        any("EPS 160 mm" in p for p in llm2.prompts)
        and r2["project"]["name"] == "School roof Bern"
    )
    llm3 = SeqLLM([ANSWER])
    r3 = client(llm3).post("/api/chat", json={"message": Q_DOC}).json()
    assert "project" not in r3 and not any("project context" in p for p in llm3.prompts)


def _ask(c, **kw):
    return c.post("/api/chat", json={"message": Q_DOC, **kw}).json()


def test_feedback_becomes_reported_case_until_confirmed(client):
    c = client(SeqLLM([ANSWER]))
    r = _ask(c, project_id="logistik-pratteln")
    fb = c.post("/api/feedback", json={"log_id": r["log_id"], "rating": "up"}).json()
    assert fb["status"] == "reported"
    assert [x["status"] for x in c.get("/api/cases").json()["items"]] == ["reported"]
    again = _ask(c, project_id="logistik-pratteln")
    assert all(s["kind"] == "note" for s in again["secondary_sources"])
    assert c.post(f"/api/cases/{r['log_id']}/confirm").status_code == 401
    ok = c.post(f"/api/cases/{r['log_id']}/confirm", headers=TOKEN).json()
    assert (
        ok["status"] == "confirmed" and ok["project_name"] == "Logistics hall Pratteln"
    )
    assert c.get("/api/cases").json()["confirmed"] == 1
    k = c.get("/api/projects/logistik-pratteln/knowledge").json()
    assert len(k["confirmed"]) == 1 and k["history"][0]["question"] == Q_DOC


def test_plain_thumbs_down_cannot_be_confirmed_but_correction_can(client):
    c = client(SeqLLM([ANSWER]))
    r = _ask(c)
    c.post(
        "/api/feedback",
        json={"log_id": r["log_id"], "rating": "down", "comment": "wrong"},
    )
    assert c.post(f"/api/cases/{r['log_id']}/confirm", headers=TOKEN).status_code == 422
    k = c.post(
        "/api/feedback",
        json={"log_id": r["log_id"], "rating": "down", "correct_answer": "250 mm"},
    ).json()
    assert k["status"] == "reported"
    assert (
        c.post(f"/api/cases/{r['log_id']}/confirm", headers=TOKEN).json()["answer"]
        == "250 mm"
    )


def test_rule1_2_documents_first_secondary_only_adds_context(client, monkeypatch):
    monkeypatch.setenv("APERTUS_MEMORY_MATCH", "0")
    c = client(SeqLLM([ANSWER]))
    r = c.post(
        "/api/chat",
        json={"message": Q_DOC + " " + Q_NOTE, "project_id": "logistik-pratteln"},
    ).json()
    assert r["status"] == "answer" and r["sources"] and not r.get("secondary_only")
    assert r["answer"].startswith("300 mm")
    sec = r["secondary_sources"]
    assert sec and sec[0]["label"].startswith("Team note by Beat (Logistics hall Pratteln") and sec[0]["label"].endswith("03.12.2026)")
    assert not sec[0]["used_as_answer"]
    assert all(s["kind"] in ("note", "case") for s in sec) and all(
        s.get("chunk_id") for s in r["sources"]
    )


def test_note_without_the_asked_code_is_not_shown_by_default(client):
    c = client(SeqLLM([ANSWER]))
    r = c.post("/api/chat", json={"message": Q_DOC + " " + Q_NOTE, "project_id": "logistik-pratteln"}).json()
    assert r["status"] == "answer" and r["secondary_sources"] == []


def test_rule3_note_only_is_marked_limited_and_outside_document_sources(client):
    c = client(SeqLLM([NOANS]))
    r = c.post(
        "/api/chat", json={"message": Q_NOTE, "project_id": "logistik-pratteln"}
    ).json()
    assert r["status"] == "answer" and r["secondary_only"] and r["sources"] == []
    assert r["answer"].startswith("From a team note, not in the SFS documents")
    assert "higher density" in r["answer"]
    assert (
        r["evidence"]["level"] == "limited"
        and "team note" in r["evidence"]["reasons"][0].lower()
    )
    assert r["secondary_sources"][0]["used_as_answer"]
    r2 = c.post("/api/chat", json={"message": Q_NOTE}).json()
    assert r2["status"] == "no_answer" and not r2.get("secondary_only")


def test_rule4_note_numbers_never_reach_document_checks(client, monkeypatch):
    from app import answer as answer_mod

    seen = []
    real = answer_mod.ask
    monkeypatch.setattr(
        answer_mod, "ask", lambda q, *a, **k: (seen.append(q), real(q, *a, **k))[1]
    )
    c = client(SeqLLM([NOANS]))
    c.post(
        "/api/projects/schule-bern/notes",
        json={"text": "Bitumen membrane edge strip needs 14 fasteners per metre."},
        headers=TOKEN,
    )
    r = c.post(
        "/api/chat",
        json={
            "message": "How many fasteners per metre for the bitumen membrane edge strip?",
            "project_id": "schule-bern",
        },
    ).json()
    assert "14 fasteners" in r["answer"] and r["answer"].startswith("From a team note")
    assert r["evidence"]["level"] == "limited" and r["sources"] == []
    assert seen and all("14 fasteners" not in q for q in seen)


def test_rule5_only_confirmed_cases_and_same_secondary_rule(client):
    c = client(SeqLLM([ANSWER, NOANS, NOANS]))
    r = c.post("/api/chat", json={"message": Q_DOC, "project_id": "schule-bern"}).json()
    q2 = "Which length has WX-6,1 with material number 2656413?"
    c.post(
        "/api/feedback",
        json={
            "log_id": r["log_id"],
            "rating": "down",
            "correct_answer": "The 300 mm length is 2656413 as confirmed in the project.",
        },
    )
    reported = c.post(
        "/api/chat", json={"message": q2, "project_id": "schule-bern"}
    ).json()
    assert (
        all(s["kind"] != "case" for s in reported["secondary_sources"])
        and reported["status"] == "no_answer"
    )
    c.post(f"/api/cases/{r['log_id']}/confirm", headers=TOKEN)
    r3 = c.post("/api/chat", json={"message": q2, "project_id": "schule-bern"}).json()
    case = [s for s in r3["secondary_sources"] if s["kind"] == "case"]
    assert case and case[0]["label"].startswith(
        "Similar confirmed case (School roof Bern"
    )
    assert (
        r3["secondary_only"]
        and r3["evidence"]["level"] == "limited"
        and r3["sources"] == []
    )
    assert r3["answer"].startswith("From a team note")


def test_note_from_other_project_needs_same_buildup(client):
    c = client(SeqLLM([ANSWER]))
    msg = "Was the compression under the plate checked on site with a longer fastener?"
    r = c.post(
        "/api/chat", json={"message": msg, "project_id": "kuehllager-basel"}
    ).json()
    assert r["secondary_sources"] == []
    r = c.post("/api/chat", json={"message": msg, "project_id": "buero-chur"}).json()
    assert r["secondary_sources"][0]["label"].startswith(
        "Note from project Retail centre Lugano"
    )


LENA = {"X-Demo-User": "lena-brunner"}


def test_guest_reads_and_rates_but_cannot_write(client):
    c = client(SeqLLM([ANSWER]))
    assert [u["id"] for u in c.get("/api/users").json()["items"]][0] == "lena-brunner"
    assert c.post("/api/projects/schule-bern/notes", json={"text": "x"}, headers={"X-Demo-User": "nobody"}).status_code == 401
    r = _ask(c, project_id="schule-bern")
    assert c.post("/api/feedback", json={"log_id": r["log_id"], "rating": "up"}).status_code == 200
    assert c.post(f"/api/cases/{r['log_id']}/confirm").status_code == 401


def test_demo_user_writes_are_traced(client):
    c = client(SeqLLM([ANSWER]))
    n = c.post("/api/projects/schule-bern/notes", json={"text": "Check the edge strip first."}, headers=LENA).json()
    assert n["author"] == "Lena Brunner" and n["created_at"]
    r = _ask(c, project_id="schule-bern")
    c.post("/api/feedback", json={"log_id": r["log_id"], "rating": "up"}, headers={"X-Demo-User": "sofia-rossi"})
    case = c.get("/api/cases").json()["items"][0]
    assert case["reported_by"] == "Sofia Rossi" and case["status"] == "reported"
    done = c.post(f"/api/cases/{r['log_id']}/confirm", headers={"X-Demo-User": "marco-keller"}).json()
    assert done["confirmed_by"] == "Marco Keller" and done["confirmed_at"]
    out = c.post(f"/api/cases/{r['log_id']}/unconfirm", headers=LENA).json()
    assert out["withdrawn_by"] == "Lena Brunner" and out["confirmed_by"] is None
    kinds = [a["kind"] for a in c.get("/api/audit").json()["items"]]
    assert {"note_added", "case_reported", "case_confirmed", "case_withdrawn"} <= set(kinds)
    assert c.get("/api/audit").json()["items"][0]["by"] == "Lena Brunner"


def _projdir(monkeypatch_dir):
    return monkeypatch_dir / "projects"


def test_beat_is_a_former_colleague_not_a_user(client):
    c = client(FakeLLM(ANSWER))
    assert "Beat" not in [u["name"] for u in c.get("/api/users").json()["items"]]
    notes = c.get("/api/projects/logistik-pratteln/notes").json()["items"]
    assert notes[0]["author"] == "Beat" and notes[0]["former"] is True
    assert c.post("/api/projects/schule-bern/notes", json={"text": "x"}, headers={"X-Demo-User": "beat"}).status_code == 401


def test_migration_assigns_old_authors_to_beat_once(client, index):
    from app import cases, projects, qlog

    c = client(FakeLLM(ANSWER))
    p = projects.get("schule-bern")
    p["team_notes"] = [{"id": "o1", "text": "Old note", "author": "team", "created": "2026-11-01"}, {"id": "o2", "text": "No author", "created": "2026-11-01"}]
    projects._write(p)
    qlog._append(cases.FILE, {"id": "oldcase", "ts": 1, "date": "2026-11-01", "question": "q", "answer": "a", "rating": "up", "status": "confirmed", "corrected": False, "issue": False, "project_id": None})
    assert projects.migrate() == 3
    assert [(n["author"], n["former"]) for n in projects.get("schule-bern")["team_notes"]] == [("Beat", True)] * 2
    old = c.get("/api/cases").json()["items"][0]
    assert old["reported_by"] == "Beat" and old["confirmed_by"] == "Beat"
    assert projects.migrate() == 0
    assert [a["kind"] for a in c.get("/api/audit").json()["items"]].count("migration") == 1


GERMAN_NOTE = "Die Randzonen wurden nach dem Windlastnachweis dichter befestigt."
ENGLISH_NOTE = "The ridge bays needed the longer fastener combination."


class _Translate:
    llm = None

    def __init__(self, table):
        self.table = table

    def to_english(self, q):
        return next((v for k, v in self.table.items() if q.startswith(k)), None), 0, 0


def _translator(monkeypatch):
    from app import norm

    table = {
        GERMAN_NOTE: "The edge zones were fastened more densely after the wind load check.",
        "Wie dicht wurden die Randzonen nach dem Windlastnachweis befestigt?": "How densely were the edge zones fastened after the wind load check?",
        "Welche Befestiger braucht das Firstfeld, Kombination länger?": "Which fasteners does the ridge bay need, longer combination?",
    }
    monkeypatch.setattr(norm, "_hooks", {**norm._hooks, "normalize": lambda t: table.get(t)})
    monkeypatch.setattr(main, "get_translator", lambda llm: _Translate(table))


def test_cross_language_note_matches_question_in_other_language(client, monkeypatch):
    _translator(monkeypatch)
    c = client(SeqLLM([NOANS]))
    n = c.post("/api/projects/schule-bern/notes", json={"text": GERMAN_NOTE}, headers=LENA).json()
    assert n["text_en"].startswith("The edge zones")
    r = c.post("/api/chat", json={"message": "How densely were the edge zones fastened after the wind load check?", "project_id": "schule-bern"}).json()
    assert any(s["id"] == n["id"] for s in r["secondary_sources"])
    c2 = client(SeqLLM([NOANS]))
    c2.post("/api/projects/schule-bern/notes", json={"text": "The edge zones were fastened more densely after the wind load check."}, headers=LENA)
    r2 = c2.post("/api/chat", json={"message": "Wie dicht wurden die Randzonen nach dem Windlastnachweis befestigt?", "project_id": "schule-bern"}).json()
    assert any("edge zones" in s["text"] for s in r2["secondary_sources"] if s["project"]["id"] == "schule-bern")


def test_topic_near_note_shows_as_card_but_does_not_answer(client):
    c = client(SeqLLM([NOANS]))
    c.post("/api/projects/schule-bern/notes", json={"text": "Bitumen membrane edge strip needs 14 fasteners per metre in wind zones."}, headers=LENA)
    r = c.post("/api/chat", json={"message": "Which bitumen membrane thickness is allowed in wind zones?", "project_id": "schule-bern"}).json()
    assert r["status"] == "no_answer" and not r.get("secondary_only")
    assert r["secondary_sources"] and not r["secondary_sources"][0]["used_as_answer"]
    assert "Related entry from your team" in r["answer"] and "14 fasteners" in r["answer"]


def test_note_with_matching_product_code_may_answer(client):
    c = client(SeqLLM([NOANS]))
    c.post("/api/projects/schule-bern/notes", json={"text": "BS-4,8x90 was needed in the ridge bays, BS-4,8x80 was too short."}, headers=LENA)
    r = c.post("/api/chat", json={"message": "Is BS-4,8x80 long enough for the ridge bays?", "project_id": "schule-bern"}).json()
    assert r["status"] == "answer" and r["secondary_only"] and "BS-4,8x90" in r["answer"]


def test_confirmed_case_from_document_answer_carries_its_sources_and_does_not_contradict(client):
    c = client(SeqLLM([ANSWER, NOANS, NOANS]))
    first = c.post("/api/chat", json={"message": Q_DOC, "project_id": "schule-bern"}).json()
    assert first["sources"]
    c.post("/api/feedback", json={"log_id": first["log_id"], "rating": "up"}, headers=LENA)
    c.post(f"/api/cases/{first['log_id']}/confirm", headers=LENA)
    r = c.post("/api/chat", json={"message": "Which length has WX-6,1 with material number 2656413?", "project_id": "schule-bern"}).json()
    assert r["status"] == "answer" and r["from_case"] and not r.get("secondary_only")
    assert r["sources"] and r["sources"][0]["chunk_id"] and "not in the SFS documents" not in r["answer"]
    assert r["evidence"]["level"] == "limited" and "[P1]" in r["answer"]
    weak = c.post("/api/chat", json={"message": "Which length does the material have for roofs?", "project_id": "schule-bern"}).json()
    assert not weak.get("from_case")
    assert not weak["secondary_sources"] or weak["status"] != "no_answer" or "related entry" in weak["answer"]


def test_wrong_feedback_never_leaks(client):
    c = client(SeqLLM([ANSWER, NOANS]))
    r = c.post("/api/chat", json={"message": Q_DOC, "project_id": "schule-bern"}).json()
    c.post("/api/feedback", json={"log_id": r["log_id"], "rating": "down", "correct_answer": "Article 1328444"})
    again = c.post("/api/chat", json={"message": Q_DOC, "project_id": "schule-bern"}).json()
    assert "1328444" not in json.dumps(again)


ENG = {"X-Demo-User": "tobias-frei"}
Q_ENG = "Can we use a non-standard build-up with 300 mm mineral wool instead of the documented system for our roof?"


def test_engineer_suggested_only_for_judgement_questions(client):
    c = client(SeqLLM([NOANS]))
    price = c.post("/api/chat", json={"message": "What is the price and delivery time of BS-6,1x120?"}).json()
    assert price["engineer"]["suggested"] is False and "engineer" not in price["answer"].lower()
    size = c.post("/api/chat", json={"message": "Is BS-6,1x150 available? Only 120, 140 and 160 are documented."}).json()
    assert size["engineer"]["suggested"] is False and "engineer" not in size["answer"].lower()
    hard = c.post("/api/chat", json={"message": Q_ENG, "project_id": "schule-bern"}).json()
    assert hard["engineer"] == {"suggested": True, "reason": "deviation"}
    assert "engineer's judgement" in hard["answer"]
    calc = c.post("/api/chat", json={"message": "Please calculate the fastener count for wind zone 3 on this roof."}).json()
    assert calc["engineer"]["suggested"] and calc["engineer"]["reason"] == "calculation"


def test_questions_are_tagged_and_filterable(client):
    c = client(SeqLLM([NOANS]))
    c.post("/api/chat", json={"message": Q_ENG})
    c.post("/api/chat", json={"message": "What is the price of BS-6,1x120?"})
    r = c.get("/api/questions", params={"needs_engineer": True}, headers=TOKEN).json()
    assert r["matching"] == 1 and r["items"][0]["engineer_reason"] == "deviation"
    assert r["stats"]["engineer"] == {"sent": 0, "prepared": 0}


class FakeSMTP:
    sent: list = []
    log: list = []
    code = 250

    def __init__(self, host, port, timeout=None):
        self.log.append(("connect", host, port))

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def ehlo(self):
        self.log.append(("ehlo",))

    def starttls(self, context=None):
        self.log.append(("starttls", context is not None))

    def login(self, user, password):
        self.log.append(("login", user))
        self.pw = password

    def mail(self, sender):
        self.log.append(("mail", sender))

    def rcpt(self, to):
        self.log.append(("rcpt", to))

    def data(self, raw):
        FakeSMTP.sent.append(raw.decode("utf-8", "replace"))
        return FakeSMTP.code, b"2.0.0 OK queued"


MAIL_ENV = {"SMTP_HOST": "smtp.example.test", "SMTP_PORT": "587", "SMTP_USER": "bot@example.test", "SMTP_PASSWORD": "s3cret-pw", "ENGINEER_MAIL_TO": "inbox@example.test", "MAIL_FROM_NAME": "TorqueStripe Demo"}


def _mail(monkeypatch):
    from app import engineer

    FakeSMTP.sent, FakeSMTP.log, FakeSMTP.code = [], [], 250
    for k, v in MAIL_ENV.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(engineer.smtplib, "SMTP", FakeSMTP)


def _send_body(chat, **kw):
    return {"question": Q_ENG, "chat": [{"question": Q_DOC, "answer": chat["answer"], "status": chat["status"]}], "log_id": chat["log_id"], "project_id": "logistik-pratteln", "engineer_id": "tobias-frei", "comment": "Needed by Friday", "reason": "deviation", **kw}


def test_send_goes_to_the_test_inbox_via_starttls_and_names_the_engineer(client, monkeypatch):
    _mail(monkeypatch)
    c = client(SeqLLM([ANSWER]))
    chat = c.post("/api/chat", json={"message": Q_DOC, "project_id": "logistik-pratteln"}).json()
    r = c.post("/api/engineer/send", json=_send_body(chat), headers=LENA).json()
    assert r["sent"] and r["smtp_code"] == 250 and r["engineer_name"] == "Tobias Frei"
    log = FakeSMTP.log
    assert ("starttls", True) in log and ("login", "bot@example.test") in log
    assert ("rcpt", "inbox@example.test") in log and ("mail", "bot@example.test") in log
    raw = FakeSMTP.sent[0]
    for part in ("To: inbox@example.test", "[For: Tobias Frei]", f"[TS-{r['id']}]", "TorqueStripe Demo", "text/html", "For: Tobias Frei (demo, delivered to test inbox)", "Lena Brunner asked", "PIR 200 mm", "deviation or combination beyond the documented systems", "Needed by Friday", "https://torquestripe.apertool.ch/api/source/"):
        assert part in raw, part
    assert "Please ask an engineer" not in raw and "tobias-frei@" not in raw
    assert c.post("/api/engineer/send", json=_send_body(chat, engineer_id="nadia-berger")).status_code == 200
    assert ("rcpt", "inbox@example.test") in FakeSMTP.log and "[For: Nadia Berger]" in FakeSMTP.sent[1]
    assert "Guest asked" in FakeSMTP.sent[1]
    audit = c.get("/api/audit").json()["items"]
    assert [a["kind"] for a in audit][:2] == ["engineer_sent", "engineer_sent"]
    assert "s3cret-pw" not in json.dumps(audit) and "s3cret-pw" not in open(os.path.join(os.environ["SFS_INDEX_DIR"], "engineer.jsonl"), encoding="utf-8").read()
    st = c.get("/api/questions", headers=TOKEN).json()["stats"]["engineer"]
    assert st == {"sent": 2, "prepared": 0}


def test_send_without_smtp_is_503_and_failures_are_502(client, monkeypatch):
    from app import engineer

    c = client(SeqLLM([ANSWER]))
    for k in MAIL_ENV:
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("ENGINEER_MAIL_MODE", "send")
    chat = c.post("/api/chat", json={"message": Q_DOC}).json()
    r = c.post("/api/engineer/send", json=_send_body(chat))
    assert r.status_code == 503 and "E-mail not configured" in r.json()["detail"]
    _mail(monkeypatch)
    monkeypatch.setenv("ENGINEER_MAIL_MODE", "send")
    assert c.post("/api/engineer/send", json=_send_body(chat, engineer_id="lena-brunner")).status_code == 422
    FakeSMTP.code = 554
    bad = c.post("/api/engineer/send", json=_send_body(chat))
    assert bad.status_code == 502 and "s3cret-pw" not in bad.text

    def boom(*a, **k):
        raise OSError("down")

    monkeypatch.setattr(engineer.smtplib, "SMTP", boom)
    assert c.post("/api/engineer/send", json=_send_body(chat)).status_code == 502
    assert c.get("/api/questions", headers=TOKEN).json()["stats"]["engineer"] == {"sent": 0, "prepared": 0}


def test_preview_records_nothing_and_simulated_reply_becomes_a_project_note(client, monkeypatch):
    _mail(monkeypatch)
    c = client(SeqLLM([ANSWER]))
    chat = c.post("/api/chat", json={"message": Q_DOC, "project_id": "logistik-pratteln"}).json()
    p = c.post("/api/engineer/message", json=_send_body(chat)).json()
    assert p["subject"].startswith("[TS-preview] [For: Tobias Frei]") and p["teams"]["links"] is not None
    assert FakeSMTP.sent == [] and "engineer_sent" not in [a["kind"] for a in c.get("/api/audit").json()["items"]]
    sent = c.post("/api/engineer/send", json=_send_body(chat), headers=LENA).json()
    assert c.post(f"/api/engineer/{sent['id']}/simulate-reply").status_code == 401
    r = c.post(f"/api/engineer/{sent['id']}/simulate-reply", headers=LENA).json()
    assert r["simulated"] and r["engineer_name"] == "Tobias Frei"
    note = [n for n in c.get("/api/projects/logistik-pratteln/notes").json()["items"] if n.get("simulated")][0]
    assert note["author"] == "Tobias Frei" and note["asked_by"] == "Lena Brunner" and "Please send me its data sheet" in note["text"]
    assert c.post(f"/api/engineer/{sent['id']}/simulate-reply", headers=LENA).status_code == 409
    assert c.post("/api/engineer/nope/simulate-reply", headers=LENA).status_code == 404
    assert "engineer_reply_simulated" in [a["kind"] for a in c.get("/api/audit").json()["items"]]
    free = c.post("/api/chat", json={"message": Q_DOC}).json()
    s2 = c.post("/api/engineer/send", json=_send_body(free, project_id=None), headers=LENA).json()
    assert c.post(f"/api/engineer/{s2['id']}/simulate-reply", headers=LENA).status_code == 422


def test_meeting_examples_are_routed_to_an_engineer(client):
    c = client(SeqLLM([NOANS]))
    a = c.post("/api/chat", json={"message": "Which exact screw length and sleeve length in millimeters are required for 250 mm total insulation build-up on C24/25 concrete with a minimum embedment depth of 30 mm?"}).json()
    b = c.post("/api/chat", json={"message": "Our supplier cannot deliver the specified sleeves in time. Can we replace them with another option while keeping the same fasteners and build-up?"}).json()
    assert a["engineer"]["suggested"] and b["engineer"]["suggested"] and b["engineer"]["reason"] == "deviation"


def test_feedback_draft_is_never_used_until_confirmed(client):
    c = client(SeqLLM([ANSWER, NOANS, NOANS, NOANS]))
    first = c.post("/api/chat", json={"message": Q_DOC, "project_id": "schule-bern"}).json()
    fb = c.post("/api/feedback", json={"log_id": first["log_id"], "rating": "down", "correct_answer": "Use the 260 mm sleeve for this slab."}, headers={"X-Demo-User": "sofia-rossi"}).json()
    assert fb["draft_id"] == first["log_id"]
    assert c.post("/api/feedback", json={"log_id": first["log_id"], "rating": "up"}).json()["draft_id"] is None
    drafts = c.get("/api/projects/schule-bern/knowledge").json()["drafts"]
    assert len(drafts) == 1 and drafts[0]["author"] == "Sofia Rossi" and drafts[0]["status"] == "draft"
    assert all("260 mm sleeve" not in n["text"] for n in c.get("/api/projects/schule-bern/notes").json()["items"])
    again = c.post("/api/chat", json={"message": Q_DOC, "project_id": "schule-bern"}).json()
    assert "260 mm sleeve" not in json.dumps(again)
    assert c.post(f"/api/drafts/{first['log_id']}/confirm").status_code == 401
    done = c.post(f"/api/drafts/{first['log_id']}/confirm", headers=LENA).json()
    assert done["status"] == "confirmed" and done["confirmed_by"] == "Lena Brunner"
    note = [n for n in c.get("/api/projects/schule-bern/notes").json()["items"] if n.get("from_feedback")][0]
    assert note["confirmed_by"] == "Lena Brunner" and note["author"] == "Sofia Rossi"
    assert c.post(f"/api/drafts/{first['log_id']}/discard", headers=LENA).status_code == 409
    later = c.post("/api/chat", json={"message": Q_DOC, "project_id": "schule-bern"}).json()
    assert any("260 mm sleeve" in s["text"] for s in later["secondary_sources"])
    assert "draft_confirmed" in [a["kind"] for a in c.get("/api/audit").json()["items"]]


def test_discarded_draft_and_feedback_without_project_makes_no_draft(client):
    c = client(SeqLLM([ANSWER]))
    r = c.post("/api/chat", json={"message": Q_DOC, "project_id": "schule-bern"}).json()
    c.post("/api/feedback", json={"log_id": r["log_id"], "rating": "down", "comment": "Wrong sleeve"})
    assert c.post(f"/api/drafts/{r['log_id']}/discard", headers=LENA).json()["status"] == "discarded"
    assert c.get("/api/projects/schule-bern/knowledge").json()["drafts"] == []
    assert c.post("/api/feedback", json={"log_id": r["log_id"], "rating": "down", "comment": "again"}).json()["draft_id"] is None
    free = c.post("/api/chat", json={"message": Q_DOC}).json()
    fb = c.post("/api/feedback", json={"log_id": free["log_id"], "rating": "down", "comment": "No project here"}).json()
    assert fb["ok"] and fb["draft_id"] is None
    assert c.get("/api/drafts").json()["items"] == []
    assert c.get("/api/questions", headers=TOKEN).json()["items"][0]["comment"] == "No project here"



def test_suitability_questions_answered_by_documents_never_suggest_an_engineer(client):
    from app import engineer

    conflicting = {"evidence": {"level": "conflicting"}}
    for q in ("Is the BS-6,1 suitable for aerated concrete?", "Which fastener is approved for aerated concrete?", "Ist die BS-6,1 für Porenbeton geeignet?"):
        assert engineer.reason_for(q) is None and engineer.reason_for(q, conflicting) is None, q
    assert engineer.reason_for("Please interpret the older and the newer sheet for BS-6,1.", conflicting) == "conflict"
    c = client(SeqLLM([NOANS]))
    r = c.post("/api/chat", json={"message": "Is the BS-6,1 suitable for aerated concrete?"}).json()
    assert r["engineer"]["suggested"] is False and "engineer" not in r["answer"].lower()


def test_mode_defaults_to_preview_without_smtp_and_send_with_it(client, monkeypatch):
    c = client(SeqLLM([ANSWER]))
    for k in (*MAIL_ENV, "ENGINEER_MAIL_MODE"):
        monkeypatch.delenv(k, raising=False)
    assert c.get("/api/engineer/mode").json() == {"mode": "preview"}
    _mail(monkeypatch)
    assert c.get("/api/engineer/mode").json() == {"mode": "send"}
    monkeypatch.setenv("ENGINEER_MAIL_MODE", "preview")
    assert c.get("/api/engineer/mode").json() == {"mode": "preview"}


def test_preview_mode_shows_the_message_records_prepared_and_never_touches_smtp(client, monkeypatch):
    _mail(monkeypatch)
    monkeypatch.setenv("ENGINEER_MAIL_MODE", "preview")
    c = client(SeqLLM([ANSWER]))
    chat = c.post("/api/chat", json={"message": Q_DOC, "project_id": "logistik-pratteln"}).json()
    r = c.post("/api/engineer/send", json=_send_body(chat), headers=LENA).json()
    assert r["sent"] is False and r["mode"] == "preview" and r["engineer_name"] == "Tobias Frei"
    assert r["to"].startswith("Tobias Frei <") and f"[TS-{r['id']}]" in r["subject"]
    for part in ("For: Tobias Frei (demo, not sent)", "Lena Brunner asked", "PIR 200 mm", "Needed by Friday", "https://torquestripe.apertool.ch/api/source/"):
        assert part in r["email"], part
    assert FakeSMTP.log == [] and FakeSMTP.sent == []
    kinds = [a["kind"] for a in c.get("/api/audit").json()["items"]]
    assert "engineer_prepared" in kinds and "engineer_sent" not in kinds
    assert c.get("/api/questions", headers=TOKEN).json()["stats"]["engineer"] == {"sent": 0, "prepared": 1}
    assert "s3cret-pw" not in json.dumps(r)
    sim = c.post(f"/api/engineer/{r['id']}/simulate-reply", headers=LENA).json()
    assert sim["simulated"]
    note = [n for n in c.get("/api/projects/logistik-pratteln/notes").json()["items"] if n.get("simulated")][0]
    assert note["author"] == "Tobias Frei" and note["asked_at"]
    assert c.post(f"/api/engineer/{r['id']}/simulate-reply", headers=LENA).status_code == 409


def test_project_context_does_not_hide_the_product_clarify():
    from app import answer as A

    q = "Passt die Tülle auf unsere Schraube? [project context, use only for missing build-up parameters: Concrete 200 mm, EPS 160 mm]"
    assert A.PROJECT_CTX.sub("", q).strip() == "Passt die Tülle auf unsere Schraube?"
