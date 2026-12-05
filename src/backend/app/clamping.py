"""Combination tables (fastener + sleeve -> clamping length range) read by code from the indexed table rows.

A question with a roof build-up / insulation thickness gets the rows whose clamping length range contains it
as "Catalogue facts". Nothing is calculated: the facts are table rows, the model picks and cites them.
"""

import re
from collections import defaultdict

from .ingest.docmeta import normalize_code
from .products import SUBSTRATE_WORDS

SUBSTRATES = SUBSTRATE_WORDS + (
    ("steel", r"steel|stahl|acier|acciaio|trapez\w*|trapèze"),
)

# TIA-style rows: "Sleeve length: 210; min.: 220 (TIA-T25-6,3×90 Clamping length CL); max.: 255 (...)"
SLEEVE_ROW = re.compile(
    r"Sleeve type Sleeve length: ([^.;]+)\. Sleeve type Sleeve length: (\d+);(.*)"
)
PAIR = re.compile(r"(min|max)\.: (\d+) \(([^)]+?) Clamping length")
# combination product rows: "Product code: FI-R-20×70/BSA-N-4,8×110/100-120. Clamping length CL ...: 100; ...: 120"
CODE_ROW = re.compile(
    r"Product code: (\S+?)\.? Clamping length CL[^:]*: (\d+); Clamping length CL[^:]*: (\d+)"
)

BUILDUP = re.compile(
    r"(\d{2,3})\s*mm\b[^.?!\d]{0,40}?(build-?up|insulation|aufbau|dachaufbau|d[äa]mm\w*|klemm\w*|clamping|"
    r"isolation|isolant|isolamento|spessore|[ée]paisseur|roof)"
    r"|(build-?up|insulation|aufbau|dachaufbau|d[äa]mm\w*|klemml[äa]nge|clamping length|isolation|isolant|isolamento|"
    r"spessore|[ée]paisseur)[^.?!\d]{0,40}?(\d{2,3})\s*mm\b",
    re.I,
)
ASKS_LENGTH = re.compile(
    r"(length|l[äa]nge|longueur|lunghezza|which (screw|fastener|sleeve)|welche[rn]? (schraube|befestiger|t[üu]lle|h[üu]lse)|"
    r"quel(le)? (vis|manchon)|quale (vite|boccola)|replace|ersetz|statt|instead|substitut|swap|combin|kombin)",
    re.I,
)


def rows(retriever) -> list[dict]:
    cached = getattr(retriever, "_clamp_rows", None)
    if cached is not None:
        return cached
    out: list[dict] = []
    for c in retriever.chunks:
        if not c.get("table") or "Clamping length" not in c["text"]:
            continue
        for line in c["text"].splitlines():
            m = SLEEVE_ROW.search(line)
            if m:
                pairs: dict[str, dict] = {}
                for k, v, code in PAIR.findall(m.group(3)):
                    pairs.setdefault(code.strip(), {})[k] = int(v)
                for code, mm in pairs.items():
                    if "min" in mm and "max" in mm:
                        out.append(
                            {
                                "fastener": code,
                                "sleeve": f"{m.group(1).strip()} {m.group(2)} mm",
                                "cl": (mm["min"], mm["max"]),
                                "chunk": c,
                            }
                        )
                continue
            m = CODE_ROW.search(line)
            if m:
                out.append(
                    {
                        "fastener": m.group(1),
                        "sleeve": "",
                        "cl": (int(m.group(2)), int(m.group(3))),
                        "chunk": c,
                    }
                )
    retriever._clamp_rows = out
    return out


# ---- an answer's numbers against the table row of the code they stand next to ---------------------

VARCODE = re.compile(
    r"(?<![A-Za-z0-9])([A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9,.]+)*\s?[×xX]\s?\d+(?:[,.]\d+)?[a-z]?(?:/[A-Za-z0-9,.×x\-]+)*)"
)
ANYCODE = re.compile(r"(?<![A-Za-z0-9])[A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9,.]+)+")
MATNO = re.compile(r"(?<!\d)(?<!\d[.,])(\d{7})(?!\d)(?![.,]\d)")
SENTENCES = re.compile(r"(?<=[.;!?])\s+(?=[A-ZÄÖÜÉÈÀ\-•*0-9(])|\n+|\s-\s(?=[A-Z])")
RANGE = re.compile(r"(\d{2,3})\s*(?:mm)?\s*[–\-]\s*(\d{2,3})\s*mm")
RANGE_WORDED = re.compile(
    r"(\d{2,3})\s*(?:mm)?\s*(?:[–\-]|bis|to|a|à|and|und|e|et)\s*(\d{2,3})\s*mm"
    r"|min\.?\s*:?\s*(\d{2,3})\s*mm.{0,40}?max\.?\s*:?\s*(\d{2,3})\s*mm",
    re.I,
)
SLEEVE_VARIANT = re.compile(
    r"(?<![A-Za-z0-9])([A-Z][A-Za-z0-9]*(?:-[A-Za-z0-9,]+)*?)\s?[×xX]\s?(\d{2,3})(n?)\b"
)
SLEEVE_SPACED = re.compile(r"([A-Z][A-Za-z0-9-]*\d+n?)\s+(\d{3})\s*mm")
ROW_DOC_TYPES = ("product_sheet", "catalogue")


