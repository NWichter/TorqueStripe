"""Reading pipeline around Apertus vision: text gate, preprocessing, tiling, structured output,
two-read consistency and vocabulary snapping. All model calls go through `llm.chat`; everything
else is deterministic image handling (Pillow) and string logic."""

import base64
import io
import json
import re
from dataclasses import dataclass, field, replace

from ..llm import extract_json

GATE_PROMPT = (
    "Is there readable text in this image (printed or handwritten: labels, numbers, a table, drawing "
    "annotations, a title block)? Reply with JSON only: "
    '{"has_text": true or false, "where": "short location of the text, or empty"}.'
)
NEUTRAL_PROMPT = (
    "Describe this image in at most two neutral sentences: shapes, colours, material layers and "
    "visible parts. It is probably a technical rendering or photo from roof construction and fastening "
    "technology. Do NOT name any tool or everyday object (screwdriver, pin, rod, handle, cabinet, "
    "caliper, device) unless it is unmistakable; write 'fastener-like element', 'cylindrical part' or "
    "'plate' instead. Do not mention text. Start with 'Image shows:'."
)
STRUCT_PROMPT = (
    "You read an image from a fastening-technology product dossier. Return ONLY one JSON object: "
    '{"has_text": true or false, "lines": [each line of text exactly as written, top to bottom], '
    '"codes": [product codes, material and article numbers, standards, dates, barcode digits as written], '
    '"description": "one neutral sentence"}. Rules: copy every character exactly; never guess a digit '
    "or letter, write [unreadable] for a character you cannot read; do not invent text; if there is no "
    'text return has_text false and an empty "lines"; the description names only what is clearly '
    "visible and never a tool or object you are unsure about."
)
TILE_PROMPT = (
    "This is a crop of a larger image. Return ONLY one JSON object: "
    '{"lines": [each line of text exactly as written, top to bottom]}. Copy every character exactly; '
    "never guess a digit or letter, write [unreadable] instead; skip words cut off at the crop border; "
    'if the crop has no text return {"lines": []}.'
)
ORIENT_PROMPT = (
    "Which rotation makes the text in this image upright? Reply with JSON only: "
    '{"rotate_clockwise": 0 or 90 or 180 or 270}.'
)

VERSION = "v2"


@dataclass(frozen=True)
class Cfg:
    gate: bool = False
    tiles: int = 1  # n x n overlapping tiles for text images; 1 = whole image only
    side: int = 1600  # longest side of the whole-image render
    tile_side: int = 1400
    pre: str = ""  # "" or "gray" (grayscale + autocontrast + unsharp mask)
    structured: bool = False
    second: str = ""  # "" | "alt" (second independent read for number agreement, same 70B model)
    snap: bool = False
    dpi: int = 150
    orient: bool = False
    tile_gate: bool = False  # ask per tile whether it holds text before transcribing it
    drop_unconfirmed: bool = False  # drop lines the second read does not confirm (kept in `unconfirmed`)
    dverify: str = ""  # with Docling text: "none" = description only, "whole" = + completeness check, "conflict" = + mark disagreeing numbers

    def tag(self) -> str:
        return VERSION + ":" + json.dumps(self.__dict__, sort_keys=True)



class VisionTimeout(RuntimeError):
    """The time budget for a file (or for the whole vision phase) is used up; cached pages stay valid."""


@dataclass
class Stats:
    calls: int = 0
    seconds: float = 0.0
    log: list = field(default_factory=list)
    deadline: float | None = None  # time.monotonic() value after which no new model call is started


# ---------------------------------------------------------------- images


def prep(im, mode: str):
    from PIL import ImageFilter, ImageOps

    if mode != "gray":
        return im
    g = ImageOps.autocontrast(im.convert("L"), cutoff=1)
    return g.filter(
        ImageFilter.UnsharpMask(radius=2, percent=120, threshold=3)
    ).convert("RGB")


