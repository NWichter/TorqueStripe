"""PDF tables as row chunks: "Header: value; Header: value" with the page locator.

Uses PyMuPDF find_tables(). Merged cells come back as None (an empty cell is ''), which
tells spanning headers (None after a text) and vertical merges (None in a label column) apart.
"""

import re

MAX_CHARS = 1500
MARKS = {"•", "●", "■", "x", "X", "✓", "✔", "√", "◆", "+"}
FOOTNOTE_RE = re.compile(r"\s+\d\)$")


def _clean(v) -> str:
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def _label_cols(grid: list[list]) -> int:
    """Number of leading label columns: columns that hold text, not marks, in most body rows."""
    width = max(len(r) for r in grid)
    n = 0
    for j in range(width):
        vals = [_clean(r[j]) for r in grid[1:] if j < len(r)]
        vals = [v for v in vals if v]
        if not vals:
            break
        texty = sum(1 for v in vals if v not in MARKS and len(v) > 2)
        if (
            texty / len(vals) >= 0.8
            and sum(1 for v in vals if re.search(r"[A-Za-z]", v)) / len(vals) >= 0.8
        ):
            n += 1
        else:
            break
    return min(max(n, 1), 3, width - 1) if width > 1 else 1


def _span_pattern(row: list, start: int = 0) -> bool:
    for j in range(start, len(row) - 1):
        if _clean(row[j]) and row[j + 1] is None:
            return True
    return False


def _header_rows(grid: list[list], nlab: int) -> int:
    h = 1
    while h < len(grid) - 1:
        row = grid[h]
        blank_labels = all(not _clean(c) for c in row[:nlab]) or (
            nlab > 1 and all(c is None for c in row[1:nlab])
        )
        if _span_pattern(row, nlab) or (
            blank_labels and any(_clean(c) for c in row[nlab:])
        ):
            h += 1
        else:
            break
    return h


def _title_row(grid: list[list], nlab: int, h: int) -> int:
    """In a ruled table whose first rows label the value columns ('Hard top layer, thickness | 4,0 mm'), the row of
    column titles below them ('Fastening system | Membrane | ... | Requirement for pre-drilling') is header too."""
    top = grid[0]
    spans_labels = bool(_clean(top[0])) and nlab > 1 and all(c is None for c in top[1:nlab])
    if not spans_labels or h >= len(grid) - 1:
        return h
    row = grid[h]
    cells = [_clean(c) for c in row if c is not None and _clean(c)]
    if (
        cells
        and all(_clean(c) for c in row[:nlab])
        and all(re.search(r"[A-Za-z]{3}", c) and not re.search(r"\d", c) and c not in MARKS for c in cells)
        and all(_clean(c) for c in row[nlab:] if c is not None)
    ):
        return h + 1
    return h


def _condition(bit: str) -> str:
    """'Cover board, thickness: none' -> 'no cover board'; 'Roof board, thickness: 12,5 mm' -> 'roof board 12,5 mm'."""
    if ": " not in bit:
        return bit
    name, val = bit.split(": ", 1)
    thing = name.split(",")[0].strip()
    thing = thing[:1].lower() + thing[1:]
    return f"no {thing}" if val.strip() in ("none", "-", "–") else f"{thing} {val.strip()}"


NOTE_RE = re.compile(r"^(\*|\d\)\s|N/A\s*:|(Note|Hinweis|Remarque)\s*:)", re.I)
DASH = {"-", "–", "—"}


