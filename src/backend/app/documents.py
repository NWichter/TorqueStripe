import json
import re
import secrets
import shutil
import threading
import time
import zipfile
from pathlib import Path, PurePosixPath

from fastapi import APIRouter, Header, HTTPException, Request, UploadFile

from .config import admin_token, index_dir, upload_dir
from .models3d import MAX_MODEL_BYTES, MODEL_EXT
from .textnorm import fix_mojibake

ALLOWED_EXT = {
    ".pdf",
    ".docx",
    ".xlsx",
    ".pptx",
    ".txt",
    ".srt",
    ".jpg",
    ".jpeg",
    ".png",
    *MODEL_EXT,
}
MAX_TOTAL_BYTES = 2 * 1024**3
MAX_ZIP_ENTRIES = 20000

router = APIRouter()
_job_lock = threading.Lock()
_status: dict = {
    "state": "idle",
    "phase": None,
    "done": 0,
    "total": 0,
    "message": "",
    "stats": None,
}
_on_done = None
_make_llm = None


def configure(on_done, make_llm) -> None:
    global _on_done, _make_llm
    _on_done, _make_llm = on_done, make_llm


def require_token(x_admin_token: str | None) -> None:
    expected = admin_token()
    if not expected:
        raise HTTPException(
            403, "Uploads are disabled (ADMIN_TOKEN is not set on the server)."
        )
    if not x_admin_token or not secrets.compare_digest(x_admin_token, expected):
        raise HTTPException(401, "Invalid admin token.")


def safe_rel(name: str) -> PurePosixPath:
    """Relative path without traversal; raises ValueError for anything unsafe."""
    name = name.replace("\\", "/")
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise ValueError(f"absolute path in archive: {name}")
    parts = []
    for part in name.split("/"):
        if part in ("", "."):
            continue
        if part == ".." or "\x00" in part:
            raise ValueError(f"path traversal in archive: {name}")
        parts.append(re.sub(r'[<>:"|?*\x00-\x1f]', "_", part).strip() or "_")
    if not parts:
        raise ValueError("empty path")
    return PurePosixPath(*parts)


def zip_name(info: zipfile.ZipInfo) -> str:
    """Entry name; without the UTF-8 flag zipfile guessed cp437, so recover UTF-8 names from that."""
    if info.flag_bits & 0x800:
        return info.filename
    try:
        return info.filename.encode("cp437").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return info.filename


def extract_zip(zpath: Path, dest: Path, budget: int) -> tuple[list[str], int]:
    """Extract allowed files; the whole archive is rejected if any entry escapes `dest`."""
    saved, used = [], 0
    dest = dest.resolve()
    with zipfile.ZipFile(zpath) as z:
        infos = z.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            raise ValueError("too many entries in archive")
        plan = []
        for info in infos:
            if info.is_dir():
                continue
            rel = safe_rel(zip_name(info))
            target = (dest / rel).resolve()
            if dest != target and dest not in target.parents:
                raise ValueError(f"path traversal in archive: {info.filename}")
            if (
                rel.name.startswith(("~$", "."))
                or rel.suffix.lower() not in ALLOWED_EXT
            ):
                continue
            if rel.suffix.lower() in MODEL_EXT and info.file_size > MAX_MODEL_BYTES:
                raise ValueError(f"3D model larger than 50 MB: {rel.name}")
            plan.append((info, target, rel))
        if sum(i.file_size for i, _, _ in plan) > budget:
            raise ValueError("archive is too large")
        for info, target, rel in plan:
            target.parent.mkdir(parents=True, exist_ok=True)
            with z.open(info) as src, target.open("wb") as out:
                shutil.copyfileobj(src, out, 1 << 20)
            used += info.file_size
            saved.append(rel.as_posix())
    return saved, used


def progress(**kw) -> None:
    _status.update(kw)


def run_ingest() -> bool:
    """Start a background ingest; False if one is already running."""
    if not _job_lock.acquire(blocking=False):
        return False
    _status.update(
        state="running",
        phase="starting",
        done=0,
        total=0,
        message="",
        stats=None,
        started=time.time(),
    )

    def work() -> None:
        from .ingest import build

        try:
            stats = build(
                workers=1, llm=_make_llm() if _make_llm else None, progress=progress
            )
            _status.update(
                state="done",
                stats={
                    k: stats[k]
                    for k in ("files_total", "files_indexed", "chunks", "vision")
                },
            )
        except BaseException as e:  # noqa: BLE001 - surfaced through the status endpoint
            _status.update(state="error", message=str(e) or type(e).__name__)
        finally:
            _status["finished"] = time.time()
            if _on_done:
                _on_done()
            _job_lock.release()

    threading.Thread(target=work, daemon=True).start()
    return True


