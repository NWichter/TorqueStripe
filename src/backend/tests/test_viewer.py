import json

import openpyxl
import pymupdf
import pytest
from fastapi.testclient import TestClient

from app import answer as A
from app import main
from app.highlight import locate
from app.ingest import build

from .conftest import FakeLLM
from .test_upload import png_bytes

TEXT = "The BS-6,1 screw has a pull-through of 540 N in PVC membranes.\nIt needs a pilot hole of 5 mm."


@pytest.fixture
def vclient(tmp_path, monkeypatch):
    d = tmp_path / "docs"
    (d / "FR Images").mkdir(parents=True)
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Technical data", fontsize=14)
    page.insert_text(
        (72, 130),
        "The BS-6,1 screw has a pull-through of 540 N in PVC membranes.",
        fontsize=10,
    )
    page.insert_text((72, 150), "It needs a pilot hole of 5 mm.", fontsize=10)
    doc.new_page().insert_text((72, 100), "Second page", fontsize=12)
    doc.save(d / "Sheet BS-6,1.pdf")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Values"
    ws.append(["Membrane", "Pull-through"])
    for i in range(30):
        ws.append([f"M{i}", f"{500 + i} N"])
    wb.save(d / "Values.xlsx")
    (d / "notes.txt").write_text(TEXT, encoding="utf-8")
    (d / "FR Images" / "Photo_BS-6,1_high.png").write_bytes(png_bytes())
    out = tmp_path / "index"
    build(d, out, workers=1, llm=FakeLLM("Image shows: BS-6,1 screw."))
    monkeypatch.setenv("SFS_DOCS_DIR", str(d))
    monkeypatch.setenv("SFS_INDEX_DIR", str(out))
    monkeypatch.setenv("SFS_UPLOAD_DIR", str(tmp_path / "up"))
    main._state["retriever"] = None
    c = TestClient(main.app)
    chunks = {x["file"]: x for x in reversed(main.get_retriever().chunks)}
    return c, chunks


def test_pdf_page_with_yellow_highlight(vclient):
    c, ch = vclient
    cid = ch["Sheet BS-6,1.pdf"]["id"]
    r = c.get(
        f"/api/source/{cid}/page.png", params={"h": "pull-through of 540 N in PVC"}
    )
    assert r.status_code == 200 and r.content[:4] == b"\x89PNG"
    assert int(r.headers["x-highlights"]) > 0 and r.headers["x-page-count"] == "2"
    r2 = c.get(f"/api/source/{cid}/page.png", params={"page": 2})
    assert r2.headers["x-page"] == "2" and r2.headers["x-highlights"] == "0"
    assert c.get(f"/api/source/{cid}/meta").json()["pages"] == 2


def test_pdf_highlight_fallbacks(vclient):
    c, ch = vclient
    cid = ch["Sheet BS-6,1.pdf"]["id"]
    r = c.get(
        f"/api/source/{cid}/page.png",
        params={"h": "pull-through of 999 xyz 540 N in PVC membranes pilot"},
    )
    assert int(r.headers["x-highlights"]) > 0 and r.headers["x-highlight-mode"] in (
        "partial",
        "block",
    )
    r = c.get(f"/api/source/{cid}/page.png", params={"h": "zzzz qqqq"})
    assert r.headers["x-highlights"] == "0"


def test_crop(vclient):
    c, ch = vclient
    cid = ch["Sheet BS-6,1.pdf"]["id"]
    r = c.get(f"/api/source/{cid}/crop.png", params={"h": "pilot hole of 5 mm"})
    assert r.status_code == 200 and r.content[:4] == b"\x89PNG"
    assert (
        c.get(
            f"/api/source/{cid}/crop.png", params={"h": "nothing here at all"}
        ).status_code
        == 404
    )


def test_xlsx_table_and_text_and_image(vclient):
    c, ch = vclient
    x = ch["Values.xlsx"]
    t = c.get(f"/api/source/{x['id']}/table").json()
    assert t["header"] == ["Membrane", "Pull-through"]
    assert t["rows"][t["match"]][0] == x["text"].split("Membrane: ")[1].split(";")[0]
    n = ch["notes.txt"]
    tv = c.get(f"/api/source/{n['id']}/text", params={"h": "pilot hole of 5 mm"}).json()
    b = tv["blocks"][tv["highlight"]["block"]]["text"]
    assert b[tv["highlight"]["start"] : tv["highlight"]["end"]] == "pilot hole of 5 mm"
    i = ch["FR Images/Photo_BS-6,1_high.png"]
    assert (
        c.get(f"/api/source/{i['id']}/page.png").headers["content-type"] == "image/jpeg"
    )
    assert c.get("/api/source/nope/meta").status_code == 404


def test_locate_modes():
    t = "Alpha beta gamma.\nPull-through is 540 N in PVC."
    assert locate("pull-through is 540 N", t) == ("Pull-through is 540 N", "normalized")
    assert locate("Pull-through is 540 N in PVC.", t)[1] == "exact"
    assert locate("Pull-through is 54O N in PVC", t)[1] == "fuzzy"
    text, mode = locate("invented words", t, "pull-through 540")
    assert mode == "fallback" and "540" in text


