"""Transcribe images and scanned PDFs with Apertus vision (OpenAI-style image_url parts).

SFS_VISION_MODE selects the path: "v3" (default: Docling text from the ingest worker cache where it exists,
Apertus for gate, description and cross-read), "v2" (Apertus only: text gate, tiling, structured output,
second read, see vision_pipe.py) or "v1" (single transcription prompt, the first version)."""

import hashlib
import json
import os
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..config import index_dir
from . import vision_pipe as vp

MAX_SIDE = 1600
PDF_DPI = 150
MAX_PDF_PAGES = 80
PAGE_WORKERS = 4
FILE_TIMEOUT = float(os.getenv("SFS_VISION_FILE_TIMEOUT", "300"))  # seconds of model time started per file
VisionTimeout = vp.VisionTimeout
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()
PROMPT = vp.BASE_PROMPT

V1 = "v1"
CFG_V2 = vp.Cfg(
    structured=True,
    tiles=3,
    tile_gate=True,
    second="alt",
    drop_unconfirmed=True,
    snap=True,
    dpi=200,
    dverify="whole",
)
_vocab: set[str] = set()


DOCLING_PIPELINE = "docling-1"


def mode() -> str:
    m = os.getenv("SFS_VISION_MODE", "v3").strip().lower()
    return m if m in ("v1", "v2", "v3") else "v3"


def content_hash(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:20]


def docling_entry(path: Path, chash: str | None = None) -> dict | None:
    """Result of the ingest worker for this file (keyed by content hash and pipeline version), if present."""
    try:
        f = index_dir() / "docling_cache" / "docling" / f"{chash or content_hash(path)}.{DOCLING_PIPELINE}.json"
        d = json.loads(f.read_text(encoding="utf-8"))
        return d if d.get("pipeline") == DOCLING_PIPELINE else None
    except (OSError, ValueError):
        return None


def prompt_version(dl: dict | None = None) -> str:
    if mode() == "v1":
        return V1
    return CFG_V2.tag() + ("+" + DOCLING_PIPELINE if dl and mode() == "v3" else "")



def set_vocab(v: set[str]) -> None:
    """Known 7-digit material numbers from the text-layer documents, used for `possible_match`."""
    global _vocab
    _vocab = set(v)


def _jpeg(pix) -> bytes:
    return pix.tobytes("jpeg", jpg_quality=85)


def image_to_jpeg(path: Path) -> bytes:
    import pymupdf as fitz

    with fitz.open(path) as doc:
        page = doc[0]
        r = page.rect
        s = min(1.0, MAX_SIDE / max(r.width, r.height))
        return _jpeg(page.get_pixmap(matrix=fitz.Matrix(s, s), alpha=False))


def pdf_page_jpeg(doc, index: int) -> bytes:
    import pymupdf as fitz

    page = doc[index]
    r = page.rect
    s = min(PDF_DPI / 72, MAX_SIDE / max(r.width, r.height))
    return _jpeg(page.get_pixmap(matrix=fitz.Matrix(s, s), alpha=False))


def describe(llm, jpeg: bytes, deadline: float | None = None) -> str:
    """Version 1: one transcription prompt for the whole image."""
    return vp.ask(llm, jpeg, PROMPT, vp.Stats(deadline=deadline))


def _load(cache: Path, stamp: list) -> dict:
    try:
        c = json.loads(cache.read_text(encoding="utf-8"))
        if c.get("stamp") == stamp:
            return c["pages"]
    except (OSError, ValueError, KeyError):
        pass
    return {}


def _page_v2(llm, im, dtext: str | None = None, deadline: float | None = None) -> dict:
    st = vp.Stats(deadline=deadline)
    res = vp.read_page(llm, im, CFG_V2, st, _vocab, dtext)
    return {
        "text": vp.render_text(res),
        "uncertain": res.get("uncertain", []),
        "possible": res.get("possible", {}),
        "unconfirmed": res.get("unconfirmed", []),
        "alt": res.get("alt", {}),
        "reader": res.get("reader", "apertus"),
        "calls": st.calls,
    }


def _entry(v) -> dict:
    return v if isinstance(v, dict) else {"text": v}


