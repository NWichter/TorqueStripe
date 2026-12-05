"""Admin-only demo reset: bring the demo state back to the seed before a pitch.

POST /api/admin/demo-reset (X-Admin-Token). dry_run=true (default) only reports. dry_run=false applies it and writes
backups/demo-reset-<ts>.json in the index dir with everything removed or overwritten, so it can be restored.

Reset: demo projects (and their notes) to the seed; drafts; reported/withdrawn cases (confirmed cases stay); prepared
engineer records and simulated replies (really sent mails stay).

The question log and feedback (qlog.jsonl, feedback.jsonl) are never modified by the reset, so
per-project recent questions stay visible.
"""

import json
import threading
from datetime import datetime

from fastapi import APIRouter, Header
from pydantic import BaseModel

from . import cases, documents, drafts, engineer, projects, qlog, users
from .config import index_dir

router = APIRouter()
_lock = threading.RLock()
ADMIN = {"id": "admin", "name": "Admin", "role": "Team token"}


class ResetIn(BaseModel):
    dry_run: bool = True


def _seed_ids() -> set[str]:
    return {s["id"] for s in projects.SEEDS}


def _ids(rows: list[dict]) -> list[str]:
    return sorted({r["id"] for r in rows if "id" in r})


def _plan() -> tuple[dict, dict]:
    """(report, removed): report is counts and ids, removed holds the data a backup needs."""
    seeds = {s["id"]: s for s in projects.SEEDS}
    proj_reset, proj_missing, proj_notes = {}, [], []
    for pid, seed in seeds.items():
        cur = projects.get(pid)
        if cur is None:
            proj_missing.append(pid)
        elif cur != seed:
            proj_reset[pid] = cur
            keep = {n["id"] for n in seed["team_notes"]}
            proj_notes += [
                f"{pid}/{n['id']}"
                for n in cur.get("team_notes") or []
                if n["id"] not in keep
            ]
    case_rows = [r for r in cases._rows().values() if r.get("status") != "confirmed"]
    drafts_all = qlog._read(drafts.FILE)
    eng_all = qlog._read(engineer.FILE)
    prepared = {r["id"] for r in eng_all if r.get("status") == "prepared"}
    eng_rows = [
        r
        for r in eng_all
        if r.get("status") == "prepared"
        or (r.get("status") == "simulated_reply" and r.get("ref") in prepared)
    ]
    removed = {
        "projects": proj_reset,
        "case_rows": [
            r for r in qlog._read(cases.FILE) if r["id"] in {c["id"] for c in case_rows}
        ],
        "draft_rows": drafts_all,
        "engineer_rows": eng_rows,
    }
    report = {
        "projects_reset": sorted(proj_reset),
        "projects_missing_restored": proj_missing,
        "extra_notes_removed": proj_notes,
        "cases_removed": _ids(case_rows),
        "drafts_removed": _ids(drafts_all),
        "engineer_records_removed": _ids(eng_rows),
    }
    report["counts"] = {
        "projects": len(proj_reset) + len(proj_missing),
        "notes": len(proj_notes),
        "cases": len(report["cases_removed"]),
        "drafts": len(report["drafts_removed"]),
        "engineer_records": len(report["engineer_records_removed"]),
    }
    return report, removed


def _rewrite(name: str, rows: list[dict]) -> None:
    p = index_dir() / name
    if not rows and not p.exists():
        return
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
        encoding="utf-8",
    )
    tmp.replace(p)


def run(dry_run: bool = True) -> dict:
    with _lock:
        report, removed = _plan()
        out = {"dry_run": dry_run, **report}
        if dry_run:
            return out
        ts = datetime.now().strftime("%Y%m%d-%H%M%S")
        bdir = index_dir() / "backups"
        bdir.mkdir(parents=True, exist_ok=True)
        bfile = bdir / f"demo-reset-{ts}.json"
        n = 2
        while bfile.exists():
            bfile, n = bdir / f"demo-reset-{ts}-{n}.json", n + 1
        bfile.write_text(
            json.dumps(
                {"created": users.now_iso(), "report": report, **removed},
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        for pid in report["projects_reset"] + report["projects_missing_restored"]:
            projects._write(next(s for s in projects.SEEDS if s["id"] == pid))
        gone = {c["id"] for c in removed["case_rows"]}
        _rewrite(cases.FILE, [r for r in qlog._read(cases.FILE) if r["id"] not in gone])
        _rewrite(drafts.FILE, [])
        eids = {r["id"] for r in removed["engineer_rows"]}
        _rewrite(
            engineer.FILE, [r for r in qlog._read(engineer.FILE) if r["id"] not in eids]
        )
        c = report["counts"]
        users.audit(
            "demo_reset",
            ADMIN,
            f"demo reset by admin: {c['projects']} projects, {c['notes']} notes, {c['cases']} cases, {c['drafts']} drafts, "
            f"{c['engineer_records']} engineer records",
        )
        out["backup"] = str(bfile)
        out["backup_file"] = bfile.name
        return out


@router.post("/api/admin/demo-reset")
def demo_reset(
    body: ResetIn | None = None, x_admin_token: str | None = Header(None)
) -> dict:
    documents.require_token(x_admin_token)
    body = body or ResetIn()
    return run(body.dry_run)
