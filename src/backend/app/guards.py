"""Checks on a drafted answer: internal markers, invented clarify examples, product family, yes/no table cells,
alternative article numbers."""

import re

from . import levers
from .llm import extract_json
from .textnorm import numbers, tokenize

ID = r"(?:P\d+(?:\.\d+)?|Catalogue facts|Catalogue|Katalogfakten|Faits du catalogue|Fatti del catalogo)"
MARKER = re.compile(rf"\[\s*({ID}(?:\s*[,;]\s*{ID})*)\s*\]")
EXAMPLES = re.compile(
    r"\s*\((?:[^()]*?\b)?(?:z\.\s?B\.|e\.g\.|for example|for instance|par exemple|p\.\s?ex\.|ad es\.|es\.)[^()]*\)",
    re.I,
)


def clean_markers(text: str) -> str:
    """'[P1, P3, Catalogue facts]' becomes '[P1][P3]'; markers for internal inputs disappear."""

    def fix(m: re.Match) -> str:
        ids = [x.strip() for x in re.split(r"[,;]", m.group(1))]
        return "".join(f"[{i}]" for i in ids if re.fullmatch(r"P\d+(?:\.\d+)?", i))

    out = MARKER.sub(fix, text)
    return re.sub(r"\s{2,}", " ", out).replace(" .", ".").strip()


def strip_examples(text: str) -> str:
    """A clarifying question lists no examples the model made up; real candidates are added from the catalogue."""
    return re.sub(r"\s{2,}", " ", EXAMPLES.sub("", text)).replace(" ?", "?").strip()


# ---- product family ---------------------------------------------------------------------------

# a system segment of an overview row: "isotak(R) Seam fastening system > Sleeve system > ... > RP48n, TPA50n"
SEG = re.compile(
    r"(?:(?<=; )|(?<=[.] )|^)([A-Za-z][A-Za-z0-9-]{2,})" + chr(174) + r"?[^;>]*>[^;]*",
    re.M,
)


def segments(texts: list[str]) -> list[tuple[str, str]]:
    """(system name, segment text); system names are read from the documents, not listed here."""
    return [
        (m.group(1).lower(), m.group(0)) for text in texts for m in SEG.finditer(text)
    ]


def asked_system(question: str, texts: list[str]) -> str | None:
    """The one system of the cited rows that the question names, else None."""
    low = question.lower()

    def asked(name: str) -> bool:
        return bool(
            re.search(r"(?<![a-z0-9])" + re.escape(name) + r"(?![a-z0-9])", low)
        )

    named = {name for name, _ in segments(texts) if asked(name)}
    # brand names marked with (R) in the passages also count, so "isotak vs isofast" is not read as isotak only
    brands = {
        b.lower()
        for b in re.findall(r"([A-Za-z][A-Za-z0-9-]{2,})" + chr(174), " ".join(texts))
    }
    named |= {b for b in brands if asked(b)}
    return next(iter(named)) if len(named) == 1 else None


def system_codes(texts: list[str]) -> dict[str, set[str]]:
    """{product code token: systems whose segment lists it}."""
    out: dict[str, set[str]] = {}
    for system, seg in segments(texts):
        for tok in tokenize(seg):
            if "-" in tok and any(ch.isdigit() for ch in tok):
                out.setdefault(tok, set()).add(system)
    return out


def family_violations(question: str, answer: str, texts: list[str]) -> list[str]:
    """Product codes of the answer that the cited rows list only under another system than the one asked for."""
    system = asked_system(question, texts)
    if not system:
        return []
    codes = system_codes(texts)
    return [
        tok
        for tok in dict.fromkeys(tokenize(answer))
        if tok in codes and system not in codes[tok]
    ]


def system_segments(texts: list[str], system: str) -> list[str]:
    return [seg.strip() for name, seg in segments(texts) if name == system]


# ---- yes/no against the table cell --------------------------------------------------------------

YES = re.compile(r"^\W*(ja|yes|oui|s[iì]|ja,|yes,)\b", re.I)
NO = re.compile(r"^\W*(nein|no|non|nein,|no,)\b", re.I)
CHECK_YESNO = (
    "You read table rows of a product document. The rows are written 'Header: value; Header: value'; a cell value "
    "may be followed by the conditions it applies to in parentheses, and 'Yes*' / '*' refer to a footnote.\n"
    "Task: find the row whose conditions match the question exactly (system, membrane, material, thickness, and every other "
    "condition the question names). Output JSON only: "
    '{"cell": "<the cell text of the matching row, exactly>", "verdict": "yes" | "no" | "recommended" | "ambiguous", '
    '"conditions_unstated": ["<a condition that changes the cell but is not named in the question>"]}. '
    'If two matching rows have different cells because a condition is unstated, verdict is "ambiguous".'
)