def _legacy_pages(cache_root: Path, doc_id: str) -> dict:
    """Pages of the first (v1) cache, keyed by document id: a stopgap while the new reading is not done."""
    try:
        c = json.loads((cache_root / f"{doc_id}.json").read_text(encoding="utf-8"))
        return {k: {"text": v if isinstance(v, str) else v.get("text", ""), "reader": "apertus-v1"} for k, v in c["pages"].items()}
    except (OSError, ValueError, KeyError, AttributeError):
        return {}


def transcribe_full(
    llm,
    path: Path,
    doc_id: str,
    cache_root: Path,
    deadline: float | None = None,
    status: dict | None = None,
) -> list[dict]:
    """Returns [{page, text, uncertain, possible, unconfirmed, alt, reader}].

    The cache is keyed by file content and reading version, so renamed or touched files and identical copies
    cost nothing. `deadline` (time.monotonic) and SFS_VISION_FILE_TIMEOUT stop new model calls; pages read so
    far stay cached and `status["complete"]` is False, so the next ingest continues where this one stopped."""
    chash = content_hash(path)
    dl = docling_entry(path, chash) if mode() == "v3" else None
    stamp = [prompt_version(dl), chash]
    d = cache_root / "by-hash"
    d.mkdir(parents=True, exist_ok=True)
    cache = d / f"{chash}.json"
    with _locks_guard:
        lock = _locks.setdefault(chash, threading.Lock())
    own = time.monotonic() + FILE_TIMEOUT
    dead = own if deadline is None else min(deadline, own)
    v2 = mode() != "v1"
    dpages = (dl or {}).get("pages", {})
    rot = int((dl or {}).get("rotation") or 0)
    complete = True

    with lock:
        pages = _load(cache, stamp)
        wlock = threading.Lock()

        def save() -> None:
            with wlock:
                tmp = cache.with_suffix(".tmp")
                tmp.write_text(json.dumps({"stamp": stamp, "pages": pages}, ensure_ascii=False), encoding="utf-8")
                tmp.replace(cache)

        def read(key: str, im_v2, jpeg_v1) -> None:
            if key not in pages:
                if v2:
                    pages[key] = _page_v2(llm, im_v2(), dpages.get(key) if dl else None, dead)
                else:
                    pages[key] = {"text": describe(llm, jpeg_v1(), dead)}
                save()

        try:
            if path.suffix.lower() == ".pdf":
                import pymupdf as fitz

                with fitz.open(path) as doc:
                    n = min(len(doc), MAX_PDF_PAGES)
                    todo = [i for i in range(n) if str(i + 1) not in pages]

                    def one(job) -> None:
                        i, img = job
                        read(str(i + 1), lambda: img, lambda: img)

                    # PyMuPDF documents are not thread safe: render a batch here, read it in parallel
                    with ThreadPoolExecutor(PAGE_WORKERS) as ex:
                        for b in range(0, len(todo), PAGE_WORKERS):
                            if time.monotonic() > dead:
                                raise VisionTimeout("vision time budget used up")
                            batch = todo[b : b + PAGE_WORKERS]
                            jobs = [
                                (i, vp.render_pdf_page(doc, i, CFG_V2.dpi) if v2 else pdf_page_jpeg(doc, i))
                                for i in batch
                            ]
                            list(ex.map(one, jobs))
            else:
                read("0", lambda: vp.rotate(vp.load_image(path), rot), lambda: image_to_jpeg(path))
        except VisionTimeout:
            complete = False
        items = [(None if k == "0" else int(k), _entry(v)) for k, v in pages.items()]
        if not complete and not items:
            items = [(None if k == "0" else int(k), e) for k, e in _legacy_pages(cache_root, doc_id).items()]
    if status is not None:
        status["complete"] = complete
    return [
        {
            "page": p,
            "text": e["text"],
            "uncertain": e.get("uncertain", []),
            "possible": e.get("possible", {}),
            "unconfirmed": e.get("unconfirmed", []),
            "alt": e.get("alt", {}),
            "reader": e.get("reader", "apertus"),
        }
        for p, e in sorted(items, key=lambda x: x[0] or 0)
        if e.get("text")
    ]
