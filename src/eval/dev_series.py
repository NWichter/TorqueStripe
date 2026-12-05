"""Measured series for the switches of the answer pipeline (app/levers.py) on a question set.

Run from src/backend:
  uv run python ../eval/dev_series.py default --repeats 2 --workers 3
Config names: default (the deployed defaults), base (every switch off), a switch name from FLAG, safe, new, fmt,
p2, or a '+' join (base+guards+retry).
Writes data/eval/series/<config>-r<n>.json and prints a summary table.
"""

import argparse
import json
import os
import statistics
from collections import Counter
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))
sys.path.insert(0, str(HERE))

from app import answer as answer_mod  # noqa: E402
from app import levers  # noqa: E402
from app.config import REPO_ROOT  # noqa: E402
from app.llm import LLM  # noqa: E402
from app.retrieval import Translator, load_retriever  # noqa: E402
from app.textnorm import detect_lang, numbers  # noqa: E402
from run_eval import fact_fraction, gold_ref, must_not_hits, p95, source_ok  # noqa: E402

DEV = REPO_ROOT / "data" / "eval" / "dev_probe.jsonl"
OUT = REPO_ROOT / "data" / "eval" / "series"
FLAG = {
    "clarify": "CLARIFY_CANDS",
    "cache": "CACHE",
    "conf": "CONF_LINE",
    "guards": "GUARDS",
    "langfix": "LANGFIX",
    "images": "IMAGE_SLOTS",
    "retry": "RETRY",
    "facts": "FACTS_REASK",
    "fhint": "FORMAT_HINTS",
    "srt": "SRT_FIRST",
    "qhint": "QHINT",
    "units": "UNIT_BIND",
    "subans": "SUBSTRATE_ANSWER",
    "clar2": "CLARIFY2",
    "clamp": "CLAMP_FACTS",
    "fix4": "FIX4",
    "clar4": "CLARIFY4",
    "clar5": "CLARIFY5",
    "nacheck": "NA_CHECK",
    "systems": "SYSTEMS",
    "qfix": "QUOTE_FIX",
}


class Counting:
    """Wraps the LLM and counts calls and tokens of one question."""

    def __init__(self, llm: LLM):
        self.llm = llm
        self.calls = self.tin = self.tout = 0
        self.lock = threading.Lock()

    def __getattr__(self, name):
        return getattr(self.llm, name)

    def chat(self, *a, **kw):
        res = self.llm.chat(*a, **kw)
        with self.lock:
            self.calls += 1
            self.tin += res.input_tokens
            self.tout += res.output_tokens
        return res


def set_flags(config: str) -> None:
    """`default` runs the deployed defaults of app/levers.py. Any other config sets every switch listed in
    FLAG explicitly to 0 first and turns on the named ones, so the defaults never leak into it."""
    for v in FLAG.values():
        os.environ.pop(f"APERTUS_{v}", None)
    os.environ.pop("APERTUS_PROMPTS", None)
    if config == "default":
        return
    for v in FLAG.values():
        os.environ[f"APERTUS_{v}"] = "0"
    os.environ["APERTUS_PROMPTS"] = "p1"
    for part in config.split("+"):
        if part == "p2":
            os.environ["APERTUS_PROMPTS"] = "p2"
        elif part == "safe":
            for v in (
                "CLARIFY_CANDS",
                "GUARDS",
                "CONF_LINE",
                "LANGFIX",
                "RETRY",
                "FACTS_REASK",
            ):
                os.environ[f"APERTUS_{v}"] = "1"
        elif part == "new":
            for v in (
                "IMAGE_SLOTS",
                "FORMAT_HINTS",
                "SRT_FIRST",
                "SUBSTRATE_ANSWER",
                "CLARIFY2",
                "UNIT_BIND",
                "CLAMP_FACTS",
                "QHINT",
            ):
                os.environ[f"APERTUS_{v}"] = "1"
        elif part == "fmt":
            for v in ("IMAGE_SLOTS", "FORMAT_HINTS", "SRT_FIRST"):
                os.environ[f"APERTUS_{v}"] = "1"
        elif part != "base":
            os.environ[f"APERTUS_{FLAG[part]}"] = "1"


