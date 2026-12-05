"""Evidence strength of an answer, computed by code from the checks that were run. No percentages."""

import json
import re

from .config import index_dir
from .ingest.docmeta import OFFICIAL_TYPES

SECONDARY = {"transcript", "image", "other"}
CONDITIONAL_REASON = "The answer holds a condition; check that it applies to the case."
KEY_PAIR = re.compile(r"([^;:.]+?):\s*([^;]+?)(?=;|$)")


def load_conflicts() -> list[dict]:
    p = index_dir() / "insights.json"
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return data.get("sections", {}).get("conflicts", []) or []
    except (OSError, ValueError, AttributeError):
        return []


def _row_pairs(text: str) -> dict[tuple[str, str], str]:
    """{(row label, attribute): value} from table chunk lines 'Label: x. Attr: v; Attr: w'."""
    out = {}
    for ln in text.splitlines()[1:]:
        head, _, rest = ln.partition(". ")
        if not rest:
            continue
        for m in KEY_PAIR.finditer(rest):
            out[(head.strip().lower(), m[1].strip().lower())] = m[2].strip().lower()
    return out


def find_conflicts(cited: list[dict], conflicts: list[dict] | None = None) -> list[str]:
    """Reasons for conflicting values among the cited chunks."""
    reasons = []
    ids = {c["id"] for c in cited}
    for item in conflicts if conflicts is not None else load_conflicts():
        locs = item.get("locations") or []
        if item.get("status") not in (None, "confirmed", "candidate"):
            continue
        hit = [loc for loc in locs if loc.get("chunk_id") in ids]
        if not hit:
            continue
        vals = "; ".join(
            f"{loc.get('value')} ({loc.get('title')}, {loc.get('locator')})"
            for loc in locs[:3]
        )
        reasons.append(
            f"Documents disagree on {item.get('attribute')} of {item.get('product')}: {vals}."
        )
    seen: dict[tuple[str, str], tuple[str, dict]] = {}
    for c in cited:
        if not c.get("table"):
            continue
        for key, val in _row_pairs(c["text"]).items():
            if key in seen and seen[key][0] != val and seen[key][1]["id"] != c["id"]:
                o = seen[key][1]
                reasons.append(
                    f"Two cited passages give different values for '{key[1]}' ({key[0]}): "
                    f"{seen[key][0]} ({o['title']}, {o['locator']}) vs {val} ({c['title']}, {c['locator']})."
                )
            seen.setdefault(key, (val, c))
    return reasons[:3]


def assess(
    sources: list[dict],
    chunks: list[dict],
    *,
    unanswered_parts: bool = False,
    numbers_unbound: list[str] | None = None,
    numbers_outside_sentences: list[str] | None = None,
    conflicts: list[dict] | None = None,
    source_conflicts: list[str] | None = None,
    conditional: bool = False,
) -> dict:
    """Level of a status=answer result, from the checks that were run.

    verified: the cited sentence is found verbatim, all numbers are in the cited sentences, official
    document, newest version, all parts answered. supported: official and numbers in the passages, but
    one minor gap (sentence matched by meaning, number only elsewhere in the passage, unit not tied).
    limited: scan or photo value, unanswered part, older version, secondary source, or several minor gaps.
    conflicting: cited places disagree. A conditional answer (conditional=True) is at most supported.
    A limited result carries severity major (a major reason is present) or minor (only several minor gaps).
    """
    major: list[str] = []
    minor: list[str] = []
    for s, c in zip(sources, chunks):
        mode = s.get("highlight_mode")
        if mode in ("fuzzy", "fallback"):
            minor.append(f"Cited sentence matched by meaning, not verbatim ({s['title']}, {s['locator']}).")
        if c.get("via") == "apertus-vision" or c.get("ocr"):
            major.append(
                f"Value read from a scanned image ({s['title']}, {s['locator']}) - check the original."
            )
        dt = c.get("doc_type")
        if s.get("secondary") or c.get("secondary") or dt == "team_note":
            major.append(
                f"From a team note, not in the SFS documents ({s['title']}, {s['locator']})."
            )
        elif dt in SECONDARY:
            major.append(f"Source is a {dt} / secondary document ({s['title']}).")
        elif dt and dt not in OFFICIAL_TYPES:
            major.append(f"Source type is {dt}, not a technical product document.")
        if s.get("newer_version"):
            nv = s["newer_version"]
            major.append(
                f"A newer version exists: {nv['title']} {nv.get('version') or ''}.".replace("  ", " ")
            )
    if unanswered_parts:
        major.append("A part of the question is not answered by the documents.")
    if numbers_unbound:
        minor.append("Number not tied to its unit in the passage: " + ", ".join(numbers_unbound[:3]) + ".")
    if numbers_outside_sentences:
        minor.append(
            "Number found in the passage but not in the cited sentence: "
            + ", ".join(numbers_outside_sentences[:3])
            + "."
        )
    major, minor = list(dict.fromkeys(major)), list(dict.fromkeys(minor))
    conflict = find_conflicts(chunks, conflicts) + list(source_conflicts or [])
    if conflict:
        return {"level": "conflicting", "reasons": conflict + major + minor}
    if major or len(minor) >= 2:
        return {"level": "limited", "severity": "major" if major else "minor", "reasons": major + minor}
    if minor:
        return {"level": "supported", "reasons": minor}
    if conditional:
        return {"level": "supported", "reasons": [CONDITIONAL_REASON]}
    return {
        "level": "verified",
        "reasons": [
            "Cited sentence found verbatim; numbers in the cited sentences; official document; newest version; all parts answered."
        ],
    }
