"""3D models: uploaded model files and parametric previews from catalogue values.

Uploaded .glb/.gltf/.stl/.obj files are registered as documents of kind "model3d" (no text, no chunks).
The parametric spec only uses numbers read from the product sheet; anything missing stays None and the
viewer then leaves that part out.
"""

import json
import re
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .config import index_dir, upload_dir
from .ingest.docmeta import find_codes, normalize_code
from .products import SUBSTRATE_WORDS, load_catalogue

MODEL_EXT = {".glb", ".gltf", ".stl", ".obj"}
MAX_MODEL_BYTES = 50 * 1024**2
MEDIA = {
    ".glb": "model/gltf-binary",
    ".gltf": "model/gltf+json",
    ".stl": "model/stl",
    ".obj": "text/plain",
}

router = APIRouter(prefix="/api/models3d")
_retriever = None
_headers: dict[str, dict] = {}


def configure(get_retriever) -> None:
    global _retriever
    _retriever = get_retriever


def register(rel: str, abs_path: str) -> dict:
    """Document fields for a model file; product codes come from the file name only."""
    p = Path(rel)
    stem = p.stem
    codes = find_codes(stem.replace("_", " "))
    norm = normalize_code(stem)
    if norm and norm not in codes:
        codes.append(norm)
    try:
        size = Path(abs_path).stat().st_size
    except OSError:
        size = 0
    return {
        "title": re.sub(r"[_]+", " ", stem).strip(),
        "format": p.suffix.lower().lstrip("."),
        "size": size,
        "product_codes": codes,
    }


