"""Merged cells of pre-drilling tables and the column view of a system overview matrix."""

import pymupdf

from app.ingest import parsers
from app.ingest.tables import table_rows

X = [40, 200, 270, 360, 430, 500, 570]  # label columns: system, membrane, material; values: 3 board columns
ROW_H = 16


def _hline(page, y, x0, x1):
    page.draw_line((x0, y), (x1, y), color=(0, 0, 0), width=0.6)


def _vline(page, x, y0, y1):
    page.draw_line((x, y0), (x, y1), color=(0, 0, 0), width=0.6)


def _text(page, x, y, t):
    page.insert_text((x + 3, y + 12), t, fontsize=8)


def _predrill_pdf(tmp_path):
    """Header rows (board thickness), then two systems with two materials each:
    system A: one 'No' merged over both materials and all three columns;
    system B: per-column values merged over both materials ('No' / 'Yes' / 'Yes*'), footnote row."""
    doc = pymupdf.open()
    page = doc.new_page()
    top = 100
    ys = [top + i * ROW_H for i in range(9)]
    # header: two board rows and the label header with the spanning value header
    _text(page, X[2], ys[0], "Cover board, thickness")
    for k, t in enumerate(["6,0 mm", "12,5 mm", "-"]):
        _text(page, X[3 + k], ys[0], t)
    _text(page, X[2], ys[1], "Roof board, thickness")
    for k, t in enumerate(["-", "-", "12,5 mm"]):
        _text(page, X[3 + k], ys[1], t)
    for k, t in enumerate(["Fastening system", "Membrane", "Fastener material"]):
        _text(page, X[k], ys[2], t)
    _text(page, X[3], ys[2], "Requirement for pre-drilling")
    # body: system A rows 3-4, system B rows 5-6
    _text(page, X[0], ys[3] + 8, "isoalpha full metallic system")
    _text(page, X[1], ys[3] + 8, "without")
    _text(page, X[2], ys[3], "Carbon steel")
    _text(page, X[2], ys[4], "Stainless steel")
    _text(page, X[4], ys[3] + 8, "No")
    _text(page, X[0], ys[5] + 8, "isobeta sleeve system")
    _text(page, X[1], ys[5] + 8, "with")
    _text(page, X[2], ys[5], "Carbon steel")
    _text(page, X[2], ys[6], "Stainless steel")
    for k, t in enumerate(["No", "Yes", "Yes*"]):
        _text(page, X[3 + k], ys[5] + 8, t)
    _text(page, X[0], ys[7], "* Pre-drilling is recommended for this application.")
    # light grey fill drawn row by row under the values, as in the SFS sheets (find_tables splits merged cells there)
    for i in range(3, 7):
        page.draw_rect(pymupdf.Rect(X[3], ys[i], X[6], ys[i + 1]), color=None, fill=(0.95, 0.95, 0.95))
    # rules: full width at group borders, only the material column between the two material rows
    for i in (0, 1, 2, 3, 5, 7, 8):
        _hline(page, ys[i], X[0], X[6])
    for i in (4, 6):
        _hline(page, ys[i], X[2], X[3])
    for x in (X[0], X[6]):
        _vline(page, x, ys[0], ys[8])
    for x in (X[1], X[2]):
        _vline(page, x, ys[2], ys[7])
    _vline(page, X[3], ys[0], ys[7])
    for x in (X[4], X[5]):  # none in the spanning header row and none through system A's merged 'No'
        _vline(page, x, ys[0], ys[2])
        _vline(page, x, ys[5], ys[7])
    p = tmp_path / "predrill.pdf"
    doc.save(p)
    return p


def test_merged_value_cells_bind_to_every_row_they_cover(tmp_path):
    units = parsers.parse_pdf(_predrill_pdf(tmp_path))
    rows = "\n".join(u["text"] for u in units if u.get("table"))
    page = "\n".join(u["text"] for u in units if not u.get("table"))
    a = next(ln for ln in rows.splitlines() if "isoalpha" in ln)
    assert "Fastener material: Carbon steel, Stainless steel" in a
    assert a.count(": No") == 3 and "Yes" not in a
    b = next(ln for ln in rows.splitlines() if "isobeta" in ln)
    assert "Carbon steel, Stainless steel" in b
    assert "Requirement for pre-drilling with cover board 6,0 mm, no roof board: No" in b
    assert "Requirement for pre-drilling with no cover board, roof board 12,5 mm: Yes*" in b
    assert "Note: * Pre-drilling is recommended" in rows
    # the flat cell list ('No Yes Yes*' without rows) is no longer in the page text
    assert "isobeta" not in page and "Yes*" not in page


