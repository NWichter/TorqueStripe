"""Batch endpoints: parse a question list, run it through the same pipeline as /api/ask, download answer files."""

import ipaddress
import json
import os
import re
import secrets
import socket
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import unquote, urljoin, urlparse

import httpx
from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field

from . import answer as answer_mod
from . import qlog
from . import batchio
from .config import index_dir
from .llm import LLMError
from .ratelimit import client_ip

router = APIRouter()
_get: dict[str, Callable] = {}

MAX_QUESTIONS = 200
MAX_QUESTION_CHARS = 2000
MAX_BYTES = 2 * 1024 * 1024
FETCH_TIMEOUT = 15
MAX_REDIRECTS = 3
RETRIES = 3
CONCURRENCY = 2
KEEP_JOBS = 100


def configure(retriever: Callable, llm: Callable, translator: Callable) -> None:
    _get.update(retriever=retriever, llm=llm, translator=translator)


# ---- URL fetching with SSRF guard ------------------------------------------


def check_url(url: str) -> str:
    """Raise HTTPException unless url is http(s) and every resolved address is public."""
    u = urlparse(url.strip())
    if u.scheme not in ("http", "https") or not u.hostname:
        raise HTTPException(422, "Only http(s) URLs are allowed.")
    if u.username or u.password:
        raise HTTPException(422, "URLs with credentials are not allowed.")
    try:
        infos = socket.getaddrinfo(
            u.hostname,
            u.port or (443 if u.scheme == "https" else 80),
            type=socket.SOCK_STREAM,
        )
    except socket.gaierror as e:
        raise HTTPException(422, f"Cannot resolve host: {u.hostname}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if getattr(ip, "ipv4_mapped", None):
            ip = ip.ipv4_mapped
        if not ip.is_global:
            raise HTTPException(
                422, "This address is not allowed (internal or private network)."
            )
    return u.geturl()


def _share_rewrite(url: str) -> str:
    """Turn Google Drive / Docs share links into direct download links."""
    m = re.match(r"https://drive\.google\.com/file/d/([\w-]+)", url)
    if m:
        return f"https://drive.google.com/uc?export=download&id={m.group(1)}"
    m = re.match(r"https://docs\.google\.com/spreadsheets/d/([\w-]+)", url)
    if m:
        return f"https://docs.google.com/spreadsheets/d/{m.group(1)}/export?format=csv"
    return url


def fetch_url(url: str) -> tuple[bytes, str, str]:
    """Return (body, filename, content_type). Guards scheme, private IPs, size and time."""
    url = check_url(_share_rewrite(url))
    deadline = time.monotonic() + FETCH_TIMEOUT
    with httpx.Client(
        follow_redirects=False,
        timeout=FETCH_TIMEOUT,
        headers={"User-Agent": "TorqueStripe-batch/1"},
    ) as c:
        for _ in range(MAX_REDIRECTS + 1):
            try:
                with c.stream("GET", url) as r:
                    if r.status_code in (301, 302, 303, 307, 308) and r.headers.get(
                        "location"
                    ):
                        url = check_url(urljoin(url, r.headers["location"]))
                        continue
                    if r.status_code != 200:
                        raise HTTPException(
                            422, f"The URL answered with HTTP {r.status_code}."
                        )
                    if int(r.headers.get("content-length") or 0) > MAX_BYTES:
                        raise HTTPException(413, "The file is larger than 2 MB.")
                    buf = bytearray()
                    for chunk in r.iter_bytes():
                        buf += chunk
                        if len(buf) > MAX_BYTES:
                            raise HTTPException(413, "The file is larger than 2 MB.")
                        if time.monotonic() > deadline:
                            raise HTTPException(
                                504, "The download took longer than 15 s."
                            )
                    cd = r.headers.get("content-disposition", "")
                    m = re.search(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)", cd)
                    name = (
                        unquote(m.group(1))
                        if m
                        else unquote(urlparse(url).path.rsplit("/", 1)[-1])
                    )
                    return bytes(buf), name, r.headers.get("content-type", "")
            except httpx.TimeoutException as e:
                raise HTTPException(504, "The URL did not answer within 15 s.") from e
            except httpx.HTTPError as e:
                raise HTTPException(
                    422, f"Cannot fetch the URL: {type(e).__name__}"
                ) from e
    raise HTTPException(422, "Too many redirects.")


# ---- parsing ----------------------------------------------------------------


def _keep_source(raw: bytes) -> str:
    token = secrets.token_hex(8)
    with _lock:
        _sources[token] = raw
        while len(_sources) > 20:
            del _sources[next(iter(_sources))]
    return token


def _finish_parse(rows: list[dict], suffix: str, raw: bytes = b"") -> dict:
    if not rows:
        raise HTTPException(422, "No questions found in the input.")
    seen: dict[str, int] = {}
    for r in rows:
        n = seen.get(r["id"], 0)
        seen[r["id"]] = n + 1
        if n:
            r["id"] = f"{r['id']}-{n + 1}"
    return {
        "questions": rows,
        "format": suffix.lstrip("."),
        "max": MAX_QUESTIONS,
        "source_token": _keep_source(raw) if suffix == ".xml" else "",
        "too_many": len(rows) > MAX_QUESTIONS,
    }


@router.post("/api/batch/parse")
async def parse(
    file: UploadFile | None = File(None),
    text: str | None = Form(None),
    url: str | None = Form(None),
) -> dict:
    try:
        if file is not None:
            data = await file.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise HTTPException(413, "The file is larger than 2 MB.")
            rows, suffix = batchio.parse_bytes(data, file.filename or "")
        elif url:
            data, name, ctype = await _run_blocking(fetch_url, url)
            suffix = None
            if "xml" in ctype and not name.lower().endswith(batchio.SUFFIXES):
                suffix = ".xml"
            rows, suffix = batchio.parse_bytes(data, name, suffix)
        elif text and text.strip():
            if len(text) > MAX_BYTES:
                raise HTTPException(413, "The text is larger than 2 MB.")
            rows, suffix = batchio.parse_text(text), ".txt"
        else:
            raise HTTPException(422, "Send a file, a URL or text.")
    except batchio.InputError as e:
        raise HTTPException(422, str(e)) from e
    return _finish_parse(rows, suffix, data if suffix == ".xml" else b"")


async def _run_blocking(fn, *a):
    import anyio

    return await anyio.to_thread.run_sync(fn, *a)


# ---- jobs -------------------------------------------------------------------

_sources: dict[str, bytes] = {}
_jobs: dict[str, dict] = {}
_active: dict[str, str] = {}
_lock = threading.Lock()
_jl = threading.RLock()


class Q(BaseModel):
    id: str = Field(max_length=100)
    question: str = Field(default="", max_length=MAX_QUESTION_CHARS)
    input_error: str = Field(default="", max_length=500)


class StartRequest(BaseModel):
    questions: list[Q]
    source_format: str = ""
    source_token: str = ""
    detail: Literal["auto", "short", "normal", "detailed"] | None = "normal"


def _dir():
    d = index_dir() / "batch"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _persist(job: dict) -> None:
    try:
        p = _dir() / f"{job['id']}.json"
        tmp = p.with_suffix(".tmp")
        with _jl:
            tmp.write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, p)
    except OSError:
        pass


