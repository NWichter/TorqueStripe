"""Levers of the forensic round: JSON_REPAIR, NA_REASON, ROW_CHECK, PAIR_CHECK, QUOTE_RELINK, DEVICE_CLARIFY.

They are on by default; the tests of one lever switch it on explicitly and the "without" tests switch it off. Codes and texts are made up.
"""

import json

import pytest

from app import answer as A
from app import clamping, guards, levers, na_reason, question_rules
from app.products import load_catalogue
from app.retrieval import Retriever

from .test_guards import Seq, reply
from .test_quality import chunk


@pytest.fixture
def lever(monkeypatch):
    def on(*names):
        for n in names:
            monkeypatch.setenv(f"APERTUS_{n}", "1")

    return on


def test_new_levers_are_on_by_default(monkeypatch):
    for n in (
        "JSON_REPAIR",
        "NA_REASON",
        "ROW_CHECK",
        "PAIR_CHECK",
        "QUOTE_RELINK",
        "DEVICE_CLARIFY",
    ):
        monkeypatch.delenv(f"APERTUS_{n}", raising=False)
        assert levers.on(n)


# ---- JSON_REPAIR -----------------------------------------------------------------------------

INCH_REPLY = (
    '{"status": "answer", "answer": "Use the 5" bit with the 1/4" adapter [P1].", '
    '"cited": [{"id": "P1", "quote": "bit 5" with adapter 1/4" size"}], "reason": null}'
)


def test_bare_inch_sign_cuts_the_answer_without_the_lever(monkeypatch):
    monkeypatch.setenv("APERTUS_JSON_REPAIR", "0")
    assert A.answer_json(INCH_REPLY)["answer"] == "Use the 5"


def test_bare_inch_sign_is_read_whole_with_the_lever(lever):
    lever("JSON_REPAIR")
    obj = A.answer_json(INCH_REPLY)
    assert obj["answer"] == 'Use the 5" bit with the 1/4" adapter [P1].'
    assert obj["cited"] == [{"id": "P1", "quote": 'bit 5" with adapter 1/4" size'}]
    assert obj["status"] == "answer" and obj["reason"] is None


def test_a_cut_off_answer_is_unreadable_with_the_lever(lever):
    lever("JSON_REPAIR")
    cut = '{"status": "answer", "answer": "Use the 5" bit with the adapter'
    assert A.answer_json(cut) is None


def test_clean_json_is_untouched(lever):
    lever("JSON_REPAIR")
    ok = json.dumps({"status": "answer", "answer": "5 mm [P1]", "cited": ["P1"]})
    assert A.answer_json(ok)["answer"] == "5 mm [P1]"
    broken_list = '{"status": "answer", "answer": "5 mm [P1]", "cited": [{"id": "P1", "quote": "5 mm"}, "reason": null}'
    assert A.answer_json(broken_list)["cited"][0]["quote"] == "5 mm"


def test_unreadable_reply_is_asked_again(lever):
    lever("JSON_REPAIR")
    r = Retriever([chunk(1, "The ZZ-1,0 has a bit of 5 mm.")])
    cut = '{"status": "answer", "answer": "Use the 5" bit with the adapter'
    llm = Seq(cut, reply("The bit is 5 mm [P1].", cited=("P1",)))
    res = A.ask("What bit does the ZZ-1,0 need?", r, llm)
    assert res["status"] == "answer" and "5 mm" in res["answer"]


# ---- NA_REASON -------------------------------------------------------------------------------


def refusal(text):
    return json.dumps(
        {
            "status": "no_answer",
            "answer": text,
            "cited": [],
            "reason": "not_in_documents",
        }
    )


def test_refusal_text_with_foreign_numbers_becomes_a_fixed_reason(lever):
    lever("NA_REASON")
    r = Retriever(
        [
            chunk(
                1,
                "The ZZ-1,0 holds roofs of 75 mm clamping length.",
                page=3,
                locator="p. 3",
            )
        ]
    )
    llm = Seq(refusal("Only for sheets from 75 mm thickness."))
    res = A.ask("Does the ZZ-1,0 hold 0.75 mm sheet?", r, llm)
    assert res["status"] == "no_answer"
    assert "75" not in res["answer"].replace("0.75", "")
    assert "Found:" not in res["answer"]
    assert res["searched"] == [
        {"doc_id": res["searched"][0]["doc_id"], "chunk_id": res["searched"][0]["chunk_id"], "title": "Product Sheet ZZ-1,0", "page": 3}
    ]


