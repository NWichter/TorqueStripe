"""Split a passage into citable units (sentences, bullets, table rows) that are exact substrings of it."""

import re

ROW = re.compile(r".+?:\s.+;\s.+?:\s")
BULLET = re.compile(r"(?:(?<=\n)|(?<=\s))[•·▪●‣]\s*")
MIN_UNIT = 25
MAX_UNIT = 500


def _pieces(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """Boundaries inside one non-table block of text[start:end]."""
    cuts = {start, end}
    block = text[start:end]
    for m in BULLET.finditer(block):
        cuts.add(start + m.start())
    for m in re.finditer(r"[.!?:]\s+(?=[A-ZÄÖÜ•·▪●0-9])", block):
        cuts.add(start + m.end())
    for m in re.finditer(r"\n", block):
        prev = block.rfind("\n", 0, m.start()) + 1
        if m.start() - prev < 40 and block[prev : m.start()].strip():
            cuts.add(start + m.end())
    pts = sorted(cuts)
    return [(a, b) for a, b in zip(pts, pts[1:]) if text[a:b].strip()]


def split_units(text: str) -> list[str]:
    """Units in reading order; each is text[a:b].strip(), so it can be found verbatim in the passage."""
    spans: list[tuple[int, int]] = []
    pos = 0
    for line in text.splitlines(keepends=True):
        a, b = pos, pos + len(line)
        pos = b
        if not line.strip():
            continue
        if ROW.search(line):
            spans.append((a, b))
        elif (
            spans
            and not _ends_unit(text[spans[-1][0] : spans[-1][1]])
            and not ROW.search(text[spans[-1][0] : spans[-1][1]])
        ):
            spans[-1] = (spans[-1][0], b)
        else:
            spans.append((a, b))
    out: list[tuple[int, int]] = []
    for a, b in spans:
        if ROW.search(text[a:b]):
            out.append((a, b))
        else:
            out += _pieces(text, a, b)
    merged: list[tuple[int, int]] = []
    carry = None
    for a, b in out:
        if carry is not None:
            a = carry
            carry = None
        if len(text[a:b].strip()) < MIN_UNIT and not ROW.search(text[a:b]):
            carry = a
            continue
        merged.append((a, b))
    if carry is not None:
        if merged:
            merged[-1] = (merged[-1][0], len(text))
        else:
            merged.append((carry, len(text)))
    units: list[str] = []
    for a, b in merged:
        u = text[a:b].strip()
        while len(u) > MAX_UNIT:
            cut = u.rfind(" ", 0, MAX_UNIT)
            cut = cut if cut > MAX_UNIT // 2 else MAX_UNIT
            units.append(u[:cut].strip())
            u = u[cut:].strip()
        if u:
            units.append(u)
    return units


def _ends_unit(chunk: str) -> bool:
    return bool(re.search(r"[.!?:;]\s*$", chunk.rstrip()))