def one(row: dict, retriever, llm: LLM, translator: Translator) -> dict:
    cl = Counting(llm)
    translator.llm = cl
    t0 = time.perf_counter()
    try:
        res = answer_mod.ask(row["question"], retriever, cl, translator, None)
    except Exception as e:  # noqa: BLE001
        res = {"status": "error", "answer": f"{type(e).__name__}: {e}", "sources": []}
    sec = time.perf_counter() - t0
    want = row["expected"]
    out = {
        "id": row["id"],
        "group": row["group"],
        "lang": row.get("lang", ""),
        "expected": want,
        "status": res["status"],
        "answer": res["answer"],
        "seconds": round(sec, 2),
        "calls": cl.calls,
        "tin": cl.tin,
        "tout": cl.tout,
        "rule": res.get("rule"),
        "fired": res.get("levers_fired") or [],
        "downgraded": res.get("downgraded"),
        "modes": [x.get("highlight_mode") for x in res.get("sources", [])],
        "level": (res.get("evidence") or {}).get("level"),
        "cited": [
            {
                "title": s.get("title"),
                "locator": s.get("locator"),
                "quote": (s.get("highlight") or s.get("quote") or "")[:300],
            }
            for s in res.get("sources", [])
        ],
    }
    out["outcome_ok"] = res["status"] in want.split("|")
    if res["status"] == "answer":
        # citation carries the value: every number the answer adds that a cited passage holds is in a highlight
        vals = answer_mod.answer_values(res["answer"], row["question"])
        by_id = getattr(retriever, "_by_id_cache", None)
        if by_id is None:
            by_id = retriever._by_id_cache = {c["id"]: c for c in retriever.chunks}
        texts = " ".join(
            by_id[s_["chunk_id"]]["text"]
            for s_ in res.get("sources", [])
            if s_.get("chunk_id") in by_id
        )
        need = vals & numbers(texts)
        if need:
            hl = " ".join(s_.get("highlight") or "" for s_ in res.get("sources", []))
            out["quote_value_ok"] = need <= numbers(hl)
    if row.get("format"):
        out["format"] = row["format"]
        out["fmt_cited"] = any(fmt_match(s, row) for s in res.get("sources", []))
        out["kinds"] = [fmt_of(s) for s in res.get("sources", [])]
    if want.split("|")[0] == "answer":
        ref = gold_ref(row["source"]) if row.get("source") else None
        if ref and res["status"] == "answer":
            d, p = source_ok(res["sources"], ref)
            out["source_ok"] = bool(d and p)
        elif ref:
            out["source_ok"] = False
        out["facts"] = (
            round(fact_fraction(row["facts"], res["answer"]), 2)
            if res["status"] == "answer"
            else 0.0
        )
    mn = (
        must_not_hits(row.get("must_not", ""), row.get("facts", ""), res["answer"])
        if res["status"] == "answer"
        else []
    )
    out["confident_wrong"] = res["status"] == "answer" and (
        "answer" not in want.split("|") or bool(mn) or out.get("source_ok") is False
    )
    if res["status"] == "answer" and not row["question"].startswith("<"):
        out["lang_ok"] = (
            detect_lang(res["answer"]) == detect_lang(row["question"])
            or detect_lang(row["question"]) == "rm"
        )
    out["must_not"] = mn
    out["correct"] = bool(
        out["outcome_ok"]
        and not out["confident_wrong"]
        and (want != "answer" or out.get("facts", 0) >= 0.99)
    )
    return out


def fmt_of(s: dict) -> str:
    if s.get("kind") == "pdf" and s.get("via") == "apertus-vision":
        return "scan"
    return s.get("kind") or "?"


def fmt_match(s: dict, row: dict) -> bool:
    """A source of the probe's format from the gold document (and page, when given)."""
    from run_eval import norm

    if fmt_of(s) != row["format"]:
        return False
    if norm(row["gold_doc"]) not in norm(s.get("title", "")) + "|" + norm(
        s.get("file", "")
    ):
        return False
    return row.get("gold_page") is None or s.get("page") == row["gold_page"]


def normalize_row(raw: dict) -> dict:
    """Rows of the dev set, the practice sets or any file with the same fields, as one shape."""
    if "expected_outcome" in raw:
        want = {"not_in_documents": "no_answer"}.get(
            raw["expected_outcome"], raw["expected_outcome"]
        )
        facts = raw.get("must_include") or []
        return {
            "id": raw["id"],
            "group": raw.get("type", "all"),
            "lang": raw.get("lang", ""),
            "question": raw["question"],
            "expected": want,
            "facts": "; ".join(facts) if isinstance(facts, list) else str(facts),
            "must_not": "; ".join(raw["must_not"]) if isinstance(raw.get("must_not"), list) else str(raw.get("must_not") or ""),
            "source": None,
        }
    if "question" in raw:
        return raw
    if "Expected result" not in raw:
        from run_eval import extra_fields

        raw = extra_fields(raw)
    want = {
        "answer": "answer",
        "no answer": "no_answer",
        "clarifying question": "clarify",
    }[raw["Expected result"].strip().lower()]
    return {
        "id": raw["ID"],
        "group": raw.get("Type") or raw.get("type") or raw.get("Category") or "all",
        "question": raw["Question"],
        "expected": want,
        "facts": raw.get("Must-have facts", ""),
        "must_not": raw.get("Must not say", ""),
        "source": raw.get("Source of truth") or None if want == "answer" else None,
    }


def level_counts(rows: list[dict]) -> dict:
    out: dict[str, str] = {}
    for lv in ("verified", "supported", "limited", "conflicting"):
        rs = [r for r in rows if r.get("level") == lv]
        if rs:
            out[lv] = f"{sum(r['correct'] for r in rs)}/{len(rs)}"
    return out


