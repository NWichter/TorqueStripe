"""Values an answer adds that the question did not ask for (article number, packaging unit).

They are extras, so they carry no weight for the asked value, but a wrong one is still a wrong statement. Each is
held to the same checks as the main value (it stands in a cited passage, and in the table row of its code); a clause
that fails is cut out of the answer instead of sinking the whole answer.
"""

import re

from . import clamping, sourcerank
from .textnorm import numbers

ASKS_ARTICLE = re.compile(
    r"art\.?[- ]?(?:nr|no|n°)|articl\w*|artikel\w*|articol\w*|material\s?(?:no|nr|nummer|number|numero)\w*|"
    r"mat\.?[- ]?nr|num[ée]ro\w*|numer[io]\w*|codic[ei]|\bcodes?\b|r[ée]f[ée]rence\w*|referenz\w*|bestell\w*|"
    r"order\w*|part\s+numbers?|\bsku\b",
    re.I,
)
ASKS_PU = re.compile(
    r"\bvpe\b|verpackung\w*|packag\w*|pack\s?size|\bpu\b|conditionnement|confezione|unit[àa]\s+di\s+vendita|"
    r"per\s+(?:box|pack|carton)|pro\s+(?:karton|packung)|st[üu]ck\s+pro|pieces\s+per|"
    r"how\s+many\s+(?:pieces|screws)|wie\s+viele\s+(?:st[üu]ck|schrauben)",
    re.I,
)
LABEL_ARTICLE = (
    r"(?:Art\.?-?\s?Nr\.?|article\s+(?:no|number)\.?|material\s?(?:no|nr|number|nummer)\.?|Mat\.-?Nr\.?|"
    r"num[ée]ro\s+d'article|numero\s+articolo)"
)
LABEL_PU = (
    r"(?:VPE|PU|packaging\s+unit|Verpackungseinheit|unit[ée]\s+de\s+conditionnement|conditionnement|"
    r"unit[àa]\s+di\s+vendita|confezione)"
)
PU_CORE = rf"{LABEL_PU}[ ]*[:=]?[ ]*(?:of\s+|von\s+)?(\d[\d.']*)(?:[ ]*(?:pcs\.?|pieces|St[üu]ck|Stk\.?|St\.|pi[èe]ces|pezzi))?"
ARTICLE_CORE = rf"(?:{LABEL_ARTICLE}[ ]*[:.]?[ ]*)?(?<![\d.,])(\d{{7}})(?![\d]|[.,]\d)"


def _phrase(core: str) -> re.Pattern:
    """A parenthesis around the value, or the value with its leading comma / semicolon."""
    return re.compile(rf"[ ]*\([ ]*{core}[ ]*\)|[ ]*[,;]?[ ]*{core}", re.I)


PU_PHRASE, ARTICLE_PHRASE = _phrase(PU_CORE), _phrase(ARTICLE_CORE)


def _tidy(text: str) -> str:
    text = re.sub(r"\(\s*\)", "", text)
    text = re.sub(r"\s+([,.;:])", r"\1", text)
    return re.sub(r"[ ]{2,}", " ", text).strip()


def _supported(value: str, evidence: str) -> bool:
    plain = re.sub(r"(?<=\d)['.  ](?=\d{3}\b)", "", evidence)
    return bool(numbers(value) & numbers(plain)) or value in plain


def _bad_article(sentence: str, value: str, question: str, retriever, cat) -> bool:
    found = clamping.check_rows(sentence, question, retriever, cat)
    return any(value in f["claim"] for f in found)


def _bad_pu(sentence: str, value: str, retriever) -> bool:
    plain = re.sub(r"[.' ]", "", value)
    idx = sourcerank.index(retriever)
    for cl in sourcerank.claims(sentence):
        if cl["field"] == "pu" and re.sub(r"[.']", "", cl["raw"]) == plain:
            known = {e["value"] for e in idx.get(cl["code"], {}).get("pu", [])}
            if known and plain not in known:
                return True
    return False


def _sentence_spans(answer: str) -> list[tuple[int, int]]:
    spans, pos = [], 0
    for m in sourcerank.SENT.finditer(answer):
        spans.append((pos, m.start()))
        pos = m.end()
    return spans + [(pos, len(answer))]


def drop(
    answer: str, question: str, evidence: str, retriever, cat=None
) -> tuple[str, list[str]]:
    """(answer without the failing clauses, the clauses removed). Only values the question did not ask for."""
    asked = {
        "article": bool(ASKS_ARTICLE.search(question)),
        "pu": bool(ASKS_PU.search(question)),
    }
    dropped: list[str] = []
    for start, end in _sentence_spans(answer)[::-1]:
        sentence = answer[start:end]
        s = sentence
        for rx, field in ((ARTICLE_PHRASE, "article"), (PU_PHRASE, "pu")):
            if asked[field]:
                continue
            for m in list(rx.finditer(s))[::-1]:
                value = next(g for g in m.groups() if g)
                if value in question:
                    continue
                bad = not _supported(value, evidence) or (
                    _bad_article(sentence, value, question, retriever, cat)
                    if field == "article"
                    else _bad_pu(sentence, value, retriever)
                )
                if bad:
                    dropped.append(m.group(0).strip(" (),;"))
                    s = s[: m.start()] + s[m.end() :]
        if s != sentence:
            answer = answer[:start] + _tidy(s) + answer[end:]
    return answer, dropped[::-1]