def to_jpeg(im, side: int, min_side: int = 0) -> bytes:
    from PIL import Image

    w, h = im.size
    m = max(w, h)
    target = side if m > side else (min_side if min_side and m < min_side else m)
    if target != m:
        s = target / m
        im = im.resize((max(1, round(w * s)), max(1, round(h * s))), Image.LANCZOS)
    buf = io.BytesIO()
    im.convert("RGB").save(buf, "JPEG", quality=88)
    return buf.getvalue()


def tile_boxes(
    size: tuple[int, int], n: int, overlap: float = 0.15, shift: float = 0.0
):
    w, h = size
    if n <= 1:
        return [(0, 0, w, h)]
    tw, th = w / n, h / n
    ox, oy = tw * overlap, th * overlap
    boxes = []
    for j in range(n):
        for i in range(n):
            x0 = max(0, i * tw - ox + shift * tw)
            y0 = max(0, j * th - oy + shift * th)
            x1 = min(w, (i + 1) * tw + ox + shift * tw)
            y1 = min(h, (j + 1) * th + oy + shift * th)
            if x1 - x0 > 8 and y1 - y0 > 8:
                boxes.append((round(x0), round(y0), round(x1), round(y1)))
    return boxes


def rotate(im, deg: int):
    """Rotate clockwise by 90, 180 or 270 degrees."""
    from PIL import Image

    ops = {90: Image.ROTATE_270, 180: Image.ROTATE_180, 270: Image.ROTATE_90}
    return im.transpose(ops[deg]) if deg in ops else im


def load_image(path):
    from PIL import Image, ImageOps

    try:
        im = Image.open(path)
        im.load()
        return ImageOps.exif_transpose(im).convert("RGB")
    except Exception:  # noqa: BLE001 - unusual formats through PyMuPDF
        import pymupdf as fitz

        with fitz.open(path) as doc:
            pix = doc[0].get_pixmap(alpha=False)
            return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


def render_pdf_page(doc, index: int, dpi: int):
    from PIL import Image

    pix = doc[index].get_pixmap(
        matrix=__import__("pymupdf").Matrix(dpi / 72, dpi / 72), alpha=False
    )
    return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)


# ---------------------------------------------------------------- model calls


def ask(
    llm,
    jpeg: bytes,
    prompt: str,
    st: Stats,
    model: str | None = None,
    max_tokens: int = 900,
) -> str:
    import time

    url = "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
    msg = [
        {
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": url}},
            ],
        }
    ]
    if st.deadline is not None and time.monotonic() > st.deadline:
        raise VisionTimeout("vision time budget used up")
    t = time.perf_counter()
    text = llm.chat(msg, model=model, max_tokens=max_tokens, retries=4).text.strip()
    st.calls += 1
    st.seconds += getattr(llm, "last_seconds", None) or (time.perf_counter() - t)
    return text


def gate(llm, jpeg: bytes, st: Stats, model: str | None = None) -> bool:
    out = ask(llm, jpeg, GATE_PROMPT, st, model, max_tokens=80)
    d = extract_json(out)
    if d and "has_text" in d:
        v = d["has_text"]
        return v if isinstance(v, bool) else str(v).strip().lower() in ("true", "yes")
    low = out.lower()
    return not ("false" in low or low.startswith("no"))  # unclear answer: keep reading


_NOISE = re.compile(r"^\W*(no (visible )?text|none|n/?a|empty)\W*$", re.I)


def _skeleton(s: str) -> str:
    return re.sub(r"\d+", "#", s.lower())


def _last_int(s: str) -> int | None:
    m = re.findall(r"\d+", s)
    return int(m[-1]) if m else None


