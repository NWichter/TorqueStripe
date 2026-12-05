"""System families of the overview matrix ("System structure — isotak® Seam fastening system: Sleeve system with
Sleeve: RP48n, ..."), written by the ingest as their own passage. A question that names a family and asks for a
difference, comparison or definition gets these lines as Catalogue facts and the passage to cite."""

import re

STRUCT = re.compile(r"^System structure — (.+?): (.+)$")
ASKS_SYSTEM = re.compile(
    r"difference|differ|compare|comparison|unterschied|vergleich|unterscheid|diff[ée]rence|compar|differenza|confront|"
    r"what is|was ist|qu'est|che cos|cosa [eè]|tge [eè]",
    re.I,
)


ASKS_LIST = re.compile(
    r"(?=.*\b(which|what|welche[rsmn]?|quel(le)?s?|quali?|list|liste|alle|all)\b)"
    r"(?=.*\b(sleeves?|fasteners?|plates?|products?|components?|h[üu]lsen?|befestiger\w*|teller|produkte|douilles?|"
    r"fixations?|plaquettes?|produits|manicott\w+|fissagg\w+|piastr\w+|prodotti)\b)"
    r"(?=.*\b(exist\w*|available|are there|gibt es|erh[äa]ltlich|verf[üu]gbar|disponible\w*|esist\w*|disponibil\w*)"
    r"\b)",
    re.I | re.S,
)


def families(retriever) -> dict[str, dict]:
    """{'isotak': {'line': ..., 'chunk_id': ...}, ...} from the indexed structure lines (cached on the retriever)."""
    cached = getattr(retriever, "_system_families", None)
    if cached is not None:
        return cached
    out: dict[str, dict] = {}
    for c in retriever.chunks:
        if not c.get("table") or "System structure — " not in c["text"]:
            continue
        for ln in c["text"].splitlines():
            m = STRUCT.match(ln)
            if m:
                word = re.sub(r"[®™]", "", m.group(1).split()[0]).strip()
                out[word] = {"line": ln, "chunk_id": c["id"]}
    try:
        retriever._system_families = out
    except AttributeError:
        pass
    return out


def facts(question: str, retriever, enumerate_: bool = False) -> dict | None:
    """{'text', 'chunk_ids'} for "what is the difference between isofast and isotak", else None. With `enumerate_`
    also for "which sleeves exist for system X", with the note that the overview lists the current products."""
    fams = families(retriever)
    named = [
        w
        for w in fams
        if re.search(rf"(?<![a-z]){re.escape(w)}(?![a-z])", question, re.I)
    ]
    listing = enumerate_ and bool(ASKS_LIST.search(question))
    if not named or not (ASKS_SYSTEM.search(question) or listing):
        return None
    note = (
        " This overview lists the products of the current system; a product of this name in an older document "
        "that is not listed here is not part of it."
        if listing and not ASKS_SYSTEM.search(question)
        else ""
    )
    return {
        "text": "System and product overview, column structure (system — subsystem with component type: products): "
        + " ".join(fams[w]["line"] for w in named)
        + note,
        "chunk_ids": list(dict.fromkeys(fams[w]["chunk_id"] for w in named)),
    }