def test_table_rows_without_geometry_is_unchanged():
    grid = [["Product", "Thickness", "Pull-through"], ["PVC", "1.5", "540 N"], [None, "2.0", "600 N"]]
    assert table_rows(grid) == table_rows(grid, geo=None)


def test_mark_matrix_gets_column_structure_and_column_view():
    grid = [
        ["Substrate", "Material", "Fastener", "sysA Seam", None, "sysB Field"],
        [None, None, None, "Full metallic", "Sleeve", "Sleeve"],
        [None, None, None, "Plate", "Sleeve", "Sleeve + plate"],
        [None, None, None, "P-1", "S-1", "S-2 + P-2"],
    ] + [
        ["Steel", "Carbon steel", f"F-{i}", "•", "" if i % 2 else "•", "•"] for i in range(1, 9)
    ] + [["Concrete", "Carbon steel", "D-1", "", "•", "•"]]
    cap, lines = table_rows(grid, matrix_views=True)
    assert any(ln == "System structure — sysA Seam: Full metallic with Plate: P-1; Sleeve with Sleeve: S-1." for ln in lines)
    s1 = next(ln for ln in lines if ln.startswith("Column S-1"))
    assert "(sysA Seam > Sleeve > Sleeve)" in s1
    assert "Steel: F-2 (Carbon steel)" in s1 and "F-1 " not in s1 and "Concrete: D-1" in s1


class _R:
    def __init__(self, chunks):
        self.chunks = chunks


def test_system_names_get_the_structure_lines():
    from app import systems

    chunk = {
        "id": "ov-0",
        "table": True,
        "text": "System structure, table on page 1\n"
        "System structure — isofast® Seam fastening system: Full metallic system with Stress plate: IR-82×40.\n"
        "System structure — isotak® Seam fastening system: Sleeve system with Sleeve: RP50n.",
    }
    f = systems.facts("What is the difference between isofast and isotak?", _R([chunk]))
    assert f["chunk_ids"] == ["ov-0"] and "isofast® Seam fastening system: Full metallic" in f["text"]
    assert "isotak® Seam fastening system: Sleeve system" in f["text"]
    assert systems.facts("Welche Länge hat die RP50n?", _R([chunk])) is None
    assert systems.facts("Muss bei isotak vorgebohrt werden?", _R([chunk])) is None


def test_quote_without_the_answer_value_is_replaced_by_the_row_that_holds_it():
    from app.answer import align_quotes

    c = {
        "id": "x",
        "text": "Description: Self-drilling fastener for decks.\n"
        "Substrate thickness (t) — Steel: min. 0.9 mm; Wood: min. 22 mm\n"
        "Setting depth (SD) — Steel: min. 15 mm; Wood: min. 25 mm",
    }
    quotes = {"P1": "Description: Self-drilling fastener for decks."}
    st = align_quotes("The wood deck must be at least 22 mm thick [P1].", "How thick must the wood deck be for the XY-5?", {"P1": c}, quotes)
    assert st == {"P1": "replaced"} and quotes["P1"] == "Substrate thickness (t) — Steel: min. 0.9 mm; Wood: min. 22 mm"
    assert quotes["P1"] in c["text"]
    q2 = {"P1": "Substrate thickness (t) — Steel: min. 0.9 mm; Wood: min. 22 mm"}
    assert align_quotes("22 mm [P1]", "Wood thickness?", {"P1": c}, q2) == {"P1": "kept"}
    q3 = {"P1": "Description: Self-drilling fastener for decks."}
    assert align_quotes("It is self-drilling [P1].", "Is it self-drilling?", {"P1": c}, q3) == {} and q3["P1"].startswith("Description")