def _norm(code: str) -> str:
    return normalize_code(code.rstrip(".,*"))


def _stem(code: str) -> str:
    return normalize_code(code).rstrip("n")


def _row_index(retriever, cat) -> dict:
    """What the tables say, built once per index: material numbers by code, clamping ranges by code, and
    (fastener, sleeve, length) -> ranges."""
    idx = getattr(retriever, "_row_index", None)
    if idx is not None:
        return idx
    mats: dict[str, set[str]] = defaultdict(set)
    for c in retriever.chunks:
        if c.get("doc_type") not in ROW_DOC_TYPES:
            continue
        for line in c["text"].splitlines():
            codes = [_norm(m.group(1)) for m in VARCODE.finditer(line)]
            if len(codes) == 1:
                mats[codes[0]].update(MATNO.findall(line))
    if cat is not None:
        for fam in cat.families.values():
            for v in fam.get("variants", []):
                if v.get("material_no"):
                    mats[normalize_code(v["code"])].add(str(v["material_no"]))
    ranges: dict[str, set[tuple[int, int]]] = defaultdict(set)
    triples: dict[tuple[str, str, int], set[tuple[int, int]]] = defaultdict(set)
    sleeves: set[tuple[str, int]] = set()
    for r in rows(retriever):
        ranges[normalize_code(r["fastener"])].add(r["cl"])
        m = re.match(r"(.+?)\s(\d+)\smm$", r["sleeve"])
        if not m:
            continue
        for name in m.group(1).split(","):
            key = (_stem(name.strip()), int(m.group(2)))
            sleeves.add(key)
            triples[(normalize_code(r["fastener"]), *key)].add(r["cl"])
    idx = retriever._row_index = {
        "mats": mats,
        "ranges": ranges,
        "triples": triples,
        "sleeves": sleeves,
        "fasteners": {f for f, _, _ in triples},
    }
    return idx


def check_rows(answer: str, question: str, retriever, cat=None) -> list[dict]:
    """Claims of the answer that the table row of the code they stand next to does not carry.

    - a 7-digit number after a variant code must be a material number on that code's own line
      (a number that follows another product token belongs to that token and is not checked);
    - a clamping range after a fastener code must be one of the code's table ranges;
    - fastener, sleeve and length in one sentence must be a row of the combination tables, so the range
      has to be that row's.
    A part missing in the sentence is taken from the question when it names exactly one.
    Returns [{'claim': ..., 'row': what the table lists}]."""
    idx = _row_index(retriever, cat)
    found: list[dict] = []
    for sentence in SENTENCES.split(answer):
        codes = [
            (m.start(), m.end(), _norm(m.group(1))) for m in VARCODE.finditer(sentence)
        ]
        tokens = [t.start() for t in ANYCODE.finditer(sentence)]
        for m in MATNO.finditer(sentence):
            before = [(s, e, c) for s, e, c in codes if s < m.start()]
            if not before:
                continue
            _, end, code = before[-1]
            if any(end <= t < m.start() for t in tokens):
                continue
            known = idx["mats"].get(code)
            if known and m.group(1) not in known:
                found.append(
                    {
                        "claim": f"{code}: material number {m.group(1)}",
                        "row": f"{code}: material number {', '.join(sorted(known))}",
                    }
                )
        for m in RANGE.finditer(sentence):
            lo, hi = int(m.group(1)), int(m.group(2))
            before = [c for s, _, c in codes if s < m.start()]
            known = idx["ranges"].get(before[-1]) if before else None
            if (
                known
                and (lo, hi) not in known
                and not any(lo == a or hi == b for a, b in known)
            ):
                found.append(
                    {
                        "claim": f"{before[-1]}: clamping length {lo}-{hi} mm",
                        "row": f"{before[-1]}: clamping length "
                        + ", ".join(f"{a}-{b} mm" for a, b in sorted(known)),
                    }
                )
    found += _triple_claims(answer, question, idx)
    return found


