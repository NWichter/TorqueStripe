"""Highlight benchmark: does the yellow box on the rendered source cover the cited value?

  collect: run the answer pipeline on gold questions, store every source with the model's raw quote.
  score:   replay highlight.locate + the viewer's box search on the stored quotes (any backend tree),
           classify each cited source as exact / partial / wrong / none per format.

Run from src/backend:
  uv run python ../eval/highlight_bench.py collect --workers 3
  uv run python ../eval/highlight_bench.py score [--backend <path to an older src/backend>]
Data paths come from SFS_INDEX_DIR / SFS_DOCS_DIR; results go to data/eval/highlight/.
"""

import argparse
import importlib
import json
import os
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(os.getenv("HL_OUT") or HERE.parents[1] / "data" / "eval" / "highlight")
SETS = {
    "dev": "data/eval/dev_probe.jsonl",
    "format": "data/eval/format_probe.jsonl",
    "probe26": "data/eval/probe26.jsonl",
}


def data_root() -> Path:
    return Path(os.getenv("HL_DATA_ROOT") or HERE.parents[1])


def load_rows() -> list[dict]:
    rows = []
    for name, rel in SETS.items():
        p = data_root() / rel
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            d = json.loads(line)
            want = d.get("expected") or d.get("expected_outcome") or ""
            if not want.startswith("answer"):
                continue
            facts = d.get("must_include") or d.get("facts") or ""
            if isinstance(facts, str):
                facts = [f.strip() for f in facts.split(";") if f.strip()]
            rows.append(
                {
                    "set": name,
                    "id": d["id"],
                    "question": d["question"],
                    "facts": facts,
                    "format": d.get("format"),
                }
            )
    return rows


def collect(args) -> None:
    from dotenv import load_dotenv

    load_dotenv(data_root() / ".env")
    sys.path.insert(0, str(HERE.parent / "backend"))
    from app import answer as A
    from app.llm import LLM
    from app.retrieval import Translator, load_retriever

    captured: dict[int, list] = defaultdict(list)
    orig = A.source_from
    import threading

    def patched(pid, c, quote="", answer=""):
        captured[threading.get_ident()].append(
            {"chunk_id": c["id"], "quote": quote, "answer": answer}
        )
        return orig(pid, c, quote, answer)

    A.source_from = patched
    retriever = load_retriever()
    llm = LLM.from_env()
    if retriever is None or not llm.configured:
        raise SystemExit("Need an index and LLM_API_KEY.")
    rows = load_rows()
    if args.limit:
        rows = rows[: args.limit]
    import tempfile

    translator = Translator(llm, Path(tempfile.mkdtemp()) / "tr.json")

    def one(r):
        tid = threading.get_ident()
        captured[tid] = []
        try:
            res = A.ask(r["question"], retriever, llm, translator, None)
        except Exception as e:  # noqa: BLE001
            return {**r, "status": "error", "error": str(e)[:200], "sources": []}
        raw = {x["chunk_id"]: x for x in captured[tid]}
        srcs = []
        for s in res.get("sources", []):
            x = raw.get(s["chunk_id"], {})
            srcs.append(
                {
                    "chunk_id": s["chunk_id"],
                    "quote": x.get("quote", ""),
                    "answer": x.get("answer", res.get("answer", "")),
                    "highlight": s.get("highlight"),
                    "mode": s.get("highlight_mode"),
                }
            )
        print(r["id"], res["status"], len(srcs), flush=True)
        return {**r, "status": res["status"], "answer": res["answer"], "sources": srcs}

    with ThreadPoolExecutor(args.workers) as ex:
        out = list(ex.map(one, rows))
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "collect.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8"
    )


