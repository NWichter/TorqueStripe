"""Shared case memory: feedback becomes a reported case, a project manager confirms it, and confirmed cases plus
project notes come back as SECONDARY sources.

Rules: documents always rank first. Notes and confirmed cases sit in `secondary_sources`, never in `sources`.
If documents support the answer, secondary sources only add context. If only a note or case supports the
answer, the answer says so, evidence is capped at "limited", and nothing from the note reaches the checks
that run on document answers (they have finished before this module runs).
"""

import math
import re
import time
from collections import Counter
from datetime import date

from fastapi import APIRouter, Header, HTTPException

from . import confidence, drafts, levers, norm, projects, qlog, users
from .qlog import STOP as QSTOP
from .textnorm import is_special, tokenize

router = APIRouter()
FILE = "cases.jsonl"
MAX_SECONDARY = 3
NOTE_ONLY_REASONS = ("not_in_documents", None, "")

MARK = {
    "en": "From a team note, not in the SFS documents",
    "de": "Aus einer Team-Notiz, nicht in den SFS-Dokumenten",
    "fr": "D'après une note d'équipe, pas dans les documents SFS",
    "it": "Da una nota del team, non nei documenti SFS",
}
POINTER = {
    "en": "A related entry from your team is shown below. It is not part of the SFS documents.",
    "de": "Ein verwandter Eintrag aus deinem Team steht unten. Er gehört nicht zu den SFS-Dokumenten.",
    "fr": "Une entrée liée de votre équipe est affichée ci-dessous. Elle ne fait pas partie des documents SFS.",
    "it": "Una voce correlata del tuo team è mostrata qui sotto. Non fa parte dei documenti SFS.",
}
TEAM_NOTED = {
    "en": "Not in the SFS documents. Related entry from your team (secondary source, not part of the SFS documents) [{label}]: {text}",
    "de": "Nicht in den SFS-Dokumenten. Verwandter Eintrag aus deinem Team (Zweitquelle, nicht Teil der SFS-Dokumente) [{label}]: {text}",
    "fr": "Pas dans les documents SFS. Entrée liée de votre équipe (source secondaire, pas dans les documents SFS) [{label}] : {text}",
    "it": "Non nei documenti SFS. Voce correlata del tuo team (fonte secondaria, non nei documenti SFS) [{label}]: {text}",
}
GENERIC = frozenset(
    """mm cm roof dach project projekt note notiz team fastener fasteners fastening befestiger befestigung
    layer schicht use used need needed length laenge build buildup site crew installed""".split()
)
STEM = 6
MIN_SHARED, MIN_RATIO = 3, 0.15
EXCERPT = 280
FROM_CASE_REASON = "A confirmed project case, answered earlier from the cited SFS documents. Not retrieved again for this question."
EVIDENCE_REASON = (
    "Only a team note or confirmed case supports this, not the SFS documents."
)


def _terms(text: str) -> list[str]:
    return [
        t
        for t in tokenize(text or "")
        if t not in QSTOP and (len(t) >= 3 or any(c.isdigit() for c in t))
    ]


def _bm25(
    query: list[str], docs: list[list[str]], k1: float = 1.4, b: float = 0.75
) -> list[float]:
    n = len(docs)
    if not n or not query:
        return [0.0] * n
    avg = sum(len(d) for d in docs) / n or 1
    df = Counter(t for d in docs for t in set(d))
    out = []
    for d in docs:
        tf = Counter(d)
        s = 0.0
        for t in set(query):
            if t in tf:
                idf = math.log(1 + (n - df[t] + 0.5) / (df[t] + 0.5))
                s += idf * tf[t] * (k1 + 1) / (tf[t] + k1 * (1 - b + b * len(d) / avg))
        out.append(s)
    return out


def _stem(t: str) -> str:
    """Cuts long words so inflections and German compounds meet ("bewehrung", "bewehrungstreffer")."""
    return t[:STEM] if t.isalpha() and len(t) > STEM else t


def _stems(terms: list[str]) -> list[str]:
    return [_stem(t) for t in terms]


GENERIC = GENERIC | {_stem(t) for t in GENERIC}


def _content(terms: list[str]) -> set[str]:
    return {
        t for t in terms if t[0].isalpha() and not is_special(t) and t not in GENERIC
    }


def _matches(q: list[str], d: list[str], case: bool) -> bool:
    """Same asked code plus one shared content word; without a code at least three shared content words."""
    qc, dc = _content(q), _content(d)
    shared = qc & dc
    codes = {t for t in q if is_special(t)}
    if codes:
        return bool(codes & set(d)) and bool(shared)
    base = min(len(qc), len(dc)) if case else len(qc)
    return len(shared) >= MIN_SHARED and len(shared) / max(1, base) >= MIN_RATIO


