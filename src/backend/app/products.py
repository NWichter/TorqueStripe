"""Deterministic product catalogue from the indexed product sheets.

Built from chunks.jsonl (table rows "Product code: X. L mm: 35; ...") into SFS_INDEX_DIR/products.json.
Product codes are compared in a normalised form: BS-6,1 == BS-6.1 == BS6,1. A family counts as reliable
only when its range table gave several clean variants; unreliable families are left to normal retrieval.
"""

import json
import re
from pathlib import Path

from .config import index_dir
from .ingest.docmeta import normalize_code

ROW_RE = re.compile(r"^Product code: (?P<code>.+?)\. (?P<rest>.+)$")
MATERIAL_RE = re.compile(r"Material:\s*\n?\s*([^\n]{3,80})")
CORROSION_RE = re.compile(r"Corrosion protection:\s*\n?\s*([^\n]{2,80})")
SHEET_TITLE_RE = re.compile(r"^Product Sheet\s+(.+)$")
LENGTH_WORDS = re.compile(
    r"\b(length|lengths|long|länge|längen|lang|laenge|longueur|longueurs|lunghezza|lunghezze|lungo)\b",
    re.I,
)
EXIST_WORDS = re.compile(
    r"\b(gibt es|gibt|erhältlich|vorhanden|exist\w*|is there|are there|available|do you have|"
    r"existe\w*|disponible\w*|esiste\w*|c'è|ci sono|y a-t-il)\b",
    re.I,
)
SAME_MATERIAL = re.compile(
    r"(same material|gleiche[sn]? material|selbe[sn]? material|aus dem gleichen|même matériau|"
    r"meme materiau|stesso materiale|same steel|gleiche[rn]? werkstoff)",
    re.I,
)
ASKS_MATERIAL = re.compile(
    r"\b(material|werkstoff\w*|mat[ée]riau\w*|materiale|made (of|from|out of)|aus welche[mnr]?\b|fabriqu\w+ en|"
    r"realizzat\w+ in|stahlsorte|steel grade)\b",
    re.I,
)
MATERIAL_NUMBER = re.compile(
    r"\b(material|materiale?|mat[ée]riau)[\s.\-]*(no|nr|num\w*|n°)\b\.?|\bmat\.?[\s\-]*(no|nr)\b\.?|"
    r"materialnummer|num[ée]ro de mat[ée]riau",
    re.I,
)
MATERIAL_WORDS = {
    "stainless": r"stainless|edelstahl|inox|inossidabil",
    "carbon": r"carbon steel|kohlenstoff|acier au carbone|acciaio al carbonio",
}


def _variant(line: str, chunk: dict) -> dict | None:
    m = ROW_RE.match(line.strip())
    if not m:
        return None
    attrs = {}
    for part in m["rest"].split("; "):
        k, _, v = part.partition(": ")
        if v:
            attrs[k.strip()] = v.strip()
    if "Material no." not in attrs or "L mm" not in attrs:
        return None
    try:
        length = float(attrs["L mm"].replace(",", "."))
    except ValueError:
        return None
    code = m["code"].strip()
    return {
        "code": code,
        "norm": normalize_code(code),
        "length": length,
        "material_no": attrs.get("Material no."),
        "pu": attrs.get("PU"),
        "tl": attrs.get("TL mm"),
        "page": chunk.get("page"),
        "chunk_id": chunk["id"],
    }


