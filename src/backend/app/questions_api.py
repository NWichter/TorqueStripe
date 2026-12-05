"""Question log, feedback and CSV export. Admin API only; no UI."""

from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import cases, documents, drafts, engineer, qlog, users

router = APIRouter()


@router.get("/api/questions")
def list_questions(
    status: str | None = None,
    rating: str | None = Query(None, description="up | down | none"),
    language: str | None = None,
    limit: int = Query(200, ge=1, le=500),
    x_admin_token: str | None = Header(None),
    needs_engineer: bool | None = None,
    source: str = Query("chat", description="chat | batch | all"),
) -> dict:
    documents.require_token(x_admin_token)
    out = qlog.questions(status, rating, language, limit, needs_engineer, source)
    out["stats"]["engineer"] = engineer.stats()
    return out


class Feedback(BaseModel):
    log_id: str = Field(max_length=40)
    rating: str
    comment: str | None = Field(None, max_length=1000)
    correct_answer: str | None = Field(None, max_length=1000)
    project_id: str | None = None


@router.post("/api/feedback")
def feedback(body: Feedback, x_demo_user: str | None = Header(None)) -> dict:
    if body.rating not in ("up", "down"):
        raise HTTPException(422, "rating must be 'up' or 'down'.")
    if not qlog.add_feedback(
        body.log_id, body.rating, body.comment or "", body.correct_answer or ""
    ):
        raise HTTPException(404, "Unknown log_id.")
    case = cases.record_feedback(body.log_id, body.rating, body.comment or "", body.correct_answer or "", users.current(x_demo_user))
    who = users.current(x_demo_user)
    draft = drafts.create_from_feedback(body.log_id, body.comment or "", body.correct_answer or "", who)
    return {"ok": True, "case_id": case["id"] if case else None, "status": case["status"] if case else None, "draft_id": draft["id"] if draft else None}


@router.get("/api/questions/export.csv")
def export_csv(x_admin_token: str | None = Header(None)) -> Response:
    documents.require_token(x_admin_token)
    return Response(
        qlog.export_csv(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="questions.csv"'},
    )
