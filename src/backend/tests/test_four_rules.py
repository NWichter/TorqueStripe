"""Levers HIGH_NEEDS_PLAIN, SOURCE_RANK, UNASKED_VALUES, PART_CHECK. All off by default; codes and texts are made up."""

import pytest

from app import answer as A
from app import conditions, evidence, levers, partcheck, sourcerank, unasked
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


SHEET = (
    "Table on page 2 (Product code)\n"
    "Product code: ZZ-1,0×50. L mm: 50; TL mm: 47; PU: 1000; Material no.: 1000002\n"
    "Product code: ZZ-1,0×60. L mm: 60; TL mm: 57; PU: 500; Material no.: 1000003\n"
    "Product code: ZZ-1,0×80. L mm: 80; TL mm: 75; PU: 500; Material no.: 1000004"
)
CATALOGUE = (
    "Table on page 35 (Bezeichnung)\n"
    "Bezeichnung: ZZ-1,0×50. Länge L [mm]: 50; Gewindelänge TL [mm]: 47; VPE [St.]: 2.000; Art.-Nr.: 1999002\n"
    "Bezeichnung: ZZ-1,0×60. Länge L [mm]: 60; Gewindelänge TL [mm]: 57; VPE [St.]: 500; Art.-Nr.: 1000003"
)


def rank_retriever():
    return Retriever(
        [
            chunk(1, SHEET, table=True),
            chunk(
                2,
                CATALOGUE,
                table=True,
                doc_type="catalogue",
                title="Catalogue Flat Roof",
                page=35,
                locator="p. 35",
                file="Catalogue/cat.pdf",
            ),
        ]
    )


def test_defaults_follow_the_gate(monkeypatch):
    for n in ("HIGH_NEEDS_PLAIN", "SOURCE_RANK", "UNASKED_VALUES", "PART_CHECK"):
        monkeypatch.delenv(f"APERTUS_{n}", raising=False)
    assert levers.on("HIGH_NEEDS_PLAIN") and levers.on("SOURCE_RANK")
    assert not levers.on("UNASKED_VALUES") and not levers.on("PART_CHECK")


# ---- HIGH_NEEDS_PLAIN ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "Pre-drilling is required only if the sheet is thicker than 2 mm.",
        "The value applies unless a cover plate is used.",
        "The value is 15 mm. In all other cases 20 mm applies.",
        "Vorbohren ist nur wenn der Untergrund Beton ist nötig.",
        "Gilt für alle Längen, sofern kein Hartplatten-Untergrund vorliegt.",
        "Alle Größen außer der 6,3er.",
        "Seulement si la tôle est épaisse.",
        "Sinon, utiliser la version longue.",
        "Solo se la lamiera è spessa.",
        "In tutti gli altri casi vale 20 mm.",
        "With cover plate: 15 mm. Without cover plate: 20 mm.",
        "Ohne Deckplatte gilt 20 mm.",
        "The speed depends on the substrate.",
    ],
)
def test_conditional_answers_are_found(text):
    assert conditions.has_condition(text + " [P1]")


@pytest.mark.parametrize(
    "text",
    [
        "The length range is 35 to 300 mm [P1].",
        "Die Materialnummer ist 1000002 [P1].",
        "Le matériau est l'acier inoxydable [P2].",
        "Il materiale è acciaio al carbonio.",
        "The drive is T25 with a drill point.",
        "Supplied with 2 washers per pack.",
    ],
)
def test_plain_answers_are_not_conditional(text):
    assert not conditions.has_condition(text)


def sheet_ev(**kw):
    return dict(sources=[], chunks=[], **kw)


def test_a_conditional_answer_is_at_most_supported():
    ev = evidence.assess([], [], conditional=True)
    assert ev["level"] == "supported" and "condition" in ev["reasons"][0]
    assert evidence.assess([], [])["level"] == "verified"


def test_a_conditional_answer_keeps_a_lower_level():
    ev = evidence.assess([], [], conditional=True, unanswered_parts=True)
    assert ev["level"] == "limited"