def table_rows(
    grid: list[list],
    geo: list[list] | None = None,
    matrix_views: bool = False,
    legend: dict[str, str] | None = None,
) -> tuple[str, list[str]] | None:
    """(caption, row lines) for one table grid, or None if it is not a usable table.

    geo: the same grid with the text of merged cells filled in from the drawn borders (see merged_cells);
    when given, body cells take their value from it (a 'No' spanning four rows and five columns is the value
    of every cell it covers), footnote rows become 'Note:' lines and rows that differ only in their last label
    but have the same values are joined.
    """
    grid = [list(r) for r in grid if r]
    if geo is not None and len(geo) != len(grid):
        geo = None
    if len(grid) < 2:
        return None
    width = max(len(r) for r in grid)
    grid = [r + [""] * (width - len(r)) for r in grid]
    if width < 2:
        return None
    nlab = _label_cols(grid)
    h = _header_rows(grid, nlab)
    if geo is not None:
        h = _title_row(grid, nlab, h)
    head, body = grid[:h], grid[h:]

    parts: list[list[str]] = [[] for _ in range(width)]
    for row in head:
        spans = _span_pattern(row, nlab)
        rowlabel = (
            _clean(row[0])
            if (
                not spans
                and nlab > 1
                and _clean(row[0])
                and all(row[j] is None for j in range(1, nlab))
            )
            else ""
        )
        last = ""
        for j in range(width):
            c = row[j]
            t = _clean(c)
            if c is None:
                t = last if (spans and j >= nlab) else ""
            elif t:
                last = t
            else:
                last = ""
            if geo is not None and t in DASH:
                t = "none"
            if j < nlab and not (spans or not rowlabel):
                continue
            if t:
                t = f"{rowlabel}: {t}" if rowlabel and j >= nlab else t
                parts[j].append(t)
    names = [" > ".join(p) for p in parts]
    lab_names = [FOOTNOTE_RE.sub("", n) for n in names[:nlab]]
    caption = "; ".join(n for n in lab_names if n)
    if not all(lab_names):
        lab_names = [""] * nlab

    lines: list[str] = []
    carry = [""] * nlab
    pending: list[list[str]] = []
    vcarry = [""] * width
    keyed: list[
        tuple[list[str], list[str]]
    ] = []  # (labels, values) per line, for joining equal rows
    for bi, row in enumerate(body):
        row = list(row)
        if geo is not None:
            first = _clean(row[0])
            if (
                first
                and NOTE_RE.match(first)
                and all(c is None or not _clean(c) for c in row[1:])
            ):
                lines.append(f"Note: {first}")
                keyed.append(([], []))
                continue
            g = geo[h + bi]
            for j in range(nlab, width):
                if g[j] is not None and not _clean(row[j]):
                    row[j] = g[j]
        for j in range(nlab, width):
            if row[j] is None:
                row[j] = vcarry[j]
            else:
                vcarry[j] = _clean(row[j])
        labs = []
        for j in range(nlab):
            c = row[j]
            if c is None:
                labs.append(carry[j])
            else:
                t = _clean(c)
                if t:
                    carry[j] = t
                    for k in range(j + 1, nlab):
                        carry[k] = carry[k] if row[k] is None else ""
                labs.append(t)
        if not any(_clean(c) for c in row[nlab:]):
            if any(labs) and nlab > 1:
                pending.append(labs)
            continue
        if pending and nlab > 1:
            same = [
                p
                for p in pending
                if p[:-1] == labs[:-1] and p[-1] and p[-1] != labs[-1]
            ]
            if same:
                labs = labs[:-1] + [", ".join([p[-1] for p in same] + [labs[-1]])]
        pending = []
        key = [
            f"{lab_names[j]}: {labs[j]}" if lab_names[j] and labs[j] else labs[j]
            for j in range(nlab)
            if labs[j]
        ]
        marks: dict[str, list[str]] = {}
        values = []
        for j in range(nlab, width):
            t = _clean(row[j])
            if not t:
                continue
            nm = names[j]
            leaf = FOOTNOTE_RE.sub("", nm.split(" > ")[-1]) if nm else f"col{j + 1}"
            if t in MARKS:
                prefix = " > ".join(
                    FOOTNOTE_RE.sub("", x) for x in nm.split(" > ")[:-1]
                )
                marks.setdefault(prefix, []).append(leaf)
            else:
                bits = nm.split(" > ") if nm else [f"col{j + 1}"]
                if geo is not None and len(bits) > 1 and all(": " in b for b in bits[:-1]):
                    # "Requirement for pre-drilling of cover board with cover board 6,0 mm, no roof board: No"
                    cond = ", ".join(_condition(b) for b in bits[:-1])
                    values.append(f"{bits[-1]} with {cond}: {t}")
                    continue
                ctx = f" ({'; '.join(bits[:-1])})" if len(bits) > 1 else ""
                values.append(f"{bits[-1]}: {t}{ctx}")
        for prefix, leaves in marks.items():
            values.append(
                f"{prefix} > {', '.join(leaves)}" if prefix else ", ".join(leaves)
            )
        if geo is not None and key and values and keyed and keyed[-1][1] == values:
            prev = keyed[-1][0]
            if (
                nlab >= 2
                and len(prev) == len(labs)
                and prev[:-1] == labs[:-1]
                and prev[-1]
                and labs[-1]
            ):
                # same values for 'Carbon steel' and 'Stainless steel': one line naming both
                labs = prev[:-1] + [prev[-1] + ", " + labs[-1]]
                key = [
                    f"{lab_names[j]}: {labs[j]}"
                    if lab_names[j] and labs[j]
                    else labs[j]
                    for j in range(nlab)
                    if labs[j]
                ]
                lines.pop()
                keyed.pop()
        if key and values:
            lines.append("; ".join(key) + ". " + "; ".join(values))
            keyed.append((labs, values))
        elif key or values:
            lines.append("; ".join(key + values))
            keyed.append(([], []))
    if not lines:
        return None
    if matrix_views:
        mv = matrix_column_lines(names, nlab, lab_names, body, width, legend or {})
        lines += mv
    return caption, lines


