"""A choice question without a product asks back; an answer against an N/A cell is withheld."""

import json

from app import answer as A
from app import guards, qparse

from .test_guards import Seq

FERMACELL = (
    "Table on page 2 (Fastening system; Membrane; Fastener material)\n"
    "Fastening system: Example sleeve system; Membrane: none; Fastener material: Steel. "
    "Requirement for pre-drilling of cover board with no cover board, roof board 12,5 mm: "
    "N/A (Not applicable for this combination)\n"
    "Note: N/A: Not applicable for this combination."
)
CHUNK = {"id": "t-1", "text": FERMACELL, "title": "Fermacell", "locator": "p. 2"}
QUESTION = "Does the isotak sleeve system with carbon steel need pre-drilling of the roof board 12,5 mm?"


def test_choice_without_product_asks_back():
    out = qparse.choice_without_product(
        "Welchen Bohrer brauch ich für Beton?", None, "de"
    )
    assert out and "Bohrer" in out
    out = qparse.choice_without_product(
        "Which anchor do I need for concrete?", None, "en"
    )
    assert out and "anchor" in out
    assert (
        qparse.choice_without_product(
            "Which fastener do I need for 250 mm on steel?", None, "en"
        )
        is None
    )
    assert (
        qparse.choice_without_product(
            "Which fasteners are documented for timber substrates?", None, "en"
        )
        is None
    )
    assert (
        qparse.choice_without_product(
            "Welche Drehzahl für BS-6,1 in Holz brauche ich?", None, "de"
        )
        is None
    )
    assert (
        qparse.choice_without_product(
            "Sur toit, on soude une plaquette : combien de temps faut-il attendre ?",
            None,
            "fr",
        )
        is None
    )


def test_answer_against_an_na_cell_is_caught():
    meter = A.levers.Meter()
    no = Seq(json.dumps({"cell": "N/A", "answer_matches": False}))
    assert (
        guards.na_check(
            no, meter, QUESTION, "Yes, pre-drilling is required [P1].", [CHUNK]
        )
        is False
    )
    yes = Seq(json.dumps({"cell": "N/A", "answer_matches": True}))
    assert (
        guards.na_check(
            yes, meter, QUESTION, "Not applicable for this combination [P1].", [CHUNK]
        )
        is True
    )


def test_na_check_needs_an_na_row():
    llm = Seq(json.dumps({"answer_matches": False}))
    plain = {
        "id": "t-2",
        "text": "Table on page 1 (x)\nSubstrate: Steel; Length: 5 mm",
        "title": "T",
        "locator": "p. 1",
    }
    assert guards.na_check(llm, A.levers.Meter(), QUESTION, "Yes.", [plain]) is None
    assert llm.calls == 0


def test_which_part_fits_defers_the_product_code_request():
    q = "Welche Hülse passt zu isotak TI?"
    assert qparse.underspecified(q, None, "de") is None
    out = qparse.choice_without_product(q, None, "de")
    assert out and "Produktcodes für" not in out
    assert qparse.underspecified("Passt die Tülle auf unsere Schraube?", None, "de")
