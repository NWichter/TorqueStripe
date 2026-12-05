"""Answer a question list (json, xml, jsonl, csv or xlsx) and write answers with response time.

Run from src/backend: uv run python ../eval/batch.py questions.json -o answers.csv [--model ...] [--workers 1]
Also writes answers.json next to the CSV, and answers.xml when the input is XML.
"""

import argparse
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app import answer as answer_mod  # noqa: E402
from app import batchio  # noqa: E402
from app.batchio import read_questions  # noqa: E402,F401
from app.llm import LLM, LLMError  # noqa: E402
from app.retrieval import Translator, load_retriever  # noqa: E402

def run_one(item: dict, retriever, llm, translator, model, attempts: int = 4) -> dict:
    if item.get("input_error") or not item["question"].strip():
        return batchio.error_row(item, item.get("input_error") or "empty question")
    start_iso = batchio.now_iso()
    t0 = time.perf_counter()
    res, err, retries = None, "", 0
    for i in range(attempts):
        try:
            res = answer_mod.ask(item["question"], retriever, llm, translator, model)
            break
        except LLMError as e:
            err = str(e)
            if i < attempts - 1:
                retries += 1
                time.sleep(2 * (i + 1))
    return batchio.make_row(item, res, time.perf_counter() - t0, retries, err, start_iso)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("questions", type=Path)
    ap.add_argument("-o", "--output", type=Path, default=Path("answers.csv"))
    ap.add_argument("--model")
    ap.add_argument("--workers", type=int, default=1)
    args = ap.parse_args()

    retriever = load_retriever()
    if retriever is None:
        raise SystemExit("No index. Run: uv run python -m app.ingest build")
    llm = LLM.from_env()
    if not llm.configured:
        raise SystemExit("LLM_API_KEY is not set.")
    translator = Translator(llm)
    items = read_questions(args.questions)
    with ThreadPoolExecutor(args.workers) as ex:
        rows = list(
            ex.map(lambda i: run_one(i, retriever, llm, translator, args.model), items)
        )
    batchio.write_outputs(rows, args.output, args.questions.suffix.lower() == ".xml")
    if rows:
        print(f"{batchio.summary_line(rows)} -> {args.output}")


if __name__ == "__main__":
    main()
