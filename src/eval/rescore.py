"""Re-score stored eval JSON files with the current (stricter) scorer: uv run python ../eval/rescore.py FILE..."""

import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_eval as R  # noqa: E402


def rescore(path: str) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    gold = {}
    for line in R.SETS["train"].read_text(encoding="utf-8").splitlines():
        if line.strip():
            q = json.loads(line)
            gold[q["ID"]] = q
    facts, ok, doc, page, secs, wrong, abst = [], 0, 0, 0, [], 0, 0
    for r in data["rows"]:
        q = gold[r["id"]]
        ok += bool(r["status_ok"])
        secs.append(r["seconds"])
        if r["expected"] == "answer":
            if r["status"] == "answer":
                facts.append(R.fact_fraction(q["Must-have facts"], r["answer"]))
                doc += bool(r.get("source_doc"))
                page += bool(r.get("source_page"))
            else:
                facts.append(0.0)
                abst += 1
        if r["expected"] != "answer" and r["status"] == "answer":
            wrong += 1
        if r["status"] == "answer" and R.must_not_hits(q["Must not say"], q["Must-have facts"], r["answer"]):
            wrong += 1
    return {
        "file": Path(path).name,
        "status": f"{ok}/{len(data['rows'])}",
        "source_doc": doc,
        "source_page": page,
        "facts_mean_strict": round(statistics.mean(facts), 2),
        "wrong": wrong,
        "abstained": abst,
        "p50": round(statistics.median(secs), 2),
        "p95": round(R.p95(secs), 2),
    }


if __name__ == "__main__":
    for f in sys.argv[1:]:
        print(rescore(f))
