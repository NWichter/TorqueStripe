"""Draft notes from feedback. A comment or correction becomes an unconfirmed draft that no answer or
"From your team" card ever uses. A signed-in user confirms it (it becomes a normal project note) or discards it.
Feedback without a project creates no draft; it stays in the question log only.
"""

import time
from datetime import date

from fastapi import APIRouter, Header, HTTPException

from . import projects, qlog, users

router = APIRouter()
FILE = "drafts.jsonl"


def _rows() -> dict[str, dict]:
    latest: dict[str, dict] = {}
    for r in qlog._read(FILE):
        latest[r["id"]] = r
    return latest


def all_drafts(project_id: str | None = None, status: str | None = None) -> list[dict]:
    rows = sorted(_rows().values(), key=lambda r: r["ts"], reverse=True)
    if project_id:
        rows = [r for r in rows if r.get("project_id") == project_id]
    return [r for r in rows if not status or r["status"] == status]


def create_from_feedback(
    log_id: str, comment: str, correct_answer: str, user: dict
) -> dict | None:
    """One draft per answer; a newer feedback replaces an open draft, never a confirmed or discarded one."""
    comment, correct = (comment or "").strip(), (correct_answer or "").strip()
    if not (comment or correct):
        return None
    entry = next((e for e in qlog._read("qlog.jsonl") if e["id"] == log_id), None)
    if entry is None:
        return None
    old = _rows().get(log_id)
    if old and old["status"] != "draft":
        return None
    proj = projects.get(entry.get("project_id"))
    if proj is None:
        return None
    text = " ".join(
        x
        for x in (
            f"Correction: {correct}" if correct else "",
            f"Comment: {comment}" if comment else "",
        )
        if x
    )
    rec = {
        "id": log_id,
        "status": "draft",
        "ts": int(time.time()),
        "created": date.today().isoformat(),
        "created_at": users.now_iso(),
        "project_id": proj["id"],
        "project_name": proj["name"],
        "question": entry.get("question", ""),
        "comment": comment,
        "correct_answer": correct,
        "text": text,
        "author": user["name"],
    }
    qlog._append(FILE, rec)
    if not old:
        users.audit(
            "draft_created",
            user,
            f"{rec['project_name']}: {text}",
            rec["project_id"],
            log_id,
        )
    return rec


def _get(draft_id: str) -> dict:
    d = _rows().get(draft_id)
    if d is None:
        raise HTTPException(404, "Unknown draft.")
    if d["status"] != "draft":
        raise HTTPException(409, f"Draft is already {d['status']}.")
    return d


def confirm(draft_id: str, user: dict) -> dict:
    d = _get(draft_id)
    if not d.get("project_id"):
        raise HTTPException(
            422, "A draft without a project cannot become a project note."
        )
    now = users.now_iso()
    note = projects.add_note_fields(
        d["project_id"],
        {
            "text": f"Q: {d['question']} {d['text']}".strip(),
            "author": d["author"],
            "from_feedback": d["id"],
            "confirmed_by": user["name"],
            "confirmed_at": now,
        },
    )
    done = {
        **d,
        "status": "confirmed",
        "confirmed_by": user["name"],
        "confirmed_at": now,
        "note_id": note["id"],
        "ts": int(time.time()),
    }
    qlog._append(FILE, done)
    users.audit("draft_confirmed", user, d["text"], d["project_id"], d["id"])
    return done


def discard(draft_id: str, user: dict) -> dict:
    d = _get(draft_id)
    done = {
        **d,
        "status": "discarded",
        "discarded_by": user["name"],
        "discarded_at": users.now_iso(),
        "ts": int(time.time()),
    }
    qlog._append(FILE, done)
    users.audit("draft_discarded", user, d["text"], d.get("project_id"), d["id"])
    return done


@router.get("/api/drafts")
def list_drafts(project_id: str | None = None, status: str | None = "draft") -> dict:
    return {"items": all_drafts(project_id, status or None)}


@router.post("/api/drafts/{draft_id}/confirm")
def confirm_draft(
    draft_id: str,
    x_admin_token: str | None = Header(None),
    x_demo_user: str | None = Header(None),
) -> dict:
    return confirm(draft_id, users.writer(x_admin_token, x_demo_user))


@router.post("/api/drafts/{draft_id}/discard")
def discard_draft(
    draft_id: str,
    x_admin_token: str | None = Header(None),
    x_demo_user: str | None = Header(None),
) -> dict:
    return discard(draft_id, users.writer(x_admin_token, x_demo_user))
