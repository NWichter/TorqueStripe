"""Team memory levers MEMORY_XLANG, MEMORY_MATCH, MEMORY_CONSISTENT . Codes and texts are made up."""

import json

import pytest

from app import answer as A
from app import cases, levers, norm, projects
from app.retrieval import load_retriever

from .test_chat import ANSWER, SeqLLM
from .test_projects import LENA, NOANS, client  # noqa: F401

NAMES = ("MEMORY_XLANG", "MEMORY_MATCH", "MEMORY_CONSISTENT")
NOTE_DE = "Randzonen: Bewehrungstreffer im Attikastreifen, Bohrpunkt um 30 mm entlang der Naht verschoben."
NOTE_CODE = "Ridge bays needed BS-4,8x90 because BS-4,8x80 was too short at 250 mm."
NOTE_WIND = "Bitumen membrane edge strip needs 14 fasteners per metre in wind zones."


@pytest.fixture(autouse=True)
def _off_without_translator(monkeypatch):
    monkeypatch.setattr(norm, "_hooks", {**norm._hooks, "normalize": None})
    for n in NAMES:
        monkeypatch.setenv(f"APERTUS_{n}", "0")


@pytest.fixture
def lever(monkeypatch):
    def on(*names):
        for n in names:
            monkeypatch.setenv(f"APERTUS_{n}", "1")

    return on


def _add(c, text, pid="schule-bern"):
    return c.post(
        f"/api/projects/{pid}/notes", json={"text": text}, headers=LENA
    ).json()


def _chat(c, message, pid="schule-bern"):
    return c.post("/api/chat", json={"message": message, "project_id": pid}).json()


def test_levers_are_on_by_default(monkeypatch):
    for n in NAMES:
        monkeypatch.delenv(f"APERTUS_{n}", raising=False)
        assert levers.on(n)


# ---- MEMORY_XLANG ----------------------------------------------------------------------------


def test_xlang_reuses_pipeline_translation_without_extra_call(
    client, monkeypatch, lever
):
    c = client(SeqLLM([NOANS]))
    n = _add(
        c,
        "The strip needed the anchor point shifted by 30 mm after the rebar hit along the seam.",
    )
    calls = []
    monkeypatch.setattr(
        norm, "_hooks", {**norm._hooks, "normalize": lambda t: calls.append(t)}
    )
    q = "Wie weit darf der Befestigungspunkt nach dem Treffer verschoben werden?"
    en = "How far may the anchor point be shifted after the rebar hit along the seam by mm?"
    proj = projects.get("schule-bern")
    assert not cases.secondary(q, proj)
    lever("MEMORY_XLANG")
    calls.clear()
    found = cases.secondary(q, proj, question_en=en)
    assert [f["id"] for f in found] == [n["id"]] and calls == []


def test_xlang_stems_meet_german_compounds(client, lever):
    c = client(SeqLLM([NOANS]))
    n = _add(c, NOTE_DE)
    proj = projects.get("schule-bern")
    q = "Wie reagieren wir bei Bewehrungstreffern des Attikastreifens, Bohrpunkte verschieben?"
    assert not cases.secondary(q, proj, question_en="")
    lever("MEMORY_XLANG")
    assert [f["id"] for f in cases.secondary(q, proj, question_en="")] == [n["id"]]


def test_xlang_pipeline_result_carries_translation_without_project_context(
    index, monkeypatch, lever
):
    class Tr:
        llm = None

        def to_english(self, q):
            return (
                "Which length has WX-6,1? [project context, use only for missing parameters: x]",
                0,
                0,
            )

    out, _, _ = index
    monkeypatch.setenv("SFS_INDEX_DIR", str(out))
    r = load_retriever()
    q = "Welche Länge hat WX-6,1 mit 2656413 [project context: x]"
    assert "question_en" not in A.ask(q, r, SeqLLM([ANSWER]), Tr())
    lever("MEMORY_XLANG")
    assert (
        A.ask(q, r, SeqLLM([ANSWER]), Tr())["question_en"] == "Which length has WX-6,1?"
    )


# ---- MEMORY_MATCH ----------------------------------------------------------------------------


def test_match_drops_note_that_shares_code_but_answers_another_question(client, lever):
    c = client(SeqLLM([NOANS]))
    _add(c, NOTE_CODE)
    q = "Which sheet thickness and setting depth applies to BS-4,8 on steel profile sheets?"
    assert _chat(c, q)["secondary_sources"]
    lever("MEMORY_MATCH")
    assert _chat(c, q)["secondary_sources"] == []


