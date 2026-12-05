"""Product data fields (article number, packaging unit, length, diameter): the product sheet outranks other documents.

The table rows of all documents are read once into {code: {field: [value entries]}}. A value in an answer that
only a lower-ranked document gives for that code and field, while the product sheet gives another one, is a finding:
the answer is corrected to the product-sheet value and names the other document, and the evidence is conflicting.
"""

import re
from collections import defaultdict

from .clamping import ANYCODE, MATNO, VARCODE, _norm
from .ingest.docmeta import normalize_code

# a sentence ends at . ! ? before a capital letter; "Art.-Nr. 123" stays whole
SENT = re.compile(r"(?<=[.!?])\s+(?=[A-ZÄÖÜÉÈÀ])|\n+")
CODE_LABELS = re.compile(
    r"^(product code|produktcode|bezeichnung|designation|désignation|codice prodotto|code produit|product)$",
    re.I,
)
ROW = re.compile(r"^([^:]{1,40}): (\S+?)\.\s+(.+)$")
KEYS = {
    "article": re.compile(
        r"^(art\.?[- ]?(nr|no|n°)\.?|article( no\.?| number)?|material ?(no|nr|nummer|number)\.?|mat\.?[- ]?nr\.?|code|codice( articolo)?|numéro)$"
    ),
    "pu": re.compile(
        r"^(pu|vpe|cond\.?|conf\.?|packaging( unit)?|verpackungseinheit|unit[àa] di vendita)$"
    ),
    "length": re.compile(r"^(l|l mm|länge l?|length l?|longueur l?|lg|lunghezza l?)$"),
    "diameter": re.compile(r"^(d|ø|d mm|durchmesser|diameter|diamètre|diametro)$"),
}
VALUE = {
    "article": re.compile(r"^\d{6,8}$"),
    "pu": re.compile(r"^\d[\d.' ]*$"),
    "length": re.compile(r"^\d+(?:[.,]\d+)?$"),
    "diameter": re.compile(r"^\d+(?:[.,]\d+)?$"),
}
# a field named in the answer text: the value is group 1
CLAIM = {
    "pu": re.compile(
        r"(?:VPE|PU|packaging unit|Verpackungseinheit|unité de conditionnement|conditionnement|unità di vendita|confezione)\s*[:=]?\s*(?:of\s+|von\s+)?(\d[\d.']*)",
        re.I,
    ),
    "length": re.compile(
        r"(?:length|länge|longueur|lunghezza)\s*[:=]?\s*(?:of\s+)?(\d+(?:[.,]\d+)?)\s*mm",
        re.I,
    ),
    "diameter": re.compile(
        r"(?:diameter|durchmesser|ø|diamètre|diametro)\s*[:=]?\s*(?:of\s+)?(\d+(?:[.,]\d+)?)\s*mm",
        re.I,
    ),
}
FIELD_NAME = {
    "article": {
        "de": "Art.-Nr.",
        "en": "article number",
        "fr": "numéro d'article",
        "it": "numero articolo",
    },
    "pu": {
        "de": "VPE",
        "en": "packaging unit",
        "fr": "unité de conditionnement",
        "it": "unità di vendita",
    },
    "length": {"de": "Länge", "en": "length", "fr": "longueur", "it": "lunghezza"},
    "diameter": {
        "de": "Durchmesser",
        "en": "diameter",
        "fr": "diamètre",
        "it": "diametro",
    },
}
SENTENCE = {
    "de": "Maßgeblich ist das Produktblatt ({title}, S. {page}); {other} ({otitle}, S. {opage}) nennt {field} {ov}.",
    "en": "The product sheet ({title}, p. {page}) applies; {other} ({otitle}, p. {opage}) gives {field} {ov}.",
    "fr": "La fiche produit ({title}, p. {page}) fait foi ; {other} ({otitle}, p. {opage}) indique {field} {ov}.",
    "it": "Fa fede la scheda prodotto ({title}, p. {page}); {other} ({otitle}, p. {opage}) indica {field} {ov}.",
}
OTHER_DOC = {
    "de": {"catalogue": "der Katalog"},
    "en": {"catalogue": "the catalogue"},
    "fr": {"catalogue": "le catalogue"},
    "it": {"catalogue": "il catalogo"},
}


def _clean_key(key: str) -> str:
    return re.sub(r"\s*[\[(].*?[\])]", "", key).strip().lower()


def _norm_value(field: str, raw: str) -> str:
    if field == "pu":
        return re.sub(r"[.' ]", "", raw)
    if field in ("length", "diameter"):
        return f"{float(raw.replace(',', '.')):g}"
    return raw


