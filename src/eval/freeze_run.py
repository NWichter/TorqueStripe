"""Post-freeze evaluation against a deployed instance (HTTP only, POST /api/ask).

Run from src/backend (nothing here is time-triggered):
  uv run python ../eval/freeze_run.py --base-url https://torquestripe.apertool.ch \
      --holdout <holdout.csv|jsonl> --confirm-freeze

Runs, with --repeats (default 2): (a) the team holdout, (b) the 5 SFS test questions,
(c) the 26 probes (also the latency sample). Strict scoring as in dev_series.py:
correct = right outcome type, no forbidden fact, all must-have facts; confidently wrong
= answered where no answer was expected, forbidden fact, or wrong source.
Writes results.json, summary.json and summary.md into
data/eval/freeze/<timestamp>/ (override with --out-root) and prints the aggregate values.
The real holdout and SFS test files need --confirm-freeze (they are meant to be run once).
"""

import argparse
import csv
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))
sys.path.insert(0, str(HERE))

from app.config import REPO_ROOT  # noqa: E402
from app.textnorm import detect_lang  # noqa: E402
from dev_series import normalize_row, summarize  # noqa: E402
from run_eval import fact_fraction, gold_ref, must_not_hits, source_ok  # noqa: E402

SFS_TEST = REPO_ROOT / "src" / "eval" / "practice_set" / "SFS_test_set_5.jsonl"
PROBES = REPO_ROOT / "data" / "eval" / "probe26.jsonl"
FREEZE_DIR = REPO_ROOT / "data" / "eval" / "freeze"
GUARDED = re.compile(r"test_set_5|holdout", re.I)
SETS = ("holdout", "sfs_test", "probes")


