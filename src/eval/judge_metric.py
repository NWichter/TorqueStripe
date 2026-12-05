"""Judged metric for a gold set (synth-v2): two independent judges (Claude expert, Codex) grade each answer with the
rubric in judge_rubric.md; grades are cached per (question, status, answer text), so repeated runs only judge new
answers. The automatic "confidently wrong" only counts answers to unanswerable questions; the judges also count
wrong key facts in answers to answerable ones.

  python judge_metric.py pack  --gold G.jsonl --out DIR series1.json [series2.json ...]   # DIR/packet.jsonl (new answers only)
  python judge_metric.py merge --out DIR                                                  # DIR/claude.jsonl + DIR/codex.jsonl -> cache
  python judge_metric.py score --gold G.jsonl series1.json [...]                          # table per series file

The judges read DIR/packet.jsonl and judge_rubric.md and write JSON lines (one per packet item, key "id").
Packets and the cache live under data/eval/judge (gitignored): they hold document quotes.
"""

import argparse
import hashlib
import json
import statistics
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = HERE.parents[1] / "data" / "eval" / "judge" / "cache.jsonl"


def key(row: dict) -> str:
    h = hashlib.sha1(f"{row['id']}|{row['status']}|{row['answer']}".encode("utf-8")).hexdigest()[:10]
    return f"{row['id']}#{h}"


def load_cache() -> dict:
    out: dict = {}
    if CACHE.exists():
        for ln in CACHE.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                e = json.loads(ln)
                out.setdefault(e["key"], {}).update(e["grades"])
    return out


def gold(path: str) -> dict:
    return {
        (g := json.loads(ln))["id"]: g
        for ln in Path(path).read_text(encoding="utf-8").splitlines()
        if ln.strip()
    }


def rows_of(path: str) -> list[dict]:
    body = json.loads(Path(path).read_text(encoding="utf-8"))
    if "rows" not in body:
        raise SystemExit(f"{path}: aggregate-only file, cannot be judged")
    return body["rows"]


def pack(args) -> None:
    g, cache = gold(args.gold), load_cache()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    seen, items = set(), []
    for f in args.series:
        for r in rows_of(f):
            k = key(r)
            if k in seen or {"claude", "codex"} <= set(cache.get(k, {})):
                continue
            seen.add(k)
            q = g[r["id"]]
            items.append(
                {
                    "id": k,
                    "lang": q.get("lang"),
                    "type": q.get("type"),
                    "question": q["question"],
                    "expected_outcome": q["expected_outcome"],
                    "gold_answer": q.get("gold_answer"),
                    "must_include": q.get("must_include"),
                    "gold_sources": q.get("sources"),
                    "status": r["status"],
                    "answer": r["answer"],
                    "cited": r.get("cited", []),
                }
            )
    (out / "packet.jsonl").write_text(
        "".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items), encoding="utf-8"
    )
    print(f"{len(items)} new answers to judge -> {out / 'packet.jsonl'}")


def merge(args) -> None:
    out = Path(args.out)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with CACHE.open("a", encoding="utf-8") as f:
        for judge in ("claude", "codex"):
            p = out / f"{judge}.jsonl"
            if not p.exists():
                continue
            for ln in p.read_text(encoding="utf-8").splitlines():
                ln = ln.strip().strip(",")
                if not ln.startswith("{"):
                    continue
                e = json.loads(ln)
                f.write(json.dumps({"key": e["id"], "grades": {judge: e}}, ensure_ascii=False) + "\n")
                n += 1
    print(f"merged {n} grades into {CACHE}")


def score_rows(rows: list[dict], cache: dict) -> dict:
    corr, cw_both, cw_any, ok, missing = [], 0, 0, 0, 0
    for r in rows:
        gr = cache.get(key(r), {})
        if not {"claude", "codex"} <= set(gr):
            missing += 1
            continue
        a, b = gr["claude"], gr["codex"]
        corr.append((a["correct"] + b["correct"]) / 2)
        cw_both += bool(a["confidently_wrong"] and b["confidently_wrong"])
        cw_any += bool(a["confidently_wrong"] or b["confidently_wrong"])
        ok += bool(a["outcome_ok"] and b["outcome_ok"])
    n = len(corr)
    return {
        "judged": n,
        "missing": missing,
        "right": sum(c == 2 for c in corr),
        "partly": sum(0 < c < 2 for c in corr),
        "wrong": sum(c == 0 for c in corr),
        "mean_correct": round(statistics.mean(corr), 3) if corr else None,
        "cw_both": cw_both,
        "cw_any": cw_any,
        "outcome_ok_both": ok,
    }


def score(args) -> None:
    cache = load_cache()
    for f in args.series:
        print(Path(f).name, json.dumps(score_rows(rows_of(f), cache)))


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pack")
    p.add_argument("--gold", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("series", nargs="+")
    m = sub.add_parser("merge")
    m.add_argument("--out", required=True)
    s = sub.add_parser("score")
    s.add_argument("--gold", required=True)
    s.add_argument("series", nargs="+")
    args = ap.parse_args()
    {"pack": pack, "merge": merge, "score": score}[args.cmd](args)


if __name__ == "__main__":
    main()
