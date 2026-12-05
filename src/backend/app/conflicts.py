"""Document conflicts: the same product and attribute with different values in different documents.

Run after ingest (`python -m app.ingest build` calls it): writes SFS_INDEX_DIR/insights.json with a `sections.conflicts`
list, the file `app/evidence.py` reads to mark an answer "conflicting" when cited passages are part of a conflict.
No UI and no endpoint. Candidates come from material numbers, approval numbers, materials and length ranges (plus the
attributes in products.json when present); Apertus verifies up to MAX_LLM_CHECKS per run, verdicts are cached in
insights_cache.json. Without an LLM the candidates stay unverified (status "candidate").
"""

import hashlib
import json
import re
import time
from collections import defaultdict
from pathlib import Path

from .config import index_dir
from .llm import extract_json

LANGS = ("en", "de", "fr", "it")


MAX_LLM_CHECKS = 40


def load_docs(idx: Path) -> dict[str, dict]:
    """doc_id -> document summary built from chunks.jsonl (one pass)."""
    docs: dict[str, dict] = {}
    with (idx / "chunks.jsonl").open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            c = json.loads(line)
            d = docs.get(c["doc_id"])
            if d is None:
                d = docs[c["doc_id"]] = {
                    "doc_id": c["doc_id"],
                    "file": c["file"],
                    "source": c.get("source", "bundled"),
                    "title": c.get("title") or c["file"],
                    "doc_lang": c.get("doc_lang"),
                    "version": c.get("version"),
                    "kind": c.get("kind"),
                    "via": c.get("via"),
                    "ocr": bool(c.get("ocr")),
                    "lang_group": c.get("language_group_id"),
                    "doc_type": c.get("doc_type"),
                    "codes": set(),
                    "chunks": [],
                    "pages": defaultdict(int),
                }
            d["chunks"].append(
                {
                    "id": c["id"],
                    "page": c.get("page"),
                    "locator": c.get("locator"),
                    "text": c.get("text") or "",
                }
            )
            if c.get("page"):
                d["pages"][c["page"]] += len(c.get("text") or "")
            d["codes"].update(c.get("product_codes") or [])
    return docs


def loc(d: dict, chunk: dict | None = None) -> dict:
    """A checkable location; `chunk_id` opens the source viewer."""
    ch = chunk or d["chunks"][0]
    return {
        "doc_id": d["doc_id"],
        "file": d["file"],
        "title": d["title"],
        "version": d["version"] or stamp_label(parse_stamp(d)),
        "doc_lang": d["doc_lang"],
        "locator": ch.get("locator"),
        "page": ch.get("page"),
        "chunk_id": ch["id"],
        "source": d["source"],
        "kind": d["kind"],
    }


DATE_RES = [
    (
        re.compile(
            r"(?<!\d)(20\d{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12]\d|3[01])(?!\d)"
        ),
        "ymd",
    ),
    (re.compile(r"(?<!\d)(0[1-9]|1[0-2])[-_.](20\d{2})(?!\d)"), "my"),
    (re.compile(r"(?i)_dt-?[a-z]{2}_(0[1-9]|1[0-2])(2\d)(?!\d)"), "mmyy"),
]


VER_RE = re.compile(r"(?i)(?<![a-z0-9])v(\d+(?:\.\d+)*)(?![a-z0-9])")


YEAR_RE = re.compile(r"(?<!\d)(20[0-3]\d)(?!\d)")


def parse_stamp(d: dict) -> dict:
    """Version number, date and year from file name (and the parsed version field)."""
    stem = Path(d["file"]).stem
    date = None
    for rx, kind in DATE_RES:
        m = rx.search(stem)
        if m:
            g = m.groups()
            date = (
                (int(g[0]), int(g[1]), int(g[2]))
                if kind == "ymd"
                else (int(g[1]), int(g[0]), 0)
                if kind == "my"
                else (2000 + int(g[1]), int(g[0]), 0)
            )
            break
    num = None
    raw = d.get("version") or ""
    m = VER_RE.search(stem) or VER_RE.search(raw)
    if m:
        num = tuple(int(x) for x in m.group(1).split("."))
    year = date[0] if date else None
    if year is None:
        m = YEAR_RE.search(stem)
        year = int(m.group(1)) if m else None
    return {"num": num, "date": date, "year": year}


def stamp_label(s: dict) -> str | None:
    if s["num"]:
        return "V" + ".".join(str(x) for x in s["num"])
    if s["date"]:
        y, m, dd = s["date"]
        return f"{y}-{m:02d}" + (f"-{dd:02d}" if dd else "")
    return str(s["year"]) if s["year"] else None


def light(s: str) -> str:
    """Lower-case text with unified decimal commas and multiplication signs."""
    s = s.lower().replace("×", "x").replace("_", "-")
    return re.sub(r"(?<=\d)\.(?=\d)", ",", s)


