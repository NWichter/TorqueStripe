"""Finished answers of repeated questions, so a repeat (example questions, demos) needs no Apertus call.

Keyed by the normalized question, detail level, project, model, index object and all APERTUS_* flags,
so a rebuilt index or a changed flag never serves an old answer. Only checked results are stored.
"""

import copy
import json
import os
import threading
import time
from collections import OrderedDict

from . import levers

TTL_S = 3600.0
MAX = 300
STORE = {"answer", "no_answer", "clarify"}
_items: OrderedDict[str, tuple[float, dict]] = OrderedDict()
_lock = threading.Lock()


def key(question: str, detail, project_id, model: str, retriever) -> str | None:
    if not levers.on("ANSWER_CACHE") or project_id:
        return None  # project notes can change between two asks
    flags = sorted((k, v) for k, v in os.environ.items() if k.startswith("APERTUS_"))
    return json.dumps(
        [
            " ".join(question.split()),
            detail or "auto",
            project_id or "",
            model,
            id(retriever),
            flags,
        ],
        ensure_ascii=False,
    )


def get(k: str | None) -> dict | None:
    if k is None:
        return None
    now = time.monotonic()
    with _lock:
        item = _items.get(k)
        if item is None:
            return None
        if now - item[0] > TTL_S:
            del _items[k]
            return None
        _items.move_to_end(k)
        return copy.deepcopy(item[1])


def put(k: str | None, res: dict) -> None:
    if k is None or res.get("status") not in STORE:
        return
    with _lock:
        _items[k] = (time.monotonic(), copy.deepcopy(res))
        _items.move_to_end(k)
        while len(_items) > MAX:
            _items.popitem(last=False)


def clear() -> None:
    with _lock:
        _items.clear()