def matrix_column_lines(
    names: list[str],
    nlab: int,
    lab_names: list[str],
    body: list[list],
    width: int,
    legend: dict[str, str] | None = None,
) -> list[str]:
    """For a mark matrix with a deep column header (system > subsystem > type > product): one line with the
    column structure and one line per column listing the rows marked in it, grouped by the first row label.
    Answers 'what is the difference between system A and B' and 'what goes with product X' without reading
    the matrix sideways."""
    paths = [
        [FOOTNOTE_RE.sub("", b).strip() for b in names[j].split(" > ")]
        if names[j]
        else []
        for j in range(width)
    ]
    out: list[str] = []
    if any(len(p) > 5 for p in paths):
        return out  # a transposed or misread header, not system > subsystem > type > product
    # one sentence per top-level column group: "isotak® Seam fastening system — Sleeve system with Sleeve: RP48n, ..."
    tops: dict[str, dict[str, list[str]]] = {}
    for j in range(nlab, width):
        if len(paths[j]) >= 2:
            mid = " with ".join(paths[j][1:-1])
            tops.setdefault(paths[j][0], {}).setdefault(mid, []).append(paths[j][-1])
    for top, mids in tops.items():
        parts = [f"{m}: {', '.join(v)}" if m else ", ".join(v) for m, v in mids.items()]
        out.append(f"System structure — {top}: " + "; ".join(parts) + ".")
    carry = [""] * nlab
    marked: dict[int, dict[str, list[str]]] = {}
    for row in body:
        for k in range(nlab):
            c = row[k]
            if c is None:
                continue
            carry[k] = _clean(c)
            if carry[k]:
                for m in range(k + 1, nlab):
                    if row[m] is None:
                        carry[m] = ""
        for j in range(nlab, width):
            if _clean(row[j]) in MARKS:
                top = carry[0]
                mid = [x for x in carry[1:-1] if x]
                leaf = carry[-1] if nlab > 1 else top
                item = leaf + (f" ({', '.join(mid)})" if mid else "")
                marked.setdefault(j, {}).setdefault(top, []).append(item)
    head = f"{lab_names[0]} " if lab_names and lab_names[0] else ""
    for j in range(nlab, width):
        if j not in marked or not paths[j]:
            continue
        where = "; ".join(f"{top}: {', '.join(v)}" for top, v in marked[j].items())
        fn = re.search(r"\s(\d)\)$", names[j].split(" > ")[-1])
        note = (
            f" [{fn.group(1)}) {legend[fn.group(1)]}]"
            if fn and legend and fn.group(1) in legend
            else ""
        )
        out.append(
            f"Column {paths[j][-1]} ({' > '.join(paths[j][:-1])}){note} is marked for: {head}{where}"
        )
    return out