def _overlap(q: list[str], d: list[str]) -> tuple[int, bool]:
    shared = set(q) & set(d)
    return len(shared), any(is_special(t) for t in shared)


def _rows() -> dict[str, dict]:
    latest: dict[str, dict] = {}
    for r in qlog._read(FILE):
        latest[r["id"]] = r
    return latest


def all_cases(project_id: str | None = None, status: str | None = None) -> list[dict]:
    rows = sorted(_rows().values(), key=lambda r: r.get("ts", 0), reverse=True)
    if project_id:
        rows = [r for r in rows if r.get("project_id") == project_id]
    if status:
        rows = [r for r in rows if r.get("status") == status]
    return rows


def counts() -> dict:
    rows = _rows().values()
    return {
        "confirmed": sum(1 for r in rows if r["status"] == "confirmed"),
        "reported": sum(1 for r in rows if r["status"] == "reported"),
    }


def record_feedback(
    log_id: str, rating: str, comment: str = "", correct_answer: str = "", user: dict | None = None
) -> dict | None:
    """Store feedback as a reported case. A confirmed case stays confirmed unless a new correction changes its answer."""
    entry = next((e for e in qlog._read("qlog.jsonl") if e["id"] == log_id), None)
    if entry is None:
        return None
    pid = entry.get("project_id")
    proj = projects.get(pid)
    old = _rows().get(log_id)
    correct = (correct_answer or "").strip()[: qlog.A_MAX]
    answer = correct or entry.get("answer") or ""
    confirmed = bool(old and old["status"] == "confirmed" and answer == old["answer"])
    user = user or users.GUEST
    case = {
        "id": log_id,
        "ts": int(time.time()),
        "date": date.today().isoformat(),
        "question": entry.get("question", ""),
        "answer": answer,
        "corrected": bool(correct),
        "rating": rating,
        "comment": (comment or "")[: qlog.C_MAX],
        "issue": rating == "down" or bool((comment or "").strip()) or bool(correct),
        "sources": entry.get("cited") or [],
        "project_id": pid if proj else None,
        "project_name": proj["name"] if proj else None,
        "question_en": norm.english(entry.get("question", "")),
        "answer_en": norm.english(answer),
        "doc_backed": bool(entry.get("status") == "answer" and entry.get("cited") and not correct),
        "buildup": projects.buildup_text(proj) if proj else "",
        "materials": sorted(projects.materials(proj)),
        "status": "confirmed" if confirmed else "reported",
        "confirmed_date": old.get("confirmed_date") if confirmed else None,
        "reported_by": user["name"],
        "reported_at": users.now_iso(),
        "confirmed_by": old.get("confirmed_by") if confirmed else None,
        "confirmed_at": old.get("confirmed_at") if confirmed else None,
        "withdrawn_by": old.get("withdrawn_by") if old else None,
        "withdrawn_at": old.get("withdrawn_at") if old else None,
    }
    qlog._append(FILE, case)
    users.audit("case_reported", user, f"{rating}: {case['question']}", case["project_id"], log_id)
    return case


def migrate() -> int:
    n = 0
    for c in list(_rows().values()):
        new = dict(c)
        if not new.get("reported_by") or new["reported_by"] in users.OLD_AUTHORS:
            new["reported_by"], new["reported_by_former"] = users.FORMER["name"], True
        if new["status"] == "confirmed" and (not new.get("confirmed_by") or new["confirmed_by"] in users.OLD_AUTHORS):
            new["confirmed_by"], new["confirmed_by_former"] = users.FORMER["name"], True
        if new != c:
            qlog._append(FILE, new)
            n += 1
    return n


def confirm(case_id: str, user: dict) -> dict:
    c = _rows().get(case_id)
    if c is None:
        raise HTTPException(404, "Unknown case.")
    if c["rating"] != "up" and not c["corrected"]:
        raise HTTPException(
            422, "Only a helpful answer or a corrected answer can be confirmed."
        )
    c = {
        **c,
        "status": "confirmed",
        "confirmed_date": date.today().isoformat(),
        "confirmed_by": user["name"],
        "confirmed_at": users.now_iso(),
        "ts": int(time.time()),
    }
    qlog._append(FILE, c)
    users.audit("case_confirmed", user, c["question"], c.get("project_id"), case_id)
    return c


def unconfirm(case_id: str, user: dict) -> dict:
    c = _rows().get(case_id)
    if c is None:
        raise HTTPException(404, "Unknown case.")
    c = {
        **c,
        "status": "reported",
        "confirmed_date": None,
        "confirmed_by": None,
        "confirmed_at": None,
        "withdrawn_by": user["name"],
        "withdrawn_at": users.now_iso(),
        "ts": int(time.time()),
    }
    qlog._append(FILE, c)
    users.audit("case_withdrawn", user, c["question"], c.get("project_id"), case_id)
    return c