def verdict_of(answer: str) -> str | None:
    head = answer.strip()
    if YES.search(head):
        return "yes"
    if NO.search(head):
        return "no"
    return None


YESNO_CELL = re.compile(r":\s*(yes|no|ja|nein|oui|non|s[iì])\*?(?=[\s(;,.]|$)", re.I)


def table_rows(question: str, chunks: list[dict]) -> list[str]:
    """The table lines of the cited chunks that share the most words and numbers with the question."""
    words = {w for w in tokenize(question) if len(w) > 4 and not w.isdigit()}
    want = {n for n in numbers(question) if len(n) >= 2 or "." in n}
    scored: list[tuple[int, str]] = []
    for c in chunks:
        if not c["text"].startswith("Table on page"):
            continue
        for ln in c["text"].splitlines()[1:]:
            score = len(words & set(tokenize(ln))) + len(want & numbers(ln))
            if score and YESNO_CELL.search(ln):
                scored.append((score, ln[:1500]))
    if not scored:
        return []
    best = max(sc for sc, _ in scored)
    return [ln for sc, ln in scored if sc >= max(1, best - 1)][:12]


def yesno_check(llm, meter, question: str, answer: str, chunks: list[dict]) -> dict:
    """{'ok': bool|None, 'cell': str, 'verdict': str}: None when not checkable (no yes/no, no table)."""
    given = verdict_of(answer)
    rows = table_rows(question, chunks)
    if given is None or not rows:
        return {"ok": None}
    try:
        res = levers.call(
            llm,
            meter,
            [
                {"role": "system", "content": CHECK_YESNO},
                {
                    "role": "user",
                    "content": "Rows:\n"
                    + "\n".join(rows)
                    + f"\n\nQuestion: {question}\n\nJSON:",
                },
            ],
            max_tokens=250,
            retries=1,
        )
    except Exception:  # noqa: BLE001 - a failed check never blocks an answer
        return {"ok": None}
    obj = extract_json(res.text) or {}
    verdict = str(obj.get("verdict", "")).lower()
    cell = str(obj.get("cell", ""))
    if verdict in ("yes", "no", "recommended"):
        want = "yes" if verdict == "recommended" else verdict
        return {"ok": want == given, "cell": cell, "verdict": verdict}
    return {
        "ok": None,
        "cell": cell,
        "verdict": verdict,
        "unstated": obj.get("conditions_unstated") or [],
    }


NA_CELL = re.compile(r":\s*N/A\b", re.I)
CHECK_NA = (
    "You read table rows of a product document. The rows are written 'Header: value; Header: value'. 'N/A' means the "
    "combination is not applicable (see the note); a cell followed by a footnote text in parentheses holds only under "
    "that condition.\n"
    "Task: find the cell that the question asks about (system, material, board, and every other condition it names) and "
    "compare it with the answer. Output JSON only: "
    '{"cell": "<the cell text, exactly>", "answer_matches": true | false | null}. '
    "answer_matches is false when the answer states a requirement, a recommendation or a permission for a combination "
    "whose cell is N/A or says the opposite of the cell; null when no cell matches the question."
)


def na_rows(question: str, chunks: list[dict]) -> list[str]:
    """Table rows with an N/A cell that share the most words with the question."""
    words = {w for w in tokenize(question) if len(w) > 4 and not w.isdigit()}
    scored: list[tuple[int, str]] = []
    for c in chunks:
        if not c["text"].startswith("Table on page"):
            continue
        for ln in c["text"].splitlines()[1:]:
            if NA_CELL.search(ln):
                scored.append((len(words & set(tokenize(ln))), ln[:1500]))
    if not scored:
        return []
    best = max(sc for sc, _ in scored)
    return [ln for sc, ln in scored if best and sc >= best - 1][:8]