def build_catalogue(chunks: list[dict]) -> dict:
    docs: dict[str, dict] = {}
    for c in chunks:
        f = c["file"]
        if not f.startswith("Product Sheets/") or c["kind"] != "pdf":
            continue
        d = docs.setdefault(
            f,
            {
                "file": f,
                "title": c["title"],
                "version": c.get("version"),
                "folder": f.split("/")[1] if "/" in f else "",
                "variants": [],
                "material": None,
                "material_chunk": None,
                "corrosion": None,
            },
        )
        text = c["text"]
        if c.get("table") and "Material no." in text:
            for ln in text.splitlines()[1:]:
                v = _variant(ln, c)
                if v:
                    d["variants"].append(v)
        if d["material"] is None and c.get("page") == 1 and not c.get("table"):
            m = MATERIAL_RE.search(text)
            if m:
                d["material"] = re.sub(r"\s+", " ", m[1]).strip(" .")
                d["material_chunk"] = c["id"]
                k = CORROSION_RE.search(text)
                if k:
                    d["corrosion"] = k[1].strip()
    families = {}
    for f, d in docs.items():
        m = SHEET_TITLE_RE.match(d["title"])
        if not m:
            continue
        name = m[1].strip()
        key = normalize_code(name)
        pre = re.match(r"[a-z]+\d*(?:\.\d+)?", key)
        prefix = pre[0] if pre else key
        vs = [
            v
            for v in d["variants"]
            if v["norm"].startswith(prefix) and "x" in v["norm"]
        ]
        reliable = len(vs) >= 3
        d["variants"] = vs if reliable else d["variants"]
        families[key] = {
            "key": key,
            "name": name,
            "folder": d["folder"],
            "file": f,
            "title": d["title"],
            "version": d["version"],
            "material": d["material"],
            "material_chunk": d["material_chunk"],
            "corrosion": d["corrosion"],
            "reliable": reliable,
            "variants": d["variants"] if reliable else [],
        }
    return {"families": families, "substrates": _substrates(chunks)}


SUB_RE = re.compile(
    r"^(?P<sub>[A-Za-z ]+?) substrate; (?P<mat>[^;]+?); (?P<fast>[^;]+?)\. "
)


def _substrates(chunks: list[dict]) -> dict:
    """fastener (normalised) -> {name, subs: [...], chunk_ids: [...]} from the system overview matrix."""
    out: dict[str, dict] = {}
    for c in chunks:
        if not c.get("table") or "System and Product Overview" not in c["file"]:
            continue
        for ln in c["text"].splitlines()[1:]:
            m = SUB_RE.match(ln)
            if not m:
                continue
            sub = m["sub"].strip().lower()
            for name in m["fast"].split("/"):
                name = name.strip()
                e = out.setdefault(
                    normalize_code(name), {"name": name, "subs": [], "chunk_ids": []}
                )
                if sub not in e["subs"]:
                    e["subs"].append(sub)
                if c["id"] not in e["chunk_ids"]:
                    e["chunk_ids"].append(c["id"])
    return out


SUBSTRATE_WORDS = (
    (
        "aerated concrete",
        r"aerated|porenbeton|gasbeton|b[ée]ton cellulaire|aerato|cellulare",
    ),
    ("concrete", r"concrete|beton|béton|calcestruzzo"),
    ("timber", r"timber|wood|holz|bois|legno|osb|plywood|sperrholz"),
)


