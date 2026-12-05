"""Mean and spread over the repeats of every config in data/eval/series, plus the non-regression gate.

Run: uv run python ../eval/series_table.py g-        (files <tag><config>-r<n>.json; base config is "base")
Gate (default-on only if nothing is worse than the base beyond noise and one metric improves):
outcome and completeness not lower, confidently wrong / over-abstention / language mismatches not higher,
clarify correctness not lower, median and p95 latency at most +20 %.
"""

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

SERIES = Path(__file__).resolve().parents[2] / "data" / "eval" / "series"
tag = sys.argv[1] if len(sys.argv) > 1 else "m-"
BASE = sys.argv[2] if len(sys.argv) > 2 else "base"
runs: dict[str, list[dict]] = defaultdict(list)
for p in sorted(SERIES.glob(f"{tag}*-r[0-9].json")):
    d = json.loads(p.read_text(encoding="utf-8"))
    runs[d["config"]].append(d["summary"])


def frac(v: str) -> float:
    a, _, b = v.partition("/")
    return int(a)


def agg(ss: list[dict], key: str, conv=lambda x: x) -> tuple[float, float, float]:
    xs = [conv(s[key]) for s in ss]
    return statistics.mean(xs), min(xs), max(xs)


METRICS = [
    ("outcome", "outcome", lambda x: x, 1),
    ("source ok", "source", frac, 1),
    ("conf. wrong", "confident_wrong", lambda x: x, -1),
    ("over-abstain", "over_abstain", lambda x: x, -1),
    ("completeness", "completeness", lambda x: x, 1),
    ("clarify ok", "clarify_ok", frac, 1),
    ("lang mismatch", "lang_mismatch", lambda x: x, -1),
    ("p50 s", "p50_s", lambda x: x, -1),
    ("p95 s", "p95_s", lambda x: x, -1),
    ("calls/q", "calls_per_q", lambda x: x, -1),
    ("tok in/q", "tin_per_q", lambda x: x, -1),
    ("tok out/q", "tout_per_q", lambda x: x, -1),
]

print("| config | runs | " + " | ".join(m[0] for m in METRICS) + " |")
print("|---|---|" + "---|" * len(METRICS))
base = runs.get(BASE)
means: dict[str, dict[str, float]] = {}
for cfg, ss in runs.items():
    cells, means[cfg] = [], {}
    for label, key, conv, _ in METRICS:
        try:
            m, lo, hi = agg(ss, key, conv)
        except KeyError:
            cells.append("-")
            continue
        means[cfg][key] = m
        cells.append(
            f"{m:.2f}" + (f" ({lo:g}-{hi:g})" if len(ss) > 1 and lo != hi else "")
        )
    print(f"| {cfg} | {len(ss)} | " + " | ".join(cells) + " |")

if base:
    print("\nGate against base:")
    b = means[BASE]
    for cfg, m in means.items():
        if cfg == BASE:
            continue
        worse, better = [], []
        for label, key, conv, sign in METRICS[:8]:
            if key not in m or key not in b:
                continue
            d = (m[key] - b[key]) * sign
            noise = (
                0.5
                if key in ("outcome", "source", "clarify_ok")
                else 0.02
                if key == "completeness"
                else 0.0
            )
            if key in ("p50_s", "p95_s"):
                if m[key] > b[key] * 1.2:
                    worse.append(f"{label} {b[key]:.2f}->{m[key]:.2f}")
                continue
            if d < -noise:
                worse.append(f"{label} {b[key]:.2f}->{m[key]:.2f}")
            elif d > noise:
                better.append(f"{label} {b[key]:.2f}->{m[key]:.2f}")
        verdict = "PASS" if not worse and better else "FAIL"
        print(
            f"- {cfg}: {verdict}; better: {', '.join(better) or '-'}; worse: {', '.join(worse) or '-'}"
        )
