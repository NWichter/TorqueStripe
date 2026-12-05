import json

from app import answer as A
from app import evidence as E
from app import qparse
from app.ingest import docmeta
from app.ingest.tables import table_rows
from app.products import build_catalogue, Catalogue
from app.rank import dedupe_languages, prefer_newest
from app.retrieval import Retriever
from app.textnorm import numbers, tokenize

from .conftest import FakeLLM


def chunk(i, text, **kw):
    base = {
        "id": f"d-{i}",
        "doc_id": "d",
        "file": "Product Sheets/02 Fasteners/ZZ-1,0_Product Sheet_EN_V3.01.pdf",
        "title": "Product Sheet ZZ-1,0",
        "doc_lang": "en",
        "version": "V3.01",
        "kind": "pdf",
        "locator": "p. 2",
        "page": 2,
        "text": text,
        "doc_type": "product_sheet",
    }
    base.update(kw)
    return base


def range_chunk():
    rows = [
        ("35", "32", "1000", "1001"),
        ("50", "47", "", "1002"),
        ("60", "57", "", "1003"),
        ("80", "75", "500", "1004"),
    ]
    lines = []
    for l, tl, pu, mn in rows:
        pu_s = f"; PU: {pu}" if pu else ""
        lines.append(
            f"Product code: ZZ-1,0×{l}. L mm: {l}; TL mm: {tl}{pu_s}; Material no.: {mn}"
        )
    return chunk(1, "Table on page 2 (Product code)\n" + "\n".join(lines), table=True)


def material_chunk():
    return chunk(
        0,
        "Material\nMaterial:\ncarbon steel, case hardened\nCorrosion protection:\nDurocoat",
        locator="p. 1",
        page=1,
    )


def make_retriever():
    return Retriever(
        [
            material_chunk(),
            range_chunk(),
            chunk(2, "Installation speed in wood 300-700 rpm.", locator="p. 5", page=5),
        ]
    )


def test_table_rows_header_value_with_merged_cells():
    grid = [
        ["Product", "Thickness", "Pull-through"],
        ["PVC", "1.5", "540 N"],
        [None, "2.0", "600 N"],
    ]
    cap, lines = table_rows(grid)
    assert lines[0] == "Product: PVC. Thickness: 1.5; Pull-through: 540 N"
    assert "Product: PVC" in lines[1]


def test_table_rows_bullet_matrix_grouped():
    grid = [
        ["Fastener", "", "System A", None],
        [None, None, "Plate X", "Plate Y"],
        ["F-1", "steel", "•", ""],
        ["F-2", "steel", "•", "•"],
    ]
    cap, lines = table_rows(grid)
    assert any("Plate X" in ln and "F-2" in ln for ln in lines)


def test_normalize_code_variants():
    n = docmeta.normalize_code
    assert n("BS-6,1") == n("BS-6.1") == n("BS6,1") == "bs6.1"
    assert n("BS-6,1×300") == n("BS-6.1x300")


def test_tokenize_splits_code_and_length_and_keeps_decimal():
    toks = tokenize("BS-6,1×300 und DT-4,8x60")
    assert "bs-6.1" in toks and "300" in toks and "dt-4.8" in toks and "60" in toks


def test_numbers_normalisation():
    assert "6" in numbers("6,0 mm") and "6.0" in numbers("6,0 mm")
    assert (
        "1000" in numbers("1 000")
        and "1000" in numbers("1'000")
        and "1000" in numbers("1.000")
    )
    assert "61" not in numbers("6.1")


