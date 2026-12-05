"""Server-side rendering of the cited place of a source: one page, crop, table or text excerpt.

Original files are never served; only the rendered part that is needed.
"""

import re
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Response

from .config import docs_dir, upload_dir
from .ingest.parsers import KINDS, parse_file
from .ingest.vision import MAX_SIDE
from .highlight import locate, values
from .textnorm import tokenize

router = APIRouter()
_lookup = None
PAGE_DPI = 110
CROP_ZOOM = 2.0


def configure(lookup) -> None:
    """`lookup(chunk_id)` returns the chunk dict or None."""
    global _lookup
    _lookup = lookup


def chunk_and_path(chunk_id: str) -> tuple[dict, Path]:
    c = _lookup(chunk_id) if _lookup else None
    if c is None:
        raise HTTPException(404, "Unknown source.")
    root = (upload_dir() if c.get("source") == "uploaded" else docs_dir()).resolve()
    path = (root / c["file"]).resolve()
    if root not in path.parents or not path.is_file():
        raise HTTPException(404, "The original file is not available on this server.")
    return c, path


def squash(s: str) -> str:
    return " ".join((s or "").split())


TABLE_TITLE = re.compile(r"^Table on page \d+(?: \([^)]*\))?\s*")
UNIT_GAP = re.compile(r"(\d)\s+(mm|cm|m|kN|N|kg|%|°C|V|W)(?![\w])")
UNIT_TIGHT = re.compile(r"(\d)(mm|cm|m|kN|N|kg|%|°C|V|W)(?![\w])")


def variants(s: str) -> list[str]:
    """Spellings a value or phrase may have on the page: unit spacing, decimal comma or dot, x or ×."""
    out = [s]
    for v in (
        UNIT_GAP.sub(r"\1\2", s),
        UNIT_TIGHT.sub(r"\1 \2", s),
        re.sub(r"(\d),(\d)", r"\1.\2", s),
        re.sub(r"(\d)\.(\d)", r"\1,\2", s),
        s.replace("×", "x"),
        re.sub(r"(\d)x(\d)", r"\1×\2", s),
    ):
        if v not in out:
            out.append(v)
    return out


def search(page, s: str, clip=None) -> list:
    for v in variants(s):
        if len(v) < 2:
            continue
        rects = (
            page.search_for(v, clip=clip) if clip is not None else page.search_for(v)
        )
        if rects:
            return rects
    return []


def band(page, r, pad: float = 1.0):
    import pymupdf as fitz

    return fitz.Rect(page.rect.x0, r.y0 - pad, page.rect.x1, r.y1 + pad)


def has_value(page, r, vals: list[str]) -> bool:
    """A value of the highlight printed on the same line as the rectangle (or the line next to it)."""
    return any(search(page, v, clip=band(page, r, r.height)) for v in vals)


def row_cells(h: str) -> list[str]:
    """The cell values of a flattened row ("Code: X. L mm: 240; d mm: 6" -> ["X", "240", "6"])."""
    return [
        m.group(1).strip()
        for m in re.finditer(r"(?:^|[.;]\s)[^:;]{1,40}:\s*([^;]+?)(?=;|\.\s|\.?$)", h)
    ]


def specificity(cell: str) -> tuple:
    """Product codes and long numbers first: they name one row, a "-" or "50" does not."""
    core = re.sub(r"\W", "", cell)
    return (
        bool(re.search(r"\d", core)) and bool(re.search(r"[A-Za-z]", core)),
        len(core),
    )


def row_lines(page, h: str) -> list:
    """The printed table row(s) that hold the most cells of a flattened row highlight."""
    cells = list(
        dict.fromkeys(c for c in row_cells(h) if len(re.sub(r"\W", "", c)) >= 2)
    )
    if not cells:
        return []
    lines: dict = {}
    anchors = sorted(cells, key=specificity, reverse=True)[:3]
    for a in anchors:
        for r in search(page, a):
            ln = line_of(page, r)
            k = (round(ln.y0), round(ln.y1))
            if k not in lines:
                n = sum(1 for c in cells if search(page, c, clip=band(page, ln)))
                lines[k] = (n, ln, a == anchors[0])
    if not lines:
        return []
    top = max(n for n, _, _ in lines.values())
    if top < min(2, len(cells)):
        return []
    keep = [ln for n, ln, first in lines.values() if n == top or (first and n >= 2)]
    return sorted(keep, key=lambda r: r.y0)[:3]


