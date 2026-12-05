import json

from app import answer as A
from app import guards, qparse
from app.llm import LLMResult
from app.retrieval import Retriever

from .conftest import FakeLLM
from .test_quality import chunk, range_chunk


class Seq(FakeLLM):
    """Replies in order; keeps the last one."""

    def __init__(self, *replies):
        super().__init__("")
        self.replies = list(replies)
        self.seen = []

    def chat(self, messages, model=None, **kw):
        self.calls += 1
        self.seen.append(messages)
        r = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return LLMResult(r, 10, 5)


def reply(answer, cited=("P1",), status="answer"):
    return json.dumps(
        {"status": status, "answer": answer, "cited": list(cited), "reason": None}
    )


def test_internal_markers_are_removed():
    assert (
        guards.clean_markers("Mat.-Nr. 2656413 [P1, Catalogue facts].")
        == "Mat.-Nr. 2656413 [P1]."
    )
    assert guards.clean_markers("Wert [P1, P3, Catalogue facts]") == "Wert [P1][P3]"
    assert guards.clean_markers("Wert [Catalogue facts].") == "Wert."


def test_clarify_examples_are_not_invented():
    out = guards.strip_examples(
        "Welchen Befestiger meinen Sie (z. B. isovelte, Zika plant)?"
    )
    assert "isovelte" not in out and out.endswith("?")
    assert "Zika" not in guards.strip_examples("Which one? (for example Zika plant)")


def test_sleeve_length_without_product_is_a_clarification():
    q = qparse.underspecified("Welche Tüllenlänge brauche ich?", None, "de")
    assert q and "Tülle" in q
    assert qparse.underspecified("Welchen Befestiger brauche ich?", None, "de")
    assert qparse.underspecified("Which sleeve do I need?", None, "en")
    assert qparse.underspecified("Welche Länge hat die ZZ-1,0?", None, "de") is None


OVERVIEW = (
    "Table on page 1 (Application)\n"
    "Steel substrate; Carbon steel; BS-6,1. isotak® Seam fastening system > Sleeve system > Sleeve + stress plate > "
    "TPA50n + TPA-P-70, FI-R-20n + BSA-P-50; isoweld® Field fastening system > Sleeve system > Sleeve + stress plate > "
    "FI-R-20n + FI-P-16,0"
)


def test_family_violation_isotak_plate_in_isoweld_answer():
    bad = guards.family_violations(
        "Which sleeve and stress plate make up the isoweld sleeve system?",
        "isoweld uses FI-R-20n with FI-P-16,0 and BSA-P-50.",
        [OVERVIEW],
    )
    assert bad == ["bsa-p-50"]
    ok = guards.family_violations(
        "Which sleeve and stress plate make up the isoweld sleeve system?",
        "FI-R-20n with FI-P-16,0.",
        [OVERVIEW],
    )
    assert ok == []


DENS = (
    "Table on page 2 (Fastening system; Membrane)\n"
    "Fastening system: isoweld® full metallic system; Membrane: without; Fastener material: Carbon steel. "
    "Requirement for pre-drilling of cover board: No (Cover board, thickness: 12,7 mm; Roof board, thickness: -)"
)


def test_yes_no_contradicting_the_table_cell_is_caught():
    llm = Seq(json.dumps({"cell": "No", "verdict": "no", "conditions_unstated": []}))
    meter = A.levers.Meter()
    c = {"id": "t-1", "text": DENS, "title": "DensDeck", "locator": "p. 2"}
    q = "Muss ich bei einer 12,7 mm DensDeck-Deckplatte mit dem isoweld Vollmetallsystem vorbohren?"
    out = guards.yesno_check(llm, meter, q, "Ja, es muss vorgebohrt werden [P1].", [c])
    assert out["ok"] is False
    out = guards.yesno_check(llm, meter, q, "Nein, es ist nicht nötig [P1].", [c])
    assert out["ok"] is True
    assert (
        guards.yesno_check(llm, meter, q, "Die Platte ist 12,7 mm dick.", [c])["ok"]
        is None
    )


def retriever_with_table():
    return Retriever(
        [
            chunk(
                5,
                DENS,
                title="Hardboard pre-drilling DensDeck",
                locator="p. 2",
                page=2,
                doc_type="recommendation",
                table=True,
            )
        ]
    )