def na_check(llm, meter, question: str, answer: str, chunks: list[dict]) -> bool | None:
    """False when the answer contradicts the N/A cell of the cited table, None when not checkable."""
    rows = na_rows(question, chunks)
    if not rows:
        return None
    try:
        res = levers.call(
            llm,
            meter,
            [
                {"role": "system", "content": CHECK_NA},
                {
                    "role": "user",
                    "content": "Rows:\n"
                    + "\n".join(rows)
                    + f"\n\nQuestion: {question}\n\nAnswer: {answer}\n\nJSON:",
                },
            ],
            max_tokens=200,
            retries=1,
        )
    except Exception:  # noqa: BLE001 - a failed check never blocks an answer
        return None
    match = (extract_json(res.text) or {}).get("answer_matches")
    return match if isinstance(match, bool) else None


# ---- combination of two parts -------------------------------------------------------------------

PAIR_FOLDERS = ("02 Fasteners", "03 Sleeves", "04 Stress Plates")
PAIR_DOC_TYPES = ("product_sheet", "catalogue", "other", "recommendation")
PAIR_WINDOW = 250
NEGATION = re.compile(
    r"\b(nicht|kein\w*|not|no|never|non|pas|ne|nessun\w*|n'est|isn't|aren't|cannot|can't|weder|ohne Beleg|unklar|"
    r"unclear)\b",
    re.I,
)
SENTENCES = re.compile(r"(?<=[.;!?])\s+(?=[A-ZÄÖÜÉÈÀ\-•*0-9(])|\n+|\s-\s(?=[A-Z])")


def _flat(text: str) -> str:
    return (
        " "
        + re.sub(r"\s+", " ", text.lower().replace("×", "x").replace(",", "."))
        + " "
    )


def _flat_docs(retriever) -> list[tuple[str, str]]:
    cached = getattr(retriever, "_pair_docs", None)
    if cached is None:
        cached = retriever._pair_docs = [
            (c["id"], _flat(c["text"]))
            for c in retriever.chunks
            if c.get("doc_type") in PAIR_DOC_TYPES
        ]
    return cached


def named_together(cat, retriever, a: dict, b: dict) -> bool:
    """A product sheet or catalogue passage that names both families within PAIR_WINDOW characters."""
    memo = retriever.__dict__.setdefault("_pair_memo", {})
    key = tuple(sorted((a["name"], b["name"])))
    if key not in memo:
        pa, pb = cat._patterns(a)[0], cat._patterns(b)[0]
        memo[key] = any(
            re.search(pb, text[max(0, m.start() - PAIR_WINDOW) : m.end() + PAIR_WINDOW])
            for _, text in _flat_docs(retriever)
            for m in re.finditer(pa, text)
        )
    return memo[key]


def pair_check(question: str, answer: str, cat, retriever) -> list[tuple[dict, dict]]:
    """Pairs of families from two different folders (fastener, sleeve, plate) that an affirmative sentence of the
    answer joins, without any document naming both near each other. A part missing from the sentence is taken from
    the question."""
    if cat is None:
        return []

    def parts(text: str) -> list[dict]:
        return [
            f
            for f in cat.mentioned(text)
            if f.get("reliable") and f["folder"] in PAIR_FOLDERS
        ]

    asked = parts(question)
    out: list[tuple[dict, dict]] = []
    for sentence in SENTENCES.split(answer):
        if NEGATION.search(sentence):
            continue
        named = parts(sentence)
        pool = named + [
            f for f in asked if f["folder"] not in {x["folder"] for x in named}
        ]
        for i, a in enumerate(pool):
            for b in pool[i + 1 :]:
                if a["folder"] == b["folder"] or (a not in named and b not in named):
                    continue
                if not named_together(cat, retriever, a, b) and (a, b) not in out:
                    out.append((a, b))
    return out


def documented_partners(cat, retriever, fam: dict, limit: int = 4) -> list[str]:
    """Families of the other folders that a document names together with `fam`."""
    return [
        o["name"]
        for o in cat.families.values()
        if o.get("reliable")
        and o["folder"] in PAIR_FOLDERS
        and o["folder"] != fam["folder"]
        and named_together(cat, retriever, fam, o)
    ][:limit]


# ---- tools and accessories: the tool row of the documents names the system -----------------------

TOOL_DOC = re.compile(
    r"tools?\b|accessor|zubeh[öo]r|werkzeug|outil|accessoire|attrezz|utensil", re.I
)
TOOL_CODE = re.compile(
    r"(?<![A-Za-z0-9])[A-Z0-9][A-Za-z0-9¼½\"]*(?:[-×xX][A-Za-z0-9¼½\".,]+)+"
)
TOOL_CODE_FLAT = re.compile(r"(?<![a-z0-9])[a-z0-9][a-z0-9¼½\"]*(?:[-x][a-z0-9¼½\".]+)+")
STEM_MIN = 3