def test_refusal_text_without_numbers_stays_free(lever):
    lever("NA_REASON")
    r = Retriever([chunk(1, "The ZZ-1,0 is a fastener.")])
    llm = Seq(refusal("The documents do not say which tool fits."))
    res = A.ask("Which tool fits the ZZ-1,0?", r, llm)
    assert res["answer"].startswith("The documents do not say which tool fits.")
    assert "Found:" not in res["answer"]
    assert [x["title"] for x in res["searched"]] == ["Product Sheet ZZ-1,0"]


def test_searched_groups_by_document_with_lowest_page_and_limit():
    hits = [({"id": f"c{i}", "title": t, "page": p, "doc_id": t}, 1.0) for i, (t, p) in enumerate([("A", 5), ("B", None), ("A", 2), ("C", 1), ("D", 1)])]
    out = na_reason.searched(hits)
    assert [(x["title"], x["page"], x["chunk_id"]) for x in out] == [("A", 2, "c2"), ("B", None, "c1"), ("C", 1, "c3")]


def test_refusal_text_is_unchanged_without_the_lever(monkeypatch):
    monkeypatch.setenv("APERTUS_NA_REASON", "0")
    r = Retriever([chunk(1, "The ZZ-1,0 is a fastener.")])
    res = A.ask("Which tool fits the ZZ-1,0?", r, Seq(refusal("Unknown.")))
    assert res["answer"] == "Unknown."


def test_withheld_answer_gets_a_reason_and_the_places_searched(lever):
    lever("NA_REASON")
    r = Retriever([chunk(1, "The ZZ-1,0 is available up to 80 mm.", page=2)])
    res = A.ask(
        "How long is the ZZ-1,0?", r, Seq(reply("Up to 99 mm [P1].", cited=("P1",)))
    )
    assert res["status"] == "no_answer" and "numbers" in res["downgraded"]
    assert res["answer"].startswith(na_reason.REASONS["number"]["en"])
    assert "99" not in res["answer"]
    assert res["levers_fired"] == ["NA_REASON"]


def test_reason_kinds_and_languages():
    assert na_reason.kind_of("yes/no contradicts the table cell: x") == "cell"
    assert na_reason.kind_of("products of another system in the answer: a") == "system"
    assert (
        na_reason.kind_of("the answer differs from the table row of the code named")
        == "row"
    )
    assert "Gefunden:" in na_reason.found_line([(chunk(1, "x"), 1.0)], "de")
    assert na_reason.reason_text("number", "rm") == na_reason.REASONS["number"]["en"]


# ---- ROW_CHECK -------------------------------------------------------------------------------

SHEET_ROWS = (
    "Table on page 2 (Product code)\n"
    "Product code: ZZ-1,0×35. L mm: 35; TL mm: 32; PU: 1000; Material no.: 1000001\n"
    "Product code: ZZ-1,0×50. L mm: 50; TL mm: 47; Material no.: 1000002\n"
    "Product code: ZZ-1,0×60. L mm: 60; TL mm: 57; Material no.: 1000003\n"
    "Product code: ZZ-1,0×80. L mm: 80; TL mm: 75; PU: 500; Material no.: 1000004"
)
COMBI = (
    "Table on page 5 (Sleeve; Fastener)\n"
    "Sleeve type Sleeve length: XS-2n, XS-3n. Sleeve type Sleeve length: 90; "
    "min.: 100 (ZZ-1,0×80 Clamping length CL); max.: 120 (ZZ-1,0×80 Clamping length CL)\n"
    "Sleeve type Sleeve length: XS-2n, XS-3n. Sleeve type Sleeve length: 120; "
    "min.: 130 (ZZ-1,0×80 Clamping length CL); max.: 160 (ZZ-1,0×80 Clamping length CL)"
)


def row_retriever():
    return Retriever(
        [
            chunk(1, SHEET_ROWS, table=True),
            chunk(2, COMBI, table=True, doc_type="catalogue", page=5, locator="p. 5"),
        ]
    )


def test_material_number_of_the_neighbour_row_is_found():
    r = row_retriever()
    cat = load_catalogue(r)
    bad = clamping.check_rows("The ZZ-1,0×50 has material number 1000003.", "", r, cat)
    assert len(bad) == 1 and "1000002" in bad[0]["row"]
    assert (
        clamping.check_rows("The ZZ-1,0×50 has material number 1000002.", "", r, cat)
        == []
    )


def test_number_after_another_product_token_is_not_checked():
    r = row_retriever()
    cat = load_catalogue(r)
    text = "The ZZ-1,0×50 needs the bit TQ-9 with number 1000003."
    assert clamping.check_rows(text, "", r, cat) == []


