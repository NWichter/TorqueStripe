"""Levers for the cases left open after the forensic round: MATERIAL_ONE, ABSENT_PART, ROW_CHECK2, PAIR_TOOLS,
SYSTEMS_LIST, CAVEATS. All are on by default; the tests of one lever switch it on explicitly and the "without" tests switch it off. Codes and texts are made up."""

import pytest

from app import answer as A
from app import claims, columns, guards, levers, systems
from app.products import load_catalogue
from app.retrieval import Retriever

from .test_forensik_levers import sheet
from .test_guards import Seq, reply
from .test_quality import chunk


@pytest.fixture
def lever(monkeypatch):
    def on(*names):
        for n in names:
            monkeypatch.setenv(f"APERTUS_{n}", "1")

    return on


def test_levers_are_on_by_default(monkeypatch):
    monkeypatch.delenv("APERTUS_MATERIAL_ONE", raising=False)
    assert not levers.on("MATERIAL_ONE")
    for n in (
        "ABSENT_PART",
        "ROW_CHECK2",
        "PAIR_TOOLS",
        "SYSTEMS_LIST",
        "CAVEATS",
    ):
        monkeypatch.delenv(f"APERTUS_{n}", raising=False)
        assert levers.on(n)


# ---- MATERIAL_ONE ----------------------------------------------------------------------------


def material_retriever():
    page1 = (
        "ZZ-1,0\nDescription\nSelf-drilling fastener.\nMaterial:\nstainless steel, grade A9,\n"
        "Corrosion protection:\nQuarkcoat"
    )
    return Retriever(
        [
            chunk(
                1,
                "Table on page 2 (Product code)\n"
                + sheet(1, "x", "ZZ-1,0", "100")["text"].split("\n", 1)[1],
                table=True,
                page=2,
            ),
            chunk(2, page1, page=1, locator="p. 1"),
        ]
    )


def test_material_of_one_named_product_becomes_a_fact():
    cat = load_catalogue(material_retriever())
    got = cat.material_one(
        "What lengths does the ZZ-1,0 come in and which material is it made of?"
    )
    assert (
        got
        and "stainless steel, grade A9" in got["text"]
        and "Quarkcoat" in got["text"]
    )
    assert got["chunk_ids"]


def test_material_number_or_two_products_are_no_material_question():
    cat = load_catalogue(material_retriever())
    assert cat.material_one("What is the material number of the ZZ-1,0?") is None
    assert cat.material_one("Welche Materialnummer hat die ZZ-1,0×50?") is None
    assert cat.material_one("What is the best fastener for steel?") is None


def test_material_fact_reaches_the_prompt_only_with_the_lever(lever, monkeypatch):
    r = material_retriever()
    q = "Which material is the ZZ-1,0 made of?"
    llm = Seq(reply("Stainless steel [P1].", cited=("P1",)))
    monkeypatch.setenv("APERTUS_MATERIAL_ONE", "0")
    A.ask(q, r, llm)
    assert "Give this material as listed" not in str(llm.seen)
    lever("MATERIAL_ONE")
    llm = Seq(reply("Stainless steel [P1].", cited=("P1",)))
    res = A.ask(q, r, llm)
    assert "Give this material as listed" in str(llm.seen)
    assert res["levers_fired"] == ["MATERIAL_ONE"]


# ---- ABSENT_PART -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Die Dokumente nennen keine Lagerdauer.",
        "No storage time is documented for this product.",
        "The sheets do not specify a torque.",
        "Le couple n'est pas précisé dans les documents.",
        "Non è indicato alcun valore di coppia.",
        "Eine Angabe ist nicht dokumentiert.",
        "Die Bohrerlänge ist nicht in den technischen Dokumenten angegeben.",
    ],
)
def test_absence_phrases_are_found(text):
    assert claims.absence_claim("Das Teil ist 5 mm lang [P1]. " + text)


@pytest.mark.parametrize(
    "text",
    [
        "The ZZ-1,0 is 5 mm long [P1].",
        "Der Wert ist angegeben [P1].",
        "Use the bit T25.",
    ],
)
def test_plain_answers_are_no_absence_claim(text):
    assert not claims.absence_claim(text)


def test_absence_claim_caps_the_level_at_limited(lever, monkeypatch):
    r = Retriever([chunk(1, "The ZZ-1,0 is 80 mm long.")])
    text = "The ZZ-1,0 is 80 mm long [P1]. No storage time is documented."
    monkeypatch.setenv("APERTUS_ABSENT_PART", "0")
    res = A.ask(
        "How long is the ZZ-1,0 and how long can it be stored?", r, Seq(reply(text))
    )
    assert "levers_fired" not in res
    lever("ABSENT_PART")
    res = A.ask(
        "How long is the ZZ-1,0 and how long can it be stored?", r, Seq(reply(text))
    )
    assert res["evidence"]["level"] == "limited"
    assert res["levers_fired"] == ["ABSENT_PART"]


