"""Question analysis: price terms, multi-part split, under-specified questions."""

import re

from . import levers
from .ingest.docmeta import find_codes
from .products import SUBSTRATE_WORDS
from .textnorm import tokenize

# Only terms that are never in technical documents. "available" is NOT one of them.
HARD_PRICE = re.compile(
    r"\b(preis\w*|price\w*|prix|prezz\w*|kostet|kosten|cost|costs|ean|gtin|lieferzeit\w*|"
    r"lieferbar\w*|lagerbestand|in stock|on stock|delivery times?|d[ée]lais? de livraison|"
    r"tempi di consegna|en stock|a magazzino|rabatt\w*|discount\w*)\b",
    re.I,
)

INTERROG = (
    r"(?:was|wie|welche\w*|wo|wann|warum|wieviel\w*|which|what|how|where|when|why|does|do|is|are|can|"
    r"quel\w*|comment|combien|o[uù]|quand|pourquoi|quale|quali|come|quanto\w*|cosa|dove|quando|perch[ée])"
)
SPLIT_AT_CONJ = re.compile(
    rf"\s+(?:und|and|et|e|sowie|as well as|plus|ainsi que|nonch[ée])\s+(?={INTERROG}\b)",
    re.I,
)

PRICE_NOTE = {
    "de": "Preise, EAN und Verfügbarkeit stehen nicht in den technischen Unterlagen (Webshop, SAP oder SFS-Vertrieb fragen).",
    "en": "Prices, EAN codes and availability are not in the technical documents (ask the web shop, SAP or SFS sales).",
    "fr": "Les prix, codes EAN et disponibilités ne figurent pas dans les documents techniques (boutique en ligne, SAP ou service commercial SFS).",
    "it": "Prezzi, codici EAN e disponibilità non sono nei documenti tecnici (webshop, SAP o ufficio vendite SFS).",
}
NOT_IN_DOCS = {
    "de": "Nicht in den Dokumenten:",
    "en": "Not in the documents:",
    "fr": "Pas dans les documents :",
    "it": "Non nei documenti:",
}


def split_parts(question: str) -> list[str]:
    """Split a question into its parts, or [question]. Rule-based, no model call."""
    q = " ".join(question.split())
    segs = [s.strip() for s in re.split(r"\?+", q) if s.strip()]
    if len(segs) >= 2 and all(len(s.split()) >= 2 for s in segs):
        return [s + "?" for s in segs]
    m = SPLIT_AT_CONJ.search(q.rstrip("?"))
    if m:
        first, second = q[: m.start()].strip(" ,;"), q[m.end() :].strip(" ?")
        if len(first.split()) >= 3 and len(second.split()) >= 3:
            return [first + "?", second + "?"]
    return [q]


def context_terms(question: str) -> str:
    """Product codes of the whole question, appended to each part so parts without a subject still retrieve."""
    return " ".join(find_codes(question))


def price_split(question: str) -> tuple[list[str], list[str]]:
    """(technical parts, price parts)."""
    parts = split_parts(question)
    price = [p for p in parts if HARD_PRICE.search(p)]
    tech = [p for p in parts if not HARD_PRICE.search(p)]
    if price and not tech and len(parts) == 1:
        return [], price
    return tech, price


# ---- clarify ---------------------------------------------------------------------------------