NUM_UNIT = re.compile(
    r"(?<![\w.,])(?:min\.\s?|max\.\s?|ø\s?|Ø\s?)?\d+(?:[.,]\d+)?(?:\s?[x×]\s?\d+(?:[.,]\d+)?)*"
    r"(?:\s?(?:mm|cm|m|kN|N|kg|rpm|U/min|°C|%|V|Ah|W|pcs|Stk))?(?![\w])"
)
CODE = re.compile(r"\b[A-Za-z]{1,6}\d*(?:[-–][A-Za-z0-9]+(?:[.,]\d+)?)+\b")


def nz(s: str) -> str:
    """Comparable form: casefold, no spaces, decimal comma as dot, soft hyphens and dashes unified."""
    s = unicodedata.normalize("NFKC", s or "").casefold()
    s = s.replace("­", "").replace("–", "-").replace("×", "x").replace(",", ".")
    s = re.sub(r"-\s*\n\s*", "", s)
    return re.sub(r"\s+", "", s)


def value_tokens(fact: str) -> list[str]:
    """The checkable parts of a gold fact: codes and numbers with units, else the short fact itself."""
    toks = [m.group().strip() for m in CODE.finditer(fact)]
    toks += [
        m.group().strip()
        for m in NUM_UNIT.finditer(fact)
        if len(re.sub(r"\D", "", m.group())) >= 1
    ]
    toks = [t for t in toks if len(nz(t)) >= 2 or re.search(r"\d", t)]
    if not toks and len(fact.split()) <= 4:
        toks = [fact]
    return toks


def cited_values(row: dict, chunk_text: str, answer: str) -> list[str]:
    ct = nz(chunk_text)
    vals = []
    for f in row["facts"]:
        for t in value_tokens(f):
            if nz(t) and nz(t) in ct and nz(t) in nz(answer):
                vals.append(t)
    if not vals:
        for t in [m.group() for m in CODE.finditer(answer)] + [
            m.group() for m in NUM_UNIT.finditer(answer)
        ]:
            if re.search(r"\d", t) and len(nz(t)) >= 3 and nz(t) in ct:
                vals.append(t.strip())
    seen, out = set(), []
    for v in sorted(vals, key=lambda v: -len(nz(v))):
        k = nz(v)
        if k not in seen and not any(k in s for s in seen):
            seen.add(k)
            out.append(v)
    return out


def fmt_of(c: dict) -> str:
    if c["kind"] == "pdf":
        if c.get("via") == "apertus-vision":
            return "scan"
        return "pdf-table" if c.get("table") else "pdf-text"
    return c["kind"]


def words_in(page, rects) -> str:
    import pymupdf as fitz

    out = []
    for w in page.get_text("words"):
        wr = fitz.Rect(w[:4])
        c = fitz.Point((wr.x0 + wr.x1) / 2, (wr.y0 + wr.y1) / 2)
        if any(fitz.Rect(r).contains(c) for r in rects):
            out.append(w[4])
    return " ".join(out)


def value_rects(page, vals):
    out = []
    for v in vals:
        for variant in {
            v,
            v.replace(",", "."),
            v.replace(".", ","),
            v.replace(" ", ""),
        }:
            out += page.search_for(variant)
    return out


LAST_RECTS: list = []


def classify_pdf(V, H, c, path, hl, vals):
    import pymupdf as fitz

    with fitz.open(path) as doc:
        n = min(max(int(c.get("page") or 1), 1), len(doc))
        page = doc[n - 1]
        rects, how = V.find_rects(page, hl)
        LAST_RECTS[:] = [list(fitz.Rect(r)) for r in rects[:20]]
        if not rects:
            return "none", how, ""
        text = words_in(page, rects)
        area = sum(fitz.Rect(r).get_area() for r in rects) / page.rect.get_area()
        hit = any(nz(v) in nz(text) for v in vals)
        if hit and area <= 0.08 and len(text) <= 400:
            return "exact", how, text
        if hit:
            return "partial", how, text
        vr = value_rects(page, vals)
        for r in rects:
            band = fitz.Rect(page.rect.x0, r.y0 - 14, page.rect.x1, r.y1 + 14)
            if any(band.intersects(x) for x in vr):
                return "partial", how, text
        return "wrong", how, text


def classify(V, H, c, path, src, row):
    hl, mode = H.locate(src["quote"], c["text"], src["answer"])
    vals = cited_values(row, c["text"], src["answer"])
    if not vals:
        return None
    fmt = fmt_of(c)
    if fmt == "image":
        return {
            "fmt": fmt,
            "cls": "none",
            "how": "image",
            "box": "",
            "vals": vals,
            "hl": hl,
            "mode": mode,
        }
    if c["kind"] == "pdf":
        cls, how, box = classify_pdf(V, H, c, path, hl, vals)
        return {
            "fmt": fmt,
            "cls": cls,
            "how": how,
            "box": box[:300],
            "rects": list(LAST_RECTS),
            "page": c.get("page"),
            "vals": vals,
            "hl": hl,
            "mode": mode,
        }
    if c["kind"] == "xlsx":
        hit = any(nz(v) in nz(hl) for v in vals)
        return {
            "fmt": fmt,
            "cls": "exact" if hit else "partial",
            "how": "row",
            "box": hl,
            "vals": vals,
            "hl": hl,
            "mode": mode,
        }
    sub, _ = H.locate(hl, c["text"], hl) if hl else ("", "")
    if not sub or c["text"].find(sub) < 0:
        cls = "none"
    elif any(nz(v) in nz(sub) for v in vals):
        cls = "exact" if len(sub) <= 400 else "partial"
    else:
        cls = "wrong"
    return {
        "fmt": fmt,
        "cls": cls,
        "how": "text",
        "box": sub[:300],
        "vals": vals,
        "hl": hl,
        "mode": mode,
    }


def score(args) -> None:
    backend = Path(args.backend or HERE.parent / "backend").resolve()
    sys.path.insert(0, str(backend))
    H = importlib.import_module("app.highlight")
    V = importlib.import_module("app.viewer")
    from app.config import docs_dir, index_dir

    chunks = {}
    with open(index_dir() / "chunks.jsonl", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            chunks[d["id"]] = d
    rows = json.loads((OUT / "collect.json").read_text(encoding="utf-8"))
    results = []
    for r in rows:
        if r.get("status") != "answer":
            continue
        for i, s in enumerate(r["sources"][: args.top]):
            c = chunks.get(s["chunk_id"])
            if not c:
                continue
            path = docs_dir() / c["file"]
            if not path.is_file():
                continue
            try:
                res = classify(V, H, c, path, s, r)
            except Exception as e:  # noqa: BLE001
                res = {
                    "fmt": fmt_of(c),
                    "cls": "error",
                    "how": str(e)[:80],
                    "box": "",
                    "vals": [],
                    "hl": "",
                    "mode": "",
                }
            if res is None:
                continue
            results.append({"id": r["id"], "rank": i, "chunk_id": s["chunk_id"], **res})
    tab: dict[str, Counter] = defaultdict(Counter)
    for x in results:
        tab[x["fmt"]][x["cls"]] += 1
        tab["ALL"][x["cls"]] += 1
    print(
        f"{'format':10} {'n':>4} {'exact':>6} {'partial':>8} {'wrong':>6} {'none':>5}"
    )
    for k in sorted(tab, key=lambda k: (k == "ALL", k)):
        t = tab[k]
        print(
            f"{k:10} {sum(t.values()):4} {t['exact']:6} {t['partial']:8} {t['wrong']:6} {t['none']:5}"
        )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"score-{args.tag}.json").write_text(
        json.dumps(
            {"table": {k: dict(v) for k, v in tab.items()}, "rows": results},
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--workers", type=int, default=3)
    c.add_argument("--limit", type=int, default=0)
    s = sub.add_parser("score")
    s.add_argument("--backend")
    s.add_argument("--tag", default="new")
    s.add_argument("--top", type=int, default=3)
    args = ap.parse_args()
    collect(args) if args.cmd == "collect" else score(args)


if __name__ == "__main__":
    main()