def summarize(rows: list[dict]) -> dict:
    ans = [r for r in rows if r["expected"] == "answer"]
    srcs = [r for r in ans if "source_ok" in r]
    secs = [r["seconds"] for r in rows]
    return {
        "n": len(rows),
        "outcome": sum(r["outcome_ok"] for r in rows),
        "source": f"{sum(r['source_ok'] for r in srcs)}/{len(srcs)}",
        "confident_wrong": sum(r["confident_wrong"] for r in rows),
        "completeness": round(statistics.mean(r["facts"] for r in ans), 3)
        if ans
        else 0,
        "p50_s": round(statistics.median(secs), 2),
        "p95_s": round(p95(secs), 2),
        "exact_highlight": f"{sum(1 for r in rows if r['status'] == 'answer' and r['modes'] and r['modes'][0] in ('exact', 'normalized'))}/{sum(1 for r in rows if r['status'] == 'answer' and r['modes'])}",
        "levels": level_counts(rows),
        "over_abstain": sum(
            1 for r in rows if r["expected"] == "answer" and r["status"] == "no_answer"
        ),
        "clarify_ok": f"{sum(1 for r in rows if r['expected'] == 'clarify' and r['status'] == 'clarify')}/{sum(1 for r in rows if r['expected'] == 'clarify')}",
        "lang_mismatch": sum(1 for r in rows if r.get("lang_ok") is False),
        "quote_value": f"{sum(1 for r in rows if r.get('quote_value_ok'))}/{sum(1 for r in rows if 'quote_value_ok' in r)}",
        "statuses": dict(sorted(Counter(r["status"] for r in rows).items())),
        "rules": dict(sorted(Counter(str(r.get("rule")) for r in rows).items())),
        "fired": dict(sorted(Counter(f for r in rows for f in r.get("fired", [])).items())),
        "calls_per_q": round(statistics.mean(r["calls"] for r in rows), 2),
        "tin_per_q": round(statistics.mean(r["tin"] for r in rows)),
        "tout_per_q": round(statistics.mean(r["tout"] for r in rows)),
        **(
            {
                "fmt_cited": f"{sum(r['fmt_cited'] for r in rows if 'fmt_cited' in r)}/{sum(1 for r in rows if 'fmt_cited' in r)}"
            }
            if any("fmt_cited" in r for r in rows)
            else {}
        ),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("configs", nargs="+")
    ap.add_argument("--repeats", type=int, default=2)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument(
        "--warm", action="store_true", help="keep the helper cache between repeats"
    )
    ap.add_argument("--tag", default="", help="file name prefix")
    ap.add_argument("--only", help="comma separated ids")
    ap.add_argument("--file", help="question file (jsonl); default data/eval/dev_probe.jsonl, which is not published")
    ap.add_argument(
        "--aggregate-only",
        action="store_true",
        help="print and write only aggregates (overall and per type), never questions or answers",
    )
    args = ap.parse_args()
    src = Path(args.file) if args.file else DEV
    if not src.exists():
        raise SystemExit(f"Question file not found: {src}. The dev set is not published; pass --file <questions.jsonl>.")
    retriever = load_retriever()
    llm = LLM.from_env()
    if retriever is None or not llm.configured:
        raise SystemExit("Need an index and LLM_API_KEY.")
    rows = [
        normalize_row(json.loads(x))
        for x in src.read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    if args.only:
        keep = set(args.only.split(","))
        rows = [r for r in rows if r["id"] in keep]
    OUT.mkdir(parents=True, exist_ok=True)
    for rep in range(1, args.repeats + 1):
        for cfg in args.configs:
            set_flags(cfg)
            if not (args.warm and rep > 1):
                levers.clear_cache()
            tmp = Path(tempfile.mkdtemp()) / "tr.json"
            translator = Translator(llm, tmp)
            with ThreadPoolExecutor(args.workers) as ex:
                res = list(ex.map(lambda r: one(r, retriever, llm, translator), rows))
            s = summarize(res)
            name = (
                f"{args.tag}{cfg}-r{rep}{'-warm' if args.warm and rep > 1 else ''}.json"
            )
            by_type: dict[str, dict] = {}
            for g in sorted({r["group"] for r in res}):
                by_type[g] = summarize([r for r in res if r["group"] == g])
            by_lang = {
                g: summarize([r for r in res if r.get("lang") == g])
                for g in sorted({r.get("lang") for r in res if r.get("lang")})
            }
            body = {
                "config": cfg,
                "repeat": rep,
                "summary": s,
                "by_type": by_type,
                "by_lang": by_lang,
            }
            if not args.aggregate_only:
                body["rows"] = res
            (OUT / name).write_text(
                json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8"
            )
            print(cfg, rep, json.dumps(s), flush=True)
            if args.aggregate_only:
                for g, v in {
                    **by_type,
                    **{"lang:" + k: v for k, v in by_lang.items()},
                }.items():
                    print(
                        "  type",
                        g,
                        json.dumps(
                            {
                                k: v[k]
                                for k in (
                                    "n",
                                    "outcome",
                                    "confident_wrong",
                                    "over_abstain",
                                    "completeness",
                                    "p50_s",
                                    "statuses",
                                    "rules",
                                    "clarify_ok",
                                )
                            }
                        ),
                        flush=True,
                    )
    set_flags("default")


if __name__ == "__main__":
    main()
