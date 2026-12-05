"""Locate a model quote inside a passage; fall back to the passage line that holds the answer's value."""

import difflib
import re

from .textnorm import tokenize

FUZZY_MIN = 0.85
MAX_HIGHLIGHT = 240
SEGMENT_RE = re.compile(r"[^\n]+?(?:[.;!?](?=\s)|$|\n)")
VALUE_RE = re.compile(
    r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s?(mm|cm|kN|N|kg|rpm|°C|%)(?![A-Za-z])"
)
ROW_RE = re.compile(r"^[^:;\n]{1,60}: [^\n]*; ")
CODE_RE = re.compile(
    r"(?<![\w-])[A-Za-z]{1,8}(?:-[A-Za-z0-9]+(?:[.,]\d+)?)+(?:[x×]\d+)?(?![\w-])"
)
NUM_RE = re.compile(r"(?<![\w.,])\d+(?:[.,]\d+)?(?:\s?[x×]\s?\d+(?:[.,]\d+)?)*(?![\w])")


def _fold(text: str) -> tuple[str, list[int]]:
    """Casefolded text with whitespace runs collapsed, plus a map to original offsets."""
    out, mapping, prev_space = [], [], True
    for i, ch in enumerate(text):
        if ch.isspace():
            if not prev_space:
                out.append(" ")
                mapping.append(i)
            prev_space = True
        else:
            out.append(ch.casefold()[:1] or ch)
            mapping.append(i)
            prev_space = False
    return "".join(out), mapping


SAME = str.maketrans(
    {"×": "x", "–": "-", "—": "-", "‑": "-", ",": ".", "’": "'", "‘": "'"}
)


def _tight(text: str) -> tuple[str, list[int]]:
    """Casefolded text without whitespace, soft hyphens and line-break hyphens; decimal comma as dot.

    "18mm" matches "18 mm", "Befesti-\\ngung" matches "Befestigung", "3,5" matches "3.5"."""
    out, mapping = [], []
    n = len(text)
    i = 0
    while i < n:
        ch = text[i]
        if (
            ch == "-"
            and i + 1 < n
            and text[i + 1] == "\n"
            and out
            and out[-1].isalpha()
        ):
            j = i + 1
            while j < n and text[j].isspace():
                j += 1
            if j < n and text[j].islower():
                i = j
                continue
        if ch.isspace() or ch == "­":
            i += 1
            continue
        out.append((ch.casefold()[:1] or ch).translate(SAME))
        mapping.append(i)
        i += 1
    return "".join(out), mapping


def _segments(text: str) -> list[tuple[int, int]]:
    segs = [
        (m.start(), m.end()) for m in SEGMENT_RE.finditer(text) if m.group().strip()
    ]
    return segs or [(0, len(text))]


def _rows(text: str) -> list[tuple[int, int]]:
    """Whole lines of a flattened table ("Code: X. L mm: 240; d mm: 6")."""
    out, pos = [], 0
    for line in text.split("\n"):
        if ROW_RE.match(line):
            out.append((pos, pos + len(line)))
        pos += len(line) + 1
    return out


def locate(quote: str, text: str, hint: str = "") -> tuple[str, str]:
    hl, mode = _locate(quote, text, hint)
    focus = hint or quote
    if mode != "fallback" and (moved := _anchor(text, hl, hint)):
        hl, focus = moved
    if len(hl) > MAX_HIGHLIGHT:
        hl = _trim(hl, focus)
    return hl, mode


