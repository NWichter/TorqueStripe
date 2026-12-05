"""Claims of an answer that its sources do not carry: "the documents do not say" and total statements next to
an exception of the cited passage. Pure code, word lists in DE/EN/FR/IT."""

import re

from .ingest.docmeta import normalize_code

SENTENCES = re.compile(r"(?<=[.;!?])\s+(?=[A-ZÄÖÜÉÈÀ\-•*0-9(\[])|\n+")
MARKER = re.compile(r"\[P\d+(?:\.\d+)?\]")

# ---- "the documents do not say" ------------------------------------------------------------------

ABSENCE = re.compile(
    r"(nicht|kein\w*)\s+(in\s+den\s+(\w+\s+){0,2}(dokumenten|unterlagen|passagen)\s+)?"
    r"(dokumentiert|angegeben|genannt|erw[äa]hnt|aufgef[üu]hrt|spezifiziert|beschrieben|belegt|zu\s+finden|enthalten)|"
    r"(dokumente|unterlagen|datenbl[äa]tter|passagen)\s+(nennen|enthalten|erw[äa]hnen|geben|machen)\s+\w*\s*(nicht|kein)|"
    r"keine\s+(angabe|angaben|information\w*|hinweis\w*)\s+(zu|in|dazu|vorhanden)|"
    r"\bnot\s+(specified|mentioned|documented|stated|listed|provided|given|described|covered|found)\b|"
    r"\b(do|does|did)\s+not\s+(specify|mention|state|list|provide|give|say|contain|describe|document|cover)\b|"
    r"\bno\s+\w+(\s+\w+){0,4}\s+(is|are|was|were)\s+(specified|mentioned|documented|stated|listed|given|described)\b|"
    r"\bno\s+(information|data|details?|mention|indication)\b|"
    r"\b(ne|n')\s*\w*\s*(pr[ée]cise\w*|mentionne\w*|donne\w*|indique\w*|sp[ée]cifie\w*|contien\w*|document\w*)\s+pas\b|"
    r"\bpas\s+(de\s+\w+\s+)?(document[ée]e?s?|mentionn[ée]e?s?|indiqu[ée]e?s?|pr[ée]cis[ée]e?s?|sp[ée]cifi[ée]e?s?)\b|"
    r"\baucune?\s+\w+(\s+\w+){0,3}\s+(document[ée]e?|mentionn[ée]e?|indiqu[ée]e?|pr[ée]cis[ée]e?)\b|"
    r"\bnon\s+(è|sono|viene|vengono)\s+(document|indicat|menzionat|specificat|riportat|descritt)\w*|"
    r"\bnon\s+(specifica|specificano|menziona|menzionano|indica|indicano|riporta|riportano|contiene|contengono)\b|"
    r"\bnessun\w*\s+\w+(\s+\w+){0,3}\s+(documentat|indicat|menzionat|specificat)\w*",
    re.I,
)


def absence_claim(answer: str) -> bool:
    """A sentence of the answer says that the documents do not state something."""
    return any(ABSENCE.search(s) for s in SENTENCES.split(answer))


# ---- total claim next to an exception ------------------------------------------------------------

TOTAL = re.compile(
    r"\b(entire(ly)?|whole|completely|fully|always|every|without exception|in all cases|for all|in all|on all|"
    r"all (of|the|variants|types|sizes|lengths|substrates|parts|components)|"
    r"ganz\w*|gesamt\w*|vollst[äa]ndig\w*|komplett\w*|immer|stets|ausnahmslos|uneingeschr[äa]nkt|f[üu]r alle|in allen|auf allen|"
    r"alle (varianten|typen|gr[öo]ßen|l[äa]ngen|untergr[üu]nde|teile|komponenten)|"
    r"enti[eè]rement|tout(e|es|s)?\b|toujours|sans exception|pour tous|pour toutes|"
    r"intero|interamente|completamente|sempre|senza eccezioni|per tutti|per tutte|tutt[oiae]\b)\b",
    re.I,
)
NEGATED = re.compile(
    r"\b(not|never|no|nicht|nie|kein\w*|ne|pas|jamais|non|mai)\b", re.I
)
EXCEPTION = re.compile(
    r"\b(except(ion|ed)?|excluding|excluded|apart from|other than|unless|restricted to|limited to|"
    r"not (for|suitable|valid|applicable|permitted|allowed|approved|intended)|only (for|with|in|on|when|if|up to)|"
    r"ausgenommen|au(ß|ss)er|ausnahme\w*|beschr[äa]nkt auf|"
    r"nur (f[üu]r|bei|mit|in|auf|wenn|bis)|nicht (f[üu]r|geeignet|zul[äa]ssig|g[üu]ltig|anwendbar|erlaubt)|"
    r"sauf|except[ée]|[àa] l.exception|uniquement|seulement|ne convient pas|pas pour|r[ée]serv[ée]|"
    r"eccetto|tranne|salvo|escluso|esclus[ia]|solo (per|con|in)|soltanto|non (per|adatto|valido|ammesso))\b",
    re.I,
)
FOOTNOTE = re.compile(
    r"^\s*(\*+|†|‡|[¹²³⁴]|\(\d\)|note\s*:|hinweis\s*:|remarque\s*:|nota\s*:)\s*\S", re.I
)
CODE = re.compile(
    r"(?<![A-Za-z0-9])[A-Z][A-Za-z0-9]*(?:[-/][A-Za-z0-9,.]+)*(?:\s?[×xX]\s?\d+(?:[,.]\d+)?[a-z]?)?"
)


def codes(text: str) -> set[str]:
    return {
        normalize_code(m.group(0).rstrip(".,"))
        for m in CODE.finditer(text)
        if any(ch.isdigit() for ch in m.group(0))
    }


def exceptions_of(chunk: dict, asked: set[str]) -> list[str]:
    """Exception sentences or footnote lines of the chunk that are about one of the asked product codes: they
    name one of them, or name none and stand in the document of one of them."""
    in_title = bool(asked & codes(f"{chunk.get('title', '')} {chunk.get('file', '')}"))
    out = []
    for line in chunk["text"].splitlines():
        for s in SENTENCES.split(line):
            if not (EXCEPTION.search(s) or FOOTNOTE.search(s)) or len(s) < 12:
                continue
            named = codes(s)
            if named & asked or (not named and in_title):
                out.append(s.strip())
    return out


def total_claims(answer: str) -> list[str]:
    return [
        s
        for s in SENTENCES.split(MARKER.sub("", answer))
        if TOTAL.search(s) and not NEGATED.search(s)
    ]


def caveat(question: str, answer: str, chunks: list[dict]) -> str | None:
    """The exception sentence of a cited passage, when the answer states a total claim and does not repeat it."""
    claims = total_claims(answer)
    if not claims:
        return None
    asked = codes(question) | codes(answer)
    low = answer.lower()
    for c in chunks:
        for s in exceptions_of(c, asked):
            if s.lower()[:40] not in low:
                return s[:200]
    return None