# ---- ROW_CHECK2 ------------------------------------------------------------------------------

PRE_ROWS = (
    "Table on page 2 (Product code)\n"
    "Product code: QQ-7/70-90. Clamping length CL min. max.: 70; Clamping length CL min. max.: 90; "
    "Sleeve length Fastener length PU Material no.: 60; Sleeve length Fastener length PU Material no.: 90; "
    "Sleeve length Fastener length PU Material no.: 250; Sleeve length Fastener length PU Material no.: 5000001\n"
    "Product code: QQ-7/90-130. Clamping length CL min. max.: 90; Clamping length CL min. max.: 130; "
    "Sleeve length Fastener length PU Material no.: 80; Sleeve length Fastener length PU Material no.: 110; "
    "Sleeve length Fastener length PU Material no.: 250; Sleeve length Fastener length PU Material no.: 5000002"
)


def columns_retriever():
    return Retriever([chunk(1, PRE_ROWS, table=True)])


def test_header_is_split_into_roles():
    assert columns.roles("Sleeve length Fastener length PU Material no.") == [
        "Sleeve length",
        "Fastener length",
        "PU",
        "Material no.",
    ]


def test_value_of_the_wrong_column_is_found():
    r = columns_retriever()
    bad = "For QQ-7/70-90 the sleeve lengths are 60 mm and 90 mm [P1]."
    found = columns.check(bad, "", r)
    assert [f["claim"] for f in found] == [
        "qq-7/70-90".replace("-", "").replace("/", "") + ": sleeve length 90"
    ]
    assert columns.check("For QQ-7/70-90 the sleeve length is 60 mm [P1].", "", r) == []


def test_packaging_unit_must_be_in_the_row_of_the_code():
    r = columns_retriever()
    text = "The code is QQ-7/70-90. The packaging unit is 750 pieces per box [P1]."
    assert columns.check(text, "", r)
    ok = "The code is QQ-7/70-90. The packaging unit is 250 pieces per box [P1]."
    assert columns.check(ok, "", r) == []


def test_unknown_codes_and_merged_rows_are_not_checked():
    r = columns_retriever()
    assert columns.check("The sleeve length of XX-1/1-2 is 99 mm.", "", r) == []
    merged = Retriever(
        [
            chunk(
                1,
                "Table on page 2 (Product code)\nProduct code: QQ-7/10-20. "
                "Sleeve length Fastener length PU Material no.: 80; Sleeve length Fastener length PU Material no.: 5000003",
                table=True,
            )
        ]
    )
    assert columns.check("QQ-7/10-20 has the sleeve length 5 mm.", "", merged) == []


def test_wrong_column_is_asked_again_with_the_lever(lever):
    lever("ROW_CHECK2")
    r = columns_retriever()
    wrong = reply("QQ-7/70-90 has the sleeve lengths 60 mm and 90 mm [P1].")
    right = reply("QQ-7/70-90 has the sleeve length 60 mm [P1].")
    res = A.ask("Which sleeve lengths has QQ-7/70-90?", r, Seq(wrong, right))
    assert res["status"] == "answer" and "90 mm" not in res["answer"]
    assert res["levers_fired"] == ["ROW_CHECK2"]
    res = A.ask("Which sleeve lengths has QQ-7/70-90?", r, Seq(wrong, wrong))
    assert res["status"] == "no_answer"


def test_wrong_column_passes_without_the_lever(monkeypatch):
    monkeypatch.setenv("APERTUS_ROW_CHECK2", "0")
    r = columns_retriever()
    wrong = reply("QQ-7/70-90 has the sleeve lengths 60 mm and 90 mm [P1].")
    res = A.ask("Which sleeve lengths has QQ-7/70-90?", r, Seq(wrong))
    assert res["status"] == "answer"


# ---- PAIR_TOOLS ------------------------------------------------------------------------------

TOOL_TEXT = (
    "Bits and accessories\nProduct code Description Head drive\n"
    "AJ-1 Bit for height adjustment of sleeves for fasteners TAF-1,0 – 1312296\n"
    "HX9×80 Bit for height adjustment of sleeves ORB 80 1560379\n"
    "E3-25-M6 Connecting piece between socket and drive bar 1158456"
)


def tool_retriever():
    return Retriever(
        [
            sheet(1, "02 Fasteners", "TAF-1,0", "100"),
            sheet(2, "03 Sleeves", "ORB-2", "200"),
            chunk(
                3,
                TOOL_TEXT,
                file="Product Sheets/05 Tools & Accessories/Tools_and_Accessories.pdf",
                title="Tools_and_Accessories",
                doc_id="tools",
            ),
        ]
    )


