"""Switches from the review of live questions: ENGINEER_PRECISE, CLARIFY_KNOWN, NA_ASK_CONTEXT, OFFER_CHECK."""

import re

import pytest

from app import engineer, na_context, na_reason, qparse


@pytest.fixture
def on(monkeypatch):
    def _set(name: str, value: bool = True):
        monkeypatch.setenv(f"APERTUS_{name}", "1" if value else "0")

    return _set


def test_engineer_precise_documented_depth_is_no_calculation(on):
    asks = [
        "What is the minimum embedment depth of the BS-6,1 in concrete?",
        "Quelle est la profondeur d'ancrage minimale du TS-6,0 dans le béton ?",
        "How do I install the TS-6,0 in structural concrete? Which steps?",
        "Quali sono le dimensioni della rondella?",
    ]
    on("ENGINEER_PRECISE", False)
    assert [engineer.reason_for(q) for q in asks[:3]] == ["calculation"] * 3
    on("ENGINEER_PRECISE")
    for q in asks:
        assert engineer.reason_for(q) is None, q


def test_engineer_precise_keeps_real_calculations(on):
    on("ENGINEER_PRECISE")
    for q in (
        "Which exact screw length and sleeve length are required for 250 mm build-up on C20/25 concrete with a minimum embedment depth of 30 mm?",
        "Please calculate the pull-out load of the BS-6,1 for my roof.",
        "How many fasteners per square metre do I need?",
        "Können Sie die Befestigung für mein Dach bemessen?",
        "Pouvez-vous dimensionner la fixation de mon toit plat ?",
        "Do we need a structural analysis for the roof?",
    ):
        assert engineer.reason_for(q) == "calculation", q


def test_engineer_precise_french_line_reads_correctly(on):
    on("ENGINEER_PRECISE")
    res = {"answer": "Réponse.", "language": "fr"}
    engineer.suggest(res, "Pouvez-vous dimensionner la fixation de mon toit plat ?")
    assert "porte sur un calcul" in res["answer"] and "de un" not in res["answer"]
    assert engineer._plain(res["answer"]) == "Réponse."
    on("ENGINEER_PRECISE", False)
    res = {"answer": "Réponse.", "language": "fr"}
    engineer.suggest(res, "Pouvez-vous calculer la fixation de mon toit plat ?")
    assert "il s'agit de un calcul" in res["answer"]


def test_clarify_known_does_not_ask_again_for_the_substrate(on):
    q = "Welchen Bohrer brauche ich für Beton?"
    on("CLARIFY_KNOWN", False)
    old = qparse.choice_without_product(q, None, "de")
    assert old and "Untergrund" in old
    on("CLARIFY_KNOWN")
    new = qparse.choice_without_product(q, None, "de")
    assert (
        new.startswith("Für Beton") and "Untergrund" not in new and "Befestiger" in new
    )
    assert (
        qparse.choice_without_product("Welchen Bohrer brauche ich?", None, "de") == old
    )


def test_na_ask_context_only_for_selection_without_substrate():
    assert na_context.ask_line(
        "How many fasteners per square metre do I need on a 30 m wide roof?", "en"
    )
    assert na_context.ask_line(
        "Please calculate the pull-out load of the BS-6,1 for my roof.", "en"
    )
    assert na_context.ask_line(
        "Welche Hülsenlänge brauche ich bei 140 mm PIR auf altem Bitumendach?", "de"
    )
    assert (
        na_context.ask_line(
            "Pull-out load of the BS-6,1 on a 0.75 mm steel deck?", "en"
        )
        is None
    )
    assert na_context.ask_line("Which sleeve for 200 mm on concrete?", "en") is None
    assert (
        na_context.ask_line("What is the maximum length of the BS-6,1?", "en") is None
    )
    assert na_context.ask_line("How many fasteners per square metre?", "rm") is None


def test_na_ask_context_is_appended_to_a_plain_refusal_only():
    q = "How many fasteners per square metre on my roof?"
    out = na_context.with_ask_line("no_answer", "Not documented.", "not_in_documents", None, q, "en")
    assert out.startswith("Not documented.") and "substrate" in out
    assert na_context.with_ask_line("no_answer", "x", "webshop_or_sap", None, q, "en") == "x"
    assert na_context.with_ask_line("no_answer", "x", "not_in_documents", "catalogue:variant_missing", q, "en") == "x"
    assert na_context.with_ask_line("answer", "x", None, None, q, "en") == "x"
    assert na_context.with_ask_line("no_answer", out, "not_in_documents", None, q, "en") == out


def test_offer_check():
    class Cat:
        def mentioned(self, text):
            return [{"name": "FI-P-16,0"}] if re.search(r"FI-P-16", text) else []

    cat = Cat()
    q = "Offre SFS anche le membrane impermeabili in PVC?"
    assert na_context.unbacked_offer(
        q, "Sì, SFS offre membrane impermeabili in PVC con spessori 1,2 mm.", cat
    )
    assert not na_context.unbacked_offer(q, "Sì: per PVC esiste FI-P-16,0.", cat)
    assert not na_context.unbacked_offer(q, "No, non risulta.", cat)
    assert not na_context.unbacked_offer(
        "What is the length of the BS-6,1?", "Yes, 300 mm.", cat
    )
    assert not na_context.unbacked_offer(q, "Sì, SFS offre membrane.", None)
    assert na_reason.kind_of("offer not backed by a catalogue product") == "offer"
    assert "SFS" in na_reason.reason_text("offer", "it")
