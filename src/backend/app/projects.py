"""Projects: roof build-ups planners select in the chat, plus short team notes per project.

Files in SFS_INDEX_DIR/projects/: one <id>.json per project (notes inside). Reading is open, writes need ADMIN_TOKEN.
The six demo projects are synthetic and marked demo; they are written once on first access.
"""

import json
import re
import threading
import time
import uuid
from datetime import date

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from . import documents, norm, users
from .config import index_dir

router = APIRouter()
_lock = threading.RLock()
NOTE_MAX = 600
NOTE_AUTHOR = "team"
SEED_AUTHORS = {"logistik-pratteln": "Beat", "einkauf-lugano": "Beat", "schule-bern": "Lena Brunner"}
PID_RE = re.compile(r"[a-z0-9-]{1,60}")


class Layer(BaseModel):
    type: str = Field("", max_length=60)
    thickness_mm: float | None = Field(None, ge=0, le=1000)


class Roof(BaseModel):
    deck: Layer = Layer()
    insulation: Layer = Layer()
    membrane: Layer = Layer()


class ProjectIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    location: str = Field("", max_length=60)
    building_type: str = Field("", max_length=60)
    roof: Roof = Roof()
    planner: str = Field("", max_length=60)
    notes: str = Field("", max_length=600)


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=NOTE_MAX)


def _dir():
    d = index_dir() / "projects"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _layer(t: str, mm: float | None) -> dict:
    return {"type": t, "thickness_mm": mm}


def _demo(pid, name, loc, btype, deck, ins, mem, planner, notes, team_notes=()):
    return {
        "id": pid,
        "name": name,
        "demo": True,
        "location": loc,
        "building_type": btype,
        "roof": {
            "deck": _layer(*deck),
            "insulation": _layer(*ins),
            "membrane": _layer(*mem),
        },
        "planner": planner,
        "notes": notes,
        "created": "2026-12-04",
        "team_notes": [
            {
                "id": f"{pid}-n{i}",
                "text": t,
                "author": SEED_AUTHORS.get(pid, NOTE_AUTHOR),
                "former": SEED_AUTHORS.get(pid) == users.FORMER["name"],
                "created": "2026-12-03",
                "created_at": "2026-12-03T14:20:00",
            }
            for i, t in enumerate(team_notes, 1)
        ],
    }


SEEDS = [
    _demo(
        "logistik-pratteln",
        "Logistics hall Pratteln",
        "Pratteln BL",
        "Logistics hall",
        ("Steel trapezoidal deck", 0.75),
        ("PIR", 200),
        ("TPO", 1.8),
        "A. Muster (demo)",
        "Demo project, fictitious data. Large roof, high wind suction in the edge zones.",
        [
            "Demo note: the edge zones were fastened at a higher density after the wind-load check. Ask the planner before changing the pattern."
        ],
    ),
    _demo(
        "schule-bern",
        "School roof Bern",
        "Bern BE",
        "School",
        ("Concrete", 200),
        ("EPS", 160),
        ("Bitumen", 5),
        "B. Beispiel (demo)",
        "Demo project, fictitious data. Refurbishment of a flat roof on a concrete slab.",
        ["Demo note: on the concrete slab the old bitumen layer was left in place and the insulation was fastened through it with longer fasteners."],
    ),
    _demo(
        "einkauf-lugano",
        "Retail centre Lugano",
        "Lugano TI",
        "Retail centre",
        ("Steel trapezoidal deck", 0.88),
        ("Mineral wool", 120),
        ("PVC", 1.5),
        "C. Esempio (demo)",
        "Demo project, fictitious data. Mineral wool for fire protection requirements.",
        [
            "Demo note: with mineral wool the compression under the plate was checked on site and a longer fastener than first planned was needed."
        ],
    ),
    _demo(
        "buero-chur",
        "Timber office Chur",
        "Chur GR",
        "Office building",
        ("Timber", 120),
        ("Mineral wool", 240),
        ("PVC", 1.5),
        "D. Beispiel (demo)",
        "Demo project, fictitious data. Timber roof element with thick insulation.",
    ),
    _demo(
        "sanierung-lausanne",
        "Renovation Lausanne",
        "Lausanne VD",
        "Residential renovation",
        ("Concrete", 180),
        ("PIR", 80),
        ("Bitumen", 4),
        "E. Exemple (demo)",
        "Demo project, fictitious data. Thin insulation on top of an old bitumen layer.",
    ),
    _demo(
        "kuehllager-basel",
        "Cold store Basel",
        "Basel BS",
        "Cold store",
        ("Steel trapezoidal deck", 0.75),
        ("PIR", 160),
        ("TPO", 1.5),
        "F. Muster (demo)",
        "Demo project, fictitious data. Vapour barrier and cold-store roof build-up.",
    ),
]