NOUNS = {
    "fastener": r"(schraube\w*|befestiger\w*|fastener\w*|screw\w*|vis\b|fixation\w*|vite|viti|fissagg\w*)",
    "sleeve": r"(t[üu]lle\w*|h[üu]lse\w*|sleeve\w*|manchon\w*|boccol\w*)",
    "plate": r"(teller\w*|platte\w*|plate\w*|plaquette\w*|piastr\w*|stress plate\w*)",
}
FOLDER = {
    "fastener": "02 Fasteners",
    "sleeve": "03 Sleeves",
    "plate": "04 Stress Plates",
}
LABEL = {
    "fastener": {
        "de": "Befestiger",
        "en": "fastener",
        "fr": "fixation",
        "it": "fissaggio",
    },
    "sleeve": {"de": "Tülle/Hülse", "en": "sleeve", "fr": "manchon", "it": "boccola"},
    "plate": {
        "de": "Lastverteilteller",
        "en": "stress plate",
        "fr": "plaquette de répartition",
        "it": "piastra",
    },
}
COMPAT = re.compile(
    r"\b(passt\w*|pass\w+|fit|fits|fitting|compatible|kompatibel\w*|combin\w*|kombin\w*|geeignet|suitable|"
    r"convient|adatt\w*|compatibil\w*|va bene)\b",
    re.I,
)
LISTING = re.compile(
    r"\b(welche|which|quel\w*|quali?)\b.*\b(gibt|there|exist\w*|available|have|propos\w*|offre\w*|disponibil\w*|sono|ci)\b",
    re.I,
)
PROPERTY = re.compile(
    r"\b(lang|long|l[äa]nge|length|longueur|lunghezza|dick\w*|thick\w*|[ée]pais\w*|spess\w*|"
    r"durchmesser|diameter|diam[èe]tre|diametro|gewicht|weight|poids|peso|drehzahl|speed|rpm|"
    r"material\w*|mat[ée]riau\w*|breit\w*|wide|width|hoch|high|height)\b",
    re.I,
)

COMPOUND_PROP = re.compile(r"\w*(l[äa]nge|dicke|durchmesser|gewicht)\b", re.I)
WHICH = re.compile(r"\b(welche[nrms]?|which|quel\w*|quale?)\b", re.I)
NEED = re.compile(
    r"\b(brauche|brauchen|ben[öo]tige\w*|need|nehme|w[äa]hle\w*|choose|should i use|dois[- ]je|faut[- ]il|servono?|devo)\b",
    re.I,
)

CLARIFY = {
    "listing": {
        "de": "Welche {what} meinen Sie? Zur Auswahl stehen z. B. {cands}. Bitte nennen Sie den Produktcode oder die Anwendung (Untergrund, Material), damit ich die passende Angabe finde.",
        "en": "Which {what} do you mean? Examples are {cands}. Please give the product code or the application (substrate, material) so I can find the right information.",
        "fr": "Quel(le)(s) {what} souhaitez-vous ? Par exemple {cands}. Merci d'indiquer le code produit ou l'application (support, matériau).",
        "it": "Quale/i {what} intende? Ad esempio {cands}. Indichi il codice prodotto o l'applicazione (supporto, materiale).",
    },
    "compat": {
        "de": "Um das zu prüfen, brauche ich die Produktcodes für: {what}. Bitte nennen Sie sie, z. B. {cands}.",
        "en": "To check this I need the product codes for: {what}. Please name them, for example {cands}.",
        "fr": "Pour vérifier cela, j'ai besoin des codes produit pour : {what}. Merci de les indiquer, par exemple {cands}.",
        "it": "Per verificarlo ho bisogno dei codici prodotto per: {what}. Li indichi, ad esempio {cands}.",
    },
    "property": {
        "de": "Worauf bezieht sich Ihre Frage? Bitte nennen Sie das Produkt (Produktcode){ex}, damit ich die Angabe aus dem Datenblatt finde.",
        "en": "What does your question refer to? Please name the product (product code){ex} so I can look it up in the data sheet.",
        "fr": "À quoi se rapporte votre question ? Merci d'indiquer le produit (code produit){ex} afin que je trouve l'information.",
        "it": "A cosa si riferisce la domanda? Indichi il prodotto (codice prodotto){ex} così posso trovare l'informazione.",
    },
}


def _named(question: str, catalogue) -> bool:
    if find_codes(question) or re.search(r"\b\d{5,}\b", question):
        return True
    if catalogue is not None and catalogue.mentioned(question):
        return True
    return any(
        any(ch.isdigit() for ch in t) and len(t) >= 3 for t in tokenize(question)
    )


