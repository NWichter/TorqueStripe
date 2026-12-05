import openpyxl
import docx

from app.ingest import parsers


def _xlsx(tmp_path, rows, name="t.xlsx"):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Data"
    for r in rows:
        ws.append(r)
    f = tmp_path / name
    wb.save(f)
    return f


def test_xlsx_title_row_then_header_names_each_row(tmp_path):
    f = _xlsx(
        tmp_path,
        [
            ["Membrane list"],
            [],
            ["Product", "Thickness mm", "Pull-through N"],
            ["Flagon", 1.8, "Limited to 500 N"],
        ],
    )
    units = parsers.parse_xlsx(f)
    text = [u["text"] for u in units]
    assert any(
        "Product: Flagon; Thickness mm: 1.8; Pull-through N: Limited to 500 N" in t
        for t in text
    )
    assert not any("col2" in t for t in text)


def test_xlsx_multi_row_header_is_joined(tmp_path):
    f = _xlsx(
        tmp_path,
        [
            ["Product", "Size", None, "Pull-through", None],
            [None, "length", "width", "dry", "wet"],
            ["RG45", 60, 40, 700, 650],
        ],
    )
    t = parsers.parse_xlsx(f)[-1]["text"]
    assert "Size / length: 60" in t and "Size / width: 40" in t
    assert (
        "Pull-through / dry: 700" in t
        and "Pull-through / wet: 650" in t
        and "Product: RG45" in t
    )


def test_xlsx_numeric_first_data_row_is_not_a_header(tmp_path):
    f = _xlsx(tmp_path, [["Code", "Length"], ["A1", 10], ["B2", 20]])
    texts = [u["text"] for u in parsers.parse_xlsx(f)]
    assert texts == [
        "Sheet Data. Code: A1; Length: 10",
        "Sheet Data. Code: B2; Length: 20",
    ]


def test_xlsx_second_table_after_blank_row_gets_its_own_header(tmp_path):
    f = _xlsx(tmp_path, [["A", "B", "C"], [1, 2, 3], [], ["X", "Y", "Z"], [4, 5, 6]])
    texts = [u["text"] for u in parsers.parse_xlsx(f)]
    assert (
        "Sheet Data. A: 1; B: 2; C: 3" in texts
        and "Sheet Data. X: 4; Y: 5; Z: 6" in texts
    )


def test_docx_locator_has_real_paragraph_numbers_and_nearest_heading(tmp_path):
    d = docx.Document()
    d.add_paragraph("Intro text before any heading.")
    d.add_heading("Installation", 1)
    d.add_paragraph("Step one.")
    d.add_paragraph("Step two.")
    d.add_heading("Limits", 1)
    d.add_paragraph("Max 500 N.")
    f = tmp_path / "a.docx"
    d.save(f)
    locs = [u["locator"] for u in parsers.parse_docx(f)]
    assert locs[0] == "paragraph 1"
    assert locs[1] == "heading 'Installation', paragraphs 2-4"
    assert locs[2] == "heading 'Limits', paragraphs 5-6"


def test_docx_bold_short_line_acts_as_heading(tmp_path):
    d = docx.Document()
    p = d.add_paragraph()
    p.add_run("Safety notes").bold = True
    d.add_paragraph("Wear gloves.")
    f = tmp_path / "b.docx"
    d.save(f)
    assert parsers.parse_docx(f)[0]["locator"].startswith("heading 'Safety notes'")


def test_srt_and_txt_transcripts_get_no_version(tmp_path):
    f = tmp_path / "talk.srt"
    f.write_text(
        "1\n00:28:55,000 --> 00:28:58,000\nWe now use V2.1 of the system.\n",
        encoding="utf-8",
    )
    assert parsers.parse_file(f)[1]["version"] is None
    t = tmp_path / "talk.txt"
    t.write_text(
        "Version 2.1 of the talk and V3 later.\nmore text here for the file.",
        encoding="utf-8",
    )
    assert parsers.parse_file(t)[1]["version"] is None
    d = tmp_path / "Sheet_V2.1.txt"
    d.write_text("hello world text", encoding="utf-8")
    assert parsers.parse_file(d)[1]["version"] == "V2.1"


def test_xlsx_comment_with_a_unit_binds_to_that_value_and_floats_are_clean(tmp_path):
    f = _xlsx(
        tmp_path,
        [
            [
                "Name",
                "Characteristic\nValue (N)",
                "Limited Design Value (N)",
                "Comments",
            ],
            ["Premio 180", 2300.2701119999997, 800, "Limited to 500 N"],
            ["SR 1.2", 952.5747, 635.0498, "not discussed"],
        ],
    )
    a, b = [u["text"] for u in parsers.parse_xlsx(f)][-2:]
    assert (
        a
        == "Sheet Data. Name: Premio 180; Characteristic Value (N): 2300.27; Limited Design Value (N): 800 (Comments on this value: Limited to 500 N)"
    )
    assert (
        b
        == "Sheet Data. Name: SR 1.2; Characteristic Value (N): 952.57; Limited Design Value (N): 635.05; Comments: not discussed"
    )


def _sheet_pdf(tmp_path):
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()

    def put(x, y, text, bold=False, right=False):
        font = "hebo" if bold else "helv"
        if right:
            x -= pymupdf.get_text_length(text, fontname=font, fontsize=9)
        page.insert_text((x, y), text, fontname=font, fontsize=9)

    put(28, 420, "Description", bold=True)
    put(28, 432, "Self-drilling fastener for steel and timber.")
    put(28, 535, "Substrate", bold=True)
    put(160, 535, "Steel", bold=True)
    put(567, 535, "Timber", bold=True, right=True)
    put(28, 549, "Substrate thickness (t)")
    put(160, 549, "min. 0.6 mm")
    put(567, 549, "min. 18 mm", right=True)
    put(160, 563, "max. 2x1.25 mm")
    put(28, 577, "Setting depth (SD)")
    put(160, 577, "min. 20 mm")
    put(567, 577, "min. 30 mm", right=True)
    put(28, 591, "*Local conditions might require an alternative pre-drill diameter.")
    put(28, 700, "Material", bold=True)
    f = tmp_path / "Example_Product Sheet_EN_V3.01.pdf"
    doc.save(f)
    return f


def test_product_sheet_substrate_grid_binds_values_to_their_column(tmp_path):
    units = parsers.parse_pdf(_sheet_pdf(tmp_path))
    page = next(u for u in units if not u.get("table"))["text"]
    table = [u for u in units if u.get("table")]
    assert "Substrate thickness (t) — Steel: min. 0.6 mm, max. 2x1.25 mm" in page
    assert "Substrate thickness (t) — Timber: min. 18 mm" in page
    assert (
        "Setting depth (SD) — Steel: min. 20 mm\nSetting depth (SD) — Timber: min. 30 mm"
        in page
    )
    assert (
        "Note: *Local conditions might require an alternative pre-drill diameter."
        in page
    )
    assert (
        "\nmin. 18 mm" not in page
        and "Material" in page
        and "Self-drilling fastener" in page
    )
    assert page.count("Table (Substrate: Steel | Timber)") == 1 and table == []