def whole_words(page, r):
    """A hit inside a longer printed word grows to that word ("20x400" in "FI-R-20x400/BSA")."""
    import pymupdf as fitz

    out = fitz.Rect(r)
    for w in page.get_text("words"):
        wr = fitz.Rect(w[:4])
        if (
            wr.intersects(r)
            and (wr & fitz.Rect(r)).get_area() > 0.5 * fitz.Rect(r).get_area()
        ):
            out |= wr
    return out


def find_rects(page, h: str) -> tuple[list, str]:
    """Rectangles for the highlight text: full phrase, table row, word windows on a line with the value,
    the value itself, then the best block. Nothing when the highlight's value is not on the page:
    the page without a box is better than a box on the wrong place."""
    import pymupdf as fitz

    h = squash(TABLE_TITLE.sub("", squash(h)))
    if not h:
        return [], "none"
    vals = [v for v in values(h) if len(re.sub(r"\W", "", v)) >= 2]
    rects = search(page, h)
    if rects:
        return rects, "exact"
    key = row_key(h)
    if key and (lines := row_lines(page, h)):
        return lines, "row"
    if key and (hits := search(page, key)):
        return [line_of(page, r) for r in hits], "row"
    words = h.split()
    found = []
    size = 4
    for i in range(0, len(words), size):
        win = " ".join(words[i : i + size])
        if len(win) >= 6:
            found += search(page, win)
    if found and vals:
        found = [r for r in found if has_value(page, r, vals)]
    if found:
        return found, "partial"
    for v in vals:
        hits = search(page, v)
        if 0 < len(hits) <= 3 and len(re.sub(r"\W", "", v)) >= 3:
            return [whole_words(page, r) for r in hits], "value"
    want = set(tokenize(h))
    best, rect = 0, None
    for b in page.get_text("blocks"):
        if b[6] != 0:
            continue
        n = len(want & set(tokenize(b[4])))
        if n > best:
            best, rect = n, fitz.Rect(b[:4])
    if rect is not None and vals and not any(search(page, v, clip=rect) for v in vals):
        return [], "none"
    return ([rect], "block") if rect is not None and best >= 2 else ([], "none")


def open_pdf(path: Path):
    import pymupdf as fitz

    try:
        return fitz.open(path)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(422, "Cannot open the document.") from e


def page_range(c: dict, count: int) -> tuple[int, int]:
    """Pages a viewer may see: the cited page and its direct neighbours."""
    cited = min(max(int(c.get("page") or 1), 1), count)
    return max(cited - 1, 1), min(cited + 1, count)


def page_index(c: dict, page: int | None, count: int) -> int:
    lo, hi = page_range(c, count)
    if page is None:
        return min(max(int(c.get("page") or 1), 1), count)
    if not lo <= int(page) <= hi:
        raise HTTPException(403, "Only the cited page and its neighbours can be shown.")
    return int(page)


def line_of(page, r):
    """The whole printed line (table row) that a hit sits on."""
    import pymupdf as fitz

    out = fitz.Rect(r)
    mid = (r.y0 + r.y1) / 2
    for w in page.get_text("words"):
        if w[1] <= mid <= w[3]:
            out |= fitz.Rect(w[:4])
    return out


def row_key(h: str) -> str:
    """First value of a flattened table row ("Product code: TS-6,0x240. L mm: 240; ..." -> "TS-6,0x240")."""
    m = re.match(r"\s*[^:;\n]{1,40}:\s*([^;\n]+?)(?:\.\s|;|$)", h or "")
    return m.group(1).strip() if m and ";" in h else ""


def near_first(rects, gap: float = 160.0) -> list:
    """A short highlight can also hit the page title and the footer: crop only around the topmost hit."""
    y0 = min(r.y0 for r in rects)
    return sorted((r for r in rects if r.y0 - y0 < gap), key=lambda r: (r.y0, r.x0))


def mark(page, rects) -> int:
    n = 0
    for r in rects:
        try:
            page.add_highlight_annot(r)
            n += 1
        except Exception:  # noqa: BLE001 - a bad rect must not fail the render
            continue
    return n


def downscaled_image(path: Path, width: int) -> bytes:
    import pymupdf as fitz

    with fitz.open(path) as doc:
        page = doc[0]
        r = page.rect
        s = min(1.0, width / r.width, MAX_SIDE / max(r.width, r.height))
        return page.get_pixmap(matrix=fitz.Matrix(s, s), alpha=False).tobytes(
            "jpeg", jpg_quality=82
        )