def _hborders(page, bbox) -> list[tuple[float, float, float]]:
    """Horizontal rules (y, x0, x1) drawn inside bbox: lines, hairline rectangles and the edges of stroked boxes."""
    out: list[tuple[float, float, float]] = []
    x0b, y0b, x1b, y1b = bbox
    try:
        drawings = page.get_drawings()
    except Exception:  # noqa: BLE001
        return out
    for d in drawings:
        stroked = d.get("color") is not None and "s" in (d.get("type") or "")
        for it in d.get("items", []):
            if it[0] == "l":
                a, b = it[1], it[2]
                if abs(a.y - b.y) < 1:
                    out.append(((a.y + b.y) / 2, min(a.x, b.x), max(a.x, b.x)))
            elif it[0] == "re":
                r = it[1]
                if r.height < 2 and r.width > 2:
                    out.append(((r.y0 + r.y1) / 2, r.x0, r.x1))
                elif stroked:
                    out += [(r.y0, r.x0, r.x1), (r.y1, r.x0, r.x1)]
    return [s for s in out if y0b - 2 <= s[0] <= y1b + 2 and s[2] > x0b and s[1] < x1b]


def merged_cells(page, t, body_from: int = 1) -> tuple[list[list], bool] | None:
    """The table's text grid with merged cells filled in, and whether any vertical merge was found.

    find_tables() splits a value cell that spans several rows at the row lines of the label columns: the text
    lands in one of the rows, the others come back ''. Whether two stacked cells are one is read from the
    drawing: no horizontal rule between them over their width. A cell that spans columns (None in extract())
    takes the text of the cell covering it. Only body rows (from body_from) are merged, so an empty column under
    a header never takes the header text. None when the page draws no rules (nothing to decide on)."""
    try:
        grid = [list(r) for r in t.extract()]
        rows = [r.cells for r in t.rows]
    except Exception:  # noqa: BLE001
        return None
    if len(rows) != len(grid):
        return None
    rules = _hborders(page, t.bbox)
    if len(rules) < 3:
        return None

    def ruled(y: float, x0: float, x1: float) -> bool:
        w = max(x1 - x0, 1)
        return any(
            abs(ry - y) <= 2 and min(rx1, x1) - max(rx0, x0) >= 0.5 * w
            for ry, rx0, rx1 in rules
        )

    width = max(len(r) for r in grid)
    left = [
        min((r[j][0] for r in rows if j < len(r) and r[j] is not None), default=None)
        for j in range(width)
    ]
    geo: list[list] = [[None] * width for _ in grid]
    for i, cells in enumerate(rows):
        owner = None
        for j in range(width):
            c = cells[j] if j < len(cells) else None
            if c is not None:
                geo[i][j] = _clean(grid[i][j]) if j < len(grid[i]) else ""
                owner = (c, geo[i][j])
            elif (
                owner is not None and left[j] is not None and owner[0][2] > left[j] + 1
            ):
                geo[i][j] = owner[1]
    merged = False
    for j in range(width):
        i = max(body_from, 1)
        while i < len(rows):
            c = rows[i][j] if j < len(rows[i]) else None
            if c is None:
                i += 1
                continue
            run = [i]
            k = i + 1
            while k < len(rows):
                n = rows[k][j] if j < len(rows[k]) else None
                prev = rows[run[-1]][j]
                if n is None or abs(n[0] - prev[0]) > 1.5 or abs(n[2] - prev[2]) > 1.5:
                    break
                if ruled(prev[3], prev[0], prev[2]):
                    break
                if rows[k][0] is not None:
                    # a value cell spans rows only inside one merged row label (system > membrane > material)
                    break
                run.append(k)
                k += 1
            texts = [geo[r][j] for r in run if geo[r][j]]
            if len(run) > 1 and len(texts) == 1 and j >= 1 and len(texts[0]) <= 30:
                merged = True
                for r in run:
                    geo[r][j] = texts[0]
                    # the columns this cell spans to the right carry the same text
                    for m in range(j + 1, width):
                        if (
                            m < len(rows[r])
                            and rows[r][m] is None
                            and geo[r][m] is not None
                        ):
                            geo[r][m] = texts[0]
                        elif m < len(rows[r]) and rows[r][m] is not None:
                            break
            i = run[-1] + 1
    return geo, merged


