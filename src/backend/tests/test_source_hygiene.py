import re
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"


def test_no_control_characters_in_source():
    """A backspace instead of \\b (or a raw newline in a regex) silently breaks patterns; see Learnings."""
    bad = [
        str(p.relative_to(APP))
        for p in APP.rglob("*.py")
        if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", p.read_text(encoding="utf-8"))
    ]
    assert bad == []