def secondary(
    question: str, project: dict | None, k: int = MAX_SECONDARY, question_en: str | None = None
) -> list[dict]:
    """Relevant notes of this project, notes of projects with the same build-up materials, and confirmed cases.

    With MEMORY_XLANG the translation the pipeline made is reused (no extra call) and words are compared as stems.
    """
    xlang, match = levers.on("MEMORY_XLANG"), levers.on("MEMORY_MATCH")
    en = question_en if xlang and question_en is not None else norm.english(question)
    q = _terms(question + " " + en)
    if xlang:
        q = _stems(q)
    if not q:
        return []
    cands: list[dict] = []
    mine = project["id"] if project else None
    mats = projects.materials(project)
    for p in projects.all_projects():
        for n in p.get("team_notes") or []:
            cands.append(
                {
                    "kind": "note",
                    "id": n["id"],
                    "text": n["text"],
                    "date": n["created"],
                    "by": n.get("author") or "team",
                    "former": bool(n.get("former")),
                    "terms": _terms(n["text"] + " " + (n.get("text_en") or "")),
                    "project": {"id": p["id"], "name": p["name"]},
                    "own": p["id"] == mine,
                    "same_buildup": bool(mats & projects.materials(p)),
                }
            )
    for c in all_cases(status="confirmed"):
        cands.append(
            {
                "kind": "case",
                "id": c["id"],
                "text": c["answer"],
                "question": c["question"],
                "date": c.get("confirmed_date") or c["date"],
                "by": c.get("confirmed_by") or "",
                "former": bool(c.get("confirmed_by_former")),
                "terms": _terms(
                    c["question"] + " " + (c.get("question_en") or "") + " " + c.get("buildup", "")
                ),
                "qterms": _terms(c["question"] + " " + (c.get("question_en") or "")),
                "doc_backed": bool(c.get("doc_backed")),
                "doc_sources": c.get("sources") or [],
                "project": {"id": c["project_id"], "name": c["project_name"]}
                if c.get("project_id")
                else None,
                "own": bool(mine and c.get("project_id") == mine),
                "same_buildup": bool(mats & set(c.get("materials") or [])),
            }
        )
    if not cands:
        return []
    if xlang:
        for c in cands:
            c["terms"] = _stems(c["terms"])
            if "qterms" in c:
                c["qterms"] = _stems(c["qterms"])
    scores = _bm25(q, [c["terms"] for c in cands])
    out = []
    for c, s in zip(cands, scores):
        n, special = _overlap(q, c.get("qterms") or c["terms"])
        if s <= 0 or n < 2:
            continue
        if match and not _matches(q, c.get("qterms") or c["terms"], c["kind"] == "case"):
            continue
        if not c["own"] and not (c["same_buildup"] or special):
            continue
        base = min(len(set(q)), len(set(c.get("qterms") or []))) if c["kind"] == "case" else len(set(q))
        out.append({**c, "score": round(s, 3), "overlap": n, "special": special, "ratio": round(n / max(1, base), 2)})
    out.sort(key=lambda c: (c["own"], c["score"]), reverse=True)
    return out[:k]


def _fmt(d: str) -> str:
    y, m, day = (d or "").split("-")[:3] if (d or "").count("-") >= 2 else ("", "", "")
    return f"{day}.{m}.{y}" if y else d


def _label(c: dict) -> str:
    proj, d, by = c.get("project"), _fmt(c["date"]), c.get("by") or ""
    where = proj["name"] + ", " if proj else ""
    if c["kind"] == "note":
        if proj and not c.get("own"):
            return f"Note from project {proj['name']} by {by} ({d})"
        return f"Team note by {by} ({where}{d})"
    return f"Similar confirmed case ({where}confirmed by {by}, {d})" if by else f"Similar confirmed case ({where}{d})"


def _public(c: dict) -> dict:
    return {
        "kind": c["kind"],
        "id": c["id"],
        "label": _label(c),
        "text": c["text"],
        "question": c.get("question"),
        "date": c["date"],
        "by": c.get("by"),
        "former": c.get("former", False),
        "project": c.get("project"),
        "own": c["own"],
        "used_as_answer": False,
        "note": "Secondary source. Not part of the SFS documents.",
    }