def _stem(fam: dict) -> str:
    m = re.match(r"[a-z]+", fam["name"].lower())
    return m.group(0) if m and len(m.group(0)) >= STEM_MIN else ""


def _tool_docs(retriever) -> list[str]:
    cached = getattr(retriever, "_tool_docs", None)
    if cached is None:
        cached = retriever._tool_docs = [
            _flat(c["text"])
            for c in retriever.chunks
            if c.get("doc_type") in PAIR_DOC_TYPES
            and TOOL_DOC.search(f"{c.get('title', '')} {c.get('file', '')}")
        ]
    return cached


def tool_systems(cat, retriever, tool: str) -> set[str]:
    """System stems named in the row of the tool in the tool documents: from its code to the next tool code."""
    stems = {_stem(f) for f in cat.families.values() if f["folder"] in PAIR_FOLDERS} - {""}
    flat_tool = _flat(tool).strip()
    named: set[str] = set()
    for text in _tool_docs(retriever):
        for m in re.finditer(
            r"(?<![a-z0-9])" + re.escape(flat_tool) + r"(?![a-z0-9])", text
        ):
            end = min(m.end() + PAIR_WINDOW, len(text))
            for nxt in TOOL_CODE_FLAT.finditer(text, m.end(), end):
                if any(ch.isdigit() for ch in nxt.group(0)) and not any(
                    nxt.group(0).startswith(st) for st in stems
                ):
                    end = nxt.start()
                    break
            span = text[m.end() : end]
            named |= {
                st for st in stems if re.search(rf"(?<![a-z0-9]){st}(?![a-z])", span)
            }
    return named


def tool_pairs(question: str, answer: str, cat, retriever) -> list[tuple[str, dict, list[str]]]:
    """(tool code, system family, systems the tool row names) for an affirmative sentence that joins a tool of the
    tool documents with a system its row does not name. Tools whose row names no system are not checked."""
    if cat is None:
        return []
    tool_text = " ".join(_tool_docs(retriever))
    fams = [f for f in cat.families.values() if f["folder"] in PAIR_FOLDERS and _stem(f)]
    out: list[tuple[str, dict, list[str]]] = []
    for sentence in SENTENCES.split(answer):
        if NEGATION.search(sentence):
            continue
        tools = [
            t
            for t in dict.fromkeys(m.group(0).rstrip(".,") for m in TOOL_CODE.finditer(sentence))
            if not cat.mentioned(t) and re.search(r"(?<![a-z0-9])" + re.escape(_flat(t).strip()) + r"(?![a-z0-9])", tool_text)
        ]
        named = [f for f in cat.mentioned(sentence) if f in fams]
        for tool in tools:
            systems = tool_systems(cat, retriever, tool)
            if not systems:
                continue
            for f in named:
                if _stem(f) not in systems and all(o[0] != tool or o[1] is not f for o in out):
                    out.append((tool, f, sorted(systems)))
    return out


# ---- alternative article numbers ----------------------------------------------------------------

ART = re.compile(r"Art\.-Nr\.:\s*(\d{6,8})")
VPE = re.compile(r"VPE[^:]*:\s*(\d+)")
LEN = re.compile(r"(?:L[äa]nge L|Length L|Longueur L)[^:]*:\s*(\d+(?:[.,]\d+)?)")


def alt_numbers(
    retriever, family_name: str, length: float, own_number: str
) -> list[dict]:
    """The same variant listed under another article number in a catalogue ('Bezeichnung: BS-6,1x300 ... Art.-Nr.')."""
    key = f"{family_name}×{length:g}".lower().replace(" ", "")
    key2 = key.replace("×", "x")
    found: list[dict] = []
    for c in retriever.chunks:
        if c.get("doc_type") != "catalogue" or not c["text"].startswith(
            "Table on page"
        ):
            continue
        for ln in c["text"].splitlines()[1:]:
            low = ln.lower().replace(" ", "")
            if f"{key}." not in low and f"{key2}." not in low:
                continue
            art = ART.search(ln)
            if not art or art.group(1) == own_number:
                continue
            pu = VPE.search(ln)
            found.append(
                {
                    "number": art.group(1),
                    "pu": pu.group(1) if pu else None,
                    "chunk_id": c["id"],
                    "title": c["title"],
                    "page": c.get("page"),
                    "lang": c.get("doc_lang"),
                    "line": ln,
                }
            )
    return found[:2]