def _triple_claims(answer: str, question: str, idx: dict) -> list[dict]:
    def fasteners(text: str) -> list[str]:
        return [
            c
            for c in (_norm(m.group(0)) for m in VARCODE.finditer(text))
            if c in idx["fasteners"]
        ]

    def sleeves(text: str) -> list[tuple[str, int]]:
        pairs = [
            (_stem(m.group(1)), int(m.group(2))) for m in SLEEVE_VARIANT.finditer(text)
        ]
        pairs += [
            (_stem(m.group(1)), int(m.group(2))) for m in SLEEVE_SPACED.finditer(text)
        ]
        return [p for p in pairs if p in idx["sleeves"]]

    asked_f, asked_s = fasteners(question), sleeves(question)
    out: list[dict] = []
    for sentence in SENTENCES.split(answer):
        fs, ss = fasteners(sentence), sleeves(sentence)
        if not fs and len(set(asked_f)) == 1:
            fs = asked_f[:1]
        if not ss and len(set(asked_s)) == 1:
            ss = asked_s[:1]
        if len(set(fs)) != 1 or len(set(ss)) != 1:
            continue
        table = idx["triples"].get((fs[0], *ss[0]))
        if not table:
            continue
        for m in RANGE_WORDED.finditer(sentence):
            pair = (
                (int(m.group(1)), int(m.group(2)))
                if m.group(1)
                else (int(m.group(3)), int(m.group(4)))
            )
            if pair not in table:
                out.append(
                    {
                        "claim": f"{fs[0]} with sleeve {ss[0][0]} {ss[0][1]} mm: clamping length {pair[0]}-{pair[1]} mm",
                        "row": f"{fs[0]} with sleeve {ss[0][0]} {ss[0][1]} mm: clamping length "
                        + ", ".join(f"{a}-{b} mm" for a, b in sorted(table)),
                    }
                )
    return out


def buildup_mm(question: str) -> int | None:
    m = BUILDUP.search(question)
    if not m:
        return None
    return int(m.group(1) or m.group(4))


def facts(question: str, retriever, cat=None) -> dict | None:
    """{'text': lines for the prompt, 'chunk_ids': [...]} for a build-up question, else None."""
    t = buildup_mm(question)
    if t is None or not ASKS_LENGTH.search(question):
        return None
    cands = [r for r in rows(retriever) if r["cl"][0] <= t <= r["cl"][1]]
    if not cands:
        return None
    flat = question.lower().replace("×", "x")
    named = [r for r in cands if _code_named(r, flat)]
    if named:
        cands = named
    else:
        sub = substrate(question)
        if sub:
            cands = [r for r in cands if sub in doc_substrates(r["chunk"], retriever)]
    if not cands:
        return None
    seen, lines, ids = set(), [], []
    for r in sorted(cands, key=lambda r: r["cl"][1] - r["cl"][0]):
        c = r["chunk"]
        key = (r["fastener"], r["sleeve"])
        if key in seen:
            continue
        seen.add(key)
        sleeve = f" with sleeve {r['sleeve']}" if r["sleeve"] else ""
        lines.append(
            f"{c['title']} p. {c.get('page')}: {r['fastener']}{sleeve}: clamping length CL {r['cl'][0]}-{r['cl'][1]} mm"
        )
        if c["id"] not in ids:
            ids.append(c["id"])
        if len(lines) >= 8:
            break
    head = (
        f"Combination table rows whose clamping length range contains {t} mm (clamping length = roof build-up "
        "between substrate and membrane). Answer with these rows as listed (fastener, sleeve, clamping length range) and "
        "cite the passage of the combination table; do not add or calculate other lengths. Choosing from this table is a product selection, not a design calculation. If the question names a "
        "setting depth or embedment depth, give the minimum setting depth of the product sheet instead of a calculation."
    )
    return {"text": head + "\n" + "\n".join(lines), "chunk_ids": ids[:3]}


def substrate(text: str) -> str | None:
    return next((name for name, rx in SUBSTRATES if re.search(rx, text, re.I)), None)


def doc_substrates(chunk: dict, retriever) -> set[str]:
    """Substrates named on the first page of the chunk's document (e.g. 'Structural concrete' on a product sheet)."""
    cache = getattr(retriever, "_clamp_subs", None)
    if cache is None:
        cache = retriever._clamp_subs = {}
    doc = chunk.get("doc_id")
    if doc not in cache:
        text = " ".join(
            c["text"]
            for c in retriever.chunks
            if c.get("doc_id") == doc and c.get("page") in (1, None)
        )
        # only what follows the word "Substrate" counts ("carbon steel" is the material, not the substrate)
        near = " | ".join(
            text[m.end() : m.end() + 60] for m in re.finditer(r"substrate", text, re.I)
        )
        found = set()
        for name, rx in SUBSTRATES:
            if re.search(rx, near, re.I):
                found.add(name)
        cache[doc] = found
    return cache[doc]


def _code_named(r: dict, flat: str) -> bool:
    for code in re.findall(
        r"[A-Za-z]+[\w,.-]*\d[\w,.×x-]*", f"{r['fastener']} {r['sleeve']}"
    ):
        c = code.lower().replace("×", "x")
        base = c.split("x")[0] if re.match(r"^[a-z]+-", c) else c
        if len(base) >= 3 and base in flat:
            return True
    return False
