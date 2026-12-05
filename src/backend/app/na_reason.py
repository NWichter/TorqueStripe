"""Refusals with a fixed reason and the places that were searched, never a value.

The free text of a refusing model can carry numbers from unrelated passages, and nothing checks that text. With
NA_REASON the reason is one of a few fixed sentences; documents are named with their pages only.
"""

REASONS = {
    "number": {
        "de": "Die Antwort enthielt Zahlen, die in den zitierten Dokumenten nicht belegt sind. Deshalb nenne ich keinen Wert.",
        "en": "The draft answer contained numbers that the cited documents do not support, so I give no value.",
        "fr": "La réponse contenait des chiffres que les documents cités ne confirment pas ; je n'indique donc aucune valeur.",
        "it": "La risposta conteneva numeri che i documenti citati non confermano, quindi non indico alcun valore.",
    },
    "cell": {
        "de": "Die Antwort widersprach der Tabellenzelle der zitierten Dokumente. Deshalb nenne ich keinen Wert.",
        "en": "The draft answer contradicted the table cell of the cited documents, so I give no value.",
        "fr": "La réponse contredisait la cellule du tableau des documents cités ; je n'indique donc aucune valeur.",
        "it": "La risposta contraddiceva la cella della tabella dei documenti citati, quindi non indico alcun valore.",
    },
    "system": {
        "de": "Die Antwort nannte Produkte eines anderen Systems als des gefragten. Deshalb nenne ich keine Auswahl.",
        "en": "The draft answer named products of another system than the one asked about, so I give no selection.",
        "fr": "La réponse citait des produits d'un autre système que celui demandé ; je ne propose donc aucune sélection.",
        "it": "La risposta citava prodotti di un altro sistema rispetto a quello richiesto, quindi non propongo alcuna selezione.",
    },
    "variant": {
        "de": "Die Antwort nannte eine Variante, die im Produktkatalog nicht vorkommt. Deshalb nenne ich keine Variante.",
        "en": "The draft answer named a variant that is not in the product catalogue, so I name no variant.",
        "fr": "La réponse citait une variante absente du catalogue ; je n'en indique donc aucune.",
        "it": "La risposta citava una variante assente dal catalogo, quindi non ne indico alcuna.",
    },
    "row": {
        "de": "Die Angaben der Antwort stimmten nicht mit der Tabellenzeile des genannten Produkts überein. Deshalb nenne ich keinen Wert.",
        "en": "The values of the draft answer did not match the table row of the product named, so I give no value.",
        "fr": "Les valeurs de la réponse ne correspondaient pas à la ligne du tableau du produit cité ; je n'indique donc aucune valeur.",
        "it": "I valori della risposta non corrispondevano alla riga della tabella del prodotto citato, quindi non indico alcun valore.",
    },
}
NO_PAIR = {
    "de": "Eine dokumentierte Kombination von {a} mit {b} finde ich in den Unterlagen nicht.",
    "en": "I find no documented combination of {a} with {b} in the documents.",
    "fr": "Je ne trouve aucune combinaison documentée de {a} avec {b} dans les documents.",
    "it": "Non trovo nei documenti alcuna combinazione documentata di {a} con {b}.",
}
PAIR_PARTNERS = {
    "de": "Dokumentiert sind für {a}: {list}.",
    "en": "Documented for {a}: {list}.",
    "fr": "Documentés pour {a} : {list}.",
    "it": "Documentati per {a}: {list}.",
}
FOUND = {"de": "Gefunden:", "en": "Found:", "fr": "Trouvé :", "it": "Trovato:"}
PAGE = {"de": "S.", "en": "p.", "fr": "p.", "it": "pag."}
KIND_OF = (
    ("numbers not in cited", "number"),
    ("force value", "number"),
    ("contradicts", "cell"),
    ("another system", "system"),
    ("not in the product catalogue", "variant"),
    ("table row", "row"),
    ("offer not backed", "offer"),
)
REASONS["offer"] = {
    "de": "Dass SFS dieses Produkt anbietet, ist in den Unterlagen nicht belegt; sie nennen dazu kein SFS-Produkt mit Produktcode.",
    "en": "The documents do not show that SFS offers this product; they name no SFS product code for it.",
    "fr": "Les documents ne montrent pas que SFS propose ce produit ; ils ne citent aucun code produit SFS correspondant.",
    "it": "I documenti non dimostrano che SFS offra questo prodotto; non citano alcun codice prodotto SFS corrispondente.",
}


def kind_of(downgraded: str) -> str:
    return next((k for p, k in KIND_OF if p in downgraded), "number")


def reason_text(kind: str, lang: str) -> str:
    texts = REASONS[kind]
    return texts.get(lang) or texts["en"]


def found_line(hits: list[tuple[dict, float]], lang: str, limit: int = 3) -> str:
    """'Found: <title> p. 1-2; <title> p. 4' for the first documents of the search, in search order."""
    docs: dict[str, list[int]] = {}
    for c, _ in hits:
        pages = docs.setdefault(c["title"], [])
        if isinstance(c.get("page"), int) and c["page"] not in pages:
            pages.append(c["page"])
    page = PAGE.get(lang, PAGE["en"])
    parts = []
    for title, pages in list(docs.items())[:limit]:
        if pages:
            lo, hi = min(pages), max(pages)
            parts.append(f"{title} {page} {lo}" + (f"-{hi}" if hi != lo else ""))
        else:
            parts.append(title)
    return f"{FOUND.get(lang, FOUND['en'])} {'; '.join(parts)}" if parts else ""


def searched(hits: list[tuple[dict, float]], limit: int = 3) -> list[dict]:
    """The first documents of the search, in search order, each with its best page: structured, for clickable chips."""
    docs: dict[str, dict] = {}
    for c, _ in hits:
        page = c.get("page") if isinstance(c.get("page"), int) else None
        cur = docs.get(c["title"])
        if cur is None:
            docs[c["title"]] = {"doc_id": c.get("doc_id"), "chunk_id": c["id"], "title": c["title"], "page": page}
        elif page is not None and (cur["page"] is None or page < cur["page"]):
            cur.update(chunk_id=c["id"], page=page)
    return list(docs.values())[:limit]
