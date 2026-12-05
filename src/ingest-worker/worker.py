"""One-shot ingest worker: Docling (layout, tables, RapidOCR) for images and scanned PDFs.

Writes one JSON per file into <cache>/docling/<sha256-prefix>.<PIPELINE>.json. The backend ingest reads
these files; without them it reads the images with Apertus alone. Run it, let it exit, re-run the ingest.

    python worker.py --docs /data/docs --cache /data/index/docling_cache
"""

import argparse
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "2")

PIPELINE = "docling-1"
IMAGE_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp", ".webp"}
MAX_SIDE = 1600
MAX_PAGES = 80
PROBE_SIDE = 1000
MIN_ALNUM = 12  # below this a first pass counts as "no text" and rotations are tried


def file_hash(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()[:20]


def cache_path(cache: Path, p: Path) -> Path:
    return cache / "docling" / f"{file_hash(p)}.{PIPELINE}.json"


def is_scan(p: Path) -> bool:
    if p.suffix.lower() in IMAGE_EXT:
        return True
    if p.suffix.lower() != ".pdf":
        return False
    import pymupdf

    try:
        with pymupdf.open(p) as doc:
            return not any(page.get_text().strip() for page in doc)  # same rule as the backend: no text layer at all
    except Exception:  # noqa: BLE001
        return False


def alnum(s: str) -> int:
    return len(re.findall(r"[A-Za-z0-9]", s))


def make_converter():
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, RapidOcrOptions, TableFormerMode
    from docling.document_converter import DocumentConverter, ImageFormatOption, PdfFormatOption

    po = PdfPipelineOptions()
    po.do_ocr = True
    po.do_table_structure = True
    po.table_structure_options.mode = TableFormerMode.FAST
    po.accelerator_options.num_threads = int(os.environ.get("OMP_NUM_THREADS", "2"))
    po.ocr_options = RapidOcrOptions(force_full_page_ocr=True)
    return DocumentConverter(
        format_options={
            InputFormat.IMAGE: ImageFormatOption(pipeline_options=po),
            InputFormat.PDF: PdfFormatOption(pipeline_options=po),
        }
    )


def convert_image(conv, p: Path, tmp: Path) -> tuple[str, int]:
    """Returns (markdown, clockwise rotation applied). When the first pass finds no text, 90/270/180 degrees are
    probed on a small copy; a rotation that yields text is then read again at full size."""
    from PIL import Image, ImageOps

    Image.MAX_IMAGE_PIXELS = None
    im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
    im.thumbnail((MAX_SIDE, MAX_SIDE))
    q = tmp / f"cur-{os.getpid()}.jpg"

    def read(img, rot: int) -> str:
        (img if rot == 0 else img.rotate(-rot, expand=True)).save(q, quality=92)
        return conv.convert(str(q)).document.export_to_markdown()

    md = read(im, 0)
    if alnum(md) >= MIN_ALNUM:
        return md, 0
    small = im.copy()
    small.thumbnail((PROBE_SIDE, PROBE_SIDE))
    for rot in (90, 270, 180):
        if alnum(read(small, rot)) >= MIN_ALNUM:
            return read(im, rot), rot
    return md, 0


def convert_pdf(conv, p: Path, max_pages: int) -> dict[str, str]:
    doc = conv.convert(str(p), page_range=(1, max_pages)).document
    return {str(n): doc.export_to_markdown(page_no=n) for n in sorted(doc.pages)}


def versions() -> dict:
    from importlib.metadata import version

    out = {}
    for n in ("docling", "docling-core", "docling-ibm-models", "rapidocr", "onnxruntime", "torch"):
        try:
            out[n] = version(n)
        except Exception:  # noqa: BLE001
            pass
    return out


def run(docs: Path, cache: Path, only: str = "", max_pages: int = MAX_PAGES, force: bool = False, shard: str = "0/1") -> dict:
    (cache / "docling").mkdir(parents=True, exist_ok=True)
    tmp = cache / "tmp"
    tmp.mkdir(exist_ok=True)
    files = [p for p in sorted(docs.rglob("*")) if p.is_file() and not p.name.startswith(("~$", ".")) and only in p.as_posix()]
    todo = [p for p in files if (force or not cache_path(cache, p).exists()) and is_scan(p)]
    k, n = (int(x) for x in shard.split("/"))
    todo = todo[k::n]
    print(f"{len(todo)} of {len(files)} files to read (shard {shard})", flush=True)
    conv = make_converter() if todo else None
    stats = {"done": 0, "failed": 0, "seconds": 0.0}
    for p in todo:
        if not force and cache_path(cache, p).exists():
            continue
        t = time.time()
        rel = p.relative_to(docs).as_posix()
        try:
            if p.suffix.lower() == ".pdf":
                pages, rot = convert_pdf(conv, p, max_pages), 0
            else:
                md, rot = convert_image(conv, p, tmp)
                pages = {"0": md}
            out = {"pipeline": PIPELINE, "file": rel, "rotation": rot, "pages": pages, "versions": versions(),
                   "seconds": round(time.time() - t, 1)}
            f = cache_path(cache, p)
            f.with_suffix(".tmp").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
            f.with_suffix(".tmp").replace(f)
            stats["done"] += 1
            print(f"ok {rel} {out['seconds']}s rot={rot}", flush=True)
        except Exception as e:  # noqa: BLE001 - one broken file must not stop the run
            stats["failed"] += 1
            print(f"FAILED {rel}: {type(e).__name__}: {str(e)[:160]}", flush=True)
        stats["seconds"] += time.time() - t
    return stats


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--docs", required=True)
    ap.add_argument("--cache", required=True)
    ap.add_argument("--only", default="", help="only files whose path contains this text")
    ap.add_argument("--max-pages", type=int, default=MAX_PAGES)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--shard", default="0/1", help="k/n: handle every n-th file, for parallel workers")
    a = ap.parse_args()
    print(json.dumps(run(Path(a.docs), Path(a.cache), a.only, a.max_pages, a.force, a.shard)))
    sys.exit(0)
