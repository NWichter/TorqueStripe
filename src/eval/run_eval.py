"""Score the pipeline on the practice sets.

Run from src/backend: uv run python ../eval/run_eval.py [--split train|test] [--model ...] [--retrieval-only]
"""

import argparse
import json
import re
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))

from app import answer as answer_mod  # noqa: E402
from app.config import REPO_ROOT  # noqa: E402
from app.llm import LLM  # noqa: E402
from app.retrieval import Translator, load_retriever, make_query  # noqa: E402
from app.textnorm import fold, numbers  # noqa: E402

SETS = {
    "train": HERE.parents[1] / "practice_set" / "SFS_training_set_10.jsonl",
    "test": HERE.parents[1] / "practice_set" / "SFS_test_set_5.jsonl",
    "extra": HERE.parents[1] / "practice_set" / "SFS_extra_training_set_10.jsonl",
}
EXPECTED = {
    "answer": "answer",
    "no answer": "no_answer",
    "clarifying question": "clarify",
}
PAGE_RE = re.compile(r"(?:\bS\.|\bp\.|\bpage|\bSeite)\s*(\d+)", re.I)


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", fold(s).replace(",", "."))


def gold_ref(source_of_truth: str) -> tuple[str, int | None] | None:
    s = source_of_truth.strip()
    if re.match(r"(?i)^(nicht|not|keine|ausserhalb|material no)", s):
        return None
    title = re.split(r"\s\|\s|,\s", s)[0]
    title = re.sub(r"\.(pdf|xlsx|docx|pptx)$", "", title, flags=re.I)
    m = PAGE_RE.search(s)
    return norm(title), int(m[1]) if m else None


def chunk_matches(c: dict, ref: tuple[str, int | None], page: bool) -> bool:
    title, p = ref
    hay = norm(c["title"]) + "|" + norm(c["file"])
    if title not in hay:
        return False
    return not page or p is None or c.get("page") == p


def source_ok(sources: list[dict], ref) -> tuple[bool, bool]:
    docs = [s for s in sources if ref[0] in norm(s["title"]) + "|" + norm(s["file"])]
    pages = [
        s
        for s in docs
        if ref[1] is None or s["locator"] in (f"p. {ref[1]}", f"slide {ref[1]}")
    ]
    return bool(docs), bool(pages)


def _near(answer_fold: str, num: str, words: list[str], window: int = 70) -> bool:
    """A number counts only when a content word of the fact stands next to it in the answer."""
    if not words:
        return True
    for m in re.finditer(re.escape(num), answer_fold):
        ctx = answer_fold[max(0, m.start() - window) : m.end() + window]
        if any(w[:5] in ctx for w in words):
            return True
    return False


def fact_fraction(facts: str, answer: str) -> float:
    items = [f.strip() for f in re.split(r"[;" + chr(10) + "]", facts) if f.strip()]
    if not items:
        return 1.0
    a_fold, a_nums = fold(answer).replace(",", "."), numbers(answer)
    hit = 0
    for f in items:
        nums = numbers(f)
        words = [w for w in re.findall(r"[a-z]{4,}", fold(f))]
        if nums:
            raw = [n for n in re.findall(r"\d+(?:[.,]\d+)?", f)]
            ok = all(n in a_nums for n in nums) and all(
                _near(a_fold, n.replace(",", "."), words) for n in raw[:1]
            )
        else:
            ok = bool(words) and sum(w[:5] in a_fold for w in words) / len(words) >= 0.6
        hit += ok
    return hit / len(items)


def must_not_hits(mns: str, facts: str, answer: str) -> list[str]:
    allowed = numbers(facts)
    a = numbers(answer)
    out = sorted(n for n in numbers(mns) if n in a and n not in allowed and len(n) > 1)
    a_fold = fold(answer)
    skip = {"nenne", "nennen", "angeb", "angeben", "bezei", "descr", "descri", "recom", "stati", "claim", "state", "givin", "using", "saying", "says"}
    for item in re.split(r"[;" + chr(10) + "]|,? oder |,? or ", mns):
        stems = [w[:5] for w in re.findall(r"[a-z]{4,}", fold(item))]
        stems = [w for w in dict.fromkeys(stems) if w not in skip]
        if len(stems) < 3:
            continue
        anchor = min(stems, key=lambda w: a_fold.count(w) or 99)
        for m in re.finditer(re.escape(anchor), a_fold):
            win = a_fold[max(0, m.start() - 70) : m.end() + 70]
            if all(w in win for w in stems):
                out.append("verbal:" + item.strip()[:40])
                break
    return out


