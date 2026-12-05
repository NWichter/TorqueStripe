"""Column roles of table rows: a value an answer gives for a role (sleeve length, fastener length, packaging
unit) must be the cell of that role in the row of the code it stands next to.

Table rows are written "Product code: X. Header: v; Header: v". Merged header cells repeat the whole header text
for every value ("Sleeve length Fastener length PU Material no.: 210; ...: 190; ..."); the header is split into
its roles and the values are assigned by position, only when their number equals the number of roles.
"""

import re
from collections import defaultdict

from .ingest.docmeta import normalize_code

ROW_DOC_TYPES = ("product_sheet", "catalogue")
HEAD_NOUNS = {
    "length", "diameter", "thickness", "width", "depth", "height", "weight", "no.", "number",
    "pu", "vpe", "unit", "size", "quantity",
}  # fmt: skip
LENGTH = r"(length|l[äa]nge|longueur|lunghezza)"
KINDS = {
    "sleeve length": re.compile(
        rf"(sleeve|h[üu]lse|douille|manchon|manicotto|boccola)\w*[\s\-]*{LENGTH}|{LENGTH}\s*(of|der|de|du|della)?\s*(the )?"
        r"(sleeve|h[üu]lse|douille|manchon|manicotto|boccola)",
        re.I,
    ),
    "fastener length": re.compile(
        rf"(fastener|befestiger|schraube|vis|fixation|fissaggio|vite)\w*[\s\-]*{LENGTH}|{LENGTH}\s*(of|der|de|du|della)?\s*"
        r"(the )?(fastener|befestiger|schraube|vis|fixation|fissaggio|vite)",
        re.I,
    ),
    "packaging unit": re.compile(
        r"(?<![A-Za-z])(PU|VPE|VE)(?![A-Za-z])|packag\w+ unit|packing unit|verpackungseinheit|unit[ée] de conditionnement|"
        r"conditionnement|confezione|unit[àa] di (imballo|confezion\w*)",
        re.I,
    ),
}
CODE = re.compile(
    r"(?<![A-Za-z0-9])[A-Z][A-Za-z0-9]*(?:[-/][A-Za-z0-9,.]+)*(?:\s?[×xX]\s?\d+(?:[,.]\d+)?[a-z]?)?"
)
LINE = re.compile(r"^(?P<key>[^:.]{2,40}): (?P<code>[^;]+?)\. (?P<rest>.+)$")
SENTENCES = re.compile(r"(?<=[.;!?])\s+(?=[A-ZÄÖÜÉÈÀ\-•*0-9(])|\n+")
NUMBER = re.compile(r"\d{1,4}")


def roles(header: str) -> list[str]:
    """'Sleeve length Fastener length PU Material no.' -> four roles, each ending in its head noun."""
    out, cur = [], []
    for tok in header.split():
        cur.append(tok)
        if tok.lower() in HEAD_NOUNS:
            out.append(" ".join(cur))
            cur = []
    if cur:
        out.append(" ".join(cur))
    return out


def kind_of(role: str) -> str | None:
    return next((k for k, rx in KINDS.items() if rx.search(role)), None)


def _cells(rest: str) -> list[tuple[str, str]]:
    """(role, value) of a row; a group of equal headers is mapped by position or skipped."""
    segs = [s.partition(": ") for s in rest.split("; ")]
    groups: list[tuple[str, list[str]]] = []
    for head, sep, value in segs:
        if not sep:
            continue
        if groups and groups[-1][0] == head.strip():
            groups[-1][1].append(value.strip())
        else:
            groups.append((head.strip(), [value.strip()]))
    out = []
    for head, values in groups:
        rs = roles(head)
        if len(rs) == len(values):
            out += list(zip(rs, values))
        elif len(rs) == 1:
            out += [(rs[0], v) for v in values]
    return out


def _keys(value: str) -> set[str]:
    keys = {normalize_code(value)}
    keys |= {
        normalize_code(m.group(0))
        for m in CODE.finditer(value)
        if re.search(r"[×xX]\s?\d", m.group(0))
    }
    return keys


