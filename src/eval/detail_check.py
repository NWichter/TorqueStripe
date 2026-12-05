"""Does the answer length setting change only the length? Same questions with short, normal and detailed.

Run from src/backend: uv run python ../eval/detail_check.py final+retry --every 4
Prints outcome mismatches between the three settings and the mean answer length per setting.
"""

import argparse
import json
import statistics
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "backend"))
sys.path.insert(0, str(HERE))

from app import answer as answer_mod  # noqa: E402
from app import levers  # noqa: E402
from app.llm import LLM  # noqa: E402
from app.retrieval import Translator, load_retriever  # noqa: E402
from dev_series import DEV, normalize_row, set_flags  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("config", nargs="?", default="final")
    ap.add_argument("--every", type=int, default=4)
    args = ap.parse_args()
    rows = [
        normalize_row(json.loads(x))
        for x in DEV.read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    rows = [r for r in rows if r["expected"].split("|")[0] == "answer"][:: args.every]
    retriever, llm = load_retriever(), LLM.from_env()
    set_flags(args.config)
    mismatch, lengths = [], {"short": [], "normal": [], "detailed": []}
    for row in rows:
        status = {}
        for d in lengths:
            levers.clear_cache()
            tr = Translator(llm, Path(tempfile.mkdtemp()) / "tr.json")
            res = answer_mod.ask(row["question"], retriever, llm, tr, None, detail=d)
            status[d] = res["status"]
            if res["status"] == "answer":
                lengths[d].append(len(res["answer"]))
        if len(set(status.values())) > 1:
            mismatch.append(row["id"])
    print(
        f"questions {len(rows)}; outcome differs between settings for {len(mismatch)}: {mismatch}"
    )
    print(
        {d: round(statistics.mean(x)) if x else 0 for d, x in lengths.items()},
        "mean answer characters",
    )


if __name__ == "__main__":
    main()
