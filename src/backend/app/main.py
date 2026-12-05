import json
import os
import threading
import time
from typing import Literal
from collections import Counter

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from . import answer as answer_mod
from . import models3d
from . import cases, drafts, engineer, norm, projects, users, chat, timing, documents, qlog, ratelimit, viewer, demo_reset
from .questions_api import router as questions_router
from .config import index_dir
from .llm import LLM, LLMError
from .retrieval import Retriever, Translator, load_retriever

app = FastAPI(title="Hack Apertus Basel API")
ratelimit.install(app)


@app.on_event("startup")
def _startup() -> None:
    try:
        projects.migrate()
    except Exception:  # noqa: BLE001 - migration is best effort
        pass
    if os.getenv("APERTUS_WARMUP", "1") != "0":
        warm_async()

_lock = threading.Lock()
_state: dict = {"retriever": None, "translator": None}


def _chunks_stamp() -> tuple[int, int] | None:
    try:
        st = (index_dir() / "chunks.jsonl").stat()
        return st.st_mtime_ns, st.st_size
    except OSError:
        return None


def get_retriever() -> Retriever | None:
    # The startup ingest runs next to the server; pick up a rebuilt index once it lands.
    with _lock:
        stamp = _chunks_stamp()
        if _state["retriever"] is None or stamp != _state.get("stamp"):
            try:
                fresh = load_retriever()
            except Exception:  # noqa: BLE001 - index mid-write, keep serving the old one
                fresh = None
            if fresh is not None or _state["retriever"] is None:
                _state["retriever"] = fresh
                _state["stamp"] = stamp
        return _state["retriever"]


def get_llm() -> LLM:
    return LLM.from_env()


def get_translator(llm: LLM) -> Translator:
    with _lock:
        if _state["translator"] is None:
            _state["translator"] = Translator(llm)
        _state["translator"].llm = llm
        return _state["translator"]


def warm() -> None:
    """First-question work done ahead: index, catalogue, spelling vocabulary, id maps, one token to the gateway."""
    try:
        from .products import load_catalogue
        from .retrieval import correct_tokens

        r = get_retriever()
        if r is None:
            return
        load_catalogue(r)
        correct_tokens(r, "warmup")
        lookup_chunk("")
        answer_mod._by_id(r)
        llm = get_llm()
        if llm.configured:
            llm.chat([{"role": "user", "content": "ok"}], max_tokens=1, retries=0, timeout=10)
    except Exception:  # noqa: BLE001 - warming is best effort
        pass


def warm_async() -> None:
    threading.Thread(target=warm, daemon=True).start()


def reload_index() -> None:
    with _lock:
        _state["retriever"] = None
    warm_async()


documents.configure(reload_index, lambda: get_llm())
app.include_router(documents.router)
chat.configure(
    lambda: get_retriever(), lambda: get_llm(), lambda llm: get_translator(llm)
)
app.include_router(chat.router)
from . import batch_api  # noqa: E402

batch_api.configure(
    lambda: get_retriever(), lambda: get_llm(), lambda llm: get_translator(llm)
)
app.include_router(batch_api.router)
app.include_router(timing.router)
from . import media  # noqa: E402

app.include_router(media.router)


def lookup_chunk(chunk_id: str) -> dict | None:
    r = get_retriever()
    if r is None:
        return None
    if getattr(r, "by_id", None) is None:
        r.by_id = {c["id"]: c for c in r.chunks}
    return r.by_id.get(chunk_id)


viewer.configure(lookup_chunk)
norm.configure(lambda t: get_translator(get_llm()).to_english(t)[0], lookup_chunk)
app.include_router(viewer.router)
models3d.configure(lambda: get_retriever())
app.include_router(models3d.router)
app.include_router(questions_router)
app.include_router(projects.router)
app.include_router(cases.router)
app.include_router(users.router)
app.include_router(engineer.router)
app.include_router(drafts.router)
app.include_router(demo_reset.router)


class AskRequest(BaseModel):
    question: str = Field(max_length=2000)
    model: str | None = None
    input: str | None = None
    detail: Literal["auto", "short", "normal", "detailed"] | None = None
    project_id: str | None = None


@app.get("/api/health")
def health(deep: int = 0) -> dict:
    llm = get_llm()
    r = get_retriever()
    out = {
        "ok": True,
        "llm_configured": llm.configured,
        "model": llm.model,
        "index_loaded": r is not None,
        "chunks": len(r.chunks) if r else 0,
    }
    if deep:
        t0 = time.perf_counter()
        try:
            llm.chat(
                [{"role": "user", "content": "Reply with: ok"}],
                max_tokens=1,
                retries=0,
                timeout=5,
            )
            out["llm_ok"] = True
        except LLMError as e:
            out["llm_ok"] = False
            out["llm_error"] = str(e)[:160]
        out["llm_latency_ms"] = round((time.perf_counter() - t0) * 1000)
        out["ok"] = bool(out["llm_ok"] and out["index_loaded"])
    return out


@app.get("/api/stats")
def stats() -> dict:
    p = index_dir() / "stats.json"
    if not p.exists():
        return {
            "files_total": 0,
            "files_indexed": 0,
            "files_failed": [],
            "chunks": 0,
            "by_kind": {},
        }
    s = json.loads(p.read_text(encoding="utf-8"))
    s.pop("files_skipped_list", None)
    r = get_retriever()
    if r is not None:
        by_type = getattr(r, "_by_doc_type", None)
        if by_type is None:
            docs: dict[str, str] = {}
            for c in r.chunks:
                docs.setdefault(c["doc_id"], c.get("doc_type") or "other")
            by_type = r._by_doc_type = dict(sorted(Counter(docs.values()).items()))
        s["by_doc_type"] = by_type
    return s


@app.post("/api/ask")
def ask(req: AskRequest) -> dict:
    question = req.question.strip()
    if not question:
        raise HTTPException(422, "Question is empty.")
    llm = get_llm()
    if not llm.configured:
        raise HTTPException(503, "LLM_API_KEY is not set on the backend.")
    retriever = get_retriever()
    if retriever is None:
        raise HTTPException(
            503, "The document index is not built. Run: python -m app.ingest build"
        )
    try:
        project = projects.get(req.project_id)
        res = answer_mod.ask(
            projects.combine(question, project),
            retriever,
            llm,
            get_translator(llm),
            None,
            detail=req.detail,
        )
        if res.get("status") != "no_question":
            cases.apply(res, question, project)
            engineer.suggest(res, question)
        return {**res, "log_id": qlog.record(question, res, req.input or "text")}
    except LLMError as e:
        raise HTTPException(502, str(e)) from e