@router.get("/api/ingest/status")
def ingest_status() -> dict:
    return dict(_status)


def is_admin(x_admin_token: str | None) -> bool:
    expected = admin_token()
    return bool(expected and x_admin_token and secrets.compare_digest(x_admin_token, expected))


@router.get("/api/documents")
def list_documents(x_admin_token: str | None = Header(None)) -> dict:
    """Counts for everyone; the file list only with the admin token."""
    p = index_dir() / "files.json"
    try:
        files = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        files = []
    counts: dict = {"total": len(files)}
    for key in ("source", "kind", "status"):
        c: dict[str, int] = {}
        for f in files:
            c[str(f.get(key))] = c.get(str(f.get(key)), 0) + 1
        counts[f"by_{key}"] = dict(sorted(c.items()))
    counts["vision"] = sum(1 for f in files if f.get("via") == "apertus-vision")
    out: dict = {"counts": counts, "ingest": dict(_status), "admin": False}
    if is_admin(x_admin_token):
        out["admin"] = True
        out["documents"] = [{**f, "file": fix_mojibake(f.get("file", ""))} for f in files]
    return out


@router.post("/api/documents")
def upload_documents(
    request: Request, files: list[UploadFile], x_admin_token: str | None = Header(None)
) -> dict:
    require_token(x_admin_token)
    declared = int(request.headers.get("content-length") or 0)
    if declared > MAX_TOTAL_BYTES + (1 << 20):
        raise HTTPException(413, "Upload is larger than 2 GB.")
    if _status["state"] == "running":
        raise HTTPException(
            409, "An ingest is already running. Try again when it has finished."
        )
    root = upload_dir()
    root.mkdir(parents=True, exist_ok=True)
    budget, saved, rejected = MAX_TOTAL_BYTES, [], []
    for f in files:
        name = PurePosixPath((f.filename or "").replace("\\", "/")).name
        ext = Path(name).suffix.lower()
        if not name or name.startswith(("~$", ".")):
            continue
        try:
            rel = safe_rel(name)
        except ValueError as e:
            raise HTTPException(400, str(e)) from e
        if ext == ".zip":
            tmp = root / f".upload-{secrets.token_hex(4)}.zip"
            try:
                budget = _copy(f, tmp, budget)
                try:
                    got, _ = extract_zip(tmp, root / Path(name).stem, budget)
                except (ValueError, zipfile.BadZipFile) as e:
                    raise HTTPException(400, f"{name}: {e}") from e
                saved += [f"{Path(name).stem}/{g}" for g in got]
            finally:
                tmp.unlink(missing_ok=True)
        elif ext in ALLOWED_EXT:
            budget = _copy(
                f, root / rel.name, budget, MAX_MODEL_BYTES if ext in MODEL_EXT else None
            )
            saved.append(rel.name)
        else:
            rejected.append(name)
    if not saved:
        raise HTTPException(
            400, f"No supported files in the upload. Rejected: {rejected}"
        )
    started = run_ingest()
    return {"saved": saved, "rejected": rejected, "ingest_started": started}


def _copy(f: UploadFile, dest: Path, budget: int, limit: int | None = None) -> int:
    size = 0
    with dest.open("wb") as out:
        while chunk := f.file.read(1 << 20):
            budget -= len(chunk)
            size += len(chunk)
            if limit is not None and size > limit:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(413, "A 3D model is larger than 50 MB.")
            if budget < 0:
                out.close()
                dest.unlink(missing_ok=True)
                raise HTTPException(413, "Upload is larger than 2 GB.")
            out.write(chunk)
    return budget


@router.delete("/api/documents/{doc_id}")
def delete_document(doc_id: str, x_admin_token: str | None = Header(None)) -> dict:
    require_token(x_admin_token)
    if _status["state"] == "running":
        raise HTTPException(
            409, "An ingest is running. Try again when it has finished."
        )
    try:
        files = json.loads((index_dir() / "files.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        files = []
    doc = next((d for d in files if d["id"] == doc_id), None)
    if doc is None:
        raise HTTPException(404, "Unknown document.")
    if doc["source"] != "uploaded":
        raise HTTPException(403, "Only uploaded documents can be deleted.")
    root = upload_dir().resolve()
    target = (root / doc["file"]).resolve()
    if root not in target.parents:
        raise HTTPException(400, "Invalid path.")
    target.unlink(missing_ok=True)
    for sub in ("cache", "vision_cache"):
        (index_dir() / sub / f"{doc_id}.json").unlink(missing_ok=True)
    parent = target.parent
    while parent != root and parent.is_dir() and not any(parent.iterdir()):
        parent.rmdir()
        parent = parent.parent
    run_ingest()
    return {"deleted": doc["file"]}
