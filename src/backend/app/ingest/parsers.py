"""Format parsers: each returns units {locator, page, text}."""

import re
from pathlib import Path

from ..textnorm import detect_lang
from .docmeta import build_meta
from .tables import key_value_table, page_tables

MAX_CHARS = 1800
KINDS = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".xlsx": "xlsx",
    ".xlsm": "xlsx",
    ".pptx": "pptx",
    ".srt": "srt",
    ".txt": "txt",
    ".md": "txt",
    ".csv": "txt",
}

VERSION_RE = re.compile(r"(?<![A-Za-z0-9])[Vv]\s?(\d+(?:\.\d+)+|\d+)(?![A-Za-z0-9])")
VERSION_TEXT_RE = re.compile(r"\bVersion[: ]+(\d+(?:\.\d+)*)", re.I)


def split_text(text: str, limit: int = MAX_CHARS) -> list[str]:
    """Split long text at paragraph, then sentence boundaries."""
    text = text.strip()
    if len(text) <= limit:
        return [text] if text else []
    parts, cur = [], ""
    for para in re.split(r"\n+", text):
        while len(para) > limit:
            cut = para.rfind(". ", 0, limit)
            cut = cut + 1 if cut > limit // 2 else limit
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(para[:cut].strip())
            para = para[cut:].strip()
        if len(cur) + len(para) + 1 > limit and cur:
            parts.append(cur)
            cur = para
        else:
            cur = f"{cur}\n{para}" if cur else para
    if cur:
        parts.append(cur)
    return [p for p in parts if p.strip()]


LANG_TOK = re.compile(r"^(en|de|fr|it)$", re.I)
VER_TOK = re.compile(r"^[Vv](\d+(?:\.\d+)*)$")
SHEET_RE = re.compile(r"^(?P<code>.+?)_(?P<kind>Product Sheet)$")


def meta_from_filename(path: Path) -> dict:
    """Title without trailing language/version tokens, e.g. 'Product Sheet BS-6,1'."""
    parts = re.split(r"([_ ])", path.stem)
    lang = version = None
    while len(parts) > 2:
        tok = parts[-1]
        if version is None and VER_TOK.match(tok):
            version = "V" + VER_TOK.match(tok).group(1)
        elif lang is None and LANG_TOK.match(tok) and len(parts) > 3:
            lang = tok.lower()
        else:
            break
        parts = parts[:-2]
    title = "".join(parts).strip(" |-_,")
    m = SHEET_RE.match(title)
    if m:
        title = f"{m['kind']} {m['code'].replace('.', ',')}"
    return {"title": title or path.stem, "doc_lang": lang, "version": version}


def finish_meta(meta: dict, first_text: str, detect_version: bool = True) -> dict:
    if detect_version and not meta.get("version"):
        head = first_text[:1500]
        m = VERSION_RE.search(head) or VERSION_TEXT_RE.search(head)
        if m:
            meta["version"] = "V" + m.group(1)
    if not meta.get("doc_lang"):
        meta["doc_lang"] = detect_lang(first_text)
    return meta


