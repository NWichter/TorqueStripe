"""Latency of lever configs against the base, measured back to back per question so gateway drift cancels.

Run from src/backend: uv run python ../eval/latency_ab.py base final final+guards --every 3
Each question runs once per config in a rotating order, one at a time, with the helper cache cleared.
Prints median and p95 seconds per config and the ratio to the first config.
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

from app import levers  # noqa: E402
from app.llm import LLM  # noqa: E402
from app.retrieval import Translator, load_retriever  # noqa: E402
from dev_series import DEV, normalize_row, one, set_flags  # noqa: E402
from run_eval import p95  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("configs", nargs="+")
    ap.add_argument("--every", type=int, default=3)
    ap.add_argument("--file")
    args = ap.parse_args()
    src = Path(args.file) if args.file else DEV
    rows = [
        normalize_row(json.loads(x))
        for x in src.read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    rows = rows[:: args.every]
    retriever, llm = load_retriever(), LLM.from_env()
    secs: dict[str, list[float]] = {c: [] for c in args.configs}
    for i, row in enumerate(rows):
        order = (
            args.configs[i % len(args.configs) :]
            + args.configs[: i % len(args.configs)]
        )
        for cfg in order:
            set_flags(cfg)
            levers.clear_cache()
            tr = Translator(llm, Path(tempfile.mkdtemp()) / "tr.json")
            secs[cfg].append(one(row, retriever, llm, tr)["seconds"])
    base = statistics.median(secs[args.configs[0]])
    base95 = p95(secs[args.configs[0]])
    print(f"n={len(rows)} questions per config")
    for cfg, xs in secs.items():
        m, q = statistics.median(xs), p95(xs)
        print(
            f"{cfg}: p50 {m:.2f} s ({m / base:.2f}x)  p95 {q:.2f} s ({q / base95:.2f}x)"
        )


if __name__ == "__main__":
    main()