def test_end_to_end_false_yes_is_downgraded():
    llm = Seq(
        reply("Ja, die 12,7 mm DensDeck-Deckplatte muss vorgebohrt werden [P1]."),
        json.dumps({"cell": "No", "verdict": "no", "conditions_unstated": []}),
    )
    res = A.ask(
        "Muss ich bei einer 12,7 mm DensDeck-Deckplatte mit dem isoweld Vollmetallsystem vorbohren?",
        retriever_with_table(),
        llm,
    )
    assert (
        res["status"] == "no_answer"
        and "contradicts the table cell" in res["downgraded"]
    )


def test_end_to_end_alternative_article_number_is_added():
    rows = [
        "Product code: ZZ-1,0×35. L mm: 35; TL mm: 32; PU: 1000; Material no.: 1001",
        "Product code: ZZ-1,0×50. L mm: 50; TL mm: 47; Material no.: 1002",
        "Product code: ZZ-1,0×60. L mm: 60; TL mm: 57; Material no.: 1003",
        "Product code: ZZ-1,0×80. L mm: 80; TL mm: 75; PU: 500; Material no.: 1004",
    ]
    sheet = chunk(1, "Table on page 2 (Product code)\n" + "\n".join(rows), table=True)
    cat_chunk = chunk(
        7,
        "Table on page 39 (Bezeichnung)\nBezeichnung: ZZ-1,0×80. Länge L [mm]: 80; Gewindelänge TL [mm]: 75; VPE [St.]: 250; Art.-Nr.: 1247789",
        title="Flachdach-Katalog 2025",
        file="Catalogues/Katalog_DE.pdf",
        locator="p. 39",
        page=39,
        doc_type="catalogue",
        doc_lang="de",
        table=True,
    )
    r = Retriever(
        [sheet, cat_chunk, chunk(0, "Material: carbon steel", locator="p. 1", page=1)]
    )
    llm = Seq(
        reply(
            "The ZZ-1,0×80 has material number 1004 [P1, Catalogue facts].",
            cited=("P1",),
        )
    )
    res = A.ask("What is the material number of the ZZ-1,0×80?", r, llm)
    assert res["status"] == "answer"
    assert (
        "1004" in res["answer"]
        and "1247789" in res["answer"]
        and "VPE 250" in res["answer"]
    )
    assert "Catalogue facts" not in res["answer"]
    assert res["evidence"]["level"] != "verified"
    assert any("1247789" in s["quote"] or s["highlight"] for s in res["sources"])


def test_range_chunk_helper_still_valid():
    assert "ZZ-1,0" in range_chunk()["text"]


def test_range_facts_rescue_a_refusal():
    from .test_quality import make_retriever

    refusal = json.dumps(
        {
            "status": "no_answer",
            "answer": "There is no single length; lengths range from 35 to 80 mm.",
            "cited": [],
            "reason": "not_in_documents",
        }
    )
    ok = json.dumps(
        {
            "status": "answer",
            "answer": "The ZZ-1,0 is available from 35 mm to 80 mm.",
            "cited": [{"id": "Catalogue facts", "quote": "x"}],
            "reason": None,
        }
    )
    res = A.ask("How long is the ZZ-1,0?", make_retriever(), Seq(refusal, ok))
    assert res["status"] == "answer" and "35 mm" in res["answer"] and res["sources"]


def test_unparseable_reply_is_retried_without_the_detail_rule():
    from .test_quality import make_retriever

    llm = Seq("{\"status\": \"answer\", \"answer\": \"cut off", reply("From 35 mm to 80 mm [P1]."))
    res = A.ask("What lengths does ZZ-1,0 have?", make_retriever(), llm, detail="detailed")
    assert res["status"] == "answer"
    assert "Answer length: detailed" not in llm.seen[-1][-1]["content"]


def test_yes_no_check_ignores_tables_without_yes_no_cells():
    c = {"id": "t-2", "text": "Table on page 1 (Material)\nProduct: BS-6,1. Material: carbon steel; Corrosion: Durocoat", "title": "T", "locator": "p. 1"}
    assert guards.table_rows("Are BS-4,8 and BS-6,1 made of the same material?", [c]) == []
    llm = Seq(json.dumps({"verdict": "no"}))
    out = guards.yesno_check(llm, A.levers.Meter(), "Are BS-4,8 and BS-6,1 made of the same material?", "Yes, both carbon steel [P1].", [c])
    assert out["ok"] is None and llm.calls == 0


def test_two_named_brands_are_not_one_system():
    from app import guards

    texts = ["isotak® > Sleeve RP48n > BS-4,8; isoweld® > Plate FI-P-16,0 > BS-6,1. isofast® stress plates IR-82x40"]
    assert guards.asked_system("Unterschied zwischen isotak und isofast?", texts) is None
    assert guards.asked_system("Welche Tülle gehört zu isotak?", texts) == "isotak"