def apply(res: dict, question: str, project: dict | None) -> None:
    """Attach the project, secondary sources, and (only when documents give nothing) a marked note-based answer."""
    if project:
        res["project"] = {
            "id": project["id"],
            "name": project["name"],
            "demo": bool(project.get("demo")),
            "context": projects.context_text(project),
        }
    try:
        found = secondary(question, project, question_en=res.get("question_en"))
    except Exception:  # noqa: BLE001 - secondary knowledge must never break answering
        found = []
    res["secondary_sources"] = [_public(c) for c in found]
    if not found:
        return
    doc_support = res.get("status") == "answer" and bool(res.get("sources"))
    if res.get("status") == "no_answer" and res.get("reason") not in NOTE_ONLY_REASONS and levers.on("MEMORY_CONSISTENT"):
        res["secondary_sources"] = []
        return
    if (
        doc_support
        or res.get("status") == "clarify"
        or res.get("reason") not in NOTE_ONLY_REASONS
    ):
        return
    best = next((c for c in found if _may_answer(c)), None)
    lang = res.get("language") if res.get("language") in MARK else "en"
    if best is None:
        if res.get("status") == "no_answer":
            if levers.on("MEMORY_CONSISTENT"):
                res["answer"] = _team_noted(found[0], lang)
            else:
                res["answer"] = f"{res.get('answer') or ''} {POINTER[lang]}".strip()
        return
    label = _label(best)
    srcs = _case_sources(best) if best["kind"] == "case" and best.get("doc_backed") else []
    if srcs:
        text = re.sub(r"\s*\[P\d+\]", "", best["text"]).strip()
        res["status"], res["reason"] = "answer", None
        res["sources"] = srcs
        res["answer"] = f"{text} " + "".join(f"[{s['id']}]" for s in srcs)
        res["evidence"] = {"level": "limited", "reasons": [FROM_CASE_REASON]}
        res["from_case"] = True
    else:
        res["status"] = "answer"
        res["reason"] = None
        res["answer"] = f"{MARK[lang]} [{label}]: {best['text']}"
        res["evidence"] = {"level": "limited", "reasons": [EVIDENCE_REASON]}
        res["secondary_only"] = True
    confidence.stamp_confidence(res)
    for s in res["secondary_sources"]:
        if s["id"] == best["id"] and s["kind"] == best["kind"]:
            s["used_as_answer"] = True


def _team_noted(c: dict, lang: str) -> str:
    text = re.sub(r"\s*\[P\d+\]", "", c["text"]).strip()
    if len(text) > EXCERPT:
        text = text[:EXCERPT].rsplit(" ", 1)[0] + " ..."
    return TEAM_NOTED[lang].format(label=_label(c), text=text)


def _may_answer(c: dict) -> bool:
    """A note or case may answer only on a shared product code or measure, or when it covers most of the question."""
    return (c["special"] and c["overlap"] >= 2) or (c["overlap"] >= 5 and c["ratio"] >= 0.6)


def _case_sources(c: dict) -> list[dict]:
    out = []
    for i, s in enumerate(c.get("doc_sources") or [], 1):
        ch = norm.chunk(s.get("chunk_id") or "")
        if not ch:
            continue
        out.append(
            {
                "id": f"P{i}",
                "title": ch.get("title"),
                "file": ch.get("file"),
                "version": ch.get("version"),
                "doc_lang": ch.get("doc_lang"),
                "locator": ch.get("locator"),
                "quote": (ch.get("text") or "")[:300],
                "chunk_id": ch["id"],
                "kind": ch.get("kind"),
                "page": ch.get("page"),
            }
        )
    return out


@router.get("/api/cases")
def list_cases(project_id: str | None = None, status: str | None = None) -> dict:
    return {"items": all_cases(project_id, status), **counts()}


@router.post("/api/cases/{case_id}/confirm")
def confirm_case(
    case_id: str,
    x_admin_token: str | None = Header(None),
    x_demo_user: str | None = Header(None),
) -> dict:
    return confirm(case_id, users.writer(x_admin_token, x_demo_user))


@router.post("/api/cases/{case_id}/unconfirm")
def unconfirm_case(
    case_id: str,
    x_admin_token: str | None = Header(None),
    x_demo_user: str | None = Header(None),
) -> dict:
    return unconfirm(case_id, users.writer(x_admin_token, x_demo_user))


@router.get("/api/projects/{pid}/knowledge")
def knowledge(pid: str) -> dict:
    p = projects.get(pid)
    if p is None:
        raise HTTPException(404, "Unknown project.")
    cases = all_cases(pid)
    asked = [e for e in qlog.joined() if e.get("project_id") == pid][:30]
    return {
        "history": [
            {
                "id": e["id"],
                "ts": e["ts"],
                "question": e["question"],
                "status": e["status"],
                "rating": e["rating"],
            }
            for e in asked
        ],
        "reported": [c for c in cases if c["status"] == "reported"],
        "confirmed": [c for c in cases if c["status"] == "confirmed"],
        "open_issues": [c for c in cases if c["status"] == "reported" and c["issue"]],
        "drafts": drafts.all_drafts(pid, "draft"),
    }