def index(retriever) -> dict:
    """{code: {field: [entry]}} from the table rows of every document; entry rank 0 is a product sheet."""
    cached = getattr(retriever, "_rank_index", None)
    if cached is not None:
        return cached
    out: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for c in retriever.chunks:
        if not c.get("table"):
            continue
        for line in c["text"].splitlines()[1:]:
            m = ROW.match(line.strip())
            if not m or not CODE_LABELS.match(m.group(1).strip()):
                continue
            code = normalize_code(m.group(2))
            if not re.search(r"\d", code) or not re.search(r"[a-z]", code):
                continue
            for part in m.group(3).split("; "):
                k, _, v = part.partition(": ")
                key, v = _clean_key(k), v.strip()
                for field, rx in KEYS.items():
                    if rx.match(key) and VALUE[field].match(v):
                        out[code][field].append(
                            {
                                "value": _norm_value(field, v),
                                "rank": 0
                                if c.get("doc_type") == "product_sheet"
                                else 1,
                                "doc_type": c.get("doc_type"),
                                "title": c["title"],
                                "page": c.get("page"),
                                "chunk_id": c["id"],
                                "line": line.strip(),
                            }
                        )
    retriever._rank_index = out
    return out


def claims(sentence: str) -> list[dict]:
    """Field values in a sentence with the code they belong to: {code, field, raw, span}."""
    codes = [
        (m.start(), m.end(), _norm(m.group(1))) for m in VARCODE.finditer(sentence)
    ]
    if not codes:
        return []
    tokens = [t.start() for t in ANYCODE.finditer(sentence)]
    found = []
    spans = [("article", m) for m in MATNO.finditer(sentence)]
    for field, rx in CLAIM.items():
        spans += [(field, m) for m in rx.finditer(sentence)]
    for field, m in spans:
        pos = m.start()
        before = [(s, e, c) for s, e, c in codes if s < pos]
        if before:
            _, end, code = before[-1]
            if any(end <= t < pos for t in tokens):
                continue
        elif len({c for _, _, c in codes}) == 1:
            code = codes[0][2]
        else:
            continue
        found.append(
            {"code": code, "field": field, "raw": m.group(1), "span": m.span(1)}
        )
    return found


def check(answer: str, retriever) -> list[dict]:
    """Values the answer takes from a lower-ranked document although the product sheet gives another one.

    Each finding: code, field, raw (as written), sheet (the entry to use, or None when the sheet has several
    values), other (the entry that holds the written value).
    """
    idx = index(retriever)
    findings: list[dict] = []
    for sentence in SENT.split(answer):
        for cl in claims(sentence):
            entries = idx.get(cl["code"], {}).get(cl["field"], [])
            sheet = [e for e in entries if e["rank"] == 0]
            if not sheet:
                continue
            value = _norm_value(cl["field"], cl["raw"]) if cl["raw"] else ""
            sheet_values = {e["value"] for e in sheet}
            plain = re.sub(r"(?<=\d)[.'](?=\d{3}\b)", "", answer)
            if value in sheet_values or any(
                re.search(rf"(?<![\d.,]){re.escape(sv)}(?![\d])", plain)
                for sv in sheet_values
            ):
                continue
            other = next(
                (e for e in entries if e["rank"] and e["value"] == value), None
            )
            if other:
                findings.append(
                    {
                        "code": cl["code"],
                        "field": cl["field"],
                        "raw": cl["raw"],
                        "sheet": sheet[0] if len(sheet_values) == 1 else None,
                        "sheets": sheet,
                        "other": other,
                    }
                )
    return findings


def apply(answer: str, findings: list[dict], lang: str) -> str:
    """The answer with each lower-ranked value replaced by the product-sheet value, plus one sentence that names
    both documents. Several product-sheet values: nothing replaced, both named."""
    for f in findings:
        if f["sheet"]:
            answer = re.sub(
                rf"(?<![\d.,']){re.escape(f['raw'])}(?![\d])",
                f["sheet"]["value"],
                answer,
                count=1,
            )
    notes = []
    for f in findings:
        s, o = f["sheet"] or f["sheets"][0], f["other"]
        sv = (
            f["sheet"]["value"]
            if f["sheet"]
            else ", ".join(sorted({e["value"] for e in f["sheets"]}))
        )
        other = OTHER_DOC.get(lang, OTHER_DOC["en"]).get(o["doc_type"], o["title"])
        text = SENTENCE.get(lang, SENTENCE["en"]).format(
            title=s["title"],
            page=s["page"],
            other=other,
            otitle=o["title"],
            opage=o["page"],
            ov=o["value"],
            field=FIELD_NAME[f["field"]].get(lang, FIELD_NAME[f["field"]]["en"]),
        )
        if not f["sheet"]:
            text = text.replace(f"({s['title']}, ", f"({s['title']}: {sv}, ", 1)
        notes.append(text)
    answer = answer.rstrip()
    if notes and answer[-1:] not in ".!?":
        answer += "."
    return answer + (" " + " ".join(dict.fromkeys(notes)) if notes else "")


def conflict_reasons(findings: list[dict]) -> list[str]:
    return [
        f"Documents give different values for {f['field']} of {f['code']}: "
        f"{', '.join(sorted({e['value'] for e in f['sheets']}))} ({f['sheets'][0]['title']}, p. {f['sheets'][0]['page']}) "
        f"vs {f['other']['value']} ({f['other']['title']}, p. {f['other']['page']})."
        for f in findings
    ]