def test_conditional_answer_is_medium_with_the_lever(lever):
    lever("HIGH_NEEDS_PLAIN", "CONF_LINE")
    r = Retriever([chunk(1, "The ZZ-1,0 needs pre-drilling of 5 mm in concrete.")])
    plain = reply("The pre-drill diameter is 5 mm [P1].")
    cond = reply(
        "The pre-drill diameter is 5 mm, only if the substrate is concrete [P1]."
    )
    q = "What pre-drill diameter does the ZZ-1,0 need?"
    assert A.ask(q, r, Seq(plain))["confidence_level"] == "high"
    assert A.ask(q, r, Seq(cond))["confidence_level"] == "medium"


def test_conditional_answer_is_high_without_the_lever(monkeypatch):
    monkeypatch.setenv("APERTUS_HIGH_NEEDS_PLAIN", "0")
    r = Retriever([chunk(1, "The ZZ-1,0 needs pre-drilling of 5 mm in concrete.")])
    cond = reply(
        "The pre-drill diameter is 5 mm, only if the substrate is concrete [P1]."
    )
    res = A.ask("What pre-drill diameter does the ZZ-1,0 need?", r, Seq(cond))
    assert res["confidence_level"] == "high"


# ---- SOURCE_RANK -----------------------------------------------------------------------------


def test_index_reads_sheet_and_catalogue_rows():
    idx = sourcerank.index(rank_retriever())
    art = {(e["rank"], e["value"]) for e in idx["zz1.0x50"]["article"]}
    assert art == {(0, "1000002"), (1, "1999002")}
    pu = {(e["rank"], e["value"]) for e in idx["zz1.0x50"]["pu"]}
    assert pu == {(0, "1000"), (1, "2000")}


def test_lower_ranked_value_is_a_finding():
    found = sourcerank.check(
        "The ZZ-1,0×50 has article number 1999002.", rank_retriever()
    )
    assert len(found) == 1
    assert found[0]["field"] == "article" and found[0]["sheet"]["value"] == "1000002"


def test_sheet_value_and_equal_values_are_no_finding():
    r = rank_retriever()
    assert sourcerank.check("The ZZ-1,0×50 has article number 1000002.", r) == []
    assert sourcerank.check("The ZZ-1,0×60 has article number 1000003.", r) == []
    both = "The ZZ-1,0×50 has 1000002; the catalogue lists 1999002."
    assert sourcerank.check(both, r) == []


def test_packaging_unit_of_a_lower_ranked_document():
    found = sourcerank.check("The ZZ-1,0×50 comes with VPE 2.000.", rank_retriever())
    assert [f["field"] for f in found] == ["pu"] and found[0]["sheet"][
        "value"
    ] == "1000"


def test_apply_replaces_and_names_both():
    r = rank_retriever()
    text = "The ZZ-1,0×50 has article number 1999002."
    found = sourcerank.check(text, r)
    out = sourcerank.apply(text, found, "en")
    assert "1000002" in out and out.count("1999002") == 1
    assert "catalogue" in out.lower() and "p. 35" in out
    assert "Catalogue Flat Roof" in out


def test_answer_with_lower_ranked_value_is_corrected_and_conflicting(lever):
    lever("SOURCE_RANK", "GUARDS")
    r = rank_retriever()
    wrong = reply("The ZZ-1,0×50 has article number 1999002 [P2].", cited=("P2",))
    res = A.ask("Which article number has the ZZ-1,0×50?", r, Seq(wrong))
    assert res["status"] == "answer"
    assert "1000002" in res["answer"]
    assert res["evidence"]["level"] == "conflicting"
    assert res["levers_fired"] == ["SOURCE_RANK"]
    assert {s["doc_type"] for s in res["sources"]} == {"product_sheet", "catalogue"}


