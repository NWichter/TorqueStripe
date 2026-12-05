"""Follow-up rewrite (conversation.rewrite) with the prompt versions p1 and p2 on synthetic follow-ups.

Run from src/backend: uv run python ../eval/rewrite_series.py --repeats 2
A case passes when the standalone question holds every required fragment and no product code that no turn mentioned.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app import conversation  # noqa: E402
from app.config import REPO_ROOT  # noqa: E402
from app.llm import LLM  # noqa: E402

CODE = re.compile(r"[A-Z]{1,4}\d?-\d[\d,.]*(?:x\d+)?", re.I)


def turn(q, status="answer", a="ok"):
    return {"question": q, "status": status, "answer": a, "titles": []}


CASES = [
    (
        [turn("Welche Länge hat die BS-4,8?", a="Bis 300 mm [P1].")],
        "Und die BS-6,1?",
        ["BS-6,1", "länge"],
    ),
    (
        [turn("What is the material number of the BS-6,1x200?", a="2655086 [P1].")],
        "and for the 220 mm one?",
        ["220", "BS-6,1"],
    ),
    (
        [turn("Welche Schrauben gibt es?", "clarify", "Welche Schrauben meinen Sie?")],
        "für Stahl",
        ["stahl", "schraube"],
    ),
    (
        [turn("How long is the BS-6,1?")],
        "What is the packaging unit of the BS-6,1x100?",
        ["BS-6,1x100", "packaging"],
    ),
    (
        [turn("Quelle est la longueur maximale de la BS-4,8 ?")],
        "Et la vitesse de rotation ?",
        ["BS-4,8", "vitesse"],
    ),
    (
        [turn("Qual è la lunghezza della DT-6,3?")],
        "e della TS-6,0?",
        ["TS-6,0", "lunghezza"],
    ),
    (
        [turn("How long is the BS-6,1?")],
        "what about the rotation speed in steel?",
        ["BS-6,1", "steel"],
    ),
    (
        [turn("Which sleeves exist for isotak?")],
        "and their length?",
        ["isotak", "length"],
    ),
]


def passes(hist, last, need, out):
    low = out.lower()
    known = {
        c.lower()
        for c in CODE.findall(
            " ".join([t["question"] + " " + t["answer"] for t in hist] + [last])
        )
    }
    extra = [c for c in CODE.findall(out) if c.lower() not in known]
    return all(n.lower() in low for n in need) and not extra


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeats", type=int, default=2)
    args = ap.parse_args()
    llm = LLM.from_env()
    res = {}
    rows = {}
    for ver in ("p1", "p2"):
        os.environ["APERTUS_PROMPTS"] = ver
        ok = n = 0
        rows[ver] = []
        for _ in range(args.repeats):
            for hist, last, need in CASES:
                out, _, _ = conversation.rewrite(last, hist, llm)
                good = passes(hist, last, need, out)
                ok += good
                n += 1
                rows[ver].append({"last": last, "out": out, "ok": good})
        res[ver] = f"{ok}/{n}"
    os.environ.pop("APERTUS_PROMPTS", None)
    out_dir = REPO_ROOT / "data" / "eval" / "series"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "rewrite.json").write_text(
        json.dumps({"summary": res, "rows": rows}, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    print(json.dumps(res))
    for ver in rows:
        for r in rows[ver]:
            if not r["ok"]:
                print(ver, "|", r["last"], "->", r["out"])


if __name__ == "__main__":
    main()
