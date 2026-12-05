"""Honest time estimate for the loader: median and p90 of the last real answer times."""

import statistics
import threading
import time

from fastapi import APIRouter

from . import qlog

router = APIRouter()
WINDOW, MIN_N, TTL = 50, 5, 60.0
_cache: dict = {"at": 0.0, "value": None}
_lock = threading.Lock()


def compute() -> dict | None:
    times = [t for t in (qlog.total_ms(e) for e in qlog._read("qlog.jsonl")) if t and t > 0][-WINDOW:]
    if len(times) < MIN_N:
        return None
    s = sorted(times)
    p90 = s[min(len(s) - 1, int(round(0.9 * (len(s) - 1))))]
    return {"median_s": round(statistics.median(s) / 1000, 1), "p90_s": round(p90 / 1000, 1), "n": len(s)}


@router.get("/api/timing-estimate")
def timing_estimate() -> dict | None:
    now = time.monotonic()
    with _lock:
        if now - _cache["at"] > TTL:
            _cache.update(at=now, value=compute())
        return _cache["value"]