def test_catalogue_variants_and_existence():
    cat = Catalogue(build_catalogue(make_retriever().chunks))
    fam = cat.families["zz1.0"]
    assert fam["reliable"] and len(fam["variants"]) == 4
    assert cat.check_variant("Gibt es die ZZ-1,0 auch in 500 mm?")["exists"] is False
    assert cat.check_variant("Material number of ZZ-1.0x50?")["exists"] is True
    miss = cat.check_variant("Does ZZ1,0×70 exist?")
    assert not miss["exists"] and [v["length"] for v in miss["nearest"]] == [50, 60, 80]
    # the packaging unit 500 is not a length
    assert cat.check_variant("Is ZZ-1,0 available in 1000 mm?")["exists"] is False
    assert [x.replace(",", ".").lower() for x in cat.invented_variants("Available as ZZ-1,0×500")] == ["zz-1.0x500"]


def test_catalogue_same_material():
    chunks = make_retriever().chunks
    other = chunk(
        10,
        "Material\nMaterial:\ncarbon steel, case hardened\n",
        locator="p. 1",
        page=1,
        file="Product Sheets/02 Fasteners/YY-2,0_Product Sheet_EN_V3.01.pdf",
        title="Product Sheet YY-2,0",
        id="e-0",
        doc_id="e",
    )
    cat = Catalogue(build_catalogue(chunks + [other]))
    facts = cat.material_facts("Do ZZ-1,0 and YY-2,0 have the same material?")
    assert "identical" in facts["text"] and len(facts["chunk_ids"]) >= 2


def test_missing_variant_answers_without_llm():
    r = make_retriever()
    llm = FakeLLM("{}")
    res = A.ask("Gibt es die ZZ-1,0 auch in 500 mm?", r, llm)
    assert (res["status"], res["reason"], llm.calls) == (
        "no_answer",
        "not_in_documents",
        0,
    )
    assert "80" in res["answer"] and res["sources"] and "timings_ms" in res


def test_existing_variant_goes_to_llm_with_facts():
    r = make_retriever()
    reply = {
        "status": "answer",
        "answer": "Material number 1002 [P1].",
        "cited": [{"id": "P1", "quote": "Material no.: 1002"}],
    }
    llm = FakeLLM(json.dumps(reply))
    seen = {}
    orig = llm.chat

    def spy(messages, **kw):
        seen["u"] = messages[-1]["content"]
        return orig(messages, **kw)

    llm.chat = spy
    res = A.ask("What is the material number of ZZ-1,0x50?", r, llm)
    assert "Catalogue facts" in seen["u"] and "1002" in seen["u"]
    assert res["status"] == "answer" and res["evidence"]["level"] in (
        "verified",
        "supported",
        "limited",
    )


def test_question_numbers_are_not_evidence():
    r = make_retriever()
    reply = {
        "status": "answer",
        "answer": "ZZ-1,0 hat die Materialnummer 4711 [P1].",
        "cited": ["P1"],
    }
    res = A.ask(
        "Welche Materialnummer hat ZZ-1,0 mit 4711 mm?", r, FakeLLM(json.dumps(reply))
    )
    assert res["status"] == "no_answer" and "4711" in res["downgraded"]


def test_harmless_numbers_do_not_downgrade():
    ev = ["Speed in wood 300-700 rpm. Use 2 batteries of 18 V."]
    assert (
        A.unsupported_numbers("1. In Holz 300-700 U/min [P1]. 2 Akkus mit 18 V.", ev)
        == []
    )
    assert A.unsupported_numbers("Es sind 7 mm.", ev) == ["7"]


def test_unit_binding_flags_packaging_unit_as_length():
    ev = ["Table\nProduct code: ZZ-1,0×80. L mm: 80; PU: 500; Material no.: 1004"]
    assert A.unbound_lengths("Länge 500 mm.", ev) == ["500"]
    assert A.unbound_lengths("Länge 80 mm.", ev) == []


