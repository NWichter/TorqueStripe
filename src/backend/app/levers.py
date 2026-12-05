"""Switches and the shared call path of the answer pipeline.

Each switch is read as env `APERTUS_<NAME>` (1/true/yes/on or 0); without it `_DEFAULTS` applies,
and that is what a deployment runs. A name missing from `_DEFAULTS` is off.
"""

import hashlib
import json
import os
import threading

from .llm import LLM

_DEFAULTS: dict[str, bool] = {
    "CACHE": True,  # identical helper calls within the process reuse the first reply
    "CLARIFY_CANDS": True,  # example product codes appended to a clarifying question
    "CONF_LINE": True,
    "GUARDS": True,
    "LANGFIX": True,
    "RETRY": True,
    "FACTS_REASK": True,
    "IMAGE_SLOTS": True,
    "FORMAT_HINTS": True,
    "SRT_FIRST": True,
    "SUBSTRATE_ANSWER": True,
    "CLARIFY2": True,  # per-variant fact without a length: ask for the length
    "UNIT_BIND": True,
    "CLAMP_FACTS": True,
    "QHINT": True,  # English reading of the question, Romansh only
    "FIX4": True,  # injection note, drill-bit/tool lengths are not fastener lengths
    "CLARIFY4": True,  # length or sleeve asked without a build-up: ask for it
    "NA_CHECK": True,  # an answer that contradicts an N/A cell of the cited table is withheld
    "CLARIFY5": True,  # a component to choose without product, build-up measure or system: ask
    "SAFETY_FASTENERS": True,  # never an affirmative answer to fewer fasteners or another pattern
    "SMALLTALK": True,  # greetings never become product questions
    "SYSTEMS": True,
    "QUOTE_FIX": True,
    "ANSWER_CACHE": True,  # a repeated question returns the stored checked result
    "STREAM_DRAFT": False,  # opt-in: unchecked draft text reaches the UI before the checks
    "JSON_REPAIR": True,  # a reply with a bare " inside the answer text is read whole; a cut-off one is retried
    "NA_REASON": True,  # a refusal gives a fixed reason and the places searched instead of free model text
    "ROW_CHECK": True,  # material number, CL range and sleeve triple must come from the table row of the code named
    "PAIR_CHECK": True,  # a combination of two parts needs a document that names both near each other
    "QUOTE_RELINK": True,  # a quote under the wrong passage number is linked to the passage that holds it
    "DEVICE_CLARIFY": True,  # a question about an unnamed device is asked back when several devices are documented
    "MEMORY_XLANG": True,  # team notes and cases are matched with the question translation of the pipeline and word stems
    "MEMORY_MATCH": True,  # a note or case is shown only when it shares the asked product code or enough content words
    "YESNO_LEAD": True,  # verdict lead from code rules (variant missing, substrate list)
    "YESNO_MODEL": False,  # also from the model's first clause or a checked cell
    "YESNO_NOT_DOC": False,  # with YESNO_LEAD: a plain refusal of a yes/no question is labelled "not documented"
    "MEMORY_CONSISTENT": True,  # a shown team card is reflected in the answer text, never "not in the documents" alone
    "MATERIAL_ONE": False,  # the material of one named product is a catalogue fact (no gain in the gate)
    "ABSENT_PART": True,  # "the documents do not say" counts as an unanswered part, so at most limited
    "ROW_CHECK2": True,  # ROW_CHECK also for column roles (sleeve vs fastener length) and the packaging unit of the row
    "PAIR_TOOLS": True,  # PAIR_CHECK for bits and tools: the tool row of the documents must name the system
    "SYSTEMS_LIST": True,  # system overview lines also for "which X exist for system Y"
    "CAVEATS": True,  # a total claim next to an exception sentence of the cited passage is at most limited
    "ENGINEER_PRECISE": True,  # a documented setting depth or "structural concrete" is no calculation for the engineer line
    "CLARIFY_KNOWN": True,  # a clarifying question never asks again for a substrate the question names
    "NA_ASK_CONTEXT": True,  # a refused selection or load question without substrate asks for substrate and build-up
    "OFFER_CHECK": True,  # "does SFS offer X?" answered yes needs an SFS product code, else refused
    "HIGH_NEEDS_PLAIN": True,  # confidence High only for an answer without a conditional clause
    "SOURCE_RANK": True,  # product data fields: the product sheet outranks other documents; differing values conflict
    "UNASKED_VALUES": False,  # an article number or packaging unit nobody asked for must pass the row checks or goes
    "PART_CHECK": False,  # a part of the question without an answer sentence is named as not found
}
CACHE_MAX = 2000


def on(name: str) -> bool:
    v = os.getenv(f"APERTUS_{name}")
    if v is None:
        return _DEFAULTS.get(name, False)
    return v.strip().lower() in ("1", "true", "yes", "on")


class Meter:
    """Tokens and calls of the helper steps of one question."""

    def __init__(self) -> None:
        self.tin = self.tout = self.calls = 0
        self._lock = threading.Lock()

    def add(self, res) -> None:
        with self._lock:
            self.tin += getattr(res, "input_tokens", 0)
            self.tout += getattr(res, "output_tokens", 0)
            self.calls += 1


_cache: dict[str, object] = {}
_cache_lock = threading.Lock()


def call(llm: LLM, meter: Meter, messages: list[dict], *, model=None, **kw):
    """One chat call; cached when APERTUS_CACHE is on."""
    key = None
    if on("CACHE"):
        key = hashlib.sha1(
            json.dumps([model or llm.model, messages, kw], sort_keys=True).encode()
        ).hexdigest()
        with _cache_lock:
            if key in _cache:
                return _cache[key]
    res = llm.chat(messages, model=model, **kw)
    meter.add(res)
    if key:
        with _cache_lock:
            if len(_cache) >= CACHE_MAX:
                _cache.pop(next(iter(_cache)))
            _cache[key] = res
    return res


def clear_cache() -> None:
    with _cache_lock:
        _cache.clear()