class Catalogue:
    def __init__(self, data: dict, retriever_chunks: dict | None = None):
        self.families: dict[str, dict] = data["families"]
        self.substrates: dict[str, dict] = data.get("substrates", {})
        self.by_id = retriever_chunks or {}
        # longest keys first so BS-S-6,1 wins over BS-6,1 in the same text
        self._keys = sorted(self.families, key=len, reverse=True)

    def mentioned(self, text: str) -> list[dict]:
        """Families named in free text (normalised code match on token boundaries)."""
        flat = (
            " "
            + re.sub(r"\s+", " ", text.lower().replace("×", "x").replace(",", "."))
            + " "
        )
        found, used = [], []
        for key in self._keys:
            fam = self.families[key]
            for pat in self._patterns(fam):
                m = re.search(pat, flat)
                if m and not any(a <= m.start() < b for a, b in used):
                    used.append((m.start(), m.end()))
                    found.append(fam)
                    break
        return found

    def _patterns(self, fam: dict) -> list[str]:
        name = fam["name"].lower().replace("×", "x").replace(",", ".")
        parts = [re.escape(p) for p in re.split(r"[-\s]+", name) if p]
        loose = r"[-\s]?".join(parts)
        return [rf"(?<![a-z0-9]){loose}(?![a-z0-9]|\.\d)"]

    def variant_claims(self, text: str) -> list[tuple[dict, float, str]]:
        """Explicit 'family x length' mentions: (family, length, as written)."""
        flat = text.replace("×", "x").replace(",", ".")
        out = []
        for fam in self.families.values():
            if not fam["reliable"]:
                continue
            name = fam["name"].replace("×", "x").replace(",", ".")
            parts = [re.escape(p) for p in re.split(r"[-\s]+", name) if p]
            rx = re.compile(
                r"(?<![A-Za-z0-9])"
                + r"[-\s]?".join(parts)
                + r"\s?[xX]\s?(\d+(?:\.\d+)?)",
                re.I,
            )
            for m in rx.finditer(flat):
                out.append((fam, float(m[1]), m[0]))
        return out

    def check_variant(self, question: str) -> dict | None:
        """Existence check for a named variant. Returns {exists, family, length, variant|nearest}, or None."""
        claims = self.variant_claims(question)
        if not claims:
            fams = [f for f in self.mentioned(question) if f["reliable"]]
            mm = [
                float(x.replace(",", "."))
                for x in re.findall(r"(\d+(?:[.,]\d+)?)\s*mm\b", question)
            ]
            if (
                len(fams) == 1
                and len(mm) == 1
                and (EXIST_WORDS.search(question) or LENGTH_WORDS.search(question))
            ):
                other = {mm[0]} & {
                    float(a.replace(",", "."))
                    for v in fams[0]["variants"]
                    for a in (v["tl"],)
                    if a
                }
                if other:
                    return None
                claims = [(fams[0], mm[0], f"{mm[0]:g} mm")]
            else:
                return None
        fam, length, _ = claims[0]
        match = [v for v in fam["variants"] if abs(v["length"] - length) < 1e-6]
        if match:
            return {
                "exists": True,
                "family": fam,
                "length": length,
                "variant": match[0],
            }
        lens = sorted(fam["variants"], key=lambda v: abs(v["length"] - length))[:3]
        return {
            "exists": False,
            "family": fam,
            "length": length,
            "nearest": sorted(lens, key=lambda v: v["length"]),
        }

    def substrate_check(self, question: str) -> dict | None:
        """A named fastener asked about for a substrate the system overview does not list for it."""
        sub = None
        for name, rx in SUBSTRATE_WORDS:
            if re.search(rx, question, re.I):
                sub = name
                break
        if sub is None:
            return None
        fams = [f for f in self.mentioned(question) if f["key"] in self.substrates]
        if len(fams) != 1:
            return None
        entry = self.substrates[fams[0]["key"]]
        if sub in entry["subs"] or not entry["subs"]:
            return None
        alts = [e["name"] for e in self.substrates.values() if sub in e["subs"]]
        return {
            "family": fams[0],
            "substrate": sub,
            "supported": entry["subs"],
            "alternatives": alts,
            "chunk_ids": entry["chunk_ids"][:1],
        }

    def invented_variants(self, answer: str) -> list[str]:
        """Variant codes written in an answer that do not exist in a reliable family."""
        bad = []
        for fam, length, written in self.variant_claims(answer):
            if not any(abs(v["length"] - length) < 1e-6 for v in fam["variants"]):
                bad.append(written)
        return bad

    RANGE = {
        "en": "available lengths from {a:g} mm up to {b:g} mm ({n} variants)",
        "de": "Längen von {a:g} mm bis {b:g} mm ({n} Varianten)",
        "fr": "longueurs de {a:g} mm à {b:g} mm ({n} variantes)",
        "it": "lunghezze da {a:g} mm a {b:g} mm ({n} varianti)",
    }

    def range_text(self, fam: dict, lang: str = "en") -> str:
        lens = sorted({x["length"] for x in fam["variants"]})
        if not lens:
            return ""
        return self.RANGE.get(lang, self.RANGE["en"]).format(
            a=lens[0], b=lens[-1], n=len(lens)
        )

    def material_facts(self, text: str) -> dict | None:
        """Facts block for comparison / same-material questions, or None."""
        fams = [f for f in self.mentioned(text) if f.get("material")]
        same = SAME_MATERIAL.search(text)
        want = next(
            (k for k, rx in MATERIAL_WORDS.items() if re.search(rx, text, re.I)), None
        )
        if len(fams) >= 2 or (fams and same):
            return self._compare(
                fams, same_of=fams[0] if same and len(fams) == 1 else None
            )
        if (
            want
            and not fams
            and re.search(
                r"\b(which|welche|quel\w*|quali?|list|liste|alle|all)\b", text, re.I
            )
        ):
            hits = [
                f
                for f in self.families.values()
                if f["material"]
                and re.search(MATERIAL_WORDS[want], f["material"], re.I)
            ]
            if len(hits) >= 2:
                return self._listing(hits, f"products whose material is {want} steel")
        return None

    def material_one(self, text: str) -> dict | None:
        """The material of the one product named in the question, from its product sheet (page 1)."""
        if not ASKS_MATERIAL.search(MATERIAL_NUMBER.sub(" ", text)):
            return None
        named = self.mentioned(text)
        if len(named) != 1 or not named[0].get("material"):
            return None
        f = named[0]
        line = f"{f['name']}: material {f['material']}"
        if f.get("corrosion"):
            line += f"; corrosion protection {f['corrosion']}"
        return {
            "text": f"{line} ({f['title']}, p. 1). Give this material as listed; do not name other materials.",
            "chunk_ids": [f["material_chunk"]] if f.get("material_chunk") else [],
        }

    def _compare(self, fams: list[dict], same_of: dict | None) -> dict:
        lines, chunks = [], []
        if same_of:
            norm = re.sub(r"\W+", " ", same_of["material"].lower()).strip()
            others = [
                f
                for f in self.families.values()
                if f is not same_of
                and f["material"]
                and re.sub(r"\W+", " ", f["material"].lower()).strip() == norm
            ]
            lines.append(
                f"{same_of['name']}: material {same_of['material']} ({same_of['title']}, p. 1). "
                f"Other product sheets with the identical material entry: "
                + (", ".join(f["name"] for f in others) or "none")
                + "."
            )
            chunks += [same_of["material_chunk"]] + [
                f["material_chunk"] for f in others[:6]
            ]
        else:
            for f in fams[:4]:
                bit = f"{f['name']}: material {f['material']}"
                if f.get("corrosion"):
                    bit += f"; corrosion protection {f['corrosion']}"
                if f["reliable"]:
                    bit += f"; {self.range_text(f)}"
                lines.append(bit + f" ({f['title']}).")
                chunks.append(f["material_chunk"])
                if f["reliable"]:
                    chunks.append(f["variants"][0]["chunk_id"])
            mats = {
                re.sub(r"\W+", " ", f["material"].lower()).strip() for f in fams[:4]
            }
            lines.append(
                "Material entries are identical."
                if len(mats) == 1
                else "Material entries differ."
            )
        return {"text": "\n".join(lines), "chunk_ids": [c for c in chunks if c]}

    def _listing(self, fams: list[dict], what: str) -> dict:
        lines = [
            f"{what}: "
            + "; ".join(f"{f['name']} ({f['material']})" for f in fams[:30])
            + "."
        ]
        return {
            "text": "\n".join(lines),
            "chunk_ids": [f["material_chunk"] for f in fams[:8] if f["material_chunk"]],
        }


def products_path(directory: Path | None = None) -> Path:
    return Path(directory or index_dir()) / "products.json"


def load_catalogue(retriever) -> Catalogue | None:
    """Catalogue for the loaded index; rebuilt from the chunks when the stored one is stale."""
    cached = getattr(retriever, "_catalogue", None)
    if cached is not None:
        return cached
    d = index_dir()
    cp = d / "chunks.jsonl"
    data = None
    pp = products_path(d)
    stamp = None
    if cp.exists():
        st = cp.stat()
        stamp = [st.st_mtime_ns, st.st_size]
        try:
            stored = json.loads(pp.read_text(encoding="utf-8"))
            if stored.get("stamp") == stamp and stored.get("n") == len(
                retriever.chunks
            ):
                data = stored
        except (OSError, ValueError):
            pass
    if data is None:
        data = build_catalogue(retriever.chunks)
        data["stamp"], data["n"] = stamp, len(retriever.chunks)
        if stamp is not None and getattr(retriever, "loaded_from", None) == str(d):
            try:
                pp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            except OSError:
                pass
    cat = Catalogue(data, {c["id"]: c for c in retriever.chunks})
    retriever._catalogue = cat
    return cat