def _real_grid(grid: list[list], depth: int) -> bool:
    """A ruled table with row labels, not a layout box: at least 3 labelled body rows and most cells real
    (not None), as in the pre-drilling tables; catalogue page frames and title boxes fail this."""
    g = [list(r) for r in grid if r]
    if len(g) < 4:
        return False
    width = max(len(r) for r in g)
    labelled = sum(1 for r in g[depth:] if _clean(r[0]))
    real = sum(1 for r in g for c in r if c is not None) / (len(g) * width)
    return labelled >= 3 and real >= 0.55


def _is_mark_matrix(grid: list[list], depth: int) -> bool:
    vals = [_clean(c) for r in grid for c in r[1:] if c is not None and _clean(c)]
    return (
        depth >= 3
        and len(vals) >= 20
        and sum(v in MARKS for v in vals) >= 0.6 * len(vals)
    )


def page_tables(
    page, page_no: int, skip_band: tuple[float, float] | None = None
) -> tuple[list[dict], list[tuple[float, float, float, float]]]:
    """(table chunks, bboxes whose flat page text should be dropped) for one page.

    A table whose merged cells were resolved from the drawing, or a mark matrix with a deep column header,
    replaces its flat text in the page chunk: the flat cell list ('No / without / with / No / Yes') binds values
    to nothing and was read as the wrong row."""
    try:
        found = page.find_tables()
    except Exception:  # noqa: BLE001 - table detection is a bonus, never fatal
        return [], []
    units: list[dict] = []
    drop: list[tuple[float, float, float, float, str]] = []
    for ti, t in enumerate(found.tables, 1):
        if skip_band and t.bbox[1] < skip_band[1] and t.bbox[3] > skip_band[0]:
            continue
        try:
            grid = t.extract()
            depth = _header_depth(grid)
            mg = merged_cells(page, t, body_from=depth)
            geo = mg[0] if mg and mg[1] and _real_grid(grid, depth) else None
            views = _is_mark_matrix(grid, depth)
            res = table_rows(
                grid,
                geo=geo,
                matrix_views=views,
                legend=_legend(page) if views else None,
            )
            if geo is not None and res == table_rows(grid):
                geo = None  # the drawing changed nothing: keep the page text as it was
        except Exception:  # noqa: BLE001
            continue
        if not res:
            continue
        if geo is not None or (
            views and any(ln.startswith("System structure") for ln in res[1])
        ):
            notes = [ln for ln in res[1] if ln.startswith("Note: ")]
            drop.append((*t.bbox, "\n".join(notes)))
        units += _table_units(page_no, res)
    return units, drop


LEGEND_RE = re.compile(r"^\s*(\d)\)\s+(\S.{2,60}?)\s*$")


def _legend(page) -> dict[str, str]:
    """Footnote legend of a page ('1) For membrane and insulation securement'), by number."""
    try:
        lines = page.get_text().splitlines()
    except Exception:  # noqa: BLE001
        return {}
    out: dict[str, str] = {}
    for ln in lines:
        m = LEGEND_RE.match(ln)
        if m and m.group(1) not in out:
            out[m.group(1)] = m.group(2)
    return out


