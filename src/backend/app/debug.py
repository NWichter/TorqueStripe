"""Technical details of one answer: calls, queries, retrieval and the checks that ran. Never holds keys or prompts."""

import threading
import time

from .llm import LLM, LLMResult

PURPOSES = (
    ("Identify the language", "language detection"),
    ("Translate the user's question", "translate question"),
    ("rewrite the last message", "follow-up rewrite"),
    ("SFS product knowledge assistant", "answer"),
)


def _purpose(messages: list[dict]) -> str:
    head = str(messages[0].get("content") if messages else "")[:400]
    for needle, name in PURPOSES:
        if needle.lower() in head.lower():
            return name
    return "helper"


class Tracked:
    """Wraps an LLM and records every call (purpose, model, tokens, time)."""

    def __init__(self, llm: LLM):
        self.inner = llm
        self.calls: list[dict] = []
        self._lock = threading.Lock()

    def __getattr__(self, name: str):
        return getattr(self.inner, name)

    def chat(self, messages: list[dict], model: str | None = None, **kw) -> LLMResult:
        t0 = time.perf_counter()
        entry = {
            "purpose": _purpose(messages),
            "model": model or self.inner.model,
            "ms": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "ok": True,
        }
        try:
            res = self.inner.chat(messages, model=model, **kw)
            entry["input_tokens"], entry["output_tokens"] = res.input_tokens, res.output_tokens
            return res
        except Exception:
            entry["ok"] = False
            raise
        finally:
            entry["ms"] = round((time.perf_counter() - t0) * 1000)
            with self._lock:
                self.calls.append(entry)


def _check(name: str, result: str, detail: str = "") -> dict:
    return {"name": name, "result": result, "detail": detail}


def checks_for(res: dict, hits: list) -> list[dict]:
    """The validation steps of one answer with their outcome, derived from the finished result."""
    status = res.get("status")
    sources = res.get("sources") or []
    rule = str(res.get("rule") or "")
    down = str(res.get("downgraded") or "")
    out: list[dict] = []
    if rule.startswith("clarify"):
        return [_check("Rule", "applied", "question lacks a product, answered with a clarifying question")]
    if rule.startswith("catalogue:"):
        out.append(_check("Product catalogue", "applied", rule.split(":", 1)[1].replace("_", " ")))
    if status != "answer":
        if down:
            out.append(_check("Answer checks", "failed", down))
        elif not rule:
            out.append(_check("Citations", "n/a", "no answer given, nothing to cite"))
        return out
    out.append(_check("Citations valid", "passed", f"{len(sources)} cited passage(s) exist in the index"))
    modes = [s.get("highlight_mode") for s in sources]
    exact = sum(1 for m in modes if m in ("exact", "normalized"))
    out.append(
        _check(
            "Quote verified",
            "passed" if exact == len(modes) else "fallback",
            f"{exact} of {len(modes)} quotes found verbatim"
            + ("" if exact == len(modes) else "; the rest shows the passage start"),
        )
    )
    out.append(_check("Numbers in passages", "passed", "every number of the answer appears in a cited passage"))
    out.append(_check("Product catalogue", "passed", "no product variant outside the catalogue"))
    newer = [s for s in sources if s.get("newer_version")]
    out.append(
        _check(
            "Version rule",
            "newer exists" if newer else "passed",
            "a newer version of a cited document exists" if newer else "newest document version used",
        )
    )
    return out


def collect(
    res: dict,
    *,
    hits: list,
    info: dict,
    calls: list[dict],
    model: str,
) -> dict:
    """The `debug` object of a response. `info` holds queries and language set during the run."""
    ev = res.get("evidence") or {}
    retrieval = [
        {
            "id": c["id"],
            "title": c["title"],
            "locator": c["locator"],
            "score": round(s, 2),
            "doc_type": c.get("doc_type") or c.get("kind"),
        }
        for c, s in hits
    ]
    return {
        "model": model,
        "language": info.get("language"),
        "queries": info.get("queries"),
        "retrieval": retrieval,
        "passages_sent": info.get("sent", 0),
        "checks": checks_for(res, hits),
        "evidence_reasons": ev.get("reasons") or [],
        "timings_ms": res.get("timings_ms"),
        "tokens": res.get("tokens"),
        "apertus_calls": len(calls),
        "calls": calls,
    }


def add_pre(res: dict, calls: list[dict], message: str, standalone: str) -> None:
    """Fold the steps before ask() (follow-up rewrite) into the debug object."""
    d = res.get("debug")
    if not isinstance(d, dict):
        return
    d["calls"] = calls + d.get("calls", [])
    d["apertus_calls"] = len(d["calls"])
    q = d.setdefault("queries", {}) or {}
    q["message"] = message
    q["standalone"] = standalone if standalone != message else None
    d["queries"] = q