def test_match_keeps_note_with_same_code_and_topic(client, lever):
    lever("MEMORY_MATCH")
    c = client(SeqLLM([NOANS]))
    _add(c, NOTE_CODE)
    r = _chat(c, "Is BS-4,8x80 long enough for the ridge bays?")
    assert (
        r["status"] == "answer" and r["secondary_only"] and "BS-4,8x90" in r["answer"]
    )


def test_match_without_code_needs_content_overlap_beyond_generic_words(client, lever):
    c = client(SeqLLM([NOANS]))
    _add(c, NOTE_WIND)
    q = "How many fasteners per metre for the roof layer in this project?"
    assert _chat(c, q)["secondary_sources"]
    lever("MEMORY_MATCH")
    assert _chat(c, q)["secondary_sources"] == []
    r = _chat(
        c,
        "How many fasteners per metre for the bitumen membrane edge strip in wind zones?",
    )
    assert r["secondary_sources"] and r["secondary_only"]


def test_match_rejects_note_about_other_code(client, lever):
    c = client(SeqLLM([NOANS]))
    _add(c, "TIA-T25-6,3 needs a worn bit replaced before driving in concrete.")
    lever("MEMORY_MATCH")
    assert (
        _chat(c, "Which pre-drill depth for RP50-150n in concrete?")[
            "secondary_sources"
        ]
        == []
    )


# ---- MEMORY_CONSISTENT -----------------------------------------------------------------------


def test_consistent_answer_reflects_the_shown_card(client, lever):
    c = client(SeqLLM([NOANS]))
    _add(c, NOTE_WIND)
    q = "Which bitumen membrane thickness is allowed in wind zones?"
    before = _chat(c, q)
    assert before["secondary_sources"] and "14 fasteners" not in before["answer"]
    lever("MEMORY_CONSISTENT")
    r = _chat(c, q)
    assert r["status"] == "no_answer" and not r.get("secondary_only")
    assert r["answer"].startswith(
        "Not in the SFS documents. Related entry from your team (secondary source"
    )
    assert "14 fasteners" in r["answer"] and "Team note by" in r["answer"]
    assert r["sources"] == [] and not r["secondary_sources"][0]["used_as_answer"]


def test_consistent_without_card_keeps_the_plain_refusal(client, lever):
    lever("MEMORY_CONSISTENT")
    c = client(SeqLLM([NOANS]))
    r = _chat(c, "Which coating does the unrelated gizmo have?")
    assert r["secondary_sources"] == [] and "team" not in r["answer"].lower()


def test_consistent_drops_cards_next_to_a_refusal_for_other_reasons(client, lever):
    reply = json.dumps(
        {
            "status": "no_answer",
            "reason": "out_of_scope",
            "answer": "Out of scope.",
            "cited": [],
        }
    )
    q = "Which bitumen membrane edge strip fasteners per metre in wind zones?"
    c = client(SeqLLM([reply]))
    _add(c, NOTE_WIND)
    r = _chat(c, q)
    if r["status"] != "no_answer" or r["reason"] in cases.NOTE_ONLY_REASONS:
        pytest.skip("pipeline did not refuse for another reason")
    assert r["secondary_sources"]
    lever("MEMORY_CONSISTENT")
    assert _chat(client(SeqLLM([reply])), q)["secondary_sources"] == []


# ---- rules that must hold with every lever on ------------------------------------------------


def test_reported_feedback_never_reaches_card_or_answer_with_all_levers(client, lever):
    lever(*NAMES)
    c = client(SeqLLM([ANSWER, NOANS]))
    r = _chat(c, "Which length has WX-6,1 with 2656413?")
    c.post(
        "/api/feedback",
        json={
            "log_id": r["log_id"],
            "rating": "down",
            "correct_answer": "Article 1328444 for WX-6,1 with 2656413",
        },
    )
    again = _chat(c, "Which length has WX-6,1 with 2656413?")
    assert "1328444" not in json.dumps(again)
    assert all(s["kind"] != "case" for s in again["secondary_sources"])
    assert cases.counts() == {"confirmed": 0, "reported": 1}


def test_documents_win_and_team_text_stays_secondary_with_all_levers(client, lever):
    lever(*NAMES)
    c = client(SeqLLM([ANSWER]))
    _add(
        c, "Widget WX-6,1 with 2656413 was ordered at 400 mm for the edge zone length."
    )
    r = _chat(c, "Which length has WX-6,1 with 2656413?")
    assert r["status"] == "answer" and r["answer"].startswith("300 mm") and r["sources"]
    assert not r.get("secondary_only") and "400 mm" not in r["answer"]
    assert all(not s["used_as_answer"] for s in r["secondary_sources"])