def load_products(idx: Path) -> list[dict] | None:
    p = idx / "products.json"
    if not p.exists():
        return None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    items = data.get("products", data) if isinstance(data, dict) else data
    if isinstance(items, dict):
        items = [
            {"code": k, **(v if isinstance(v, dict) else {})} for k, v in items.items()
        ]
    out = []
    for it in items or []:
        if isinstance(it, str):
            it = {"code": it}
        code = it.get("code") or it.get("product_code") or it.get("name")
        if code:
            out.append({**it, "code": str(code)})
    return out or None


def sheet_code(file: str) -> str | None:
    m = re.match(r"(.+?)_Product Sheet", Path(file).name)
    code = m.group(1).strip() if m else None
    return code if code and re.search(r"\d|-", code) else None


def dop_code(file: str) -> str | None:
    m = re.match(r"(.+?)_Declaration of Performance", Path(file).name, re.I)
    return m.group(1).strip() if m else None


MAT_NO = re.compile(r"(?<!\d)2\d{6}(?!\d)")


SIZED_CODE = re.compile(
    r"(?<![A-Za-z0-9])[A-Z][A-Za-z0-9]*-(?:[A-Za-z0-9]+-)*\d+(?:,\d+)?\s?(?:[^\w\s,.]|x)\s?\d{2,3}(?:x\d+)?(?![A-Za-z0-9])"
)


ETA_RE = re.compile(r"ETA[\s\-–]*(\d{2})\s?[/_\-\s]\s?(\d{4})")


MATERIALS = [
    "stainless steel",
    "carbon steel",
    "aluminium",
    "aluminum",
    "polypropylene",
    "polyamide",
    "polyethylene",
    "zinc",
]


def sized_norm(tok: str) -> str:
    t = re.sub(r"\s", "", tok).replace(".", ",")
    return re.sub(r"[^\w,\-]", "x", t)


def extract_material_numbers(chunk_text: str) -> list[tuple[str, str]]:
    """(sized code, material number) pairs: same line, or number alone on the next lines."""
    pairs, pending, age = [], None, 0
    for ln in chunk_text.split("\n"):
        ln = ln.strip()
        codes = SIZED_CODE.findall(ln)
        mats = MAT_NO.findall(ln)
        if len(codes) == 1 and len(mats) == 1:
            pairs.append((sized_norm(codes[0]), mats[0]))
            pending = None
        elif codes:
            pending, age = sized_norm(codes[-1]), 0
        elif pending and MAT_NO.fullmatch(ln):
            pairs.append((pending, ln))
            pending = None
        elif pending:
            age += 1
            if age > 4:
                pending = None
    return pairs


def needle(v: dict) -> str:
    return v.get("needle") or v["value"].split(", ")[0]


