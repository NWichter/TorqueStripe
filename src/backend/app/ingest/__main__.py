import argparse
import json
from pathlib import Path

from ..llm import LLM
from .build import build


def show(phase: str, done: int, total: int) -> None:
    if done and (done % 10 == 0 or done == total):
        print(f"{phase}: {done}/{total}", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(prog="python -m app.ingest")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser(
        "build", help="parse all documents into chunks.jsonl + stats.json"
    )
    b.add_argument("--docs", type=Path)
    b.add_argument("--out", type=Path)
    b.add_argument("--workers", type=int)
    args = ap.parse_args()
    stats = build(args.docs, args.out, args.workers, llm=LLM.from_env(), progress=show)
    from ..conflicts import build_conflicts

    build_conflicts(args.out, LLM.from_env())
    shown = {**stats, "files_failed": stats["files_failed"][:10], "files_skipped_list": "see stats.json"}
    print(json.dumps(shown, ensure_ascii=False, indent=1))
    if len(stats["files_failed"]) > 10:
        print(f"... {len(stats['files_failed'])} failures in total, see stats.json")


if __name__ == "__main__":
    main()
