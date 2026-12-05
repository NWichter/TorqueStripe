"""Simulated sign-in: four synthetic demo users, no password. Guests read and rate only.

A write needs a valid X-Demo-User (user id) or the server's ADMIN_TOKEN. Every write is recorded in audit.jsonl.
"""

import secrets
import time
from datetime import datetime

from fastapi import APIRouter, HTTPException, Query

from . import qlog
from .config import admin_token

router = APIRouter()

DEMO_USERS = [
    {"id": "lena-brunner", "name": "Lena Brunner", "role": "Planning manager"},
    {"id": "marco-keller", "name": "Marco Keller", "role": "SFS application expert"},
    {"id": "sofia-rossi", "name": "Sofia Rossi", "role": "Site lead"},
    {"id": "jan-meier", "name": "Jan Meier", "role": "Roof planner"},
    {"id": "tobias-frei", "name": "Tobias Frei", "role": "SFS application engineer", "engineer": True},
    {"id": "nadia-berger", "name": "Nadia Berger", "role": "SFS application engineer", "engineer": True},
]
BY_ID = {u["id"]: u for u in DEMO_USERS}
GUEST = {"id": "", "name": "Guest", "role": ""}
FORMER = {"id": "", "name": "Beat", "role": "former colleague"}
OLD_AUTHORS = ("team", "", None)


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def current(x_demo_user: str | None) -> dict:
    return BY_ID.get((x_demo_user or "").strip(), GUEST)


def writer(x_admin_token: str | None, x_demo_user: str | None) -> dict:
    """The acting user for a write; raises 401 for guests without a valid admin token."""
    expected = admin_token()
    if x_admin_token and expected and secrets.compare_digest(x_admin_token, expected):
        return {"id": "admin", "name": "Admin", "role": "Team token"}
    u = current(x_demo_user)
    if u is GUEST:
        raise HTTPException(401, "Sign in to write. Guests can only read and rate.")
    return u


def audit(kind: str, user: dict, text: str, project_id: str | None = None, ref: str | None = None) -> None:
    qlog._append("audit.jsonl", {"at": now_iso(), "ts": int(time.time()), "kind": kind, "by": user["name"], "text": text[:200], "project_id": project_id, "ref": ref})


def audit_list(limit: int = 100) -> list[dict]:
    return list(reversed(qlog._read("audit.jsonl")))[:limit]


@router.get("/api/users")
def users() -> dict:
    return {"items": DEMO_USERS, "simulated": True}


@router.get("/api/audit")
def audit_api(limit: int = Query(100, ge=1, le=500)) -> dict:
    return {"items": audit_list(limit)}