def excerpt(text: str, needle: str, width: int = 280) -> str:
    i = text.find(needle)
    i = max(i, 0)
    return " ".join(text[max(0, i - width // 2) : i + width // 2].split())


def collect_conflict_candidates(docs: dict, products: list[dict] | None) -> list[dict]:
    cands = []
    # 1) material numbers per sized code, one value per document
    per = defaultdict(lambda: defaultdict(dict))  # code -> doc -> {mat: chunk}
    for d in docs.values():
        if d["kind"] == "image":
            continue
        for ch in d["chunks"]:
            if not MAT_NO.search(ch["text"]):
                continue
            for code, mat in extract_material_numbers(ch["text"]):
                per[code][d["doc_id"]].setdefault(mat, ch)
    for code, byd in per.items():
        single = {did: next(iter(v.items())) for did, v in byd.items() if len(v) == 1}
        vals = {m for m, _ in single.values()}
        if len(single) >= 2 and len(vals) >= 2:
            cands.append(
                {
                    "product": code,
                    "attribute": "material number",
                    "values": [
                        {"value": m, "doc": docs[did], "chunk": ch}
                        for did, (m, ch) in sorted(single.items())
                    ],
                }
            )
    # 2) approvals and materials of documents about one product (sheet, DoP)
    subj = defaultdict(list)
    for d in docs.values():
        c = sheet_code(d["file"]) or dop_code(d["file"])
        if c:
            subj[re.sub(r"[^a-z0-9]", "", light(c))].append(d)
    for key, ds in subj.items():
        if len(ds) < 2:
            continue
        sets = []
        for d in ds:
            hits = {}
            for ch in d["chunks"]:
                for m in ETA_RE.finditer(ch["text"]):
                    hits.setdefault(f"ETA-{m.group(1)}/{m.group(2)}", ch)
            sets.append((d, hits))
        sets = [(d, h) for d, h in sets if h]
        for i, (da, ha) in enumerate(sets):
            for db, hb in sets[i + 1 :]:
                if not (set(ha) <= set(hb) or set(hb) <= set(ha)):
                    cands.append(
                        {
                            "product": sheet_code(da["file"]) or dop_code(da["file"]),
                            "attribute": "approval number",
                            "values": [
                                {
                                    "value": ", ".join(sorted(h)),
                                    "doc": d,
                                    "chunk": h[sorted(h)[0]],
                                }
                                for d, h in ((da, ha), (db, hb))
                            ],
                        }
                    )
        mats = []
        for d in ds:
            found = {}
            for ch in d["chunks"]:
                for m in re.finditer(
                    r"(?i)material\s*:?\s*([^\n]{0,60}\n?[^\n]{0,60})", ch["text"]
                ):
                    for w in MATERIALS:
                        if w in m.group(1).lower():
                            found.setdefault(w, ch)
                            break
            if len(found) == 1:
                mats.append((d, next(iter(found.items()))))
        for i, (da, (wa, ca)) in enumerate(mats):
            for db, (wb, cb) in mats[i + 1 :]:
                if wa != wb:
                    cands.append(
                        {
                            "product": sheet_code(da["file"]) or dop_code(da["file"]),
                            "attribute": "material",
                            "values": [
                                {"value": wa, "doc": da, "chunk": ca},
                                {"value": wb, "doc": db, "chunk": cb},
                            ],
                        }
                    )
    # 3) lengths mentioned elsewhere that are not in the product sheet range
    def pref(tok):
        t = sized_norm(tok)
        m = re.match(r"(.+?)x(\d+)(?:x\d+)?$", t)
        return (m.group(1), int(m.group(2))) if m else None

    def sq(x):
        return re.sub(r"[^a-z0-9,]", "", light(x).replace("-", ""))

    sheet_len = {}
    for d in docs.values():
        code = sheet_code(d["file"])
        if not code:
            continue
        lens, first = set(), None
        for ch in d["chunks"]:
            for t in SIZED_CODE.findall(ch["text"]):
                p = pref(t)
                if p and sq(p[0]) == sq(code):
                    lens.add(p[1])
                    first = first or ch
        if len(lens) >= 3:
            sheet_len[sq(code)] = (code, d, first, lens)
    other = {}
    for d in docs.values():
        if not d["file"].startswith("Catalogues/"):
            continue
        for ch in d["chunks"]:
            for t in SIZED_CODE.findall(ch["text"]):
                p = pref(t)
                if p and p[1] >= 20 and sq(p[0]) in sheet_len and p[1] not in sheet_len[sq(p[0])][3]:
                    other.setdefault((sq(p[0]), d["doc_id"]), (d, ch, set(), t))[2].add(p[1])
    for (key, _), (d, ch, lens, tok) in sorted(other.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        code, sd, sch, slens = sheet_len[key]
        cands.append(
            {
                "product": code,
                "attribute": "length",
                "values": [
                    {"value": f"{min(slens)}-{max(slens)} mm ({len(slens)} lengths)", "doc": sd, "chunk": sch, "needle": SIZED_CODE.findall(sch["text"])[0]},
                    {"value": f"{', '.join(str(x) for x in sorted(lens))} mm", "doc": d, "chunk": ch, "needle": tok},
                ],
            }
        )
    # 4) attributes from a product catalogue, when it lists sources
    for p in products or []:
        for attr, entries in (p.get("attributes") or {}).items():
            vs = [
                e
                for e in entries
                if isinstance(e, dict)
                and e.get("value") is not None
                and e.get("chunk_id")
            ]
            by_chunk = (
                {c["id"]: (d, c) for d in docs.values() for c in d["chunks"]}
                if vs
                else {}
            )
            vals = [(e, by_chunk.get(e["chunk_id"])) for e in vs]
            vals = [(e, dc) for e, dc in vals if dc]
            if (
                len({str(e["value"]) for e, _ in vals}) >= 2
                and len({dc[0]["doc_id"] for _, dc in vals}) >= 2
            ):
                cands.append(
                    {
                        "product": p["code"],
                        "attribute": attr,
                        "values": [
                            {"value": str(e["value"]), "doc": dc[0], "chunk": dc[1]}
                            for e, dc in vals[:4]
                        ],
                    }
                )
    order = {"material number": 0, "approval number": 1, "material": 2, "length": 3}
    cands.sort(key=lambda c: (order.get(c["attribute"], 3), c["product"]))
    return cands


CHECK_SYSTEM = (
    "You compare two passages from product documentation. Decide whether they state "
    "contradictory values for the same product and the same attribute. A newer approval, a different "
    "product variant, a different unit or a different attribute is not a contradiction. "
    'Reply with JSON only: {"conflict": true|false, "explanation": "<one short sentence>"}.'
)


def check_candidate(c: dict, llm, cache: dict) -> dict:
    a, b = c["values"][0], c["values"][1]
    ta = excerpt(a["chunk"]["text"], needle(a))
    tb = excerpt(b["chunk"]["text"], needle(b))
    key = hashlib.sha1(
        f"{c['product']}|{c['attribute']}|{ta}|{tb}".encode()
    ).hexdigest()
    if key in cache:
        return cache[key]
    user = (
        f"Product: {c['product']}\nAttribute: {c['attribute']}\n\n"
        f"Passage A ({a['doc']['title']}, {a['chunk'].get('locator')}):\n{ta}\n\n"
        f"Passage B ({b['doc']['title']}, {b['chunk'].get('locator')}):\n{tb}\n\n"
        "Same product and attribute, really contradictory?"
    )
    res = llm.chat(
        [
            {"role": "system", "content": CHECK_SYSTEM},
            {"role": "user", "content": user},
        ],
        max_tokens=200,
    )
    obj = extract_json(res.text) or {}
    out = {
        "conflict": bool(obj.get("conflict")),
        "explanation": str(obj.get("explanation", ""))[:300],
    }
    if "conflict" in obj:
        cache[key] = out
    return out


def find_conflicts(
    docs: dict, products, llm, cache_path: Path
) -> tuple[list[dict], dict, list[str]]:
    cands = collect_conflict_candidates(docs, products)
    cache = {}
    if cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            cache = {}
    notes, out, checks, no_conflict = [], [], 0, 0
    can_check = llm is not None and getattr(llm, "configured", False)
    if not can_check:
        notes.append("Apertus not configured: conflict candidates are not verified.")
    for c in cands:
        verdict = None
        if can_check:
            a, b = c["values"][0], c["values"][1]
            hit = (
                hashlib.sha1(
                    f"{c['product']}|{c['attribute']}|{excerpt(a['chunk']['text'], needle(a))}|{excerpt(b['chunk']['text'], needle(b))}".encode()
                ).hexdigest()
                in cache
            )
            if hit or checks < MAX_LLM_CHECKS:
                try:
                    verdict = check_candidate(c, llm, cache)
                    checks += 0 if hit else 1
                except Exception as e:  # noqa: BLE001 - keep the candidate, unverified
                    notes.append(f"Check failed for {c['product']}: {type(e).__name__}")
        if verdict and not verdict["conflict"]:
            no_conflict += 1
            continue
        locs = []
        for v in c["values"]:
            l = loc(v["doc"], v["chunk"])
            l["value"] = v["value"]
            locs.append(l)
        out.append(
            {
                "type": "conflict",
                "id": "conf-"
                + hashlib.sha1(
                    f"{c['product']}{c['attribute']}{[v['value'] for v in c['values']]}".encode()
                ).hexdigest()[:8],
                "product": c["product"],
                "attribute": c["attribute"],
                "status": "confirmed" if verdict and c["attribute"] != "length" else "candidate",
                "explanation": verdict["explanation"] if verdict else None,
                "summary": (
                    f"{c['product']}: length in another document is not in the product sheet range"
                    if c["attribute"] == "length"
                    else f"{c['product']}: different {c['attribute']} in {len(locs)} documents"
                ),
                "locations": locs,
            }
        )
    if can_check:
        try:
            cache_path.write_text(
                json.dumps(cache, ensure_ascii=False), encoding="utf-8"
            )
        except OSError:
            pass
    if len(cands) - no_conflict > MAX_LLM_CHECKS and can_check:
        notes.append(
            f"Only {MAX_LLM_CHECKS} candidates per run are checked with Apertus; the rest stay unverified."
        )
    out.sort(key=lambda f: (f["status"] != "confirmed", f["product"]))
    return (
        out,
        {
            "candidates": len(cands),
            "checked_no_conflict": no_conflict,
            "llm_checks": checks,
        },
        notes,
    )


def build_conflicts(idx: Path | None = None, llm=None, now: float | None = None) -> dict:
    idx = Path(idx or index_dir())
    t0 = time.perf_counter()
    docs = load_docs(idx)
    products = load_products(idx)
    conflicts, stats, notes = find_conflicts(docs, products, llm, idx / "insights_cache.json")
    data = {
        "version": 1,
        "generated_at": int(now or time.time()),
        "seconds": round(time.perf_counter() - t0, 1),
        "summary": {
            "documents": len(docs),
            "conflicts": sum(1 for f in conflicts if f["status"] == "confirmed"),
            "conflict_candidates": sum(1 for f in conflicts if f["status"] == "candidate"),
            **stats,
        },
        "notes": notes,
        "sections": {"conflicts": conflicts},
    }
    tmp = idx / "insights.json.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    tmp.replace(idx / "insights.json")
    return data
