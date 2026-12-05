from types import SimpleNamespace

from app import answer


def test_vision_body_marks_printed_text_and_description():
    c = {
        "kind": "image",
        "via": "apertus-vision",
        "text": "PRESS\nFIT\nImage shows: A wooden board.",
    }
    out = answer.vision_body(c)
    assert "Text printed in the image:\nPRESS\nFIT" in out
    assert "Description of the picture: A wooden board." in out
    empty = answer.vision_body(
        {"kind": "image", "text": "No visible text.\nImage shows: a plate."}
    )
    assert "Text printed" not in empty and "a plate" in empty
    scan = answer.vision_body(
        {"kind": "pdf", "via": "apertus-vision", "text": "Matiere: INOX A5"}
    )
    assert "scanned page" in scan and "INOX A5" in scan


def test_doc_context_takes_preceding_cells_of_the_same_docx():
    chunks = [
        {
            "id": "d-0",
            "kind": "docx",
            "text": "Patent Situation\nWe have protected the sleeve tip.",
        },
        {"id": "d-1", "kind": "docx", "text": "Patent Number"},
        {"id": "d-2", "kind": "docx", "text": "Countries\nP0685EP"},
        {"id": "e-0", "kind": "pdf", "text": "other"},
    ]
    r = SimpleNamespace(chunks=chunks, by_id=None)
    ctx = answer.doc_context(chunks[2], r)
    assert ctx.startswith("Patent Situation") and "Patent Number" in ctx
    assert answer.doc_context(chunks[0], r) == ""


def test_srt_first_drops_txt_copy_of_a_found_srt():
    srt = ({"title": "T.transcript", "kind": "srt"}, 1.0)
    txt = ({"title": "T.transcript", "kind": "txt"}, 2.0)
    other = ({"title": "U.transcript", "kind": "txt"}, 0.5)
    assert answer.srt_first([txt, srt, other]) == [srt, other]


def test_force_binding_column_units():
    ev = [
        "Membrane Thickness / (mm): 1.8; Limited / Pull-through Design Value / (N): 800; Comments: Limited to 500 N"
    ]
    assert answer.force_binding("It holds 1,8 kN.", ev) == ([], ["1,8 kN"])
    assert answer.force_binding("Limited to 800 N, by agreement 500 N.", ev) == ([], [])
    assert answer.force_binding("1.8 kN", ["Fmax 1800 N"]) == ([], [])
    assert answer.force_binding("600 N", ["value 600 in the table"]) == (["600 N"], [])


def test_thousands_separator_is_one_number():
    assert (
        answer.unsupported_numbers("12'000 pieces per palette", ["18'000 → 12'000"])
        == []
    )


def test_variant_question_without_length_needs_clarify():
    fam = {"name": "BS-6,1", "reliable": True, "variants": [{"length": 35.0}, {"length": 80.0}]}
    cat = SimpleNamespace(mentioned=lambda q: [fam] if "BS-6,1" in q else [])
    assert answer.variant_without_length("Welche Materialnummer hat die BS-6,1?", cat) is fam
    assert answer.variant_without_length("Welche Materialnummer hat die BS-6,1x80?", cat) is None
    assert answer.variant_without_length("Wie lang ist die BS-6,1?", cat) is None


def test_broken_reply_json_keeps_the_answer():
    raw = '{"status": "answer", "answer": "31 countries [P1].", "cited": [{"id": "P1", "quote": "we have i think 31 countries"}, "reason": null}]\n}'
    obj = answer.answer_json(raw)
    assert obj["status"] == "answer" and obj["answer"] == "31 countries [P1]."
    assert obj["cited"] == [{"id": "P1", "quote": "we have i think 31 countries"}]
    ok = '{"status": "no_answer", "answer": "x", "cited": [], "reason": "out_of_scope"}'
    assert answer.answer_json(ok)["reason"] == "out_of_scope"
    assert answer.answer_json("not json") is None
