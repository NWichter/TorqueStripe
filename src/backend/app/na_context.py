"""A refusal of a selection or load question that names no substrate ends with the question for it.

The documents give fastener, sleeve and pull-out values per substrate and clamping length. When neither is in the
question and nothing was found, the refusal asks for them instead of stopping (switch NA_ASK_CONTEXT). The status
stays a refusal; no value is added.
"""

import re

from .ingest.docmeta import find_codes
from .products import SUBSTRATE_WORDS

STEEL = r"steel|stahl|acier|acciaio|trapez\w*|deck\w*|blech\w*|t[ôo]le|lamiera|profilblech|sheet metal"
TOPIC = re.compile(
    r"(pull[- ]?out|auszug\w*|ausreiss\w*|arrachement|estrazione|"
    r"per (m2|m²|sqm|square)|pro (m2|m²|quadratmeter)|par (m2|m²|m[eè]tre carr[ée])|al (m2|m²|metro quadro)|"
    r"sleeve length|h[üu]lsenl[äa]nge|t[üu]llenl[äa]nge|longueur (du |de )?manchon|lunghezza (della )?boccola|"
    r"build[- ]?up|aufbau\w*|complexe|pacchetto)",
    re.I,
)
# a choice question counts only without a product code ("which screw is comparable to <code>" is no selection)
CHOICE = re.compile(
    r"(which (fastener|screw|sleeve)s?|welche\w* (schraube|h[üu]lse|t[üu]lle|befestiger)|"
    r"quel(le)?s? (vis|manchon|fixation)|quale (vite|boccola|fissaggio))",
    re.I,
)
ASK = {
    "de": "Welcher Untergrund liegt vor (Stahltrapezblech mit Blechdicke, Beton, Holz oder Porenbeton) und wie hoch ist der gesamte Aufbau (Klemmlänge)? Mit diesen Angaben suche ich gezielt in den Dokumenten.",
    "en": "Which substrate is it (steel deck with its thickness, concrete, timber or aerated concrete) and how high is the whole build-up (clamping length)? With these details I can search the documents specifically.",
    "fr": "Quel est le support (tôle d'acier avec son épaisseur, béton, bois ou béton cellulaire) et quelle est la hauteur totale du complexe (longueur de serrage) ? Avec ces informations, je cherche de façon ciblée dans les documents.",
    "it": "Qual è il supporto (lamiera grecata con il suo spessore, calcestruzzo, legno o calcestruzzo aerato) e quanto è alto l'intero pacchetto (lunghezza di serraggio)? Con questi dati cerco in modo mirato nei documenti.",
}


def names_substrate(question: str) -> bool:
    q = question or ""
    return bool(re.search(STEEL, q, re.I)) or any(
        re.search(rx, q, re.I) for _, rx in SUBSTRATE_WORDS
    )


def ask_line(question: str, lang: str) -> str | None:
    """The question for substrate and build-up, or None when the question names a substrate or is no selection."""
    q = question or ""
    if lang not in ASK or names_substrate(q):
        return None
    if not (TOPIC.search(q) or (CHOICE.search(q) and not find_codes(q))):
        return None
    return ASK[lang]


# OFFER_CHECK: "Does SFS also offer X?" answered "yes" needs an SFS product code in the answer. A table that lists
# membranes or tools SFS fastens is no proof that SFS sells them.
OFFER = re.compile(
    r"\b(offer\w*|sells?|selling|supply|supplies|anbiet\w*|bietet\b.{0,80}\ban\b|verkauf\w*|vertreib\w*|sortiment|"
    r"offr\w*|vend\w*|commerciali\w*|fornisc\w*|assortiment\w*|assortimento)\b",
    re.I,
)
AFFIRM = re.compile(r"^\W*(ja|yes|oui|s[iì]|gea)\b", re.I)


def unbacked_offer(question: str, answer: str, cat) -> bool:
    if cat is None or not OFFER.search(question or "") or not AFFIRM.search(answer or ""):
        return False
    return not cat.mentioned(question or "") and not cat.mentioned(answer or "")


def with_ask_line(status: str, answer: str, reason: str | None, rule: str | None, question: str, lang: str) -> str:
    """A plain refusal (no code rule, no price or stock reason) with the question for substrate and build-up."""
    if status != "no_answer" or reason not in ("not_in_documents", "out_of_scope") or rule:
        return answer
    line = ask_line(question, lang)
    if not line or line in (answer or ""):
        return answer
    return f"{(answer or '').rstrip()}\n\n{line}".strip()
