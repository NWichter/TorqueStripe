"""Verdict lead for yes/no questions (lever YESNO_LEAD).

The verdict is shown before the answer text and never changes it. It is set only from sources that
are already checked: a code rule, a cell confirmed by the yes/no check, or the first clause of an
answer whose evidence level is verified or supported. Anything else leaves it empty.
"""

import re

from . import levers

YES, NO, NOT_DOCUMENTED = "yes", "no", "not_documented"
SURE_LEVELS = ("verified", "supported")

_FILLER = re.compile(
    r"^\W*(?:(?:und|and|also|bitte|please|hallo|hi|hey|salut|bonjour|ciao|et|e|ed)\b[\s,:!.-]*)+",
    re.I,
)

_STARTERS = (
    # DE
    r"ist|sind|war|waren|kann|können|darf|dürfen|muss|müssen|soll|sollen|sollte|sollten|gibt|gab|hat|haben|hast|"
    r"braucht|brauche|brauchen|lässt|lassen|eignet|geht|gehen|reicht|reichen|genügt|passt|passen|funktioniert|"
    r"gilt|wird|werden|würde|existiert|bietet|benötigt|benötige|benötigen|"
    # EN
    r"is|are|was|were|am|can|could|does|do|did|will|would|should|shall|may|might|must|has|have|need|needs|"
    # FR
    r"est-ce|est|sont|peut|peuvent|puis-je|peut-on|faut-il|doit|doivent|dois-je|y|existe-t-il|existe|convient|"
    r"a-t-on|a-t-il|ai-je|a|ont|"
    # IT
    r"è|e'|sono|può|possono|posso|si|devo|deve|devono|serve|servono|occorre|esiste|c'è|ci|ha|hanno|bisogna|"
    r"va|vanno|basta|bastano|"
    # RM
    r"èn|èsi|ha|han|datti|dastga|dastgan|dastgi|dastgel|pon|po|stoss|stos|dovi|dovel|ston|vala|valan|sa|san"
)
_START = re.compile(rf"^\W*(?:{_STARTERS})\b", re.I)

_WH = re.compile(
    r"\b(?:was|wie|wo|woher|wohin|wofür|womit|wozu|wodurch|woraus|worauf|wovon|wonach|worin|wobei|wann|warum|wieso|"
    r"weshalb|welch\w*|wer|wen|wem|wessen|"
    r"what|which|who|whom|whose|when|where|why|how|"
    r"quel|quelle|quels|quelles|quoi|qui|quand|où|comment|pourquoi|combien|lequel|laquelle|lesquels|"
    r"quale|quali|quando|dove|come|perché|perchè|chi|cosa|quanto|quanta|quanti|quante|"
    r"tge|tgi|tgei|tgenin\w*|cura|nua|co|quant\w*|pertge)\b",
    re.I,
)
_ALTERNATIVE = re.compile(r"\b(?:oder|or|ou|o|u)\b", re.I)
_CLAUSE = re.compile(r"^\W*(ja|yes|oui|sì|si|nein|no|non)\b\s*(?:[,.;:!—–-]|$)", re.I)
_CONDITIONAL = re.compile(
    r"\b(?:wenn|falls|sofern|nur|je nach|abhängig|bestimmt\w*|ausser|außer|aber|jedoch|allerdings|"
    r"if|only|depend\w*|certain|specific|unless|but|however|provided|when|except|some|"
    r"si|seulement|uniquement|selon|dépend\w*|certain\w*|sauf|mais|cependant|lorsque|quand|"
    r"se|solo|soltanto|dipende|certe|certi|alcun\w*|tranne|ma|tuttavia|quando|"
    r"sche|mo|dependenta|enzaco)\b",
    re.I,
)
_SENTENCE_END = re.compile(r"(?<=[.!?])\s|\n")
_YES_WORDS = {"ja", "yes", "oui", "sì", "si"}


def is_yes_no(question: str) -> bool:
    """One short sentence that starts with an auxiliary or modal verb and holds no question word."""
    q = _FILLER.sub("", question.strip())
    if not q or q.count("?") > 1 or not _START.search(q):
        return False
    return not _WH.search(q) and not _ALTERNATIVE.search(q)


def first_clause(answer: str) -> str | None:
    m = _CLAUSE.search(re.sub(r"^\W*\[P\d+\]\W*", "", answer.strip()))
    if not m:
        return None
    return YES if m.group(1).lower() in _YES_WORDS else NO


def _conditional(answer: str) -> bool:
    """The first sentence after the yes/no word names a condition: a bare verdict would say too much."""
    sentence = _SENTENCE_END.split(answer.strip(), maxsplit=1)[0]
    return bool(_CONDITIONAL.search(_CLAUSE.sub("", sentence, count=1)))


def decide(
    question: str,
    out: dict,
    hint: tuple[str, str] | None = None,
    cell: str | None = None,
    not_documented: bool = False,
) -> tuple[str, str] | None:
    """(verdict, basis) for a finished result, or None. Basis: catalogue, variant, cell or text.

    A refusal becomes "not documented" only when asked for: the stored runs hold refusals of
    questions the documents do answer, and the lead would state them more firmly than the text."""
    if out.get("status") not in ("answer", "no_answer") or not is_yes_no(question):
        return None
    if hint:
        return hint
    if out["status"] == "answer" and levers.on("YESNO_MODEL"):
        level = (out.get("evidence") or {}).get("level")
        said = first_clause(out.get("answer", ""))
        if level not in SURE_LEVELS or said is None:
            return None
        if cell == said:
            return said, "cell"
        return None if _conditional(out.get("answer", "")) else (said, "text")
    if (
        not_documented
        and out.get("reason") == "not_in_documents"
        and not out.get("rule")
        and not out.get("downgraded")
    ):
        return NOT_DOCUMENTED, "text"
    return None


def stamp(
    out: dict,
    question: str,
    hint: tuple[str, str] | None = None,
    cell: str | None = None,
    not_documented: bool = False,
) -> None:
    found = decide(question, out, hint, cell, not_documented)
    out["verdict"], out["verdict_basis"] = found if found else (None, None)