def test_split_parts_and_price_split():
    p = qparse.split_parts(
        "Bis zu welcher Länge gibt es die ZZ-1,0 und welche Materialnummer hat die 80 mm?"
    )
    assert len(p) == 2 and p[1].startswith("welche Materialnummer")
    tech, price = qparse.price_split(
        "Which lengths are available and what do they cost?"
    )
    assert tech == ["Which lengths are available?"] and price == ["what do they cost?"]
    assert qparse.price_split("Is FM approval available for ZZ-1,0?") == (
        ["Is FM approval available for ZZ-1,0?"],
        [],
    )
    assert qparse.price_split("Was kostet die ZZ-1,0×50 pro 100 Stück?")[0] == []


def test_mixed_question_answers_technical_part_and_flags_price():
    r = make_retriever()
    reply = {
        "status": "answer",
        "answer": "Lengths 35 to 80 mm [P1].",
        "cited": [{"id": "P1", "quote": "L mm: 35"}],
    }
    res = A.ask(
        "Which lengths does ZZ-1,0 have and what does it cost?",
        r,
        FakeLLM(json.dumps(reply)),
    )
    assert res["status"] == "answer" and "web shop" in res["answer"]


def test_multi_part_prompt_lists_parts_and_states_missing_part():
    r = make_retriever()
    seen = {}
    reply = {
        "status": "answer",
        "answer": "Speed 300-700 rpm [P1]. Not in the documents: the drill length.",
        "cited": [{"id": "P1", "quote": "300-700 rpm"}],
    }
    llm = FakeLLM(json.dumps(reply))
    orig = llm.chat

    def spy(messages, **kw):
        seen["u"] = messages[-1]["content"]
        return orig(messages, **kw)

    llm.chat = spy
    res = A.ask(
        "What speed in wood is recommended and what is the drill length?", r, llm
    )
    assert "Parts:" in seen["u"] and "1)" in seen["u"] and "2)" in seen["u"]
    assert res["status"] == "answer"
    assert res["evidence"]["level"] == "limited"
    assert any("not answered" in x for x in res["evidence"]["reasons"])


def test_clarify_rule_lists_candidates_without_llm():
    r = make_retriever()
    llm = FakeLLM("{}")
    res = A.ask("Passt die Hülse auf unsere Schraube?", r, llm)
    assert res["status"] == "clarify" and llm.calls == 0
    res2 = A.ask("Wie lang?", r, llm)
    assert res2["status"] == "clarify"
    # named product: no rule-based clarify
    res3 = A.ask(
        "Passt die Hülse RP50n auf die ZZ-1,0?",
        r,
        FakeLLM(
            json.dumps(
                {"status": "no_answer", "answer": "Nein.", "reason": "not_in_documents"}
            )
        ),
    )
    assert res3["status"] != "clarify"


def test_evidence_levels():
    src = [{"title": "T", "locator": "p. 1", "highlight_mode": "exact"}]
    ch = [
        {
            "id": "x",
            "doc_type": "product_sheet",
            "title": "T",
            "locator": "p. 1",
            "text": "",
        }
    ]
    assert E.assess(src, ch, conflicts=[])["level"] == "verified"
    assert (
        E.assess([{**src[0], "highlight_mode": "fallback"}], ch, conflicts=[])["level"]
        == "supported"
    )
    assert (
        E.assess(src, ch, conflicts=[], numbers_outside_sentences=["300"])["level"]
        == "supported"
    )
    assert (
        E.assess(
            [{**src[0], "highlight_mode": "fuzzy"}],
            ch,
            conflicts=[],
            numbers_outside_sentences=["300"],
        )["level"]
        == "limited"
    )
    assert E.assess(src, ch, conflicts=[], unanswered_parts=True)["level"] == "limited"
    assert (
        E.assess(src, [{**ch[0], "via": "apertus-vision"}], conflicts=[])["level"]
        == "limited"
    )
    assert (
        E.assess(src, [{**ch[0], "doc_type": "transcript"}], conflicts=[])["level"]
        == "limited"
    )
    assert (
        E.assess(
            [
                {
                    **src[0],
                    "newer_version": {"title": "T", "version": "V4", "locator": "p. 1"},
                }
            ],
            ch,
            conflicts=[],
        )["level"]
        == "limited"
    )
    conf = [
        {
            "product": "P",
            "attribute": "length",
            "status": "confirmed",
            "locations": [
                {"chunk_id": "x", "value": "5 mm", "title": "T", "locator": "p. 1"},
                {"chunk_id": "y", "value": "6 mm", "title": "U", "locator": "p. 2"},
            ],
        }
    ]
    assert E.assess(src, ch, conflicts=conf)["level"] == "conflicting"


