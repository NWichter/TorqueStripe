"""Latency per pipeline stage with the production flags, plus the scoring of dev_series.py.

Run from src/backend:
  uv run python ../eval/latency_stages.py --file ../../data/eval/dev_probe.jsonl --tag lat-base --repeats 2
Writes data/eval/series/<tag>-<set>-r<n>.json (rows with timings, calls and an answer fingerprint)
and prints p50/p95 per stage. Flags stay at their defaults in app/levers.py unless --set overrides one
(e.g. --set APERTUS_KEEPALIVE=0 --set APERTUS_STREAM_DRAFT=0 for the old transport).
"""

import argparse
import hashlib
import json
import os
import statistics
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))
sys.path.insert(0, str(HERE))

import dev_series  # noqa: E402
from app import answer as answer_mod  # noqa: E402
from app import levers  # noqa: E402
from app.config import REPO_ROOT  # noqa: E402
from app.llm import LLM  # noqa: E402
from app.retrieval import Translator, load_retriever  # noqa: E402
from run_eval import p95  # noqa: E402

OUT = REPO_ROOT / "data" / "eval" / "series"
_last = threading.local()
_ask = answer_mod.ask


def _capture(*a, **kw):
    t0 = time.perf_counter()
    first: list[float] = []

    def on_stage(name, info):
        if name == "draft" and not first:
            first.append(time.perf_counter() - t0)

    res = _ask(*a, on_stage=on_stage, **kw)
    _last.res = res
    _last.first_text = first[0] if first else None
    return res


answer_mod.ask = _capture


def fingerprint(res: dict) -> str:
    key = json.dumps(
        [
            res.get("status"),
            res.get("answer"),
            [(s.get("title"), s.get("locator")) for s in res.get("sources", [])],
        ],
        ensure_ascii=False,
    )
    return hashlib.sha1(key.encode()).hexdigest()[:12]


def one(row, retriever, llm, translator) -> dict:
    _last.res, _last.first_text = {}, None
    out = dev_series.one(row, retriever, llm, translator)
    res = _last.res or {}
    calls = (res.get("debug") or {}).get("calls") or []
    out["timings"] = res.get("timings_ms") or {}
    out["lang_ms"] = ((res.get("debug") or {}).get("language") or {}).get("ms", 0)
    out["call_ms"] = [(c.get("purpose"), c.get("ms")) for c in calls]
    out["first_text_s"] = (
        round(_last.first_text, 2) if _last.first_text is not None else None
    )
    out["fp"] = fingerprint(res) if res else ""
    return out


def stage_table(rows: list[dict]) -> dict:
    def pct(xs):
        xs = [x for x in xs if x is not None]
        return (
            {"p50": round(statistics.median(xs)), "p95": round(p95(xs))} if xs else None
        )

    keys = sorted({k for r in rows for k in r["timings"]})
    out = {k: pct([r["timings"].get(k, 0) for r in rows]) for k in keys}
    out["lang"] = pct([r["lang_ms"] for r in rows])
    out["seconds"] = pct([r["seconds"] * 1000 for r in rows])
    out["first_text"] = pct(
        [r["first_text_s"] * 1000 for r in rows if r["first_text_s"] is not None]
    )
    by: dict[str, list[int]] = {}
    for r in rows:
        for p, ms in r["call_ms"]:
            by.setdefault(p, []).append(ms)
    out["calls"] = {p: {"n": len(v), **(pct(v) or {})} for p, v in sorted(by.items())}
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--file", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--warm-translations", action="store_true")
    ap.add_argument("--set", action="append", default=[], help="env override K=V")
    args = ap.parse_args()
    for kv in args.set:
        k, _, v = kv.partition("=")
        os.environ[k] = v
    retriever = load_retriever()
    llm = LLM.from_env()
    if retriever is None or not llm.configured:
        raise SystemExit("Need an index and LLM_API_KEY.")
    src = Path(args.file)
    rows = [
        dev_series.normalize_row(json.loads(x))
        for x in src.read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp()) / "tr.json"
    for rep in range(1, args.repeats + 1):
        levers.clear_cache()
        if not args.warm_translations:
            tmp = Path(tempfile.mkdtemp()) / "tr.json"
        translator = Translator(llm, tmp)
        with ThreadPoolExecutor(args.workers) as ex:
            res = list(ex.map(lambda r: one(r, retriever, llm, translator), rows))
        s = dev_series.summarize(res)
        st = stage_table(res)
        name = f"{args.tag}-{src.stem}-r{rep}.json"
        (OUT / name).write_text(
            json.dumps(
                {"summary": s, "stages": st, "rows": res}, ensure_ascii=False, indent=1
            ),
            encoding="utf-8",
        )
        print(name, json.dumps(s), flush=True)
        print("  stages", json.dumps(st), flush=True)


if __name__ == "__main__":
    main()