def clean_lines(lines, cap: int = 150) -> list[str]:
    """Drop noise, cut repetition loops (6+ lines of the same shape whose last number counts up by one,
    like "DIN ISO 965-1, 965-2, ...") and cap the length. Table rows with equal shape are kept."""
    out, run, prev = [], 0, None
    for x in lines if isinstance(lines, list) else []:
        s = str(x).strip()
        if not s or _NOISE.match(s) or s.lower() == "[unreadable]":
            continue
        counting = (
            prev is not None
            and _skeleton(s) == _skeleton(prev)
            and _last_int(s) is not None
            and _last_int(prev) is not None
            and _last_int(s) - _last_int(prev) == 1
        )
        run = run + 1 if counting else 0
        prev = s
        if run >= 5:
            continue
        out.append(s)
        if len(out) >= cap:
            break
    return out


def parse_struct(text: str) -> dict:
    d = extract_json(text)
    if not d:
        return {
            "ok": False,
            "has_text": True,
            "lines": clean_lines(text.splitlines()),
            "codes": [],
            "description": "",
        }
    ht = d.get("has_text", True)
    ht = ht if isinstance(ht, bool) else str(ht).strip().lower() in ("true", "yes")
    lines = clean_lines(d.get("lines"))
    return {
        "ok": True,
        "has_text": ht and bool(lines) or bool(lines),
        "lines": lines,
        "codes": [str(c) for c in d.get("codes") or [] if isinstance(c, (str, int))],
        "description": str(d.get("description") or "").strip(),
    }


def _key(s: str) -> str:
    return re.sub(r"[^0-9a-z]", "", s.lower())


def merge_lines(groups: list[list[str]]) -> list[str]:
    seen, out = set(), []
    for g in groups:
        for ln in g:
            k = _key(ln)
            if k and k not in seen:
                seen.add(k)
                out.append(ln)
    return out


def read_struct(llm, im, cfg: Cfg, st: Stats, model: str | None = None, shift: float = 0.0) -> dict:
    """One structured read: whole image, plus tiles when cfg.tiles > 1. Returns the parsed dict."""
    im = prep(im, cfg.pre)
    whole = parse_struct(ask(llm, to_jpeg(im, cfg.side), STRUCT_PROMPT, st, model))
    if cfg.tiles <= 1:
        return whole
    groups = []
    for box in tile_boxes(im.size, cfg.tiles, shift=shift):
        jpg = to_jpeg(im.crop(box), cfg.tile_side, min_side=900)
        if cfg.tile_gate and not gate(llm, jpg, st, model):
            continue
        groups.append(parse_struct(ask(llm, jpg, TILE_PROMPT, st, model, max_tokens=600))["lines"])
    lines = merge_lines(groups + [whole["lines"]])
    return {**whole, "lines": lines, "has_text": bool(lines)}


def confirm(a_lines: list[str], b_lines: list[str]) -> tuple[list[str], list[str]]:
    """Split read A into lines read B confirms (at least half of the 3+ char words appear in B) and the rest."""
    words = set(re.findall(r"[a-z0-9]{3,}", " ".join(b_lines).lower()))
    kept, rest = [], []
    for ln in a_lines:
        w = re.findall(r"[a-z0-9]{3,}", ln.lower())
        (kept if not w or sum(x in words for x in w) / len(w) >= 0.5 else rest).append(ln)
    return kept, rest