def _models() -> list[dict]:
    try:
        files = json.loads((index_dir() / "files.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [
        f for f in files if f.get("kind") == "model3d" and f.get("status") == "indexed"
    ]


def _public(f: dict) -> dict:
    return {
        "id": f["id"],
        "title": f.get("title") or Path(f["file"]).stem,
        "format": f.get("format"),
        "size": f.get("size"),
        "product_codes": f.get("product_codes", []),
        "source": f["source"],
    }


@router.get("")
def list_models(match: str = "") -> dict:
    """Uploaded models; with `match`, only those whose product codes occur in that text."""
    out = [_public(f) for f in _models() if f["source"] == "uploaded"]
    if match:
        flat = normalize_code(match)
        out = [
            m for m in out if any(len(c) >= 4 and c in flat for c in m["product_codes"])
        ]
    return {"models": out}


@router.get("/{doc_id}/file")
def model_file(doc_id: str) -> FileResponse:
    f = next(
        (m for m in _models() if m["id"] == doc_id and m["source"] == "uploaded"), None
    )
    if f is None:
        raise HTTPException(404, "Unknown model.")
    root = upload_dir().resolve()
    path = (root / f["file"]).resolve()
    if root not in path.parents or not path.is_file():
        raise HTTPException(404, "The model file is not available on this server.")
    return FileResponse(
        path,
        media_type=MEDIA.get(path.suffix.lower(), "application/octet-stream"),
        headers={"Cache-Control": "private, max-age=300"},
    )


ORD = r"[ØØ⌀]"
DIAM_LINE = re.compile(rf"^{ORD}\s*(\d+(?:[.,]\d+)?)$")
COND_HEAD = re.compile(
    rf"L\s*([≤≥])\s*(\d+(?:[.,]\d+)?)\s*mm\s+Head\s*{ORD}\s*(\d+(?:[.,]\d+)?)\s*mm"
)
DRIVE_LINE = re.compile(r"^T\d{2}$")
SD_LINE = re.compile(r"^min\.\s*(\d+(?:[.,]\d+)?)\s*mm$")


def num(s: str) -> float:
    return float(s.replace(",", "."))


def _name_number(name: str) -> float | None:
    m = re.search(r"-(\d+(?:[.,]\d+)?)$", name.replace("×", "x"))
    return num(m[1]) if m else None


def family_header(fam: dict) -> dict | None:
    """Dimensions from the sheet header (page 1, before 'Description'); None when not clean."""
    key = fam["key"]
    if key in _headers:
        return _headers[key]
    out = None
    r = _retriever() if _retriever else None
    if r is not None:
        chunk = next(
            (
                c
                for c in r.chunks
                if c["file"] == fam["file"]
                and c.get("page") == 1
                and not c.get("table")
                and c["text"].startswith(fam["name"])
            ),
            None,
        )
        if chunk:
            out = _parse_header(fam, chunk)
    _headers[key] = out
    return out


def _parse_header(fam: dict, chunk: dict) -> dict | None:
    text = chunk["text"]
    head, sep, _ = text.partition("\nDescription")
    if not sep:
        return None
    lines = [ln.strip() for ln in head.split("\n")[1:] if ln.strip()]
    diams = [num(m[1]) for ln in lines if (m := DIAM_LINE.match(ln))]
    cond = [(m[1], num(m[2]), num(m[3])) for m in COND_HEAD.finditer(head)]
    drive = next((ln for ln in lines if DRIVE_LINE.match(ln)), None)
    desc = text[len(head) :].lower()
    folder = fam.get("folder", "")
    base = {"chunk_id": chunk["id"], "page": 1, "text": text}
    if "Fasteners" in folder:
        want = _name_number(fam["name"])
        if not diams or want is None or abs(diams[0] - want) > 1e-6:
            return None
        return {
            "kind": "fastener",
            "diameter": diams[0],
            "head": diams[1] if len(diams) > 1 and diams[1] > diams[0] else None,
            "head_cond": cond,
            "drive": drive,
            "tip": "self-drilling" if "self-drilling" in desc else None,
            **base,
        }
    if "Sleeves" in folder and len(diams) == 2 and not cond and diams[0] != diams[1]:
        return {
            "kind": "sleeve",
            "diameter": min(diams),
            "head": max(diams),
            "head_cond": [],
            "drive": None,
            "tip": None,
            **base,
        }
    return None


def _setting_depths(text: str) -> dict[str, float]:
    """Minimum setting depth per substrate; only when the value count equals the substrate count."""
    lines = [ln.strip() for ln in text.split("\n")]
    try:
        a = lines.index("Substrate") + 1
        b = lines.index("Substrate quality")
        s = lines.index("Setting depth (SD)") + 1
    except ValueError:
        return {}
    subs = [re.sub(r"\*+$", "", x).strip().lower() for x in lines[a:b] if x]
    vals = []
    for ln in lines[s:]:
        m = SD_LINE.match(ln)
        if not m:
            break
        vals.append(num(m[1]))
    return dict(zip(subs, vals)) if subs and len(subs) == len(vals) else {}


def _ref(fam: dict, chunk_id: str, page: int | None, highlight: str) -> dict:
    return {
        "chunk_id": chunk_id,
        "page": page,
        "title": fam["title"],
        "file": fam["file"],
        "locator": f"p. {page}" if page else "",
        "highlight": highlight,
    }


def spec_for(fam: dict, variant: dict) -> dict | None:
    hd = family_header(fam)
    if hd is None:
        return None
    length = variant["length"]
    d = hd["diameter"]
    head = hd["head"]
    if head is None:
        for op, lim, val in hd["head_cond"]:
            if (op == "≤" and length <= lim) or (op == "≥" and length >= lim):
                head = val
    tl = None
    if variant.get("tl"):
        try:
            tl = num(variant["tl"])
        except ValueError:
            tl = None
    if tl is not None and tl > length:
        tl = None
    pg = variant.get("page")
    spec = {
        "kind": hd["kind"],
        "code": variant["code"],
        "family": fam["name"],
        "title": fam["title"],
        "version": fam.get("version"),
        "length": {
            "value": length,
            "ref": _ref(fam, variant["chunk_id"], pg, variant["code"]),
        },
        "diameter": {"value": d, "ref": _ref(fam, hd["chunk_id"], 1, f"Ø {d:g}")},
        "head": {"value": head, "ref": _ref(fam, hd["chunk_id"], 1, f"Ø {head:g}")}
        if head
        else None,
        "thread_length": {
            "value": tl,
            "ref": _ref(fam, variant["chunk_id"], pg, variant["code"]),
        }
        if tl
        else None,
        "drive": hd["drive"],
        "tip": hd["tip"],
        "buildup": None,
    }
    return spec


class SpecRequest(BaseModel):
    texts: list[str]


DECK = (
    ("aerated concrete", SUBSTRATE_WORDS[0][1]),
    ("concrete", SUBSTRATE_WORDS[1][1]),
    ("timber", SUBSTRATE_WORDS[2][1]),
    ("steel", r"steel|stahl|trapez|acier|acciaio|lamiera"),
)
INSUL = r"(?:insulation|insulating|d[äa]mm\w*|isolation|isolant\w*|isolamento|PIR|PUR|EPS|XPS|mineral wool|steinwolle)"
INS_RES = (
    re.compile(
        rf"{INSUL}\s*(?:thickness\s*|dicke\s*)?(?:of|is|=|:|von|de|di)?\s*(\d{{2,3}})\s*mm",
        re.I,
    ),
    re.compile(rf"(\d{{2,3}})\s*mm\s*(?:of\s+|dicke[rn]?\s+)?{INSUL}", re.I),
)
MEM_RE = re.compile(
    r"(\d(?:[.,]\d)?)\s*mm\s*(?:thick\s+)?(?:membrane|membran\w*|FPO|PVC|TPO|EPDM|bahn\w*)",
    re.I,
)


def _buildup(text: str, fam: dict, spec: dict) -> dict | None:
    ins = {int(m[1]) for rx in INS_RES for m in rx.finditer(text)}
    if len(ins) != 1:
        return None
    mem = {num(m[1]) for m in MEM_RE.finditer(text) if num(m[1]) <= 4}
    deck = next((name for name, rx in DECK if re.search(rx, text, re.I)), None)
    hd = family_header(fam)
    sd = None
    if deck and hd:
        depths = _setting_depths(hd["text"])
        hit = next(
            (
                s
                for s in depths
                if deck in s and not (deck == "concrete" and "aerated" in s)
            ),
            None,
        )
        if hit:
            sd = {
                "value": depths[hit],
                "substrate": hit,
                "ref": _ref(fam, hd["chunk_id"], 1, "Setting depth (SD)"),
            }
    return {
        "insulation": ins.pop(),
        "membrane": mem.pop() if len(mem) == 1 else None,
        "deck": deck,
        "setting_depth": sd,
    }


@router.post("/spec")
def spec(req: SpecRequest) -> dict:
    """Parametric spec when the first text that names a variant names exactly one existing variant."""
    r = _retriever() if _retriever else None
    cat = load_catalogue(r) if r is not None else None
    if cat is None:
        return {"spec": None}
    for text in req.texts:
        claims = cat.variant_claims(text[:6000])
        found = {(f["key"], ln) for f, ln, _ in claims}
        if not found:
            continue
        if len(found) != 1:
            return {"spec": None}
        fam, length, _ = claims[0]
        v = next((x for x in fam["variants"] if abs(x["length"] - length) < 1e-6), None)
        s = spec_for(fam, v) if v else None
        if s is not None:
            s["buildup"] = _buildup(" ".join(req.texts), fam, s)
        return {"spec": s}
    return {"spec": None}