def page_headings(page) -> list[str]:
    """Heading-like lines of a page: clearly larger or bold short lines, in reading order."""
    try:
        d = page.get_text("dict")
    except Exception:  # noqa: BLE001 - headings are a bonus
        return []
    lines: list[tuple[float, float, bool, str]] = []
    sizes: list[float] = []
    for b in d.get("blocks", []):
        for ln in b.get("lines", []):
            spans = [sp for sp in ln.get("spans", []) if sp.get("text", "").strip()]
            if not spans:
                continue
            text = " ".join(sp["text"].strip() for sp in spans).strip()
            size = max(sp["size"] for sp in spans)
            bold = all(
                sp.get("flags", 0) & 16 or "bold" in sp.get("font", "").lower()
                for sp in spans
            )
            sizes.extend([size] * len(text))
            lines.append((ln["bbox"][1], size, bold, text))
    if not sizes:
        return []
    sizes.sort()
    body = sizes[len(sizes) // 2]
    out = []
    for _, size, bold, text in sorted(lines):
        if not 3 <= len(text) <= 80 or text.replace(" ", "").isdigit():
            continue
        if text.endswith((".", ",", ";")) or text.count(" ") > 9:
            continue
        if size >= body * 1.2 or (
            bold and size >= body * 1.0 and len(text) <= 50 and size > 7
        ):
            out.append(re.sub(r"\s+", " ", text))
    return out


def parse_pdf(path: Path) -> list[dict]:
    import pymupdf as fitz

    units = []
    heading = ""
    with fitz.open(path) as doc:
        for i, page in enumerate(doc, 1):
            blocks = [b for b in page.get_text("blocks") if b[6] == 0 and b[4].strip()]
            kv = key_value_table(page)
            band = None
            if kv:
                # the grid's flat cell text binds values to the wrong column; use the column-aware rows instead
                band = (kv["y0"], kv["y1"])
                blocks = [
                    b for b in blocks if not band[0] <= (b[1] + b[3]) / 2 <= band[1]
                ]
                blocks.append((0, kv["y0"], 0, kv["y0"], kv["text"], 0, 0))
            tables, drop = page_tables(page, i, skip_band=band)
            if drop:
                # merged-cell tables and deep mark matrices: the flat cell list binds values to no row
                blocks = [
                    b
                    for b in blocks
                    if not any(
                        x0 - 1 <= (b[0] + b[2]) / 2 <= x1 + 1
                        and y0 - 1 <= (b[1] + b[3]) / 2 <= y1 + 1
                        for x0, y0, x1, y1, _ in drop
                    )
                ]
                # the table's footnotes stay in the page text, next to the notes below the table
                blocks += [(x0, y1, x0, y1, notes, 0, 0) for x0, y0, x1, y1, notes in drop if notes]
            blocks.sort(key=lambda b: (round(b[1] / 4), b[0]))
            text = "\n".join(re.sub(r"[ \t]+", " ", b[4]).strip() for b in blocks)
            heads = page_headings(page)
            for part in split_text(text):
                pos = [(part.find(h), h) for h in heads if h in part]
                first = min(pos)[1] if pos and min(pos)[0] <= 100 else None
                cur = first or heading
                if pos:
                    heading = max(pos)[1]
                unit = {"locator": f"p. {i}", "page": i, "text": part}
                if cur:
                    unit["heading"] = cur
                    if not part.startswith(cur):
                        unit["text"] = f"Section: {cur}\n{part}"
                units.append(unit)
            # no separate table chunk for the grid: measured, a duplicate chunk crowded out other passages
            for tu in tables:
                if heading:
                    tu["heading"] = heading
                units.append(tu)
    return units


def _is_num(c: str) -> bool:
    try:
        float(c.replace(",", ".").replace("'", ""))
        return True
    except ValueError:
        return False


def _texty(cells: list[str]) -> bool:
    filled = [c for c in cells if c]
    return len(filled) >= 2 and sum(_is_num(c) for c in filled) <= 0.3 * len(filled)


def _header_names(rows: list[list[str]]) -> list[str]:
    """Column names from one header row or several: in the upper rows a blank cell continues the cell on its
    left (merged group header) where the row below has a label; names are joined as 'group / sub'."""
    width = max(len(r) for r in rows)
    grid = [r + [""] * (width - len(r)) for r in rows]
    for a in range(len(grid) - 1):
        last = ""
        for j in range(width):
            if grid[a][j]:
                last = grid[a][j]
            elif last and any(grid[b][j] for b in range(a + 1, len(grid))):
                grid[a][j] = last
    names = []
    for j in range(width):
        parts = []
        for r in grid:
            if r[j] and r[j] not in parts:
                parts.append(r[j])
        names.append(" / ".join(parts))
    return names


def _find_header(
    rows: list[tuple[int, list[str]]], start: int
) -> tuple[int, int] | None:
    """(first, last) index of the header rows at or after start, or None. The header is the first mostly
    text row with at least 40% of the widest row's filled cells; a second text row of short labels directly
    below a header with gaps (or fewer cells) is a sub header."""
    look = rows[start : start + 15]
    if not look:
        return None
    widest = max(sum(1 for c in r if c) for _, r in look)
    for k, (_, cells) in enumerate(look):
        n = sum(1 for c in cells if c)
        if _texty(cells) and n >= max(2, 0.4 * widest):
            first = start + k
            last = first
            while last - first < 2 and last + 1 < len(rows):
                nxt = rows[last + 1][1]
                top = rows[last][1]
                gaps = (
                    any(not top[a] for a in range(min(len(top), len(nxt))) if nxt[a])
                    or sum(1 for c in nxt if c) > n
                )
                short = all(len(c) <= 30 for c in nxt if c)
                if _texty(nxt) and short and gaps and sum(1 for c in nxt if c) >= 2:
                    last += 1
                else:
                    break
            return first, last
    return None


COMMENT_RE = re.compile(
    r"^(comments?|remarks?|notes?|bemerkung(en)?|kommentar(e)?|hinweis(e)?|anmerkung(en)?)\b",
    re.I,
)


def _xlsx_cell(v) -> str:
    """Cell text; floats lose binary noise (2300.2701119999997 -> 2300.27), whole floats print as integers."""
    if v is None:
        return ""
    if isinstance(v, float):
        if v.is_integer():
            return str(int(v))
        return f"{round(v, 2 if abs(v) >= 10 else 4):g}" if abs(v) < 1e15 else str(v)
    return re.sub(r"\s*\n\s*", " ", str(v)).strip()


UNIT_RE = re.compile(r"[(\[]\s*([A-Za-zµ°%/²³]+)\s*[)\]]")


def _comment_target(comment: str, value_cols: list[tuple[int, str]]) -> int | None:
    """Index of the nearest numeric column to the left whose header unit, e.g. '(N)', appears with a number in
    the comment ('Limited to 500 N'); None when the comment names no such value."""
    for k, name in reversed(value_cols):
        for unit in UNIT_RE.findall(name or ""):
            if re.search(rf"\d[\d'.,]*\s*{re.escape(unit)}(?![A-Za-z])", comment):
                return k
    return None


def parse_xlsx(path: Path) -> list[dict]:
    import openpyxl

    units = []
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            rows = []
            for r, row in enumerate(ws.iter_rows(values_only=True), 1):
                cells = [_xlsx_cell(c) for c in row]
                if any(cells):
                    rows.append((r, cells))
            names: list[str] | None = None
            skip_to = -1
            hdr = _find_header(rows, 0)
            for k, (r, cells) in enumerate(rows):
                if hdr and k == hdr[0]:
                    names = _header_names([c for _, c in rows[hdr[0] : hdr[1] + 1]])
                    skip_to = hdr[1]
                if k <= skip_to:
                    continue
                # a text row after a blank row number gap starts a new table with its own header
                if (
                    names is not None
                    and k > 0
                    and r - rows[k - 1][0] > 1
                    and _texty(cells)
                    and sum(1 for c in cells if c) >= 3
                ):
                    nh = _find_header(rows, k)
                    if nh and nh[0] == k:
                        names = _header_names([c for _, c in rows[nh[0] : nh[1] + 1]])
                        skip_to = nh[1]
                        continue
                pairs: list[str] = []
                value_cols: list[
                    tuple[int, str]
                ] = []  # (index in pairs, column name) of numeric cells
                for j, c in enumerate(cells):
                    if not c:
                        continue
                    name = (
                        names[j]
                        if names and j < len(names) and names[j]
                        else ("" if names is None else f"col{j + 1}")
                    )
                    if name and COMMENT_RE.match(name) and not _is_num(c):
                        k = _comment_target(c, value_cols)
                        if k is not None:
                            # "Limited to 500 N" in a comment column qualifies the (N) value of the same row
                            pairs[k] += f" ({name} on this value: {c})"
                            continue
                    if _is_num(c):
                        value_cols.append((len(pairs), name))
                    pairs.append(f"{name}: {c}" if name and name != c else c)
                if pairs:
                    units.append(
                        {
                            "locator": f"sheet '{ws.title}', row {r}",
                            "page": None,
                            "text": f"Sheet {ws.title}. " + "; ".join(pairs),
                        }
                    )
    finally:
        wb.close()
    return units


def parse_docx(path: Path) -> list[dict]:
    import docx
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    d = docx.Document(str(path))
    state = {"heading": "", "start": 1, "end": 1, "buf": []}
    units: list[dict] = []
    n = 0

    def flush():
        text = "\n".join(state["buf"]).strip()
        state["buf"] = []
        for part in split_text(text):
            h = state["heading"]
            span = (
                f"paragraph {state['start']}"
                if state["end"] <= state["start"]
                else f"paragraphs {state['start']}-{state['end']}"
            )
            loc = f"heading '{h}', {span}" if h else span
            units.append({"locator": loc, "page": None, "text": part})

    for child in d.element.body.iterchildren():
        tag = child.tag.rsplit("}", 1)[-1]
        if tag == "p":
            p = Paragraph(child, d)
            t = p.text.strip()
            if not t:
                continue
            n += 1
            style = (p.style.name or "").lower() if p.style is not None else ""
            bold = (
                bool(p.runs)
                and all(r.bold for r in p.runs if r.text.strip())
                and len(t) <= 80
                and not t.endswith((".", ":", ";", ","))
            )
            if style.startswith(("heading", "title", "überschrift")) or bold:
                flush()
                state["heading"], state["start"], state["end"] = t, n, n
                state["buf"] = [t]
            else:
                if not state["buf"]:
                    state["start"] = n
                state["buf"].append(t)
                state["end"] = n
        elif tag == "tbl":
            rows = [[c.text.strip() for c in r.cells] for r in Table(child, d).rows]
            if not rows:
                continue
            head = rows[0]
            body = rows[1:] or rows
            for r in body:
                n += 1
                cells = [
                    f"{head[j]}: {c}"
                    if (j < len(head) and head[j] and body is not rows)
                    else c
                    for j, c in enumerate(r)
                    if c
                ]
                if cells:
                    if not state["buf"]:
                        state["start"] = n
                    state["buf"].append("; ".join(cells))
                    state["end"] = n
    flush()
    return units


def parse_pptx(path: Path) -> list[dict]:
    from pptx import Presentation

    units = []
    prs = Presentation(str(path))
    for i, slide in enumerate(prs.slides, 1):
        lines: list[str] = []

        def walk(shapes):
            for sh in shapes:
                if hasattr(sh, "shapes"):
                    walk(sh.shapes)
                if getattr(sh, "has_text_frame", False) and sh.has_text_frame:
                    t = sh.text_frame.text.strip()
                    if t:
                        lines.append(t)
                if getattr(sh, "has_table", False) and sh.has_table:
                    for r in sh.table.rows:
                        row = "; ".join(
                            c.text.strip() for c in r.cells if c.text.strip()
                        )
                        if row:
                            lines.append(row)

        walk(slide.shapes)
        if slide.has_notes_slide:
            nt = slide.notes_slide.notes_text_frame.text.strip()
            if nt:
                lines.append("Notes: " + nt)
        for part in split_text("\n".join(lines)):
            units.append({"locator": f"slide {i}", "page": i, "text": part})
    return units


SRT_TIME = re.compile(r"(\d+):(\d+):(\d+)[,.]\d+\s*-->")


def parse_srt(path: Path) -> list[dict]:
    raw = read_text(path)
    groups: list[tuple[str, str]] = []
    cur: list[str] = []
    cur_start, cur_t = "00:00:00", -999
    for block in re.split(r"\n\s*\n", raw):
        lines = [x.strip() for x in block.strip().splitlines() if x.strip()]
        m = next((SRT_TIME.search(x) for x in lines if "-->" in x), None)
        if not m:
            continue
        text = " ".join(x for x in lines if "-->" not in x and not x.isdigit())
        t = int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])
        if cur and t - cur_t > 60:
            groups.append((cur_start, " ".join(cur)))
            cur = []
        if not cur:
            cur_t, cur_start = t, f"{m[1].zfill(2)}:{m[2]}:{m[3]}"
        cur.append(text)
    if cur:
        groups.append((cur_start, " ".join(cur)))
    return [
        {"locator": loc, "page": None, "text": part}
        for loc, text in groups
        for part in split_text(text)
    ]