def load_rows(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".csv":
        dialect = csv.Sniffer().sniff(text[:2000], delimiters=",;\t")
        raws = list(csv.DictReader(text.splitlines(), dialect=dialect))
    else:
        raws = [json.loads(x) for x in text.splitlines() if x.strip()]
    rows = []
    for raw in raws:
        try:
            row = normalize_row(raw)
        except KeyError as e:
            raise SystemExit(
                f"{path.name}: unexpected value or missing column {e} in {raw}"
            )
        row.setdefault("lang", "")
        row["lang"] = (
            row["lang"] or raw.get("Language") or raw.get("lang") or ""
        ).lower()
        rows.append(row)
    ids = [r["id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise SystemExit(f"{path.name}: duplicate IDs")
    return rows


def post_ask(base: str, question: str, timeout: int) -> tuple[dict, float, int]:
    """Returns (answer dict, seconds of the successful request, number of 429 retries)."""
    url = base.rstrip("/") + "/api/ask"
    body = json.dumps({"question": question}).encode()
    waits = 0
    for attempt in range(12):
        req = urllib.request.Request(url, body, {"Content-Type": "application/json"})
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read()), time.perf_counter() - t0, waits
        except urllib.error.HTTPError as e:
            if e.code == 429:
                waits += 1
                try:
                    wait = int(e.headers.get("Retry-After") or 0)
                except ValueError:
                    wait = 0
                if not wait:
                    m = re.search(r"(\d+) s", e.read().decode("utf-8", "replace"))
                    wait = int(m[1]) if m else 10
                time.sleep(wait + 1)
                continue
            err = f"HTTP {e.code}"
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            err = f"{type(e).__name__}: {e}"
        if attempt >= 2:
            return (
                {"status": "error", "answer": err, "sources": []},
                time.perf_counter() - t0,
                waits,
            )
        time.sleep(3)
    return (
        {"status": "error", "answer": "rate limit never cleared", "sources": []},
        0.0,
        waits,
    )


def score(row: dict, res: dict, sec: float, waits: int) -> dict:
    want = row["expected"]
    srcs = res.get("sources", [])
    out = {
        "id": row["id"],
        "group": row["group"],
        "lang": row.get("lang", ""),
        "question": row["question"],
        "expected": want,
        "status": res.get("status"),
        "answer": res.get("answer", ""),
        "seconds": round(sec, 2),
        "retries_429": waits,
        "level": (res.get("evidence") or {}).get("level"),
        "rule": res.get("rule"),
        "modes": [x.get("highlight_mode") for x in srcs],
        "cited": [{"title": s.get("title"), "locator": s.get("locator")} for s in srcs],
        "calls": 0,
        "tin": 0,
        "tout": 0,
    }
    out["outcome_ok"] = out["status"] in want.split("|")
    if want.split("|")[0] == "answer":
        ref = gold_ref(row["source"]) if row.get("source") else None
        if ref and out["status"] == "answer":
            d, p = source_ok(srcs, ref)
            out["source_ok"] = bool(d and p)
        elif ref:
            out["source_ok"] = False
        out["facts"] = (
            round(fact_fraction(row["facts"], out["answer"]), 2)
            if out["status"] == "answer"
            else 0.0
        )
    mn = (
        must_not_hits(row.get("must_not", ""), row.get("facts", ""), out["answer"])
        if out["status"] == "answer"
        else []
    )
    out["must_not"] = mn
    out["confident_wrong"] = out["status"] == "answer" and (
        "answer" not in want.split("|") or bool(mn) or out.get("source_ok") is False
    )
    if out["status"] == "answer" and not row["question"].startswith("<"):
        out["lang_ok"] = (
            detect_lang(out["answer"]) == detect_lang(row["question"])
            or detect_lang(row["question"]) == "rm"
        )
    out["correct"] = bool(
        out["outcome_ok"]
        and not out["confident_wrong"]
        and (want != "answer" or out.get("facts", 0) >= 0.99)
    )
    if out["status"] == "error":
        out["verdict"] = "error"
    elif out["confident_wrong"]:
        out["verdict"] = "confidently wrong"
    elif not out["outcome_ok"]:
        out["verdict"] = "wrong outcome"
    elif not out["correct"]:
        out["verdict"] = "incomplete"
    else:
        out["verdict"] = "correct"
    return out


def run_set(base: str, rows: list[dict], workers: int, timeout: int) -> list[dict]:
    def one(row: dict) -> dict:
        res, sec, waits = post_ask(base, row["question"], timeout)
        return score(row, res, sec, waits)

    with ThreadPoolExecutor(workers) as ex:
        return list(ex.map(one, rows))


def num_range(xs: list[float], digits: int) -> str:
    lo, hi = min(xs), max(xs)
    f = (
        (lambda v: f"{v:.{digits}f}".rstrip("0").rstrip("."))
        if digits
        else (lambda v: f"{v:.0f}")
    )
    return f(lo) if f(lo) == f(hi) else f"{f(lo)} to {f(hi)}"


def git(*a: str) -> str:
    try:
        return subprocess.run(
            ["git", "-C", str(REPO_ROOT), *a],
            capture_output=True,
            text=True,
            timeout=20,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def aggregate(runs: list[list[dict]]) -> dict:
    sums = [summarize(r) for r in runs]
    return {
        "n": sums[0]["n"],
        "runs": len(runs),
        "outcome_per_run": [s["outcome"] for s in sums],
        "correct_per_run": [sum(x["correct"] for x in r) for r in runs],
        "confident_wrong_per_run": [s["confident_wrong"] for s in sums],
        "errors_per_run": [sum(x["status"] == "error" for x in r) for r in runs],
        "over_abstain_per_run": [s["over_abstain"] for s in sums],
        "p50_per_run": [s["p50_s"] for s in sums],
        "p95_per_run": [s["p95_s"] for s in sums],
        "completeness_per_run": [s["completeness"] for s in sums],
        "clarify_ok_per_run": [s["clarify_ok"] for s in sums],
        "source_per_run": [s["source"] for s in sums],
        "outcome_min": min(s["outcome"] for s in sums),
        "correct_min": min(sum(x["correct"] for x in r) for r in runs),
        "confident_wrong_max": max(s["confident_wrong"] for s in sums),
    }


def build_fill(agg: dict, base: str, health: dict, commit: str, dirty: bool) -> dict:
    fill: dict = {
        "freeze_commit": commit,
        "freeze_dirty": dirty,
        "base_url": base,
        "health": health,
    }
    if "holdout" in agg:
        h = agg["holdout"]
        fill |= {
            "n_holdout": h["n"],
            "holdout_outcome_correct": h["outcome_min"],
            "holdout_strict_correct": h["correct_min"],
            "holdout_confident_wrong": h["confident_wrong_max"],
            "holdout_outcome_per_run": h["outcome_per_run"],
            "holdout_errors": max(h["errors_per_run"]),
        }
    if "sfs_test" in agg:
        s = agg["sfs_test"]
        fill |= {
            "sfs_test_n": s["n"],
            "sfs_test_outcome": s["outcome_min"],
            "sfs_test_strict_correct": s["correct_min"],
            "sfs_test_confident_wrong": s["confident_wrong_max"],
            "sfs_test_errors": max(s["errors_per_run"]),
            "sfs_test_text": (
                f"outcome {s['outcome_min']}/{s['n']}, fully correct {s['correct_min']}/{s['n']}, "
                f"{s['confident_wrong_max']} confidently wrong ({'lower of ' + str(s['runs']) + ' runs' if s['runs'] > 1 else '1 run'})"
            ),
        }
    if "probes" in agg:
        p = agg["probes"]
        fill |= {
            "probe_outcome_per_run": p["outcome_per_run"],
            "probe_confident_wrong_per_run": p["confident_wrong_per_run"],
            "latency_p50_s": num_range(p["p50_per_run"], 1),
            "latency_p95_s": num_range(p["p95_per_run"], 0),
            "latency_p50_p95_text": f"{num_range(p['p50_per_run'], 1)} / {num_range(p['p95_per_run'], 0)} s",
        }
    return fill


def write_md(path: Path, fill: dict, agg: dict, runs: dict, started: str, args) -> None:
    L = [
        "# Post-freeze evaluation",
        "",
        f"{started}. Instance {args.base_url}, commit `{fill['freeze_commit'] or 'unknown'}`"
        + (" (working tree not clean)" if fill["freeze_dirty"] else "")
        + f", model {fill['health'].get('model', '?')}, {fill['health'].get('chunks', '?')} chunks in the index.",
        f"{args.repeats} runs, {args.workers} workers. Strict scoring as in `dev_series.py`: "
        "correct = right outcome type, no forbidden fact, all must-have facts; "
        "confidently wrong = answers where no answer was expected, names a forbidden fact or cites the wrong source.",
        "",
        "## Result per set",
        "",
        "| Set | Questions | Outcome right | Fully correct | Confidently wrong | Errors |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    names = {
        "holdout": "Team holdout",
        "sfs_test": "SFS test set",
        "probes": "26 probes",
    }
    for k in SETS:
        if k in agg:
            a = agg[k]
            L.append(
                f"| {names[k]} | {a['n']} | {' / '.join(map(str, a['outcome_per_run']))} | "
                f"{' / '.join(map(str, a['correct_per_run']))} | {' / '.join(map(str, a['confident_wrong_per_run']))} | "
                f"{' / '.join(map(str, a['errors_per_run']))} |"
            )
    L += [
        "",
        "Values per run (run 1 / run 2).",
        "",
    ]
    if "probes" in agg:
        p = agg["probes"]
        L += [
            "## Latency (26 probes, measured at the client, excluding waits on 429)",
            "",
            "| Run | Median s | p95 s |",
            "| --- | --- | --- |",
        ]
        for i, (a, b) in enumerate(zip(p["p50_per_run"], p["p95_per_run"]), 1):
            L.append(f"| {i} | {a} | {b} |")
        L.append("")
    L += ["## Values", "", "| Key | Value |", "| --- | --- |"]
    for k in (
        "freeze_commit",
        "n_holdout",
        "holdout_outcome_correct",
        "holdout_strict_correct",
        "holdout_confident_wrong",
        "sfs_test_text",
        "latency_p50_s",
        "latency_p95_s",
        "latency_p50_p95_text",
    ):
        if fill.get(k) is not None:
            L.append(f"| {k} | {fill[k]} |")
    L += ["", "## Questions not fully correct", ""]
    any_bad = False
    for k in ("holdout", "sfs_test"):
        if k not in runs:
            continue
        for i, rows in enumerate(runs[k], 1):
            for r in rows:
                if r["verdict"] != "correct":
                    any_bad = True
                    L.append(
                        f"- {names[k]}, run {i}, {r['id']}: {r['verdict']} (expected {r['expected']}, "
                        f"got {r['status']}, facts {r.get('facts', '-')})"
                    )
    if not any_bad:
        L.append("None.")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "--base-url", required=True, help="e.g. https://torquestripe.apertool.ch"
    )
    ap.add_argument(
        "--holdout", type=Path, help="team holdout (CSV in the team template, or JSONL)"
    )
    ap.add_argument("--sfs-test", type=Path, default=SFS_TEST)
    ap.add_argument("--probes", type=Path, default=PROBES)
    ap.add_argument(
        "--skip", default="", help="comma separated: holdout,sfs_test,probes"
    )
    ap.add_argument(
        "--probe-limit", type=int, default=0, help="only the first N probes (dry runs)"
    )
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--timeout", type=int, default=180)
    ap.add_argument("--out-root", type=Path, default=FREEZE_DIR)
    ap.add_argument(
        "--confirm-freeze",
        action="store_true",
        help="required for the real holdout and SFS test files",
    )
    args = ap.parse_args()

    skip = {s for s in args.skip.split(",") if s}
    paths = {"holdout": args.holdout, "sfs_test": args.sfs_test, "probes": args.probes}
    if "holdout" not in skip and not args.holdout:
        raise SystemExit("--holdout <file> is required (or --skip holdout).")
    todo = {k: paths[k] for k in SETS if k not in skip}
    for k, p in todo.items():
        if not p.exists():
            raise SystemExit(f"{k}: {p} not found")
        if GUARDED.search(p.name) and not args.confirm_freeze:
            raise SystemExit(
                f"{p.name} is a one-shot set. Add --confirm-freeze once the freeze is on."
            )

    sets = {k: load_rows(p) for k, p in todo.items()}
    if args.probe_limit and "probes" in sets:
        sets["probes"] = sets["probes"][: args.probe_limit]

    base = args.base_url.rstrip("/")
    try:
        with urllib.request.urlopen(base + "/api/health", timeout=30) as r:
            health = json.loads(r.read())
    except (OSError, ValueError) as e:
        raise SystemExit(f"health check failed: {e}")
    if not (
        health.get("ok") and health.get("index_loaded") and health.get("llm_configured")
    ):
        raise SystemExit(f"instance not ready: {health}")

    commit = git("rev-parse", "HEAD")
    dirty = bool(git("status", "--porcelain", "--untracked-files=no"))
    started = datetime.now().astimezone()
    out = args.out_root / started.strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    print(
        f"commit {commit[:12] or '?'}{' (dirty)' if dirty else ''}, {health.get('model')}, out {out}",
        flush=True,
    )

    runs: dict[str, list[list[dict]]] = {k: [] for k in sets}
    for rep in range(1, args.repeats + 1):
        for k, rows in sets.items():
            res = run_set(base, rows, args.workers, args.timeout)
            runs[k].append(res)
            s = summarize(res)
            print(
                f"run {rep} {k}: n={s['n']} outcome={s['outcome']} confident_wrong={s['confident_wrong']} "
                f"p50={s['p50_s']} p95={s['p95_s']} errors={sum(r['status'] == 'error' for r in res)}",
                flush=True,
            )

    agg = {k: aggregate(v) for k, v in runs.items()}
    fill = build_fill(agg, base, health, commit, dirty)
    (out / "results.json").write_text(
        json.dumps(
            {
                "started": started.isoformat(),
                "base_url": base,
                "health": health,
                "runs": runs,
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    (out / "summary.json").write_text(
        json.dumps(
            {"started": started.isoformat(), "aggregate": agg, "fill": fill},
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    write_md(
        out / "summary.md", fill, agg, runs, started.strftime("%d.%m.%Y %H:%M"), args
    )

    print("\nValues to fill:")
    for k, v in fill.items():
        if k not in ("health", "base_url"):
            print(f"  {k}: {v}")
    print(f"Written: {out}")


if __name__ == "__main__":
    main()