def test_clamping_range_must_be_a_row_of_the_combination_table():
    r = row_retriever()
    cat = load_catalogue(r)
    q = "Which range has the ZZ-1,0×80 with sleeve XS-2n 120 mm?"
    ok = "ZZ-1,0×80 with XS-2n 120 mm has a clamping length of 130-160 mm."
    wrong = "ZZ-1,0×80 with XS-2n 120 mm has a clamping length of 100-120 mm."
    assert clamping.check_rows(ok, q, r, cat) == []
    found = clamping.check_rows(wrong, q, r, cat)
    assert found and "130-160" in found[0]["row"]


def test_wrong_row_is_asked_again_and_withheld_if_still_wrong(lever):
    lever("ROW_CHECK")
    r = row_retriever()
    wrong = reply("The ZZ-1,0×50 has material number 1000003 [P1].", cited=("P1",))
    right = reply("The ZZ-1,0×50 has material number 1000002 [P1].", cited=("P1",))
    res = A.ask("What is the material number of the ZZ-1,0×50?", r, Seq(wrong, right))
    assert res["status"] == "answer" and "1000002" in res["answer"]
    assert res["levers_fired"] == ["ROW_CHECK"]
    res = A.ask("What is the material number of the ZZ-1,0×50?", r, Seq(wrong, wrong))
    assert res["status"] == "no_answer" and "table row" in res["downgraded"]


def test_row_check_is_silent_without_the_lever(monkeypatch):
    monkeypatch.setenv("APERTUS_ROW_CHECK", "0")
    r = row_retriever()
    wrong = reply("The ZZ-1,0×50 has material number 1000003 [P1].", cited=("P1",))
    res = A.ask("What is the material number of the ZZ-1,0×50?", r, Seq(wrong))
    assert res["status"] == "answer"


# ---- PAIR_CHECK ------------------------------------------------------------------------------


def sheet(i, folder, name, prefix):
    rows = "\n".join(
        f"Product code: {name}×{n}. L mm: {n}; TL mm: {n - 3}; Material no.: {prefix}{n}"
        for n in (35, 50, 60, 80)
    )
    return chunk(
        i,
        f"Table on page 2 (Product code)\n{rows}",
        table=True,
        file=f"Product Sheets/{folder}/{name}_Product Sheet_EN.pdf",
        title=f"Product Sheet {name}",
        doc_id=f"sheet-{i}",
    )


def pair_retriever(with_pair_text=False):
    chunks = [
        sheet(1, "02 Fasteners", "ZZ-1,0", "100"),
        sheet(2, "03 Sleeves", "XS-2", "200"),
        sheet(3, "03 Sleeves", "XS-3", "300"),
        chunk(
            4,
            "Overview: the ZZ-1,0 fastener is combined with the sleeve XS-2 for roofs. "
            + ("x " * 200)
            + "The XS-3 sleeve is a separate system.",
            doc_type="catalogue",
            file="Catalogues/Katalog.pdf",
            title="Catalogue 2025",
            page=9,
            locator="p. 9",
        ),
    ]
    return Retriever(chunks)


def test_pair_without_a_document_naming_both_is_found():
    r = pair_retriever()
    cat = load_catalogue(r)
    found = guards.pair_check("", "The ZZ-1,0 can be used with the XS-3.", cat, r)
    assert [(a["name"], b["name"]) for a, b in found] == [("ZZ-1,0", "XS-3")]
    assert guards.pair_check("", "The ZZ-1,0 can be used with the XS-2.", cat, r) == []


def test_negated_sentence_and_single_part_are_not_checked():
    r = pair_retriever()
    cat = load_catalogue(r)
    assert (
        guards.pair_check("", "The ZZ-1,0 cannot be used with the XS-3.", cat, r) == []
    )
    assert guards.pair_check("", "The ZZ-1,0 is a fastener.", cat, r) == []


def test_part_missing_from_the_sentence_comes_from_the_question():
    r = pair_retriever()
    cat = load_catalogue(r)
    found = guards.pair_check(
        "Can the XS-3 take the ZZ-1,0?", "Yes, it is possible.", cat, r
    )
    assert found == []
    found = guards.pair_check("Which fits the XS-3?", "The ZZ-1,0 fits.", cat, r)
    assert len(found) == 1


def test_combination_without_proof_becomes_a_limited_statement(lever):
    lever("PAIR_CHECK")
    r = pair_retriever()
    llm = Seq(
        reply("Yes, the ZZ-1,0 can be combined with the XS-3 [P1].", cited=("P1",))
    )
    res = A.ask("Can the ZZ-1,0 be combined with the XS-3?", r, llm)
    assert res["status"] == "answer"
    assert "no documented combination of ZZ-1,0 with XS-3" in res["answer"]
    assert "XS-2" in res["answer"]
    assert res["evidence"]["level"] == "limited"
    assert res["levers_fired"] == ["PAIR_CHECK"]