def test_answer_sources_carry_highlight_and_product_image(vclient, monkeypatch):
    _, ch = vclient
    r = main.get_retriever()
    reply = {
        "status": "answer",
        "answer": "540 N for BS-6,1 [P1].",
        "cited": [{"id": "P1", "quote": "pull-through of 540 N"}],
    }
    res = A.ask("pull-through BS-6,1 PVC", r, FakeLLM(json.dumps(reply)))
    s = res["sources"][0]
    assert (
        res["status"] == "answer"
        and s["chunk_id"]
        and s["highlight"]
        and s["highlight_mode"] in ("exact", "normalized")
    )
    assert res["product_image"]["code"] == "bs-6.1"
    legacy = {"status": "answer", "answer": "540 N.", "cited": ["P1"]}
    res = A.ask("pull-through BS-6,1 PVC", r, FakeLLM(json.dumps(legacy)))
    assert "540" in res["sources"][0]["highlight"]  # QUOTE_FIX: the line with the value becomes the quote
    monkeypatch.setenv("APERTUS_QUOTE_FIX", "0")
    res = A.ask("pull-through BS-6,1 PVC", r, FakeLLM(json.dumps(legacy)))
    assert res["sources"][0]["highlight_mode"] == "fallback"


def test_highlight_box_fractions(vclient):
    c, ch = vclient
    cid = ch["Sheet BS-6,1.pdf"]["id"]
    d = c.get(
        f"/api/source/{cid}/highlight", params={"h": "pull-through of 540 N in PVC"}
    ).json()
    assert (
        d["boxes"]
        and all(0 <= v <= 1 for b in d["boxes"] for v in b)
        and d["boxes"][0][1] < d["boxes"][0][3]
    )
    assert (
        c.get(f"/api/source/{cid}/highlight", params={"page": 2}).json()["boxes"] == []
    )


ROWS = (
    "Table on page 2\n"
    "Product code: BS-6,1x35. L mm: 35; Mat. no.: 2654925\n"
    "Product code: BS-6,1x300. L mm: 300; Mat. no.: 2656413"
)


def test_locate_spacing_hyphenation_and_rows():
    t = "The screw needs a pilot hole of 18 mm and a Befesti-\ngung in 3,5 mm steel."
    assert locate("pilot hole of 18mm and a Befestigung", t)[1] == "normalized"
    hl, mode = locate("Material no. 2656413 (300)", ROWS, "Mat.-Nr. 2656413 for the 300 mm")
    assert (
        mode == "fallback"
        and hl.startswith("Product code: BS-6,1x300")
        and "2656413" in hl
    )
    long = "Intro words " + "filler " * 60 + "the torque is 12 Nm at 1800 rpm on site"
    hl, _ = locate("", long, "1800 rpm")
    assert len(hl) <= 240 and "1800 rpm" in hl


def test_find_rects_marks_row_value_or_nothing():
    from app.viewer import find_rects

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 100), "Product code   L mm   Mat. no.", fontsize=10)
    page.insert_text((72, 120), "BS-6,1x35      35     2654925", fontsize=10)
    page.insert_text((72, 140), "BS-6,1x300     300    2656413", fontsize=10)
    page.insert_text(
        (72, 200), "Pull-through values are measured in PVC membranes.", fontsize=10
    )
    rects, mode = find_rects(
        page, "Product code: BS-6,1x300. L mm: 300; Mat. no.: 2656413"
    )
    assert mode == "row" and len(rects) == 1 and 130 < rects[0].y1 < 150
    rects, mode = find_rects(page, "measured value 2656413 of the item")
    assert mode == "value" and 130 < rects[0].y1 < 150
    rects, mode = find_rects(page, "Pull-through values in PVC membranes are 999 N")
    assert rects == [] and mode == "none"


SHEET = (
    "Description\n"
    "Self-tapping fastener for concrete and steel substrates.\n"
    "Substrate\nSteel\nConcrete\n"
    "Setting depth (SD)\nmin. 25 mm\nmin. 50 mm\n"
    "Edge distance\nmin. 50 mm\n–"
)


def test_locate_moves_a_found_quote_without_the_answer_value_to_the_value():
    quote = "Self-tapping fastener for concrete and steel substrates."
    answer = "Die Setztiefe in Beton beträgt mindestens 50 mm."
    hl, mode = locate(quote, SHEET, answer)
    assert mode == "exact"
    assert hl.startswith("Setting depth (SD)") and hl.endswith("min. 50 mm")
    hl, _ = locate(quote, SHEET, "Die Setztiefe beträgt 25 mm.")
    assert hl == "min. 25 mm"
    hl, _ = locate("Edge distance", SHEET, "Der Randabstand beträgt 50 mm.")
    assert hl.startswith("Edge distance")


def test_locate_keeps_the_quote_when_it_holds_the_value_or_the_answer_words():
    quote = "Self-tapping fastener for concrete and steel substrates."
    assert locate("min. 25 mm", SHEET, "Mindestens 25 mm.")[0] == "min. 25 mm"
    answer = "It is a self-tapping fastener for concrete and steel substrates, 50 mm deep."
    assert locate(quote, SHEET, answer)[0] == quote
    assert locate(quote, SHEET, "Die Setztiefe beträgt 70 mm.")[0] == quote