def _write(p: dict) -> None:
    f = _dir() / f"{p['id']}.json"
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(f)


def _seed() -> None:
    with _lock:
        marker = _dir() / ".seeded"
        if marker.exists():
            return
        for p in SEEDS:
            if not (_dir() / f"{p['id']}.json").exists():
                _write(p)
        marker.write_text("1")


def all_projects() -> list[dict]:
    _seed()
    out = []
    for f in sorted(_dir().glob("*.json")):
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return sorted(out, key=lambda p: p["name"])


def get(pid: str | None) -> dict | None:
    if not pid or not PID_RE.fullmatch(pid):
        return None
    _seed()
    try:
        return json.loads((_dir() / f"{pid}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _num(x) -> str:
    return f"{x:g}"


def _lay(l: dict) -> str:
    t, mm = l.get("type") or "", l.get("thickness_mm")
    if mm is None:
        return t
    return f"{t} {_num(mm)} mm".strip()


def context_text(p: dict) -> str:
    """Compact build-up, e.g. 'Logistics hall Pratteln (Pratteln BL): Steel trapezoidal deck 0.75 mm, PIR 200 mm, TPO 1.8 mm membrane'."""
    r = p.get("roof") or {}
    parts = [_lay(r.get("deck") or {}), _lay(r.get("insulation") or {})]
    m = r.get("membrane") or {}
    mem = _lay(m)
    if mem:
        parts.append(mem + " membrane")
    ins = (r.get("insulation") or {}).get("thickness_mm")
    if ins is not None:
        parts.append(
            f"build-up above the deck about {_num(ins + (m.get('thickness_mm') or 0))} mm"
        )
    head = p["name"] + (f" ({p['location']})" if p.get("location") else "")
    return f"{head}: " + ", ".join(x for x in parts if x)


def buildup_text(p: dict) -> str:
    """Material words of the build-up, used to match similar projects."""
    r = p.get("roof") or {}
    return " ".join(
        f"{(r.get(k) or {}).get('type', '')} {(r.get(k) or {}).get('thickness_mm') or ''}"
        for k in ("deck", "insulation", "membrane")
    ).strip()


def materials(p: dict | None) -> set[str]:
    """Insulation and membrane types, the part of a build-up that decides whether another project's note is comparable."""
    r = (p or {}).get("roof") or {}
    return {(r.get(k) or {}).get("type", "").lower() for k in ("insulation", "membrane")} - {""}


def combine(question: str, p: dict | None) -> str:
    """Question plus compact project context; the model uses it only for parameters the question lacks."""
    if not p:
        return question
    return f"{question} [project context, use only for missing build-up parameters: {context_text(p)}]"


def migrate() -> int:
    """Notes and cases without a real author belong to a former colleague, Beat. Idempotent; returns the number changed."""
    from . import cases

    n = 0
    with _lock:
        for p in all_projects():
            changed = False
            for note in p.get("team_notes") or []:
                if note.get("author") in users.OLD_AUTHORS or (note.get("author") == users.FORMER["name"] and not note.get("former")):
                    note["author"], note["former"] = users.FORMER["name"], True
                    changed = True
                    n += 1
            if changed:
                _write(p)
    n += cases.migrate()
    if n:
        users.audit("migration", users.FORMER, f"{n} notes/cases without author assigned to Beat (former colleague)")
    return n


def public(p: dict) -> dict:
    return {**p, "notes_count": len(p.get("team_notes") or [])}


@router.get("/api/projects")
def list_projects() -> dict:
    return {"items": [{**public(p), "team_notes": None} for p in all_projects()]}


@router.get("/api/projects/{pid}")
def get_project(pid: str) -> dict:
    p = get(pid)
    if p is None:
        raise HTTPException(404, "Unknown project.")
    return {**public(p), "context": context_text(p)}


@router.post("/api/projects")
def create_project(body: ProjectIn, x_admin_token: str | None = Header(None)) -> dict:
    documents.require_token(x_admin_token)
    _seed()
    base = re.sub(r"[^a-z0-9]+", "-", body.name.lower()).strip("-")[:40] or "project"
    with _lock:
        pid, n = base, 2
        while (_dir() / f"{pid}.json").exists():
            pid, n = f"{base}-{n}", n + 1
        p = {
            "id": pid,
            **body.model_dump(),
            "demo": False,
            "created": date.today().isoformat(),
            "team_notes": [],
        }
        _write(p)
    return public(p)


def add_note_fields(pid: str, fields: dict) -> dict:
    """A normal project note created by the server (for example from a confirmed draft)."""
    text_en = norm.english(fields["text"])
    with _lock:
        p = get(pid)
        if p is None:
            raise HTTPException(404, "Unknown project.")
        note = {
            "id": uuid.uuid4().hex[:8],
            "created": date.today().isoformat(),
            "created_at": users.now_iso(),
            "text_en": text_en,
            "ts": int(time.time()),
            **fields,
        }
        p.setdefault("team_notes", []).append(note)
        _write(p)
    return note


@router.get("/api/projects/{pid}/notes")
def list_notes(pid: str) -> dict:
    p = get(pid)
    if p is None:
        raise HTTPException(404, "Unknown project.")
    return {
        "items": sorted(
            p.get("team_notes") or [],
            key=lambda n: (n["created"], n.get("ts", 0)),
            reverse=True,
        )
    }


@router.post("/api/projects/{pid}/notes")
def add_note(pid: str, body: NoteIn, x_admin_token: str | None = Header(None),
    x_demo_user: str | None = Header(None)) -> dict:
    user = users.writer(x_admin_token, x_demo_user)
    text = body.text.strip()
    if not text:
        raise HTTPException(422, "Note is empty.")
    text_en = norm.english(text)
    with _lock:
        p = get(pid)
        if p is None:
            raise HTTPException(404, "Unknown project.")
        note = {
            "id": uuid.uuid4().hex[:8],
            "text": text,
            "author": user["name"],
            "created": date.today().isoformat(),
            "created_at": users.now_iso(),
            "text_en": text_en,
            "ts": int(time.time()),
        }
        p.setdefault("team_notes", []).append(note)
        _write(p)
    users.audit("note_added", user, f"{p['name']}: {text}", pid, note["id"])
    return note


@router.put("/api/projects/{pid}/notes/{nid}")
def edit_note(
    pid: str, nid: str, body: NoteIn, x_admin_token: str | None = Header(None),
    x_demo_user: str | None = Header(None)
) -> dict:
    user = users.writer(x_admin_token, x_demo_user)
    with _lock:
        p = get(pid)
        for n in (p or {}).get("team_notes", []):
            if n["id"] == nid:
                n["text"] = body.text.strip()
                n["text_en"] = norm.english(n["text"])
                n["edited_by"], n["edited_at"] = user["name"], users.now_iso()
                _write(p)
                users.audit("note_edited", user, f"{p['name']}: {n['text']}", pid, nid)
                return n
    raise HTTPException(404, "Unknown note.")


@router.delete("/api/projects/{pid}/notes/{nid}")
def delete_note(pid: str, nid: str, x_admin_token: str | None = Header(None),
    x_demo_user: str | None = Header(None)) -> dict:
    user = users.writer(x_admin_token, x_demo_user)
    with _lock:
        p = get(pid)
        if p is not None:
            gone = next((n for n in p.get("team_notes", []) if n["id"] == nid), None)
            keep = [n for n in p.get("team_notes", []) if n["id"] != nid]
            if len(keep) != len(p.get("team_notes", [])):
                p["team_notes"] = keep
                _write(p)
                users.audit("note_deleted", user, f"{p['name']}: {gone['text']}", pid, nid)
                return {"ok": True}
    raise HTTPException(404, "Unknown note.")