def read_page(llm, im, cfg: Cfg, st: Stats, vocab=None, dtext: str | None = None) -> dict:
    """Full pipeline for one image. Returns {has_text, lines, description, uncertain, possible, raw}."""
    if dtext is not None:
        r = read_page_docling(llm, im, cfg, st, dtext, vocab)
        if r is not None:
            return r
    if cfg.orient:
        deg = orientation(llm, im, st)
        if deg:
            im = rotate(im, deg)
    full = to_jpeg(prep(im, cfg.pre), cfg.side)
    if (cfg.gate or dtext is not None) and not gate(llm, full, st):  # Docling found nothing: one cheap look first
        desc = ask(llm, full, NEUTRAL_PROMPT, st, max_tokens=200)
        return {
            "has_text": False,
            "lines": [],
            "description": desc,
            "uncertain": [],
            "possible": {},
        }
    if not cfg.structured:
        raw = ask(llm, full, BASE_PROMPT, st)
        return {
            "raw": raw,
            "has_text": True,
            "lines": [],
            "description": "",
            "uncertain": [],
            "possible": {},
        }
    a = read_struct(llm, im, cfg, st)
    res = {**a, "uncertain": [], "possible": {}}
    if cfg.second and a["lines"]:
        b = read_struct(
            llm,
            im,
            replace(cfg, side=int(cfg.side * 0.75), tile_side=int(cfg.tile_side * 0.75)),
            st,
            shift=0.5,
        )
        kept, rest = confirm(a["lines"], b["lines"])
        res["unconfirmed"] = rest
        if cfg.drop_unconfirmed:
            res["lines"] = kept
        res["uncertain"] = disagreeing(res["lines"], b["lines"])
    if cfg.snap and vocab and a["lines"]:
        res["possible"] = snap(a["lines"], vocab)
    return res


BASE_PROMPT = (
    "Transcribe all text visible in this image verbatim, exactly as written: keep product codes, "
    "numbers, units and line breaks, and do not correct or guess unreadable parts (write [illegible]). "
    "Then add one short factual description starting with 'Image shows:' covering product, labels and "
    "dimensions that are visible. If there is no text, say 'No visible text.' and give only the description."
)


def orientation(llm, im, st: Stats) -> int:
    d = extract_json(ask(llm, to_jpeg(im, 900), ORIENT_PROMPT, st, max_tokens=60)) or {}
    try:
        v = int(d.get("rotate_clockwise", 0))
    except (TypeError, ValueError):
        return 0
    return v if v in (90, 180, 270) else 0


# ---------------------------------------------------------------- Docling text as primary reader

_NONLATIN = re.compile("[Ͱ-῿⺀-퟿豈-﫿＀-￯]")
_TABLE_RULE = re.compile(r"^\|?[\s:|-]+\|?$")


def alnum_len(lines: list[str]) -> int:
    return len(re.findall(r"[A-Za-z0-9]", " ".join(lines)))


def clean_docling(md: str | None) -> list[str]:
    """Markdown from the Docling worker as lines: image markers, table rules, lines with CJK/Greek junk and
    lines without two alphanumerics are dropped."""
    out = []
    for ln in (md or "").replace("<!-- image -->", "").splitlines():
        ln = ln.strip()
        if not ln or _TABLE_RULE.match(ln) or _NONLATIN.search(ln) or len(re.findall(r"[A-Za-z0-9]", ln)) < 2:
            continue
        out.append(ln)
    return out


