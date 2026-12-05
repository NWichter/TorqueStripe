"""Romansh (Rumantsch Grischun) versions of the fixed answer texts; merged into the other languages' tables."""

from . import answer, products, qparse

CANNED = {
    "not_in_documents": "Jau na chat naginas infurmaziuns cumprovadas davart quai en ils documents da SFS.",
    "webshop_or_sap": "Ils pretschs, ils codes EAN e la disponibladad n'èn betg en ils documents tecnics. Dumandai per plaschair il webshop, SAP u la vendita da SFS.",
    "out_of_scope": "Quai è our da las infurmaziuns da product documentadas. Duvrai per plaschair il SFS Roof Calculator u il servetsch tecnic da SFS.",
}
NO_VARIANT = "La variant {code} n'exista tenor la fegl da product betg. Documentads èn {rng}; las variantas las pli datiantas èn {near}."
NO_SUBSTRATE = "Tenor la survista dals sistems n'è {code} betg menziunà per {sub}; fundaments documentads: {ok}. Menziunads per {sub}: {alts}."
SUBSTRATE = {
    "steel": "atschal",
    "timber": "lain",
    "concrete": "betun",
    "aerated concrete": "betun cellular",
}
PRICE_NOTE = "Ils pretschs, ils codes EAN e la disponibladad n'èn betg en ils documents tecnics (dumandar il webshop, SAP u la vendita da SFS)."
NOT_IN_DOCS = "Betg en ils documents:"
EXAMPLES = "Per exempel: {c}."
RANGE = "lunghezzas da {a:g} mm fin {b:g} mm ({n} variantas)"
LABEL = {"fastener": "fixaziun", "sleeve": "tulla", "plate": "plattina da repartiziun"}
CLARIFY = {
    "listing": "Tgenin {what} vulais Vus? Per exempel {cands}. Numnai per plaschair il code da product u l'utilisaziun (fundament, material).",
    "compat": "Per controllar quai mancan ils codes da product per: {what}. Numnai per plaschair omadus, per exempel {cands}.",
    "property": "A tge product sa referescha Vossa dumonda{ex}? Numnai per plaschair il product (code da product), per che jau chat l'infurmaziun en la fegl da product.",
}


def install() -> None:
    for reason, text in CANNED.items():
        answer.CANNED[(reason, "rm")] = text
    answer.NO_VARIANT["rm"] = NO_VARIANT
    answer.NO_SUBSTRATE["rm"] = NO_SUBSTRATE
    answer.SUBSTRATE_NAMES["rm"] = SUBSTRATE
    answer.EXAMPLES["rm"] = EXAMPLES
    qparse.PRICE_NOTE["rm"] = PRICE_NOTE
    qparse.NOT_IN_DOCS["rm"] = NOT_IN_DOCS
    for k, v in LABEL.items():
        qparse.LABEL[k]["rm"] = v
    for k, v in CLARIFY.items():
        qparse.CLARIFY[k]["rm"] = v
    for cls in (products.Catalogue,):
        if hasattr(cls, "RANGE"):
            cls.RANGE["rm"] = RANGE