def test_source_rank_is_silent_without_the_lever(monkeypatch):
    monkeypatch.setenv("APERTUS_SOURCE_RANK", "0")
    wrong = reply("The ZZ-1,0×50 has article number 1999002 [P2].", cited=("P2",))
    res = A.ask("Which article number has the ZZ-1,0×50?", rank_retriever(), Seq(wrong))
    assert "1999002" in res["answer"] and "levers_fired" not in res


# ---- UNASKED_VALUES --------------------------------------------------------------------------

EVIDENCE = SHEET


def test_unasked_article_number_of_another_row_is_dropped():
    r = rank_retriever()
    cat = load_catalogue(r)
    text = "The ZZ-1,0×50 is 50 mm long (article number 1000003) [P1]."
    out, dropped = unasked.drop(text, "How long is the ZZ-1,0×50?", EVIDENCE, r, cat)
    assert dropped and "1000003" not in out
    assert out == "The ZZ-1,0×50 is 50 mm long [P1]."


def test_unasked_packaging_unit_not_in_the_row_is_dropped():
    r = rank_retriever()
    out, dropped = unasked.drop(
        "The ZZ-1,0×50 is 50 mm long, VPE 500 [P1].",
        "How long is the ZZ-1,0×50?",
        EVIDENCE,
        r,
    )
    assert dropped and "VPE" not in out


def test_unasked_value_without_evidence_is_dropped():
    r = rank_retriever()
    out, dropped = unasked.drop(
        "The ZZ-1,0×50 is 50 mm long; Art.-Nr. 7654321.",
        "How long is the ZZ-1,0×50?",
        EVIDENCE,
        r,
    )
    assert dropped and out == "The ZZ-1,0×50 is 50 mm long."


def test_correct_unasked_values_stay():
    r = rank_retriever()
    cat = load_catalogue(r)
    text = "The ZZ-1,0×50 is 50 mm long (Art.-Nr. 1000002, VPE 1000)."
    out, dropped = unasked.drop(text, "How long is the ZZ-1,0×50?", EVIDENCE, r, cat)
    assert not dropped and out == text


def test_asked_values_are_never_dropped():
    r = rank_retriever()
    cat = load_catalogue(r)
    text = "The article number of the ZZ-1,0×50 is 1000003."
    out, dropped = unasked.drop(
        text, "What is the article number of the ZZ-1,0×50?", EVIDENCE, r, cat
    )
    assert not dropped and out == text
    text = "The ZZ-1,0×50 comes with VPE 500."
    q = "Wie hoch ist die VPE der ZZ-1,0×50?"
    assert unasked.drop(text, q, EVIDENCE, r, cat)[1] == []


def test_wrong_unasked_clause_is_cut_not_the_whole_answer(lever):
    lever("UNASKED_VALUES")
    r = rank_retriever()
    wrong = reply(
        "The ZZ-1,0×50 is 50 mm long, material number 1000003 [P1].", cited=("P1",)
    )
    res = A.ask("How long is the ZZ-1,0×50?", r, Seq(wrong))
    assert res["status"] == "answer"
    assert "1000003" not in res["answer"] and "50 mm long" in res["answer"]
    assert res["levers_fired"] == ["UNASKED_VALUES"]


def test_unasked_check_is_silent_without_the_lever(monkeypatch):
    monkeypatch.setenv("APERTUS_UNASKED_VALUES", "0")
    monkeypatch.setenv("APERTUS_ROW_CHECK", "0")
    wrong = reply(
        "The ZZ-1,0×50 is 50 mm long, material number 1000003 [P1].", cited=("P1",)
    )
    res = A.ask("How long is the ZZ-1,0×50?", rank_retriever(), Seq(wrong))
    assert "1000003" in res["answer"]


# ---- PART_CHECK ------------------------------------------------------------------------------

PARTS = [
    "Which lengths does the ZZ-1,0 come in?",
    "which material is it made of?",
]


def test_part_without_an_answer_sentence_is_reported():
    assert partcheck.unanswered(PARTS, "The lengths are 35 to 300 mm [P1].") == [
        PARTS[1]
    ]