def test_documented_combination_passes(lever):
    lever("PAIR_CHECK")
    r = pair_retriever()
    llm = Seq(
        reply("Yes, the ZZ-1,0 can be combined with the XS-2 [P1].", cited=("P1",))
    )
    res = A.ask("Can the ZZ-1,0 be combined with the XS-2?", r, llm)
    assert "no documented combination" not in res["answer"]
    assert "levers_fired" not in res


# ---- QUOTE_RELINK ----------------------------------------------------------------------------


def relink_retriever():
    return Retriever(
        [
            chunk(
                1,
                "Which diameter in concrete: see the fastener ZZ-1,0 for roofs.",
                page=1,
            ),
            chunk(2, "The pilot hole in concrete has a diameter of 5,0 mm.", page=2),
        ]
    )


QUESTION = "Which pilot hole diameter in concrete?"


def cited_wrong_number(quote="pilot hole in concrete has a diameter of 5,0 mm"):
    """The model cites the passage that does not hold the quote."""
    hits = relink_retriever().search(QUESTION, 8)
    wrong = next(n for n, (c, _) in enumerate(hits, 1) if "5,0" not in c["text"])
    return json.dumps(
        {
            "status": "answer",
            "answer": f"The pilot hole is 5,0 mm [P{wrong}].",
            "cited": [{"id": f"P{wrong}", "quote": quote}],
            "reason": None,
        }
    )


def test_quote_under_the_wrong_number_is_withheld_without_the_lever(monkeypatch):
    monkeypatch.setenv("APERTUS_QUOTE_RELINK", "0")
    res = A.ask(
        "Which pilot hole diameter in concrete?",
        relink_retriever(),
        Seq(cited_wrong_number()),
    )
    assert res["status"] == "no_answer"


def test_quote_is_relinked_to_the_passage_that_holds_it(lever):
    lever("QUOTE_RELINK")
    res = A.ask(
        "Which pilot hole diameter in concrete?",
        relink_retriever(),
        Seq(cited_wrong_number()),
    )
    assert res["status"] == "answer"
    assert any("pilot hole" in s["highlight"] for s in res["sources"])
    assert res["levers_fired"] == ["QUOTE_RELINK"]


def test_a_quote_nowhere_in_the_passages_is_not_relinked(lever):
    lever("QUOTE_RELINK")
    made_up = cited_wrong_number("a sentence that no passage contains at all")
    res = A.ask(QUESTION, relink_retriever(), Seq(made_up))
    assert res["status"] == "no_answer"
    assert "QUOTE_RELINK" not in res.get("levers_fired", [])


# ---- DEVICE_CLARIFY --------------------------------------------------------------------------

MANUAL_TITLES = ["Instructions QA100", "Instructions QB200", "Product Sheet ZZ-1,0"]


def test_unnamed_device_with_two_manuals_asks_back():
    assert question_rules.device_branch(
        "Which way does the tool turn?", MANUAL_TITLES
    ) == [
        "QA100",
        "QB200",
    ]


def test_named_device_or_single_manual_does_not_ask():
    assert (
        question_rules.device_branch(
            "Which way does the QA100 tool turn?", MANUAL_TITLES
        )
        == []
    )
    assert (
        question_rules.device_branch("Which way does the tool turn?", MANUAL_TITLES[:1])
        == []
    )
    assert (
        question_rules.device_branch("Which fastener holds best?", MANUAL_TITLES) == []
    )


def test_device_question_is_asked_back_in_the_pipeline(lever):
    lever("DEVICE_CLARIFY")
    r = Retriever(
        [
            chunk(
                1,
                "Turn the depth stop clockwise for deeper setting.",
                title="Instructions QA100",
            ),
            chunk(
                2,
                "Turn the depth stop counter-clockwise for deeper setting.",
                title="Instructions QB200",
            ),
        ]
    )
    llm = Seq(reply("Clockwise [P1].", cited=("P1",)))
    res = A.ask("Which way do I turn the depth stop of the tool?", r, llm)
    assert (
        res["status"] == "clarify"
        and "QA100" in res["answer"]
        and "QB200" in res["answer"]
    )
    assert res["rule"] == "clarify:device" and llm.calls == 0


def test_device_clarify_is_silent_without_the_lever(monkeypatch):
    monkeypatch.setenv("APERTUS_DEVICE_CLARIFY", "0")
    r = Retriever(
        [
            chunk(
                1,
                "Turn the depth stop clockwise for deeper setting.",
                title="Instructions QA100",
            ),
            chunk(
                2, "Turn the depth stop counter-clockwise.", title="Instructions QB200"
            ),
        ]
    )
    llm = Seq(reply("Clockwise [P1].", cited=("P1",)))
    assert (
        A.ask("Which way do I turn the depth stop of the tool?", r, llm)["status"]
        == "answer"
    )