def underspecified(question: str, catalogue, lang: str) -> str | None:
    """Clarifying question when a needed product/size/material is missing and several candidates match."""
    if _named(question, catalogue):
        return None
    q = " ".join(question.split())
    kinds = [k for k, rx in NOUNS.items() if re.search(rx, q, re.I)]
    words = [t for t in tokenize(q) if len(t) > 2]

    def cands(ks: list[str]) -> str:
        if catalogue is None:
            return ""
        names = []
        for k in ks:
            names += [
                f["name"]
                for f in catalogue.families.values()
                if f["folder"] == FOLDER[k]
            ][:6]
        return ", ".join(names)

    L = lang if lang in CLARIFY["listing"] else "en"
    if COMPAT.search(q) and WHICH.search(q):
        return None  # "which sleeve fits X": the part asked for is the unknown, not a missing product code
    if COMPAT.search(q) and kinds:
        what = " / ".join(LABEL[k][L] for k in kinds)
        each = " / ".join(LABEL[k][L] for k in kinds)
        return CLARIFY["compat"][L].format(
            what=what, each=each, cands=cands(kinds) or "-"
        )
    if COMPAT.search(q) and len(words) <= 4:
        return CLARIFY["property"][L].format(ex="")
    if LISTING.search(q) and kinds and len(words) <= 3:
        what = " / ".join(LABEL[k][L] for k in kinds)
        return CLARIFY["listing"][L].format(what=what, cands=cands(kinds) or "-")
    if (
        kinds
        and len(words) <= 6
        and (COMPOUND_PROP.search(q) or (WHICH.search(q) and NEED.search(q)))
    ):
        what = " / ".join(LABEL[k][L] for k in kinds)
        return CLARIFY["listing"][L].format(what=what, cands=cands(kinds) or "-")
    if PROPERTY.search(q) and len(words) <= 3:
        ex = ""
        return CLARIFY["property"][L].format(ex=ex)
    return None


EXTRA_NOUNS = {
    "drill": (
        r"(bohrer\w*|drill\w*|foret\w*|punta|punte)",
        {"de": "Bohrer", "en": "drill bit", "fr": "foret", "it": "punta"},
    ),
    "anchor": (
        r"(d[üu]bel\w*|anchor\w*|cheville\w*|tassell\w*)",
        {"de": "Dübel", "en": "anchor", "fr": "cheville", "it": "tassello"},
    ),
}
CHOICE_NEED = re.compile(
    r"\b(brauch\w*|br[äa]uchte\w*|ben[öo]tig\w*|nehme\w*|nimm\w*|soll(?:te)? ich|muss ich|need\w*|should i|do i (?:use|take|choose)|"
    r"dois[- ]je|faut[- ]il|me faut|servono?|serve|devo)\b",
    re.I,
)
CHOICE_MAX_WORDS = 8  # longer questions name a context that the documents may cover
MEASURE = re.compile(r"\d+(?:[.,]\d+)?\s*(?:mm|cm|m)\b", re.I)
CLARIFY["choice"] = {
    "de": "Welche(r) {what} passt, hängt vom Untergrund, dem Aufbau (Dämmstärke bzw. Klemmlänge) und dem System ab. {cands}Bitte nennen Sie diese Angaben oder den Produktcode, dann suche ich die passende Angabe in den Dokumenten.",
    "en": "Which {what} fits depends on the substrate, the build-up (insulation thickness or clamping length) and the system. {cands}Please give these details or the product code so I can find the right information in the documents.",
    "fr": "Le choix du/de la {what} dépend du système, du support et du complexe (épaisseur d'isolant ou longueur de serrage). {cands}Merci d'indiquer ces informations ou le code produit afin que je trouve l'information dans les documents.",
    "it": "La scelta di {what} dipende dal sistema, dal supporto e dal pacchetto (spessore dell'isolante o lunghezza di serraggio). {cands}Indichi questi dati o il codice prodotto così posso trovare l'informazione nei documenti.",
}
CHOICE_CANDS = {
    "de": "Zur Auswahl stehen z. B. {c}. ",
    "en": "Examples are {c}. ",
    "fr": "Par exemple {c}. ",
    "it": "Ad esempio {c}. ",
}