def _header_depth(grid: list[list]) -> int:
    g = [list(r) for r in grid if r]
    if len(g) < 2:
        return 0
    width = max(len(r) for r in g)
    g = [r + [""] * (width - len(r)) for r in g]
    return _header_rows(g, _label_cols(g))


def _table_units(page_no: int, res: tuple[str, list[str]]) -> list[dict]:
    """Row lines packed into chunks of at most MAX_CHARS; 'Note:' lines (footnotes such as 'Yes*', 'N/A') go
    with every chunk of the table, so a starred cell never loses its footnote."""
    caption, lines = res
    title = f"Table on page {page_no}" + (f" ({caption})" if caption else "")
    units: list[dict] = []
    structure = [ln for ln in lines if ln.startswith("System structure")]
    if structure:
        # the system structure of a matrix is its own short passage: it answers "difference between A and B"
        units.append(
            _unit(
                page_no,
                title.replace("Table on", "System structure, table on", 1),
                structure,
            )
        )
        lines = [ln for ln in lines if not ln.startswith("System structure")]
    notes = [ln[: MAX_CHARS // 3] for ln in lines if ln.startswith("Note: ")]
    rows = [ln for ln in lines if not ln.startswith("Note: ")] or notes
    if rows is notes:
        notes = []
    tail = sum(len(n) + 1 for n in notes)
    cur: list[str] = []
    size = len(title) + tail
    for ln in rows:
        ln = ln[: MAX_CHARS - 100]
        if cur and size + len(ln) > MAX_CHARS:
            units.append(_unit(page_no, title, cur + notes))
            cur, size = [], len(title) + tail
        cur.append(ln)
        size += len(ln) + 1
    if cur:
        units.append(_unit(page_no, title, cur + notes))
    return units


def _unit(page_no: int, title: str, lines: list[str]) -> dict:
    return {
        "locator": f"p. {page_no}",
        "page": page_no,
        "text": title + "\n" + "\n".join(lines),
        "table": True,
    }


HEADER_LABELS = {"substrate"}


def _join(spans: list[tuple[float, float, str]]) -> str:
    """Spans of one cell in x order; touching spans (superscripts, split glyphs) join without a space."""
    out, last = "", None
    for x0, x1, t in sorted(spans):
        out += t if last is not None and x0 - last < 1.5 else (" " if out else "") + t
        last = x1
    return out.strip()


def _page_spans(page) -> list[dict]:
    spans = []
    for b in page.get_text("dict").get("blocks", []):
        for ln in b.get("lines", []):
            for sp in ln.get("spans", []):
                t = re.sub(r"\s+", " ", sp.get("text", "")).strip()
                if t:
                    x0, y0, x1, y1 = sp["bbox"]
                    bold = (
                        bool(sp.get("flags", 0) & 16)
                        or "bold" in sp.get("font", "").lower()
                    )
                    spans.append(
                        {"x0": x0, "x1": x1, "y": y0, "y1": y1, "bold": bold, "t": t}
                    )
    return spans


def _rows(spans: list[dict], tol: float = 3.0) -> list[list[dict]]:
    rows: list[list[dict]] = []
    for sp in sorted(spans, key=lambda s: (s["y"], s["x0"])):
        if rows and sp["y"] - rows[-1][0]["y"] <= tol:
            rows[-1].append(sp)
        else:
            rows.append([sp])
    return rows


def _column(sp: dict, cols: list[dict]) -> int:
    """Column of a value span: same left or right edge as a header, else largest overlap, else nearest."""
    for k, c in enumerate(cols):
        if abs(sp["x0"] - c["x0"]) <= 3:
            return k
    for k, c in enumerate(cols):
        if abs(sp["x1"] - c["x1"]) <= 3:
            return k
    ov = [min(sp["x1"], c["x1"]) - max(sp["x0"], c["x0"]) for c in cols]
    if max(ov) > 0:
        return ov.index(max(ov))
    dist = [min(abs(sp["x0"] - c["x1"]), abs(sp["x1"] - c["x0"])) for c in cols]
    return dist.index(min(dist))


def key_value_table(page) -> dict | None:
    """The 'Substrate | Steel | Timber' grid of a product sheet (application data) read from span positions.

    find_tables() merges the header label with the first column there ('Substrate Steel') and loses
    right-aligned cells, so values ended up under the wrong column. Returns {y0, y1, text, lines} or None.
    """
    try:
        rows = _rows(_page_spans(page))
    except Exception:  # noqa: BLE001 - a bonus, never fatal
        return None
    for i, row in enumerate(rows):
        row = sorted(row, key=lambda s: s["x0"])
        first = row[0]
        if not (
            first["bold"] and first["t"].lower() in HEADER_LABELS and len(row) >= 2
        ):
            continue
        heads = [s for s in row[1:] if s["bold"]]
        if not heads or heads[0]["x0"] - first["x1"] < 20:
            continue
        cols: list[dict] = []
        for s in heads:
            if cols and s["x0"] - cols[-1]["x1"] < 1.5:
                cols[-1] = {**cols[-1], "x1": s["x1"], "t": cols[-1]["t"] + s["t"]}
            else:
                cols.append(dict(s))
        label_x, split = first["x0"], cols[0]["x0"] - 2
        names = [FOOTNOTE_RE.sub("", c["t"]).strip() for c in cols]
        body: list[tuple[str, list[list[tuple]]]] = []
        notes: list[str] = []
        last_y, y_end = first["y"], max(s["y1"] for s in row)
        for r in rows[i + 1 :]:
            r = sorted(r, key=lambda s: s["x0"])
            if r[0]["y"] - last_y > 25:
                break
            starts_left = abs(r[0]["x0"] - label_x) <= 3
            if starts_left and r[0]["bold"]:
                break
            last_y, y_end = r[0]["y"], max(y_end, *(s["y1"] for s in r))
            if notes or (
                starts_left and (r[0]["x1"] > split or r[0]["t"].startswith("*"))
            ):
                notes.append(
                    _join([(s["x0"], s["x1"], s["t"]) for s in r])
                    if len(r) == 1
                    else " ".join(s["t"] for s in r)
                )
                continue
            label = ""
            if starts_left:
                label = _join(
                    [(s["x0"], s["x1"], s["t"]) for s in r if s["x1"] <= split]
                )
                vals = [s for s in r if s["x1"] > split]
                body.append((label, [[] for _ in cols]))
            elif body:
                vals = r
            else:
                continue
            cells = body[-1][1]
            for s in vals:
                cells[_column(s, cols)].append((s["y"], s["x0"], s["x1"], s["t"]))
        if not body:
            return None
        lines = []
        for label, cells in body:
            parts = []
            for k, cell in enumerate(cells):
                if not cell:
                    continue
                by_line: dict[int, list] = {}
                for y, x0, x1, t in sorted(cell):
                    by_line.setdefault(round(y / 4), []).append((x0, x1, t))
                val = ""
                for _, v in sorted(by_line.items()):
                    t = _join(v)
                    val += (
                        (", " if re.match(r"(min|max)\.", t) else " ") + t if val else t
                    )
                parts.append(f"{names[k]}: {val}")
            if not parts and label:
                notes.insert(0, label)
            elif parts:
                # one line per cell (row label, column, value): any quoted value reads as a whole sentence
                lines += [f"{label} — {p}" if label else p for p in parts]
        if not lines:
            return None
        notes = [n for n in notes if n]
        head = f"Table ({first['t']}: {' | '.join(names)}), one line per property and {first['t'].lower()}:"
        lines = [head] + lines + [f"Note: {n}" for n in notes]
        return {
            "y0": first["y"] - 1,
            "y1": y_end + 1,
            "lines": lines,
            "text": "\n".join(lines),
        }
    return None