def test_tool_row_names_the_system_it_belongs_to():
    r = tool_retriever()
    cat = load_catalogue(r)
    assert guards.tool_systems(cat, r, "HX9×80") == {"orb"}
    assert guards.tool_systems(cat, r, "AJ-1") == {"taf"}


def test_swapped_tool_is_found_and_the_right_one_passes():
    r = tool_retriever()
    cat = load_catalogue(r)
    swapped = guards.tool_pairs("", "For the TAF-1,0 use the bit HX9×80.", cat, r)
    assert [(t, f["name"]) for t, f, _ in swapped] == [("HX9×80", "TAF-1,0")]
    assert guards.tool_pairs("", "For the ORB-2 use the bit HX9×80.", cat, r) == []
    assert guards.tool_pairs("", "The HX9×80 is not for the TAF-1,0.", cat, r) == []


def test_tool_without_a_named_system_is_not_checked():
    r = tool_retriever()
    cat = load_catalogue(r)
    assert guards.tool_pairs("", "For the TAF-1,0 use the E3-25-M6.", cat, r) == []


def test_swapped_tool_becomes_a_limited_statement(lever):
    lever("PAIR_TOOLS")
    r = tool_retriever()
    llm = Seq(reply("For the TAF-1,0 use the bit HX9×80 [P1].", cited=("P1",)))
    res = A.ask("Which bit belongs to the TAF-1,0?", r, llm)
    assert "no documented combination of HX9×80 with TAF-1,0" in res["answer"]
    assert res["evidence"]["level"] == "limited"
    assert res["levers_fired"] == ["PAIR_TOOLS"]


# ---- SYSTEMS_LIST ----------------------------------------------------------------------------


def overview_retriever():
    return Retriever(
        [
            chunk(
                1,
                "Table on page 1 (System)\nSystem structure — Quarkfix® Seam system: Sleeve system with Sleeve: SA10, SA20.",
                table=True,
                title="System and Product Overview",
            )
        ]
    )


def test_list_question_gets_the_system_line_only_with_the_flag():
    r = overview_retriever()
    q = "Which sleeves are available for the Quarkfix system?"
    assert systems.facts(q, r) is None
    got = systems.facts(q, r, True)
    assert got and "SA10, SA20" in got["text"] and "current system" in got["text"]


def test_other_questions_get_no_list_facts():
    r = overview_retriever()
    assert systems.facts("What is the torque of the TAF-1,0?", r, True) is None
    assert (
        "current system"
        not in systems.facts("What is the difference of Quarkfix?", r, True)["text"]
    )


# ---- CAVEATS ---------------------------------------------------------------------------------

CAVEAT_TEXT = (
    "Product Sheet TAF-1,0\nMaterial: stainless steel for all parts.\n"
    "Not for use in timber substrates with TAF-1,0 below 18 mm."
)


def test_total_claim_next_to_an_exception_is_found():
    c = chunk(1, CAVEAT_TEXT, title="Product Sheet TAF-1,0")
    got = claims.caveat(
        "Is the TAF-1,0 usable everywhere?",
        "Yes, the TAF-1,0 works in all cases [P1].",
        [c],
    )
    assert got and "Not for use in timber" in got


def test_no_total_claim_or_foreign_exception_is_no_caveat():
    c = chunk(1, CAVEAT_TEXT, title="Product Sheet TAF-1,0")
    assert claims.caveat("", "The TAF-1,0 works in steel [P1].", [c]) is None
    other = chunk(1, "Not for use with QQ-9 in all cases.", title="Product Sheet QQ-9")
    assert claims.caveat("", "The TAF-1,0 works in all cases [P1].", [other]) is None
    assert (
        claims.caveat("", "The TAF-1,0 does not work in all cases [P1].", [c]) is None
    )


def test_caveat_that_the_answer_repeats_is_not_flagged():
    c = chunk(1, CAVEAT_TEXT)
    answer = "It works in all cases. Not for use in timber substrates with TAF-1,0 below 18 mm [P1]."
    assert claims.caveat("TAF-1,0?", answer, [c]) is None


def test_caveat_caps_the_level_at_limited(lever):
    r = Retriever([chunk(1, CAVEAT_TEXT, title="Product Sheet TAF-1,0")])
    text = "The TAF-1,0 is made of stainless steel for all parts [P1]."
    q = "Is the whole TAF-1,0 stainless?"
    llm = Seq(reply(text, cited=("P1",)))
    lever("CAVEATS")
    res = A.ask(q, r, llm)
    assert res["status"] == "answer"
    assert res["evidence"]["level"] == "limited"
    assert res["levers_fired"] == ["CAVEATS"]
