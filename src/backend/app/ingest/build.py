import hashlib
import json
import os
import re
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path

from ..config import doc_roots, index_dir
from ..textnorm import fix_mojibake
from . import vision
from .docmeta import build_meta
from .parsers import Skipped, meta_from_filename, parse_file, split_text

CACHE_VERSION = hashlib.sha1(
    b"".join(
        (Path(__file__).parent / n).read_bytes() for n in ("parsers.py", "build.py", "tables.py", "docmeta.py")
    )
    + (Path(__file__).parents[1] / "textnorm.py").read_bytes()
).hexdigest()[:10]

VISION_WORKERS = 4
VISION_BUDGET = float(os.getenv("SFS_VISION_BUDGET", "900"))  # seconds in which the ingest may start new vision calls
META_KEYS = ("doc_type", "product_codes", "version_date", "language_group_id")


def doc_id_for(rel: str, source: str = "bundled") -> str:
    key = rel if source == "bundled" else f"{source}:{rel}"
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:8]


def make_chunks(
    doc_id: str,
    rel: str,
    source: str,
    kind: str,
    meta: dict,
    units: list[dict],
    **extra,
) -> list[dict]:
    return [
        {
            "id": f"{doc_id}-{i}",
            "doc_id": doc_id,
            "file": rel,
            "source": source,
            "title": fix_mojibake(meta["title"]),
            "doc_lang": meta["doc_lang"],
            "version": meta["version"],
            "kind": kind,
            "locator": u["locator"],
            "page": u["page"],
            "text": u["text"],
            **{k: meta[k] for k in META_KEYS if meta.get(k) is not None},
            **{k: u[k] for k in ("heading", "table") if u.get(k)},
            **extra,
        }
        for i, u in enumerate(units)
    ]


def process_file(args: tuple) -> dict:
    """Worker: parse one file (cached by mtime and size). Never raises."""
    abs_path, rel, cache_dir, source = args
    p = Path(abs_path)
    doc_id = doc_id_for(rel, source)
    base = {"file": rel, "source": source, "doc_id": doc_id, "abs": abs_path}
    from ..models3d import MODEL_EXT, register as register_model  # lazy: models3d imports this package

    if p.suffix.lower() in MODEL_EXT:
        return {**base, "ok": True, "kind": "model3d", "chunks": [], "model": register_model(rel, abs_path)}
    try:
        st = p.stat()
        stamp = [CACHE_VERSION, st.st_mtime_ns, st.st_size]
        cache = Path(cache_dir) / f"{doc_id}.json"
        if cache.exists():
            try:
                c = json.loads(cache.read_text(encoding="utf-8"))
                if c.get("stamp") == stamp:
                    return {**base, **c["result"]}
            except (OSError, ValueError):
                pass
        kind, meta, units = parse_file(p, rel)
        result = {
            "ok": True,
            "kind": kind,
            "chunks": make_chunks(doc_id, rel, source, kind, meta, units),
        }
        cache.write_text(
            json.dumps({"stamp": stamp, "result": result}), encoding="utf-8"
        )
        return {**base, **result}
    except Skipped as e:
        return {
            **base,
            "ok": False,
            "skipped": True,
            "kind": e.kind,
            "reason": e.reason,
            "vision": e.vision,
        }
    except Exception as e:  # noqa: BLE001 - one broken file must not stop the build
        return {**base, "ok": False, "reason": f"{type(e).__name__}: {str(e)[:200]}"}


def vision_meta(rel: str) -> dict:
    meta = meta_from_filename(Path(rel))
    parts = Path(rel).parts
    if len(parts) > 1:
        meta["title"] = f"{parts[0]} / {meta['title']}"
    meta.update(build_meta(rel, "image", meta, ""))
    return meta


def process_vision(r: dict, llm, cache_dir: Path, deadline: float | None = None) -> dict:
    """Transcribe an image or scanned PDF through Apertus. Never raises."""
    rel, source, doc_id, kind = r["file"], r["source"], r["doc_id"], r["kind"]
    base = {
        "file": rel,
        "source": source,
        "doc_id": doc_id,
        "abs": r["abs"],
        "kind": kind,
    }
    try:
        status: dict = {}
        full = vision.transcribe_full(llm, Path(r["abs"]), doc_id, cache_dir, deadline, status)
        units = []
        for pg in full:
            page, text = pg["page"], pg["text"]
            for part in split_text(text):
                units.append(
                    {
                        "locator": f"p. {page}" if page else "image",
                        "page": page,
                        "text": part,
                    }
                )
        if not units:
            if not status.get("complete", True):
                return {**base, "ok": False, "pending": True, "reason": "vision time budget used up, continues on the next ingest"}
            return {**base, "ok": False, "reason": "vision returned no text"}
        extra = {"via": "apertus-vision"}
        uncertain = [t for pg in full for t in pg["uncertain"]]
        possible = {k: v for pg in full for k, v in pg["possible"].items()}
        extra["reader"] = "docling" if any(pg.get("reader") == "docling" for pg in full) else "apertus"
        if uncertain:
            extra["uncertain_numbers"] = uncertain
        if possible:
            extra["possible_match"] = possible
        if kind == "pdf":
            extra["ocr"] = True
        if not status.get("complete", True):
            extra["partial"] = True
        return {
            **base,
            "ok": True,
            "via": "apertus-vision",
            "chunks": make_chunks(
                doc_id, rel, source, kind, vision_meta(rel), units, **extra
            ),
        }
    except Exception as e:  # noqa: BLE001 - reported as a failed file
        return {
            **base,
            "ok": False,
            "reason": f"vision failed: {type(e).__name__}: {str(e)[:160]}",
        }