def test_answered_parts_and_spare_sentences_are_not_reported():
    both = "The lengths are 35 to 300 mm [P1]. The material is stainless steel [P1]."
    assert partcheck.unanswered(PARTS, both) == []
    spare = "The lengths are 35 to 300 mm [P1]. Stainless steel A4 [P1]."
    assert partcheck.unanswered(PARTS, spare) == []


def test_single_part_question_is_never_reported():
    assert partcheck.unanswered(PARTS[:1], "Unrelated text about washers.") == []


def test_german_parts():
    parts = ["Welche Längen gibt es?", "wie hoch ist die Verpackungseinheit?"]
    assert partcheck.unanswered(parts, "Die Längen sind 35 bis 300 mm [P1].") == [
        parts[1]
    ]
    ok = "Die Längen sind 35 bis 300 mm [P1]. Die Verpackungseinheit ist 500 [P1]."
    assert partcheck.unanswered(parts, ok) == []


def test_missing_part_is_asked_for_once_and_capped_at_limited(lever):
    lever("PART_CHECK", "GUARDS")
    r = Retriever([chunk(1, "The ZZ-1,0 is available from 35 mm to 300 mm.")])
    only_first = reply("The lengths are 35 to 300 mm [P1].")
    second = reply(
        "The lengths are 35 to 300 mm [P1]. Not in the documents: which colour has the head."
    )
    llm = Seq(only_first, second)
    res = A.ask(
        "Which lengths does the ZZ-1,0 come in, and which colour has the head?", r, llm
    )
    assert res["status"] == "answer" and llm.calls == 2
    assert "Not in the documents: which colour has the head" in res["answer"]
    assert res["evidence"]["level"] == "limited"
    assert res["levers_fired"] == ["PART_CHECK"]


def test_second_answer_with_unsupported_number_is_ignored(lever):
    lever("PART_CHECK", "GUARDS")
    r = Retriever([chunk(1, "The ZZ-1,0 is available from 35 mm to 300 mm.")])
    first = reply("The lengths are 35 to 300 mm [P1].")
    second = reply("The lengths are 35 to 300 mm and the head is 99 mm wide [P1].")
    res = A.ask(
        "Which lengths does the ZZ-1,0 come in, and which colour has the head?",
        r,
        Seq(first, second),
    )
    assert res["answer"].startswith("The lengths are 35 to 300 mm [P1].")
    assert "99" not in res["answer"]


def test_complete_answer_is_untouched_by_part_check(lever):
    lever("PART_CHECK")
    r = Retriever(
        [chunk(1, "The ZZ-1,0 is available from 35 mm to 300 mm. Colour: grey.")]
    )
    full = reply("The lengths are 35 to 300 mm. The head colour is grey [P1].")
    res = A.ask(
        "Which lengths does the ZZ-1,0 come in, and which colour has the head?",
        r,
        Seq(full),
    )
    assert "Not in the documents" not in res["answer"] and "levers_fired" not in res


def test_german_compounds_and_shared_context_words():
    parts = ["Welche Drehzahl gilt je Untergrund?", "Wie tief min. setzen?"]
    text = "Die Drehzahl liegt bei 300 U/min [P1]. Die minimale Setztiefe beträgt 20 mm [P1]."
    assert partcheck.unanswered(parts, text) == []
    only_speed = "Die Drehzahl liegt bei 300 U/min für jeden Untergrund [P1]."
    assert partcheck.unanswered(parts, only_speed) == [parts[1]]


def test_italian_codes_are_asked_for():
    r = rank_retriever()
    cat = load_catalogue(r)
    q = "Quali combinazioni vanno bene e che codici articolo hanno?"
    text = "La ZZ-1,0×50 ha il codice articolo 1000003."
    assert unasked.drop(text, q, EVIDENCE, r, cat)[1] == []


def test_check_instruction_is_no_condition():
    assert not conditions.has_condition("Check if the battery type is the right one.")
    assert not conditions.has_condition(
        "Prüfen Sie, ob die Batterie angeschlossen ist."
    )
    assert conditions.has_condition("The value is 5 mm if the sheet is thin.")