def read_text(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def parse_txt(path: Path) -> list[dict]:
    return [
        {"locator": f"section {n}", "page": None, "text": part}
        for n, part in enumerate(split_text(read_text(path)), 1)
    ]


PARSERS = {
    "pdf": parse_pdf,
    "xlsx": parse_xlsx,
    "docx": parse_docx,
    "pptx": parse_pptx,
    "srt": parse_srt,
    "txt": parse_txt,
}


class Skipped(Exception):
    def __init__(self, kind: str, reason: str, vision: bool = False):
        super().__init__(reason)
        self.kind, self.reason, self.vision = kind, reason, vision


IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".tif", ".tiff", ".bmp", ".webp"}


def parse_file(path: Path, rel: str | None = None) -> tuple[str, dict, list[dict]]:
    ext = path.suffix.lower()
    if ext in IMAGE_EXT:
        raise Skipped("image", "needs LLM key", vision=True)
    kind = KINDS.get(ext)
    if kind is None:
        raise ValueError(f"unsupported format {path.suffix or '(no extension)'}")
    units = [u for u in PARSERS[kind](path) if u["text"].strip()]
    if not units:
        raise Skipped(kind, "no text layer (scanned or empty)", vision=kind == "pdf")
    meta = finish_meta(
        meta_from_filename(path),
        units[0]["text"],
        detect_version=kind not in ("srt", "txt"),
    )
    meta.update(build_meta(rel or path.name, kind, meta, units[0]["text"]))
    return kind, meta, units
