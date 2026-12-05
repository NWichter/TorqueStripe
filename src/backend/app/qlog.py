"""Anonymous question log and answer feedback (no IPs, no user data).

Files in SFS_INDEX_DIR: qlog.jsonl (one line per /api/ask), feedback.jsonl (one line per rating).
"""

import csv
import io
import json
import statistics
import threading
import time
import uuid
from collections import Counter

from .config import index_dir

_lock = threading.Lock()
Q_MAX, A_MAX, C_MAX = 500, 1000, 1000

STOP = set(
    """the and for with what which does how can this that are from have not you your der die das und
    ist ein eine für mit von zu den dem des auf wie was welche welcher kann gibt es im in an
    le la les des est une pour avec quel quelle quels comment que qui sur dans il lo gli per con
    quale quali come che una del della dei nel sono sind hat haben wird werden""".split()
)


def _path(name: str):
    return index_dir() / name


def _append(name: str, obj: dict) -> None:
    p = _path(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    with _lock, p.open("a", encoding="utf-8") as f:
        f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def _read(name: str) -> list[dict]:
    p = _path(name)
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue
    return out


def total_ms(e: dict) -> float | None:
    t = e.get("timings_ms")
    if isinstance(t, dict) and isinstance(t.get("total"), (int, float)):
        return float(t["total"])
    v = e.get("latency_ms")
    return float(v) if isinstance(v, (int, float)) else None


def record(question: str, res: dict, input_kind: str = "text") -> str:
    """Append one entry for an answered request; returns its id. Never raises."""
    lid = uuid.uuid4().hex[:12]
    try:
        entry = {
            "id": lid,
            "ts": int(time.time()),
            "question": (question or "").strip()[:Q_MAX],
            "language": res.get("language"),
            "input": input_kind or "text",
            "status": res.get("status"),
            "reason": res.get("reason"),
            "evidence": res.get("evidence") or res.get("evidence_level"),
            "model": res.get("model"),
            "cited": [
                {
                    "chunk_id": s.get("chunk_id"),
                    "title": s.get("title"),
                    "locator": s.get("locator"),
                }
                for s in res.get("sources") or []
            ],
            "timings_ms": res.get("timings_ms"),
            "latency_ms": res.get("latency_ms"),
            "answer": (res.get("answer") or "")[:A_MAX],
            "project_id": (res.get("project") or {}).get("id"),
            "needs_engineer": bool((res.get("engineer") or {}).get("suggested")),
            "engineer_reason": (res.get("engineer") or {}).get("reason"),
        }
        _append("qlog.jsonl", entry)
    except Exception:  # noqa: BLE001 - logging must never break answering
        pass
    return lid


def add_feedback(
    log_id: str, rating: str, comment: str = "", correct_answer: str = ""
) -> bool:
    if rating not in ("up", "down"):
        raise ValueError("rating must be 'up' or 'down'")
    if not any(e["id"] == log_id for e in _read("qlog.jsonl")):
        return False
    _append(
        "feedback.jsonl",
        {
            "log_id": log_id,
            "ts": int(time.time()),
            "rating": rating,
            "comment": (comment or "")[:C_MAX],
            "correct_answer": (correct_answer or "")[:A_MAX],
        },
    )
    return True


def joined() -> list[dict]:
    """Log entries with the latest feedback of each, newest first."""
    fb = {}
    for f in _read("feedback.jsonl"):
        fb[f["log_id"]] = f
    out = []
    for e in reversed(_read("qlog.jsonl")):
        f = fb.get(e["id"])
        out.append(
            {
                **e,
                "rating": f["rating"] if f else None,
                "comment": f["comment"] if f else None,
                "correct_answer": f["correct_answer"] if f else None,
            }
        )
    return out


def percentile(vals: list[float], q: float) -> float | None:
    if not vals:
        return None
    s = sorted(vals)
    return round(s[min(len(s) - 1, int(round(q * (len(s) - 1))))])


def questions(status=None, rating=None, language=None, limit: int = 200, needs_engineer=None, source: str = "chat") -> dict:
    rows = joined()
    if source == "batch":
        rows = [e for e in rows if e.get("input") == "batch"]
    elif source != "all":
        rows = [e for e in rows if e.get("input") != "batch"]
    times = [t for t in (total_ms(e) for e in rows) if t is not None]
    stats = {
        "total": len(rows),
        "by_status": dict(Counter(e["status"] for e in rows)),
        "by_language": dict(Counter(e.get("language") or "?" for e in rows)),
        "feedback": {
            "up": sum(1 for e in rows if e["rating"] == "up"),
            "down": sum(1 for e in rows if e["rating"] == "down"),
        },
        "median_ms": round(statistics.median(times)) if times else None,
        "p95_ms": percentile(times, 0.95),
    }
    if needs_engineer is not None:
        rows = [e for e in rows if bool(e.get("needs_engineer")) == needs_engineer]
    if status:
        rows = [e for e in rows if e["status"] == status]
    if rating:
        rows = [e for e in rows if (e["rating"] or "none") == rating]
    if language:
        rows = [e for e in rows if e.get("language") == language]
    return {
        "stats": stats,
        "matching": len(rows),
        "items": rows[: max(1, min(limit, 500))],
    }


def export_csv() -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(
        [
            "id",
            "ts",
            "question",
            "language",
            "input",
            "status",
            "reason",
            "evidence",
            "model",
            "total_ms",
            "cited",
            "answer",
            "rating",
            "comment",
            "correct_answer",
        ]
    )
    for e in reversed(joined()):
        cited = " | ".join(
            f"{c.get('title')} {c.get('locator')} [{c.get('chunk_id')}]"
            for c in e.get("cited") or []
        )
        w.writerow(
            [
                e["id"],
                e["ts"],
                e["question"],
                e.get("language"),
                e.get("input"),
                e["status"],
                e.get("reason"),
                e.get("evidence"),
                e.get("model"),
                total_ms(e),
                cited,
                e.get("answer"),
                e["rating"],
                e["comment"],
                e["correct_answer"],
            ]
        )
    return buf.getvalue()