def list_files(root: Path) -> list[Path]:
    """All files below root, ignoring dot-folders (e.g. .ts-cache), dot-files and Office lock files."""
    return sorted(
        p
        for p in root.rglob("*")
        if p.is_file()
        and not p.name.startswith("~$")
        and not any(part.startswith(".") for part in p.relative_to(root).parts)
    )


def seed_caches(seed: Path, out: Path) -> int:
    """Copy missing vision/Docling cache entries from a seed directory (SFS_SEED_CACHE_DIR)
    into the index cache dirs. Existing entries are never overwritten; returns the number copied."""
    n = 0
    for src_rel, dst_rel in (("vision/by-hash", "vision_cache/by-hash"), ("docling", "docling_cache/docling")):
        src, dst = seed / src_rel, out / dst_rel
        if not src.is_dir():
            continue
        dst.mkdir(parents=True, exist_ok=True)
        for f in src.glob("*.json"):
            if not (dst / f.name).exists():
                tmp = dst / (f.name + ".tmp")
                tmp.write_bytes(f.read_bytes())
                tmp.replace(dst / f.name)
                n += 1
    return n


def build(
    docs: Path | None = None,
    out: Path | None = None,
    workers: int | None = None,
    llm=None,
    progress=None,
) -> dict:
    """Index documents. With `docs` only that directory is used, else the configured roots."""
    out = Path(out or index_dir())
    if docs is not None:
        if not Path(docs).is_dir():
            raise SystemExit(f"Documents directory not found: {docs}")
        roots = [(Path(docs), "bundled")]
    else:
        roots = [(r, s) for r, s in doc_roots() if r.is_dir()]
    seed_caches(Path(os.getenv("SFS_SEED_CACHE_DIR", "/data/cache")), out)
    found = [(p, root, source) for root, source in roots for p in list_files(root)]
    cache_dir = out / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    report = progress or (lambda **kw: None)
    jobs = [
        (str(p), p.relative_to(root).as_posix(), str(cache_dir), source)
        for p, root, source in found
    ]
    t0 = time.perf_counter()
    report(phase="parsing", done=0, total=len(jobs))
    workers = workers or min(os.cpu_count() or 2, 8)
    if workers > 1 and len(jobs) > 4:
        with ProcessPoolExecutor(workers) as ex:
            results = list(ex.map(process_file, jobs, chunksize=4))
    else:
        results = [process_file(j) for j in jobs]

    todo = [i for i, r in enumerate(results) if r.get("vision")]
    vstats = {"done": 0, "failed": 0, "pending": 0, "skipped_no_key": 0}
    if todo and llm is not None and llm.configured:
        vision.set_vocab(
            {
                n
                for r in results
                if r.get("ok") and r.get("via") != "apertus-vision"
                for c in r.get("chunks", [])
                for n in re.findall(r"(?<!\d)\d{7}(?!\d)", c["text"])
            }
        )
        report(phase="vision", done=0, total=len(todo))
        deadline = time.monotonic() + VISION_BUDGET
        with ThreadPoolExecutor(VISION_WORKERS) as ex:
            futs = {
                i: ex.submit(process_vision, results[i], llm, out / "vision_cache", deadline)
                for i in todo
            }
            for n, (i, f) in enumerate(futs.items(), 1):
                res = f.result()
                results[i] = res
                vstats["done" if res["ok"] else "pending" if res.get("pending") else "failed"] += 1
                report(phase="vision", done=n, total=len(todo))
    else:
        vstats["skipped_no_key"] = len(todo)

    n_chunks, by_kind, failed, skipped, files = 0, Counter(), [], [], []
    tmp = out / "chunks.jsonl.tmp"
    with tmp.open("w", encoding="utf-8") as f:
        for r in results:
            entry = {
                "id": r["doc_id"],
                "file": r["file"],
                "source": r["source"],
                "kind": r.get("kind"),
                "chunks": 0,
            }
            if r.get("skipped"):
                skipped.append(
                    {"file": r["file"], "kind": r["kind"], "reason": r["reason"]}
                )
                files.append({**entry, "status": "skipped", "reason": r["reason"]})
                continue
            if not r["ok"]:
                failed.append({"file": r["file"], "reason": r["reason"]})
                files.append({**entry, "status": "failed", "reason": r["reason"]})
                continue
            by_kind[r["kind"]] += 1
            for c in r["chunks"]:
                f.write(json.dumps(c, ensure_ascii=False) + "\n")
                n_chunks += 1
            files.append(
                {
                    **entry,
                    "status": "indexed",
                    "chunks": len(r["chunks"]),
                    "via": r.get("via"),
                    **r.get("model", {}),
                }
            )
    tmp.replace(out / "chunks.jsonl")
    stats = {
        "files_total": len(found),
        "files_indexed": len(found) - len(failed) - len(skipped),
        "files_skipped": len(skipped),
        "skipped_by_kind": dict(Counter(s["kind"] for s in skipped)),
        "files_skipped_list": skipped,
        "files_failed": failed,
        "chunks": n_chunks,
        "by_kind": dict(by_kind),
        "vision": vstats,
        "build_seconds": round(time.perf_counter() - t0, 1),
    }
    (out / "stats.json").write_text(
        json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    (out / "files.json").write_text(
        json.dumps(files, ensure_ascii=False), encoding="utf-8"
    )
    (out / "bm25.pkl").unlink(missing_ok=True)
    return stats
