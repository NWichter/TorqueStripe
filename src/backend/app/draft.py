"""Early, unchecked view of the answer while Apertus is still writing it.

The model writes one JSON object; once its "status" is "answer", the growing "answer" string is sent
to the client as a draft. The checks still run on the finished reply, and only the result is final.
"""

import re
import time
from collections.abc import Callable

from . import levers

_STATUS = re.compile(r'"status"\s*:\s*"(\w+)"')
_ANSWER = re.compile(r'"answer"\s*:\s*"')
_MARKER = re.compile(r"\s*\[P\d+(?:\.\d+)?(?:\s*,\s*P?\d+(?:\.\d+)?)*\]")
_ESC = {"n": "\n", "t": " ", "r": "", '"': '"', "\\": "\\", "/": "/", "b": "", "f": ""}
MIN_GAP_S = 0.12


def partial_answer(raw: str) -> str | None:
    """The answer text written so far, or None while the status is unknown or not 'answer'."""
    st = _STATUS.search(raw)
    if not st or st.group(1) != "answer":
        return None
    m = _ANSWER.search(raw, st.end())
    if not m:
        return None
    out: list[str] = []
    i, n = m.end(), len(raw)
    while i < n:
        c = raw[i]
        if c == '"':
            break
        if c == "\\":
            if i + 1 >= n:
                break
            e = raw[i + 1]
            if e == "u":
                if i + 6 > n:
                    break
                try:
                    out.append(chr(int(raw[i + 2 : i + 6], 16)))
                except ValueError:
                    pass
                i += 6
                continue
            out.append(_ESC.get(e, e))
            i += 2
            continue
        out.append(c)
        i += 1
    text = _MARKER.sub("", "".join(out))
    text = re.sub(r"\s*\[P?\d*(?:\.\d*)?$", "", text)
    return text.strip() or None


def hook(on_stage: Callable[[str, dict], None] | None) -> dict:
    """kwargs for LLM.chat: streams draft events through `on_stage`, nothing without a listener."""
    if on_stage is None or not levers.on("STREAM_DRAFT"):
        return {}
    state = {"at": 0.0, "sent": ""}

    def on_delta(raw: str) -> None:
        now = time.monotonic()
        if now - state["at"] < MIN_GAP_S:
            return
        text = partial_answer(raw)
        if not text or text == state["sent"]:
            return
        state["at"], state["sent"] = now, text
        on_stage("draft", {"text": text})

    return {"on_delta": on_delta}
