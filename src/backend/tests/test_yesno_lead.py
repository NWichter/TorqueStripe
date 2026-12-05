"""Lever YESNO_LEAD: the verdict of a yes/no question. Codes and texts are made up."""

import json

import pytest

from app import answer as A
from app import levers, yesno

from .conftest import FakeLLM
from .test_guards import Seq, reply, retriever_with_table
from .test_quality import chunk, make_retriever, range_chunk

DENS_Q = "Muss ich bei einer 12,7 mm DensDeck-Deckplatte mit dem isoweld Vollmetallsystem vorbohren?"
CELL_NO = json.dumps({"cell": "No", "verdict": "no", "conditions_unstated": []})


@pytest.fixture
def lead(monkeypatch):
    monkeypatch.setenv("APERTUS_YESNO_LEAD", "1")
    monkeypatch.setenv("APERTUS_YESNO_MODEL", "1")


@pytest.mark.parametrize(
    "q",
    [
        "Ist die BS-6,1 für Beton geeignet?",
        "Muss ich vorbohren?",
        "Gibt es die ZZ-1,0 auch in 500 mm Länge?",
        "Kann ich TPA50 und FI-R-20 kombinieren?",
        "Is the ZZ-1,0 suitable for timber?",
        "Does the sleeve need pre-drilling?",
        "Est-ce que la vis convient pour le bois ?",
        "Peut-on combiner ces deux pièces ?",
        "È adatta al calcestruzzo la ZZ-1,0?",
        "Si può usare la vite nel legno?",
        "Und kann man das so setzen?",
    ],
)
def test_yes_no_questions_are_detected(q):
    assert yesno.is_yes_no(q)


@pytest.mark.parametrize(
    "q",
    [
        "Welche Länge hat die ZZ-1,0?",
        "What is the maximum length of the ZZ-1,0?",
        "How many fasteners do I need?",
        "Quelle est la longueur de la vis ?",
        "Qual è l'imballaggio della vite?",
        "Tge lunghezza ha la vit?",
        "Ist die ZZ-1,0 oder die ZZ-2,0 besser für Beton?",
        "Kann ich das so setzen? Welche Länge brauche ich dann?",
        "Which sleeve do I need?",
        "",
    ],
)
def test_other_questions_are_not(q):
    assert not yesno.is_yes_no(q)


def test_first_clause_needs_a_stand_alone_yes_or_no():
    assert yesno.first_clause("Ja, es muss vorgebohrt werden [P1].") == "yes"
    assert yesno.first_clause("Nein. Nicht nötig.") == "no"
    assert yesno.first_clause("Yes") == "yes"
    assert yesno.first_clause("Non, ce n'est pas possible.") == "no"
    assert yesno.first_clause("No more than 3 fasteners are allowed.") is None
    assert yesno.first_clause("Non è possibile.") is None
    assert yesno.first_clause("Die Platte ist 12,7 mm dick.") is None


def _out(status="answer", answer="Ja, geeignet.", level="supported", **kw):
    return {"status": status, "answer": answer, "evidence": {"level": level}, **kw}


def test_text_verdict_needs_a_sure_evidence_level(lead):
    q = "Ist die ZZ-1,0 für Beton geeignet?"
    assert yesno.decide(q, _out(level="verified")) == ("yes", "text")
    assert yesno.decide(q, _out(answer="Nein, nicht.", level="supported")) == (
        "no",
        "text",
    )
    assert yesno.decide(q, _out(level="limited")) is None
    assert yesno.decide(q, _out(level=None)) is None


@pytest.mark.parametrize(
    "answer",
    [
        "Ja, bei bestimmten Konfigurationen muss vorgebohrt werden.",
        "Ja, wenn eine Dachplatte fehlt.",
        "Yes, but only with the sleeve system.",
        "Oui, mais seulement avec la douille.",
        "Sì, solo con il sistema a bussola.",
    ],
)
def test_conditional_first_sentence_gets_no_text_verdict(answer):
    assert yesno.decide("Muss ich vorbohren?", _out(answer=answer)) is None