def lev(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        cur = [i]
        for j, y in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def conflicts(d_lines: list[str], a_lines: list[str]) -> tuple[list[str], dict[str, str]]:
    """Number-like tokens where Apertus read something different from Docling at (about) the same place:
    an Apertus token missing from the Docling text with exactly one Docling token within edit distance 2.
    Returns (Docling tokens to mark as uncertain, {docling token: apertus token}). Docling's value is kept."""
    dtok = {t: _key(t) for t in number_tokens(d_lines)}
    hay = _key(" ".join(d_lines))
    flagged, alt = [], {}
    for t in number_tokens(a_lines):
        k = _key(t)
        if len(k) < 4 or k in hay:
            continue
        near = [d for d, dk in dtok.items() if len(dk) >= 4 and abs(len(dk) - len(k)) <= 1 and lev(dk, k) <= 2]
        if len(near) == 1 and near[0] not in flagged:
            flagged.append(near[0])
            alt[near[0]] = t
    return flagged, alt


def read_page_docling(llm, im, cfg: Cfg, st: Stats, dtext: str, vocab=None) -> dict | None:
    """Docling text is the primary text; Apertus gates junk, describes the image and cross-reads numbers.
    Returns None when Docling found no usable text (caller falls back to the Apertus-only pipeline)."""
    dl = clean_docling(dtext)
    if alnum_len(dl) < 8:
        return None
    full = to_jpeg(prep(im, cfg.pre), cfg.side)
    if alnum_len(dl) < 40 and not gate(llm, full, st):
        return None  # a few characters and Apertus sees no text: OCR noise on a photo
    res = {"has_text": True, "lines": dl, "uncertain": [], "possible": {}, "alt": {}, "description": "", "reader": "docling"}
    if cfg.dverify in ("whole", "conflict"):
        a = read_struct(llm, im, replace(cfg, tiles=1), st)
        res["description"] = a["description"]
        if cfg.dverify == "conflict":
            res["uncertain"], res["alt"] = conflicts(dl, a["lines"])
        if alnum_len(a["lines"]) > 2 * alnum_len(dl) + 40:
            # Docling read much less than Apertus sees (dialog chrome, missed page parts): add what a
            # confirmed Apertus tile read finds that Docling does not have
            b = read_page(llm, im, cfg, st, vocab, dtext=None)
            have = _key(" ".join(dl))
            extra = [ln for ln in b.get("lines", []) if _key(ln) not in have]
            if extra:
                res["lines"] = dl + extra
                res["reader"] = "docling+apertus"
    else:
        res["description"] = ask(llm, full, NEUTRAL_PROMPT, st, max_tokens=200)
    if cfg.snap and vocab:
        res["possible"] = snap(res["lines"], vocab)
    return res


# ---------------------------------------------------------------- consistency and snapping

_TOKEN = re.compile(r"[^\s|;]*\d[^\s|;]*")


def number_tokens(lines: list[str]) -> list[str]:
    out = []
    for ln in lines:
        for m in _TOKEN.findall(ln):
            t = m.strip(".,:()[]\"'")
            if len(_key(t)) >= 3:
                out.append(t)
    return out


def disagreeing(a_lines: list[str], b_lines: list[str]) -> list[str]:
    """Number-like tokens of read A that read B does not contain (compared without punctuation)."""
    hay = _key(" ".join(b_lines))
    bad = []
    for t in number_tokens(a_lines):
        k = _key(t)
        if k and k not in hay and t not in bad:
            bad.append(t)
    return bad


def edit1(a: str, b: str) -> bool:
    """True when a and b differ by exactly one substitution, insertion or deletion."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) == 1
    s, l = (a, b) if len(a) < len(b) else (b, a)
    return any(l[:i] + l[i + 1 :] == s for i in range(len(l)))


def snap(lines: list[str], vocab: set[str]) -> dict[str, str]:
    """For each 6-8 digit number not in vocab with exactly one vocab neighbour at edit distance 1,
    suggest it. Never replaces the read value."""
    out = {}
    for t in number_tokens(lines):
        k = re.sub(r"\D", "", t)
        if not 6 <= len(k) <= 8 or k in vocab or k in out:
            continue
        near = [v for v in vocab if edit1(k, v)]
        if len(near) == 1:
            out[k] = near[0]
    return out


# ---------------------------------------------------------------- output


def mark(line: str, uncertain: list[str]) -> str:
    for t in uncertain:
        if t in line and t + "[?]" not in line:
            line = line.replace(t, t + "[?]")
    return line


def render_text(res: dict) -> str:
    if "raw" in res:
        return res["raw"]
    desc = res.get("description", "").strip()
    if not res.get("has_text") or not res.get("lines"):
        d = (
            desc
            if desc.lower().startswith("image shows")
            else ("Image shows: " + desc if desc else "")
        )
        return ("No visible text.\n" + d).strip()
    unc = res.get("uncertain") or []
    body = "\n".join(mark(ln, unc) for ln in res["lines"])
    poss = res.get("possible") or {}
    if poss:
        body += "\nPossible matches (read -> known number): " + ", ".join(
            f"{k} -> {v}" for k, v in poss.items()
        )
    if desc:
        body += "\nImage shows: " + desc.removeprefix("Image shows:").strip()
    return body