@router.get("/api/source/{chunk_id}/meta")
def meta(chunk_id: str) -> dict:
    c, path = chunk_and_path(chunk_id)
    kind = c["kind"]
    pages = None
    if kind == "pdf":
        with open_pdf(path) as doc:
            pages = len(doc)
    view = (
        "pdf"
        if kind == "pdf"
        else "image"
        if kind == "image"
        else "table"
        if kind == "xlsx"
        else "text"
    )
    return {
        "chunk_id": c["id"],
        "title": c["title"],
        "file": c["file"],
        "kind": kind,
        "view": view,
        "page": c.get("page"),
        "pages": pages,
        "page_range": list(page_range(c, pages)) if pages else None,
        "locator": c["locator"],
        "via": c.get("via"),
    }


@router.get("/api/source/{chunk_id}/page.png")
def page_png(
    chunk_id: str,
    h: str = "",
    page: int | None = None,
    dpi: int = Query(PAGE_DPI, ge=60, le=200),
) -> Response:
    c, path = chunk_and_path(chunk_id)
    if c["kind"] == "image":
        return Response(downscaled_image(path, 1200), media_type="image/jpeg")
    if c["kind"] != "pdf":
        raise HTTPException(400, "Not a page-based document.")
    import pymupdf as fitz

    with open_pdf(path) as doc:
        n = page_index(c, page, len(doc))
        pg = doc[n - 1]
        rects, how = find_rects(pg, h)
        marks = mark(pg, rects)
        png = pg.get_pixmap(
            matrix=fitz.Matrix(dpi / 72, dpi / 72), annots=True
        ).tobytes("png")
        return Response(
            png,
            media_type="image/png",
            headers={
                "X-Page": str(n),
                "X-Page-Count": str(len(doc)),
                "X-Highlights": str(marks),
                "X-Highlight-Mode": how,
            },
        )


@router.get("/api/source/{chunk_id}/highlight")
def highlight_box(chunk_id: str, h: str = "", page: int | None = None) -> dict:
    """Where the highlight sits on the page, as fractions of the page size."""
    c, path = chunk_and_path(chunk_id)
    if c["kind"] != "pdf":
        return {"boxes": [], "page": None}
    with open_pdf(path) as doc:
        n = page_index(c, page, len(doc))
        pg = doc[n - 1]
        rects, how = find_rects(pg, h)
        r = pg.rect
        boxes = [
            [
                round((b.x0 - r.x0) / r.width, 4),
                round((b.y0 - r.y0) / r.height, 4),
                round((b.x1 - r.x0) / r.width, 4),
                round((b.y1 - r.y0) / r.height, 4),
            ]
            for b in rects[:20]
        ]
        return {"boxes": boxes, "page": n, "mode": how}


@router.get("/api/source/{chunk_id}/image.jpg")
def thumb(chunk_id: str, w: int = Query(320, ge=64, le=1200)) -> Response:
    c, path = chunk_and_path(chunk_id)
    if c["kind"] != "image":
        raise HTTPException(400, "Not an image.")
    return Response(downscaled_image(path, w), media_type="image/jpeg")


@router.get("/api/source/{chunk_id}/crop.png")
def crop_png(chunk_id: str, h: str = "", page: int | None = None) -> Response:
    c, path = chunk_and_path(chunk_id)
    if c["kind"] != "pdf":
        raise HTTPException(404, "No crop for this document type.")
    import pymupdf as fitz

    with open_pdf(path) as doc:
        n = page_index(c, page, len(doc))
        pg = doc[n - 1]
        rects, _ = find_rects(pg, h)
        if not rects:
            raise HTTPException(404, "Highlight not found on the page.")
        rects = near_first(rects)
        u = line_of(pg, rects[0])
        for r in rects[1:]:
            u |= line_of(pg, r)
        u = fitz.Rect(rects[0]) | u
        for r in rects[1:]:
            u |= fitz.Rect(r)
        pr = pg.rect
        clip = fitz.Rect(
            max(pr.x0, u.x0 - 36),
            max(pr.y0, u.y0 - 36),
            min(pr.x1, u.x1 + 36),
            min(pr.y1, u.y1 + 36),
        )
        if clip.height < 90:
            clip.y1 = min(pr.y1, clip.y0 + 90)
        mark(pg, rects)
        png = pg.get_pixmap(
            matrix=fitz.Matrix(CROP_ZOOM, CROP_ZOOM), clip=clip, annots=True
        ).tobytes("png")
        return Response(png, media_type="image/png", headers={"X-Page": str(n)})