def extra_fields(q: dict) -> dict:
    """The extra training set has only a reviewed answer: expect an answer, key facts come from the dev set file."""
    curated: dict = {}
    dev = REPO_ROOT / "data" / "eval" / "dev_probe.jsonl"
    if dev.exists():
        for ln in dev.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                r = json.loads(ln)
                curated[r["id"]] = r
    c = curated.get(q["ID"], {})
    return {
        **q,
        "Expected result": "Answer",
        "Source of truth": c.get("source") or "",
        "Must-have facts": c.get("facts", ""),
        "Must not say": c.get("must_not", ""),
    }


def p95(xs: list[float]) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(0.95 * (len(xs) - 1) + 0.4999)))] if xs else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=SETS, default="train")
    ap.add_argument("--model")
    ap.add_argument("--k", type=int, default=answer_mod.TOP_K)
    ap.add_argument("--retrieval-only", action="store_true")
    ap.add_argument("--no-translate", action="store_true")
    ap.add_argument("--file", help="question file in any of the supported formats")
    ap.add_argument("--configs", nargs="+", default=["final"], help="lever configs of dev_series.py")
    ap.add_argument(
        "--aggregate-only",
        action="store_true",
        help="aggregate metrics per type and overall only; no question text, no per-question files",
    )
    args = ap.parse_args()
    if args.file or args.aggregate_only:
        import subprocess

        cmd = [sys.executable, str(HERE / "dev_series.py"), *args.configs, "--repeats", "2", "--aggregate-only"]
        if args.file:
            cmd += ["--file", args.file]
        raise SystemExit(subprocess.call(cmd, cwd=str(HERE.parent / "backend")))
    if args.split == "test":
        print(
            "WARNING: the test split is meant to be run exactly once from a tagged state.",
            file=sys.stderr,
        )

    retriever = load_retriever()
    if retriever is None:
        raise SystemExit("No index. Run: uv run python -m app.ingest build")
    llm = LLM.from_env()
    translator = None if args.no_translate else Translator(llm)
    if not args.retrieval_only and not llm.configured:
        raise SystemExit(
            "LLM_API_KEY missing (key pending). Use --retrieval-only for retrieval recall."
        )

    rows = []
    for line in SETS[args.split].read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        q = json.loads(line)
        if "Expected result" not in q:
            q = extra_fields(q)
        want = EXPECTED[q["Expected result"].strip().lower()]
        ref = gold_ref(q["Source of truth"]) if want == "answer" and q.get("Source of truth") else None
        row = {"id": q["ID"], "question": q["Question"], "expected": want}
        if args.retrieval_only or not llm.configured:
            t0 = time.perf_counter()
            tr = translator.to_english(q["Question"])[0] if translator else None
            hits = retriever.search(make_query(q["Question"], tr), args.k)
            res = {
                "status": None,
                "answer": "",
                "sources": [],
                "retrieval": [
                    {
                        "id": c["id"],
                        "title": c["title"],
                        "locator": c["locator"],
                        "score": s,
                    }
                    for c, s in hits
                ],
            }
            row["seconds"] = round(time.perf_counter() - t0, 2)
            row["_hits"] = [c for c, _ in hits]
        else:
            t0 = time.perf_counter()
            res = answer_mod.ask(
                q["Question"], retriever, llm, translator, args.model, args.k
            )
            row["seconds"] = round(time.perf_counter() - t0, 2)
            ids = {r["id"] for r in res["retrieval"]}
            row["_hits"] = (
                [c for c in retriever.chunks if c["id"] in ids] if ref else []
            )
        row.update(status=res["status"], answer=res["answer"], reason=res.get("reason"))
        row["status_ok"] = res["status"] == want if res["status"] else None
        if ref:
            row["gold"] = {"title": ref[0], "page": ref[1]}
            row["retrieval_doc"] = any(
                chunk_matches(c, ref, False) for c in row["_hits"]
            )
            row["retrieval_page"] = any(
                chunk_matches(c, ref, True) for c in row["_hits"]
            )
            if res["status"]:
                row["source_doc"], row["source_page"] = source_ok(res["sources"], ref)
        if res["status"]:
            row["facts"] = (
                round(fact_fraction(q["Must-have facts"], res["answer"]), 2)
                if want == "answer"
                else None
            )
            row["must_not_hits"] = must_not_hits(
                q["Must not say"], q["Must-have facts"], res["answer"]
            )
            row["tokens"] = res.get("tokens")
            row["evidence"] = (res.get("evidence") or {}).get("level")
            row["timings_ms"] = res.get("timings_ms")
            row["downgraded"] = res.get("downgraded")
            row["rule"] = res.get("rule")
        del row["_hits"]
        rows.append(row)
        print(row["id"], want, "->", row["status"], row["seconds"], "s", flush=True)

    ans = [r for r in rows if r.get("gold")]
    summary = {
        "split": args.split,
        "model": args.model or llm.model,
        "n": len(rows),
        "k": args.k,
        "translation": bool(translator and llm.configured),
        "retrieval_doc_recall": f"{sum(r['retrieval_doc'] for r in ans)}/{len(ans)}",
        "retrieval_page_recall": f"{sum(r['retrieval_page'] for r in ans)}/{len(ans)}",
    }
    if not args.retrieval_only and llm.configured:
        summary |= {
            "status_correct": f"{sum(bool(r['status_ok']) for r in rows)}/{len(rows)}",
            "source_doc": f"{sum(bool(r.get('source_doc')) for r in ans)}/{len(ans)}",
            "source_page": f"{sum(bool(r.get('source_page')) for r in ans)}/{len(ans)}",
            "facts_mean": round(
                statistics.mean(
                    [r["facts"] for r in rows if r.get("facts") is not None] or [0]
                ),
                2,
            ),
            "must_not_flagged": [r["id"] for r in rows if r.get("must_not_hits")],
            "seconds_p50": round(statistics.median(r["seconds"] for r in rows), 2),
            "seconds_max": max(r["seconds"] for r in rows),
        }
    for r in rows:
        if not r.get("status"):
            continue
        wrong = bool(r.get("must_not_hits")) or (
            r["expected"] != "answer" and r["status"] == "answer"
        ) or (r["expected"] == "answer" and r["status"] == "answer" and r.get("source_doc") is False)
        if wrong:
            r["verdict"] = "wrong"
        elif r["expected"] == "answer" and r["status"] != "answer":
            r["verdict"] = "abstained"
        elif r["status"] != r["expected"]:
            r["verdict"] = "wrong_type"
        elif r["expected"] == "answer" and (r.get("facts") or 0) < 0.99:
            r["verdict"] = "incomplete"
        else:
            r["verdict"] = "correct"
    if not args.retrieval_only and llm.configured:
        verdicts = [r["verdict"] for r in rows if r.get("verdict")]
        summary["verdicts"] = {v: verdicts.count(v) for v in sorted(set(verdicts))}
        levels: dict[str, dict] = {}
        for r in rows:
            if r.get("evidence"):
                lv = levels.setdefault(r["evidence"], {"n": 0, "correct": 0})
                lv["n"] += 1
                lv["correct"] += r.get("verdict") == "correct"
        summary["evidence_levels"] = levels
        stages = {}
        for st in ("translate", "retrieve", "llm", "validate", "total"):
            xs = [r["timings_ms"][st] / 1000 for r in rows if r.get("timings_ms")]
            if xs:
                stages[st] = {"median": round(statistics.median(xs), 2), "p95": round(p95(xs), 2)}
        summary["stage_seconds"] = stages
        summary["seconds_p95"] = round(p95([r["seconds"] for r in rows]), 2)
    out = REPO_ROOT / "data" / "eval"
    out.mkdir(parents=True, exist_ok=True)
    tag = f"{args.split}-{(args.model or llm.model)}{'-retrieval' if args.retrieval_only else ''}-{time.strftime('%Y%m%d-%H%M%S')}"
    (out / f"{tag}.json").write_text(
        json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    md = [
        "# Eval " + tag,
        "",
        "```json",
        json.dumps(summary, ensure_ascii=False, indent=1),
        "```",
        "",
        "| id | expected | got | verdict | evidence | facts | doc | page | s |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        md.append(
            f"| {r['id']} | {r['expected']} | {r['status']} | {r.get('verdict')} | {r.get('evidence')} | {r.get('facts')} | {r.get('source_doc', r.get('retrieval_doc', ''))} | {r.get('source_page', r.get('retrieval_page', ''))} | {r['seconds']} |"
        )
    (out / f"{tag}.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print("written", out / f"{tag}.md")


if __name__ == "__main__":
    main()