def test_confirmed_cell_shows_the_verdict_despite_a_condition(lead):
    out = _out(answer="Ja, wenn eine Dachplatte fehlt.")
    assert yesno.decide("Muss ich vorbohren?", out, cell="yes") == ("yes", "cell")


def test_no_verdict_for_other_questions_or_statuses():
    assert yesno.decide("Welche Länge?", _out()) is None
    assert yesno.decide("Ist es lang?", _out(status="clarify")) is None


def test_not_documented_only_for_a_plain_refusal_when_asked_for():
    q = "Gibt es dazu einen Wert?"
    refusal = {"status": "no_answer", "answer": "x", "reason": "not_in_documents"}
    assert yesno.decide(q, refusal) is None
    assert yesno.decide(q, refusal, not_documented=True) == ("not_documented", "text")
    other = {**refusal, "downgraded": "contradicts"}
    assert yesno.decide(q, other, not_documented=True) is None
    other = {**refusal, "rule": "safety:fastener_reduction"}
    assert yesno.decide(q, other, not_documented=True) is None
    assert (
        yesno.decide(q, {**refusal, "reason": "webshop_or_sap"}, not_documented=True)
        is None
    )


def test_lever_switches_off(monkeypatch):
    monkeypatch.setenv("APERTUS_YESNO_LEAD", "0")
    assert not levers.on("YESNO_LEAD")
    res = A.ask("Gibt es die ZZ-1,0 auch in 500 mm?", make_retriever(), FakeLLM("{}"))
    assert "verdict" not in res


def test_model_verdicts_are_off_by_default(monkeypatch):
    monkeypatch.delenv("APERTUS_YESNO_MODEL", raising=False)
    assert levers.on("YESNO_LEAD") and not levers.on("YESNO_MODEL")


def test_missing_variant_is_a_no(lead):
    res = A.ask("Gibt es die ZZ-1,0 auch in 500 mm?", make_retriever(), FakeLLM("{}"))
    assert (res["verdict"], res["verdict_basis"]) == ("no", "variant")


def test_value_question_gets_no_verdict(lead):
    res = A.ask(
        "Welche Längen gibt es für ZZ-1,0×500?", make_retriever(), FakeLLM("{}")
    )
    assert res["verdict"] is None


def test_cell_confirmed_answer_carries_the_verdict(lead):
    llm = Seq(reply("Nein, es ist nicht nötig [P1]."), CELL_NO)
    res = A.ask(DENS_Q, retriever_with_table(), llm)
    assert res["status"] == "answer"
    if res["evidence"]["level"] in yesno.SURE_LEVELS:
        assert (res["verdict"], res["verdict_basis"]) == ("no", "cell")
    else:
        assert res["verdict"] is None


def test_contradicting_answer_is_withheld_without_a_verdict(lead):
    llm = Seq(reply("Ja, es muss vorgebohrt werden [P1]."), CELL_NO)
    res = A.ask(DENS_Q, retriever_with_table(), llm)
    assert res["status"] == "no_answer" and res["verdict"] is None


OVERVIEW = chunk(
    9,
    "Table on page 1 (Application)\nSteel substrate; Carbon steel; ZZ-1,0. isotak system",
    file="System and Product Overview_Example_EN_V1.00.pdf",
    title="System and Product Overview",
    table=True,
    page=1,
    locator="p. 1",
)


def test_substrate_not_listed_is_not_intended(lead):
    r = A.Retriever([range_chunk(), OVERVIEW])
    res = A.ask("Is the ZZ-1,0 suitable for concrete?", r, FakeLLM("{}"))
    assert res["rule"] == "catalogue:substrate_not_listed"
    assert (res["verdict"], res["verdict_basis"]) == ("no", "catalogue")


def test_substrate_value_question_gets_no_verdict(lead):
    r = A.Retriever([range_chunk(), OVERVIEW])
    res = A.ask("Does the ZZ-1,0 have a drill depth in concrete?", r, FakeLLM("{}"))
    assert res.get("verdict") is None
