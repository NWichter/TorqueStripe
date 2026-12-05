"""Hooks main.py fills in: English normalisation through the Apertus translator, and chunk lookup."""

from collections.abc import Callable

_hooks: dict[str, Callable | None] = {"normalize": None, "lookup": None}


def configure(
    normalize: Callable[[str], str | None] | None = None,
    lookup: Callable[[str], dict | None] | None = None,
) -> None:
    _hooks["normalize"], _hooks["lookup"] = normalize, lookup


def english(text: str) -> str:
    """English version of a note, case or question; empty when it is English already or no translator is available."""
    fn = _hooks["normalize"]
    if not fn or not (text or "").strip():
        return ""
    try:
        out = fn(text[:600]) or ""
    except Exception:  # noqa: BLE001 - matching still works on the original
        return ""
    return "" if out.strip() == text.strip() else out.strip()


def chunk(chunk_id: str) -> dict | None:
    fn = _hooks["lookup"]
    try:
        return fn(chunk_id) if fn else None
    except Exception:  # noqa: BLE001
        return None