def test_two_cited_passages_disagree_on_same_row_attribute():
    a = {
        "id": "a",
        "title": "A",
        "locator": "p. 1",
        "table": True,
        "text": "Table\nProduct code: Q-1. L mm: 50; PU: 100",
    }
    b = {
        "id": "b",
        "title": "B",
        "locator": "p. 2",
        "table": True,
        "text": "Table\nProduct code: Q-1. L mm: 55; PU: 100",
    }
    reasons = E.find_conflicts([a, b], [])
    assert reasons and "different values" in reasons[0]


def test_dedupe_language_copies_prefers_question_language():
    de = chunk(
        1,
        "Länge 35 mm Material 2654925 PU 1000",
        doc_lang="de",
        language_group_id="g",
        id="g-de",
    )
    en = chunk(
        2,
        "Length 35 mm Material 2654925 PU 1000",
        doc_lang="en",
        language_group_id="g",
        id="g-en",
    )
    out = dedupe_languages([(en, 2.0), (de, 1.0)], "de")
    assert [c["id"] for c, _ in out] == ["g-de"]
    out = dedupe_languages([(en, 2.0), (de, 1.0)], "fr")
    assert [c["id"] for c, _ in out] == ["g-en"]


def test_prefer_newest_version_substitutes_same_page():
    old = chunk(1, "Value 5", version="V1", language_group_id="g", id="o-1", doc_id="o")
    new = chunk(2, "Value 6", version="V2", language_group_id="g", id="n-1", doc_id="n")
    r = Retriever([old, new])
    hits, newer = prefer_newest([(old, 1.0)], r)
    assert [c["id"] for c, _ in hits] == ["n-1"]
    only_page3 = chunk(
        3,
        "Other",
        version="V2",
        language_group_id="g",
        id="n-2",
        doc_id="n",
        locator="p. 3",
        page=3,
    )
    r2 = Retriever([old, only_page3])
    hits2, newer2 = prefer_newest([(old, 1.0)], r2)
    assert hits2[0][0]["id"] == "o-1" and newer2["o-1"]["version"] == "V2"


def test_docmeta_types_versions_groups():
    assert (
        docmeta.doc_type(
            "Product Sheets/02 Fasteners/X_Product Sheet_EN_V3.01.pdf", "pdf"
        )
        == "product_sheet"
    )
    assert (
        docmeta.doc_type("DoPs/Fasteners/X_Declaration of Performance.pdf", "pdf")
        == "dop"
    )
    assert docmeta.doc_type("FR Infos/2016/a.transcript.srt", "srt") == "transcript"
    assert docmeta.parse_date("ETA 99-0001-v2-2026-04-14") == "2026-04-14"
    assert docmeta.language_group("ETA/X_EN_V1.pdf") == docmeta.language_group(
        "ETA/X_DE_V2.pdf"
    )
    assert docmeta.version_sort_key("V3.01", None) > docmeta.version_sort_key(
        "V3.0", None
    )


def test_timings_present():
    r = make_retriever()
    reply = {
        "status": "answer",
        "answer": "300-700 rpm [P1].",
        "cited": [{"id": "P1", "quote": "300-700 rpm"}],
    }
    res = A.ask("Speed in wood?", r, FakeLLM(json.dumps(reply)))
    t = res["timings_ms"]
    assert set(t) >= {"translate", "retrieve", "llm", "validate", "total"}