def window(rows: list, match: int, span: int = 10) -> tuple[list, int]:
    lo = max(0, match - span)
    return rows[lo : match + span + 1], match - lo


@router.get("/api/source/{chunk_id}/table")
def table(chunk_id: str, h: str = "", page: int | None = None) -> dict:
    """Rows around the cited row: an XLSX sheet or a table found on the PDF page."""
    c, path = chunk_and_path(chunk_id)
    if c["kind"] == "xlsx":
        m = re.match(r"sheet '(.*)', row (\d+)$", c["locator"])
        if not m:
            raise HTTPException(404, "No row reference.")
        import openpyxl

        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            ws = wb[m[1]]
            target = int(m[2])
            header, rows, match = None, [], 0
            for r, row in enumerate(ws.iter_rows(values_only=True), 1):
                cells = ["" if v is None else str(v).strip() for v in row]
                if not any(cells):
                    continue
                if header is None:
                    header = cells
                    if r != target:
                        continue
                if abs(r - target) <= 10:
                    if r == target:
                        match = len(rows)
                    rows.append(cells)
                if r > target + 10:
                    break
        finally:
            wb.close()
        return {
            "sheet": m[1],
            "header": header or [],
            "rows": rows,
            "match": match,
            "row_number": target,
        }
    if c["kind"] != "pdf":
        raise HTTPException(404, "No table for this document type.")
    import pymupdf as fitz

    with open_pdf(path) as doc:
        n = page_index(c, page, len(doc))
        pg = doc[n - 1]
        rects, _ = find_rects(pg, h)
        if not rects:
            raise HTTPException(404, "Highlight not found on the page.")
        all_rects = rects
        rects = near_first(rects)
        u = fitz.Rect(rects[0])
        for r in rects[1:]:
            u |= fitz.Rect(r)
        try:
            tables = pg.find_tables().tables
        except Exception:  # noqa: BLE001
            tables = []
        best, best_area = None, 0.0
        for t in tables:
            inter = fitz.Rect(t.bbox) & u
            area = 0 if inter.is_empty else inter.width * inter.height
            if area > best_area:
                best, best_area = t, area
        if best is None or len(best.rows) < 2:
            raise HTTPException(404, "The highlight is not inside a table.")
        data = [[squash(x or "") for x in row] for row in best.extract()]
        # merged cells give some rows a tall bbox: each hit counts for the smallest row it lies in
        votes: dict[int, int] = {}
        for r in all_rects:
            cands = [
                (fitz.Rect(row.bbox).height, i)
                for i, row in enumerate(best.rows)
                if i > 0 and not (fitz.Rect(row.bbox) & fitz.Rect(r)).is_empty
            ]
            if cands:
                i = min(cands)[1]
                votes[i] = votes.get(i, 0) + 1
        match = max(votes, key=lambda i: (votes[i], -i)) if votes else 0
        rows, m = (data[1:61], match - 1) if match and match <= 60 else (data[1:11], -1)
        return {"sheet": None, "page": n, "header": data[0], "rows": rows, "match": m}


@router.get("/api/source/{chunk_id}/text")
def text_view(chunk_id: str, h: str = "") -> dict:
    """Neighbouring passages of a docx, pptx, txt or srt with the highlight offsets."""
    c, path = chunk_and_path(chunk_id)
    if KINDS.get(path.suffix.lower()) is None:
        raise HTTPException(404, "No text view for this document type.")
    _, _, units = parse_file(path)
    idx = int(c["id"].rsplit("-", 1)[1])
    lo = max(0, idx - 2)
    blocks = [
        {"locator": u["locator"], "text": u["text"], "current": lo + i == idx}
        for i, u in enumerate(units[lo : idx + 3])
    ]
    cur = next((b for b in blocks if b["current"]), None)
    span = None
    if cur:
        hl, _ = locate(h, cur["text"], h) if h else ("", "")
        start = cur["text"].find(hl) if hl else -1
        if start >= 0:
            span = {"block": blocks.index(cur), "start": start, "end": start + len(hl)}
    return {"title": c["title"], "blocks": blocks, "highlight": span}