def _trim(hl: str, hint: str) -> str:
    """A long highlight cut to MAX_HIGHLIGHT, kept around the answer's value when it lies further in."""
    pos = -1
    tight = _tight(hl)
    for v in values(hint):
        t, _ = _tight(v)
        j = tight[0].find(t) if t else -1
        if j >= 0:
            pos = tight[1][j]
            break
    if pos < MAX_HIGHLIGHT - 40:
        return hl[:MAX_HIGHLIGHT].rsplit(None, 1)[0]
    s = max(0, pos - MAX_HIGHLIGHT // 2)
    s = hl.find(" ", s) + 1 if hl.find(" ", s) >= 0 else s
    return hl[s : s + MAX_HIGHLIGHT].rsplit(None, 1)[0].strip()


def _locate(quote: str, text: str, hint: str = "") -> tuple[str, str]:
    """Returns (highlight text taken from `text`, mode). Modes: exact, normalized, fuzzy, fallback."""
    quote = " ".join((quote or "").split())
    if quote:
        i = text.find(quote)
        if i >= 0:
            return text[i : i + len(quote)], "exact"
        folded, mapping = _fold(text)
        q, _ = _fold(quote)
        j = folded.find(q) if q else -1
        if j >= 0:
            end = mapping[min(j + len(q), len(mapping)) - 1] + 1
            return text[mapping[j] : end], "normalized"
        tt, tmap = _tight(text)
        tq, _ = _tight(quote)
        j = tt.find(tq) if len(tq) >= 12 else -1
        if j >= 0 and not _value_elsewhere(tq, tt, hint):
            return text[tmap[j] : tmap[j + len(tq) - 1] + 1], "normalized"
        best, span = 0.0, None
        for s, e in _segments(text):
            seg, _ = _fold(text[s:e])
            r = difflib.SequenceMatcher(None, q, seg, autojunk=False).ratio()
            if r > best:
                best, span = r, (s, e)
        if span and best >= FUZZY_MIN:
            return text[span[0] : span[1]].strip(), "fuzzy"
    value = _value_span(text, hint)
    if value:
        return value, "fallback"
    seg = _value_segment(text, quote, hint) if not quote or values(quote) else ""
    if seg:
        return seg, "fallback"
    want = set(tokenize(f"{quote} {hint}"))
    best, span = -1.0, (0, len(text))
    for s, e in _segments(text):
        toks = set(tokenize(text[s:e]))
        score = len(want & toks) / (len(toks) ** 0.5 or 1)
        if score > best:
            best, span = score, (s, e)
    return " ".join(text[span[0] : span[1]].split()), "fallback"


def _value_elsewhere(tq: str, tt: str, hint: str) -> bool:
    """The answer's value stands in the passage but not in the quote: the value fallback marks it better."""
    vs = [_tight(v)[0] for v in values(hint)]
    vs = [v for v in vs if len(v) >= 2 and v in tt]
    return bool(vs) and not any(v in tq for v in vs)


def values(text: str) -> list[str]:
    """Product codes and numbers of a text, longest first ("BS-6,1x300", "18 mm", "2656413")."""
    out = [
        m.group() for m in CODE_RE.finditer(text or "") if re.search(r"\d", m.group())
    ]
    out += [m.group(0) for m in VALUE_RE.finditer(text or "")]
    out += [
        m.group()
        for m in NUM_RE.finditer(text or "")
        if len(re.sub(r"\D", "", m.group())) >= 2 or re.search(r"[.,x×]", m.group())
    ]
    seen, res = set(), []
    for v in sorted(out, key=len, reverse=True):
        k = _tight(v)[0]
        if k and k not in seen:
            seen.add(k)
            res.append(v)
    return res


def _value_segment(text: str, quote: str, hint: str) -> str:
    """The sentence or table row that holds the most of the answer's values, ties broken by the quote's words."""
    vals = [_tight(v)[0] for v in values(hint)]
    vals = [v for v in vals if len(v) >= 2]
    if not vals:
        return ""
    want = set(tokenize(f"{quote} {hint}"))
    tq = _tight(quote)[0]
    best, pick = (0, 0.0), None
    for s, e in _segments(text) + _rows(text):
        seg = text[s:e]
        t = _tight(seg)[0]
        hits = [v for v in vals if v in t]
        hits = [v for v in hits if not any(v != w and v in w for w in hits)]
        if not hits:
            continue
        toks = set(tokenize(seg))
        score = (
            sum(1 for v in hits if v in tq),
            len(hits) + len(want & toks) / (len(toks) ** 0.5 or 1),
        )
        if score > best:
            best, pick = score, (s, e)
    if pick is None:
        return ""
    return " ".join(text[pick[0] : pick[1]].split())


LONG_NUM_RE = re.compile(r"(?<![\w.,])\d{5,}(?![\w])")
# answer words (folded stems, DE/FR/IT) -> the English row labels and column headers of the sheets
LABELS = {
    "holz": "timber wood",
    "bois": "timber wood",
    "legno": "timber wood",
    "dick": "thickness",
    "starke": "thickness",
    "epaisseur": "thickness",
    "spessore": "thickness",
    "tiefe": "depth",
    "setztief": "setting depth",
    "einschraub": "setting depth",
    "profond": "depth",
    "lange": "length",
    "laenge": "length",
    "longueur": "length",
    "lunghezza": "length",
    "stahl": "steel",
    "acier": "steel",
    "acciaio": "steel",
    "beton": "concrete",
    "durchmesser": "diameter",
    "gewicht": "weight",
    "drehzahl": "rpm speed",
    "verpackung": "pu packaging",
    "vpe": "pu",
    "artikel": "material",
    "materialnummer": "material",
    "klemm": "clamping",
    "bohr": "drill",
    "untergrund": "substrate",
    "auszug": "pull-out",
    "temperatur": "temperature",
}


def _has(tight: str, v: str) -> bool:
    """`v` (tight form) inside `tight` as a whole number: "18mm" is not in "118mm", "6mm" not in "0.6mm"."""
    pat = ("(?<!\\d)(?<!\\d\\.)" if v[:1].isdigit() else "") + re.escape(v)
    return re.search(pat + ("(?!\\d)" if v[-1:].isdigit() else ""), tight) is not None


def key_values(hint: str, text: str) -> list[str]:
    """The answer's numbers with a unit and material numbers that the passage holds (tight form).
    Product codes are left out: the answer often repeats the asked product's code."""
    tt = _tight(text)[0]

    def keep(vs: list[str]) -> list[str]:
        ts = [_tight(v)[0] for v in vs]
        ts = list(dict.fromkeys(t for t in ts if len(t) >= 2 and _has(tt, t)))
        return [t for t in ts if not any(t != u and t in u for u in ts)]

    prim = [m.group(0) for m in VALUE_RE.finditer(hint or "")]
    prim += LONG_NUM_RE.findall(hint or "")
    return keep(prim)


def _terms(hint: str) -> set[str]:
    toks = set(tokenize(hint))
    for t in list(toks):
        for k, v in LABELS.items():
            if len(t) >= 3 and (t.startswith(k) or (len(k) >= 5 and k in t)):
                toks.update(v.split())
    return toks


def _lines(text: str) -> list[tuple[int, int]]:
    out, pos = [], 0
    for line in text.split("\n"):
        out.append((pos, pos + len(line)))
        pos += len(line) + 1
    return out


def _lines_around(text: str, hl: str) -> str:
    """The whole lines a highlight sits on: a quote cut off mid-row still counts the rest of the row."""
    i = text.find(hl)
    if i < 0:
        return hl
    s = text.rfind("\n", 0, i) + 1
    e = text.find("\n", i + len(hl))
    return text[s : e if e >= 0 else len(text)]


def _anchor(text: str, hl: str, hint: str) -> tuple[str, str] | None:
    """The found quote holds none of the answer's values, the passage does: the place of the value instead.

    Among several places the one whose words (sentence, table row, or the row label above a
    column value) best match the answer wins ("Substrate thickness (t) ... min. 18 mm" for
    "Holzuntergrund ... 18 mm dick")."""
    keys = key_values(hint, text)
    if not keys or any(_has(_tight(_lines_around(text, hl))[0], k) for k in keys):
        return None
    words = {t for t in tokenize(hl) if len(t) >= 4 and t.isalpha()}
    if words and len(words & set(tokenize(hint))) >= 0.5 * len(words):
        return None
    want = _terms(hint) | words
    lines = _lines(text)
    best, pick = None, None
    for s, e in _segments(text) + _rows(text):
        t = _tight(text[s:e])[0]
        hits = [k for k in keys if _has(t, k)]
        if not hits:
            continue
        li = next(i for i, (a, b) in enumerate(lines) if a <= s <= b)
        a, b = lines[li]
        if e <= b + 1 and b - a <= 60:
            s, e = a, b
        label = ""
        for a, b in reversed(lines[max(0, li - 3) : li]):
            if not re.search(r"\d", text[a:b]) and text[a:b].strip():
                label = text[a:b]
                break
        toks = set(tokenize(text[s:e]))
        score = (
            len(hits),
            len(want & (toks | set(tokenize(label)))),
            -keys.index(hits[0]),
            -(e - s),
        )
        if best is None or score > best:
            best, pick = score, (s, e, label, hits[0])
    if pick is None:
        return None
    s, e, label, key = pick
    seg = " ".join(text[s:e].split())
    if label and text.count(text[s:e].strip()) > 1 and len(seg) <= 40:
        s = text.rfind(label, 0, s)
        seg = " ".join(text[s:e].split())
    return seg, key


def _value_span(text: str, hint: str) -> str:
    """Fallback for table rows: the first value of the answer ("18 mm") that the passage contains, with its min./max."""
    for m in VALUE_RE.finditer(hint or ""):
        num, unit = m.group(1).replace(",", "."), m.group(2)
        pat = re.compile(
            r"(?:\b(?:min|max)\.\s?)?(?<![\d.,])"
            + re.escape(num).replace(r"\.", "[.,]")
            + r"\s?"
            + re.escape(unit)
            + r"(?![A-Za-z])"
        )
        found = pat.search(text)
        if found:
            return found.group().strip()
    return ""
