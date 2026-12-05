"""Small DE/FR/IT to EN term list so retrieval still works offline or without a translation."""

from .textnorm import fold, tokenize

_RAW = {
    # German
    "drehzahl": "rpm speed",
    "laenge": "length",
    "materialnummer": "material number product code",
    "vorbohr": "pre-drilling predrill",
    "tuelle": "sleeve",
    "tuellen": "sleeve",
    "mindestabstand": "minimum distance",
    "abstand": "distance",
    "untergrund": "substrate",
    "schlagschrauber": "impact driver",
    "akkuschrauber": "cordless screwdriver battery",
    "schrauber": "screwdriver driver",
    "holz": "wood timber",
    "stahl": "steel",
    "beton": "concrete",
    "deckplatte": "cover board hardboard",
    "abdichtungsbahn": "membrane",
    "dachbahn": "membrane",
    "verpackungseinheit": "packaging unit pieces",
    "sprachen": "languages",
    "leistungserklaerung": "declaration of performance",
    "unterschied": "difference overview comparison",
    "gewicht": "weight",
    "durchmesser": "diameter",
    "korrosion": "corrosion",
    "auszug": "pull-out",
    "durchknoepf": "pull-through",
    "zulassung": "approval",
    "garantie": "warranty",
    "bedienungsanleitung": "operating instructions",
    "empfiehl": "recommended recommendation",
    "werkzeug": "tool",
    "setzen": "installation install",
    "befestiger": "fastener",
    "daemmung": "insulation",
    "windsog": "wind uplift",
    "geeignet": "suitable",
    "kombination": "combination combine",
    # French
    "longueur": "length",
    "vitesse": "speed rpm",
    "numero": "number",
    "prepercer": "pre-drilling",
    "manchon": "sleeve",
    "support": "substrate",
    "bois": "wood",
    "acier": "steel",
    "arrachement": "pull-out pull-through",
    "langues": "languages",
    "declaration": "declaration of performance",
    "difference": "overview comparison",
    "fixation": "fastener",
    "outil": "tool",
    "membrane": "membrane",
    # Italian
    "lunghezza": "length",
    "velocita": "speed rpm",
    "preforatura": "pre-drilling",
    "boccola": "sleeve",
    "supporto": "substrate",
    "legno": "wood",
    "acciaio": "steel",
    "calcestruzzo": "concrete",
    "estrazione": "pull-out pull-through",
    "lingue": "languages",
    "dichiarazione": "declaration of performance",
    "differenza": "difference overview comparison",
    "fissaggio": "fastener",
    "utensile": "tool",
}
_GLOSS = {fold(k): v for k, v in _RAW.items()}
_PREFIXES = sorted(_GLOSS, key=len, reverse=True)


def expand(question: str) -> str:
    out: list[str] = []
    for tok in tokenize(question):
        for k in _PREFIXES:
            if len(tok) >= 4 and tok.startswith(k):
                out.append(_GLOSS[k])
                break
    return " ".join(out)


def hints(question: str, limit: int = 12) -> list[str]:
    """'word=english' pairs for the glossary terms found in the question."""
    out: list[str] = []
    for word in question.replace("?", " ").split():
        f = fold(word)
        for k in _PREFIXES:
            if len(f) >= 4 and f.startswith(k):
                out.append(f"{word.strip('.,;:')}={_GLOSS[k].split()[0]}")
                break
        if len(out) >= limit:
            break
    return out