def index(retriever) -> dict:
    """{'cells': code -> kind -> {values}, 'other': code -> {role: value}, 'pu': code -> {values}} built once."""
    cached = getattr(retriever, "_column_index", None)
    if cached is not None:
        return cached
    kinds: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    cells: dict[str, dict[str, str]] = defaultdict(dict)
    for c in retriever.chunks:
        if c.get("doc_type") not in ROW_DOC_TYPES or not c.get("table"):
            continue
        for line in c["text"].splitlines()[1:]:
            m = LINE.match(line.strip())
            if not m:
                continue
            row = _cells(m.group("rest"))
            for key in _keys(m.group("code")):
                for role, value in row:
                    cells[key][role] = value
                    kind = kind_of(role)
                    if kind and NUMBER.fullmatch(value.strip()):
                        kinds[key][kind].add(value.strip())
    idx = retriever._column_index = {"kinds": kinds, "cells": cells}
    return idx


UNIT_VALUE = re.compile(
    r"(?:VPE|PU|packag\w*\s+unit|packing\s+unit|verpackungseinheit)[^:\d]{0,20}:?\s*(\d{1,5})", re.I
)


def _listed_units(retriever, code: str) -> set[str]:
    """Packaging units that any table line naming the code gives (another document may list the same variant)."""
    memo = retriever.__dict__.setdefault("_unit_memo", {})
    if code not in memo:
        found: set[str] = set()
        for c in retriever.chunks:
            if not c.get("table"):
                continue
            for line in c["text"].splitlines()[1:]:
                at = normalize_code(line).find(code)
                end = at + len(code)
                if at >= 0 and not normalize_code(line)[end : end + 1].isdigit():
                    found |= set(UNIT_VALUE.findall(line))
        memo[code] = found
    return memo[code]


def _known_codes(text: str, idx: dict) -> list[str]:
    seen = []
    for m in CODE.finditer(text):
        k = normalize_code(m.group(0).rstrip(".,"))
        if k in idx["kinds"] and k not in seen:
            seen.append(k)
    return seen


GAP = r"[^\d;.\n]{0,40}?"
LIST = r"((?:\s*(?:,|/|and|und|et|e|or|oder|ou|bzw\.)\s*\d{1,4}(?:\s*mm)?)*)"


def _claimed(sentence: str, kind: str) -> list[str]:
    """Numbers the sentence gives right after a phrase of the role: 'sleeve lengths 210 mm and 190 mm'."""
    out: list[str] = []
    for m in KINDS[kind].finditer(sentence):
        tail = sentence[m.end() : m.end() + 120]
        n = re.match(
            GAP
            + r"(\d{1,4})\b(?!\s*[×xX]\s?\d)(?:\s*(?:mm|pcs\.?|pieces|pi[èe]ces|pezzi|St[üu]ck|St\.|pz)\b)?",
            tail,
        )
        if not n or any(rx.search(tail[: n.start(1)]) for rx in KINDS.values()):
            continue
        out.append(n.group(1))
        more = re.match(LIST, tail[n.end() :])
        out += NUMBER.findall(more.group(1)) if more else []
    return out


def check(answer: str, question: str, retriever) -> list[dict]:
    """[{'claim', 'row'}]: values given for a role that are not the cell of that role in the row of the code.
    A sleeve or fastener length counts when it is another cell of the same row; a packaging unit when no row
    that names the code carries it. The code is the one of the sentence, for a packaging unit also the one of
    the sentence before."""
    idx = index(retriever)
    found: list[dict] = []
    previous: list[str] = []
    for sentence in SENTENCES.split(answer):
        here = _known_codes(sentence, idx)
        codes = here if here else previous
        previous = here or previous
        if len(codes) != 1:
            continue
        code = codes[0]
        kinds, cells = idx["kinds"][code], idx["cells"][code]
        row_text = "; ".join(f"{r} {v}" for r, v in cells.items())
        for kind in KINDS:
            have = kinds.get(kind)
            if not have or (kind != "packaging unit" and not here):
                continue
            if kind == "packaging unit":
                have = have | _listed_units(retriever, code)
            for n in _claimed(sentence, kind):
                if n in have:
                    continue
                other = {v for r, v in cells.items() if kind_of(r) != kind}
                if kind != "packaging unit" and n not in other:
                    continue
                found.append(
                    {
                        "claim": f"{code}: {kind} {n}",
                        "row": f"{code}: {kind} {', '.join(sorted(have))} (row: {row_text})",
                    }
                )
    return found