def choice_without_product(question: str, catalogue, lang: str) -> str | None:
    """'Which fastener / sleeve / drill bit do I need for concrete?': a component to choose, but neither a
    product, a build-up measure nor a system is named. Ask for them and list the catalogue candidates."""
    q = " ".join(question.split())
    which = WHICH.search(q)
    if (
        len(q.split()) > CHOICE_MAX_WORDS
        or not which
        or which.start() > 12
        or not (CHOICE_NEED.search(q) or COMPAT.search(q))
        or _named(q, catalogue)
        or MEASURE.search(q)
    ):
        return None
    kinds = [k for k, rx in NOUNS.items() if re.search(rx, q, re.I)]
    extra = [k for k, (rx, _) in EXTRA_NOUNS.items() if re.search(rx, q, re.I)]
    if not kinds and not extra:
        return None
    L = lang if lang in CLARIFY["choice"] else "en"
    what = " / ".join(
        [LABEL[k][L] for k in kinds] + [EXTRA_NOUNS[k][1][L] for k in extra]
    )
    names: list[str] = []
    if catalogue is not None:
        for k in kinds:
            names += [
                f["name"]
                for f in catalogue.families.values()
                if f["folder"] == FOLDER[k]
            ][:6]
    cands = CHOICE_CANDS[L].format(c=", ".join(names)) if names else ""
    if levers.on("CLARIFY_KNOWN"):
        sub = next(
            (name for name, rx in SUBSTRATE_WORDS if re.search(rx, q, re.I)), None
        )
        if sub:
            return CHOICE_WITH_SUBSTRATE[L].format(
                what=what, cands=cands, sub=SUBSTRATE_LABEL[sub][L]
            )
    return CLARIFY["choice"][L].format(what=what, cands=cands)


# CLARIFY_KNOWN: a substrate named in the question is not asked for again.
SUBSTRATE_LABEL = {
    "aerated concrete": {
        "de": "Porenbeton",
        "en": "aerated concrete",
        "fr": "béton cellulaire",
        "it": "calcestruzzo aerato",
    },
    "concrete": {"de": "Beton", "en": "concrete", "fr": "béton", "it": "calcestruzzo"},
    "timber": {"de": "Holz", "en": "timber", "fr": "bois", "it": "legno"},
}
CHOICE_WITH_SUBSTRATE = {
    "de": "Für {sub} hängt die Wahl des/der {what} vom Befestiger bzw. System und vom Aufbau (Dämmstärke bzw. Klemmlänge) ab. {cands}Welchen Befestiger bzw. welches System verwenden Sie? Mit dem Produktcode suche ich die passende Angabe in den Dokumenten.",
    "en": "For {sub}, the {what} depends on the fastener or system and on the build-up (insulation thickness or clamping length). {cands}Which fastener or system do you use? With the product code I can find the right information in the documents.",
    "fr": "Pour le support {sub}, le choix du/de la {what} dépend de la fixation ou du système et du complexe (épaisseur d'isolant ou longueur de serrage). {cands}Quelle fixation ou quel système utilisez-vous ? Avec le code produit, je trouve l'information dans les documents.",
    "it": "Per il supporto {sub}, la scelta di {what} dipende dal fissaggio o dal sistema e dal pacchetto (spessore dell'isolante o lunghezza di serraggio). {cands}Quale fissaggio o sistema usa? Con il codice prodotto trovo l'informazione nei documenti.",
}