def _prune() -> None:
    try:
        files = sorted(
            _dir().glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True
        )
        for p in files[KEEP_JOBS:]:
            p.unlink(missing_ok=True)
    except OSError:
        pass


def load_job(job_id: str) -> dict | None:
    with _lock:
        if job_id in _jobs:
            return _jobs[job_id]
    if not re.fullmatch(r"[0-9a-f]{12}", job_id):
        return None
    try:
        job = json.loads((_dir() / f"{job_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if job.get("state") in ("running", "queued"):
        job["state"] = "interrupted"
        for it in job["items"]:
            if it["status"] in ("queued", "running"):
                it["status"] = "error"
                it["error"] = "The server restarted before this question finished."
    return job


def _answer_one(job: dict, it: dict) -> None:
    if it.get("outcome") == "input_error":
        return
    llm = _get["llm"]()
    retriever = _get["retriever"]()
    translator = _get["translator"](llm)
    item = {"id": it["id"], "question": it["question"]}
    start_iso = batchio.now_iso()
    with _jl:
        it["status"] = "running"
        it["start_timestamp"] = start_iso
    t0 = time.perf_counter()
    res, err, retries = None, "", 0
    for attempt in range(RETRIES + 1):
        if job.get("cancel"):
            err = "Cancelled."
            break
        try:
            res = answer_mod.ask(
                it["question"], retriever, llm, translator, None, detail=job["detail"]
            )
            qlog.record(it["question"], res, "batch")
            break
        except LLMError as e:
            err = str(e)
        except Exception as e:  # noqa: BLE001 - one broken question must not stop the job
            err = f"{type(e).__name__}: {e}"
            break
        if attempt < RETRIES:
            retries += 1
            time.sleep(2 * (attempt + 1))
    row = batchio.make_row(
        item,
        res,
        time.perf_counter() - t0,
        retries,
        "" if res else err,
        start_iso,
    )
    with _jl:
        it.update(row)
        it["status"] = "done" if res else "error"


def _run_job(job: dict, ip: str) -> None:
    try:
        job["state"] = "running"
        job["started"] = time.time()
        with ThreadPoolExecutor(CONCURRENCY) as ex:
            futs = []
            for it in job["items"]:

                def work(it=it):
                    _answer_one(job, it)
                    _persist(job)

                futs.append(ex.submit(work))
            for f in futs:
                f.result()
        job["state"] = "cancelled" if job.get("cancel") else "done"
    except Exception as e:  # noqa: BLE001
        job["state"] = "error"
        job["error"] = f"{type(e).__name__}: {e}"
    finally:
        job["finished"] = time.time()
        _persist(job)
        with _lock:
            if _active.get(ip) == job["id"]:
                del _active[ip]


@router.post("/api/batch")
def start(req: StartRequest, request: Request) -> dict:
    items = [
        {
            "id": q.id.strip() or str(n),
            "question": q.question.strip(),
            "input_error": q.input_error
            or ("" if q.question.strip() else "empty question"),
        }
        for n, q in enumerate(req.questions, 1)
    ]
    if not items:
        raise HTTPException(422, "No questions.")
    if len(items) > MAX_QUESTIONS:
        raise HTTPException(
            422, f"At most {MAX_QUESTIONS} questions per job ({len(items)} sent)."
        )
    llm = _get["llm"]()
    if not llm.configured:
        raise HTTPException(503, "LLM_API_KEY is not set on the backend.")
    if _get["retriever"]() is None:
        raise HTTPException(
            503, "The document index is not built. Run: python -m app.ingest build"
        )
    ip = client_ip(request)
    with _lock:
        running = _active.get(ip)
        if running and _jobs.get(running, {}).get("state") in ("queued", "running"):
            raise HTTPException(
                429,
                "A batch job from your address is still running.",
                headers={"X-Job-Id": running},
            )
        job_id = secrets.token_hex(6)
        now = time.time()
        job = {
            "id": job_id,
            "created": now,
            "state": "queued",
            "detail": req.detail or "normal",
            "source_format": req.source_format.lstrip(".").lower(),
            "model": getattr(llm, "model", ""),
            "retries_max": RETRIES,
            "source_xml": _sources.get(req.source_token, b"").decode("utf-8", "replace"),
            "items": [
                {
                    "id": i["id"],
                    "question": i["question"],
                    "status": "queued",
                    "outcome": "",
                    "answer": "",
                    "sources": "",
                    "source_list": [],
                    "evidence": "",
                    "reason": "",
                    "response_time_s": None,
                    "retries": 0,
                    "model": "",
                    "error": "",
                }
                for i in items
            ],
        }
        for it, i in zip(job["items"], items):
            if i["input_error"]:
                it.update(batchio.error_row(i, i["input_error"]))
                it["status"] = "done"
        _jobs[job_id] = job
        _active[ip] = job_id
    _persist(job)
    _prune()
    threading.Thread(target=_run_job, args=(job, ip), daemon=True).start()
    return {"id": job_id}


def _view(job: dict) -> dict:
    with _jl:
        return json.loads(
            json.dumps(
                {
                    **{k: v for k, v in job.items() if k not in ("cancel", "source_xml")},
                    "summary": batchio.summary(job["items"]),
                    "summary_line": batchio.summary_line(job["items"]),
                }
            )
        )


def _job_or_404(job_id: str) -> dict:
    job = load_job(job_id)
    if job is None:
        raise HTTPException(404, "Unknown batch job.")
    return job


@router.get("/api/batch/{job_id}")
def status(job_id: str) -> dict:
    return _view(_job_or_404(job_id))


@router.post("/api/batch/{job_id}/cancel")
def cancel(job_id: str) -> dict:
    job = _job_or_404(job_id)
    job["cancel"] = True
    return {"ok": True}


FORMATS = {"sfs": "csv", "csv": "csv", "json": "json", "xlsx": "xlsx", "xml": "xml"}
MEDIA = {
    "csv": "text/csv; charset=utf-8",
    "json": "application/json",
    "xml": "application/xml",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


def render(job: dict, fmt: str) -> tuple[bytes, str, str]:
    rows = [it for it in job["items"] if it.get("outcome")]
    ts = datetime.fromtimestamp(job["created"], timezone.utc).strftime("%Y%m%d-%H%M%S")
    ext = FORMATS[fmt]
    stem = f"torquestripe-answers-{ts}"
    if fmt == "csv":
        stem += "-full"
        body = batchio.to_csv(rows, batchio.FULL_FIELDS)
    elif fmt == "sfs":
        body = batchio.to_csv(rows)
    elif fmt == "json":
        body = batchio.to_json(
            [{k: v for k, v in r.items() if k != "status"} for r in rows]
        )
    elif fmt == "xlsx":
        body = batchio.to_xlsx(rows)
    else:
        body = (
            job.get("source_xml")
            and batchio.mirror_xml(job["source_xml"].encode("utf-8"), rows)
        ) or batchio.to_xml(rows)
    return body, f"{stem}.{ext}", MEDIA[ext]


@router.get("/api/batch/{job_id}/download")
def download(job_id: str, format: str = "sfs") -> Response:
    if format not in FORMATS:
        raise HTTPException(422, f"Unknown format. Use one of: {', '.join(FORMATS)}.")
    body, name, media = render(_job_or_404(job_id), format)
    return Response(
        body,
        media_type=media,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )
