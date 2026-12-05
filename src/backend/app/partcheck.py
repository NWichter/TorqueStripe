"""Does the answer address every part of a multi-part question?

A part counts as answered when some sentence of the answer shares a word with it (compared by its first four
letters, so German compounds match). Words every part has are the shared context and do not count. An answer
sentence that matches no part may stand for any part, since the answer can word things differently from the
question, so a part is reported only when every sentence of the answer is already taken by other parts.
"""

import re

from .qparse import INTERROG
from .sourcerank import SENT
from .textnorm import STOP, fold

QUESTION_WORDS = set(
    """welche welcher welches welchen wieviel wieviele gibt kann muss soll darf there does which what how
    when where should must could would have has been being mein meine nicht auch noch aber oder wenn dann
    bitte please merci grazie sind wird werden
    quel quelle quels quelles combien comment peut doit faut quale quali quanto quanti come puo deve serve""".split()
)
MARKER = re.compile(r"\[P\d+(?:\.\d+)?\]")
PREFIX = 4


def words(text: str) -> set[str]:
    found = re.findall(r"[a-z]+", fold(MARKER.sub(" ", text)))
    return {
        w
        for w in found
        if len(w) >= PREFIX and w not in STOP and w not in QUESTION_WORDS
    }


def asked(parts: list[str], question: str) -> list[str]:
    """The parts that are questions: they carry a question word or stand before a question mark of the original."""
    flat = " ".join(question.split())
    return [
        p
        for p in parts
        if re.search(rf"\b{INTERROG}\b", p, re.I) or f"{p.rstrip('?').strip()}?" in flat
    ]


def unanswered(parts: list[str], answer: str) -> list[str]:
    """The parts that no sentence of the answer touches, or [] (also when the answer has a sentence to spare).
    A part with fewer than two words of its own (after the shared context) is not judged."""
    if len(parts) < 2:
        return []
    own = [words(p) for p in parts]
    context = set.intersection(*own)
    own = [w - context for w in own]
    sentences = [
        fold(MARKER.sub(" ", s)) for s in SENT.split(answer) if len(s.split()) >= 2
    ]
    touched = [[any(w[:PREFIX] in s for w in ws) for ws in own] for s in sentences]
    if any(not any(row) for row in touched):
        return []
    return [
        parts[i]
        for i, ws in enumerate(own)
        if len(ws) >= 2 and not any(row[i] for row in touched)
    ]
