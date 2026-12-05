import json
import queue
import threading
import time
from typing import Literal
from collections.abc import Callable, Iterator

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from . import answer as answer_mod
from . import answer_cache
from . import cases, engineer, conversation, debug, projects, qlog
from .llm import LLMError

router = APIRouter()
_get: dict[str, Callable] = {}

HEADERS = {"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"}


def configure(retriever: Callable, llm: Callable, translator: Callable) -> None:
    _get.update(retriever=retriever, llm=llm, translator=translator)


class Turn(BaseModel):
    question: str = ""
    status: str = ""
    answer: str = ""
    titles: list[str] = Field(default_factory=list)


class ChatRequest(BaseModel):
    message: str
    history: list[Turn] = Field(default_factory=list)
    model: str | None = None
    input: str | None = None
    detail: Literal["auto", "short", "normal", "detailed"] | None = None
    project_id: str | None = None
    fresh: bool = False


def _prepare(req: ChatRequest):
    message = req.message.strip()
    if not message:
        raise HTTPException(422, "Message is empty.")
    llm = _get["llm"]()
    if not llm.configured:
        raise HTTPException(503, "LLM_API_KEY is not set on the backend.")
    retriever = _get["retriever"]()
    if retriever is None:
        raise HTTPException(
            503, "The document index is not built. Run: python -m app.ingest build"
        )
    return message, llm, retriever


def run_chat(
    req: ChatRequest, on_stage: Callable[[str, dict], None] | None = None
) -> dict:
    message, llm, retriever = _prepare(req)
    history = [t.model_dump() for t in req.history[-conversation.MAX_TURNS :]]
    t0 = time.perf_counter()
    standalone = message
    pre_calls: list[dict] = []
    if conversation.is_followup(message, history):
        if on_stage:
            on_stage("understand", {"elapsed_ms": 0})
        rw_llm = debug.Tracked(llm)
        standalone, _, _ = conversation.rewrite(message, history, rw_llm, None)
        pre_calls = rw_llm.calls
    understood = standalone
    project = projects.get(req.project_id)
    if not conversation.not_a_question(message):
        standalone = projects.combine(standalone, project)
    understand_ms = round((time.perf_counter() - t0) * 1000)

    def relay(name: str, info: dict) -> None:
        if on_stage:
            on_stage(name, {**info, "elapsed_ms": info.get("elapsed_ms", 0) + understand_ms})

    ck = None if pre_calls else answer_cache.key(standalone, req.detail, req.project_id, llm.model, retriever)
    res = None if req.fresh else answer_cache.get(ck)
    if res is not None:
        ms = round((time.perf_counter() - t0) * 1000)
        res.update(cache="hit", cached=True, latency_ms=ms - understand_ms, timings_ms={"cache": ms - understand_ms, "total": ms - understand_ms})
        relay("done", {"elapsed_ms": ms - understand_ms})
    else:
        res = answer_mod.ask(
            standalone,
            retriever,
            llm,
            _get["translator"](llm),
            None,
            on_stage=relay if on_stage else None,
            detail=req.detail,
        )
        answer_cache.put(ck, res)
    res["standalone_question"] = understood if understood != message else None
    debug.add_pre(res, pre_calls, message, standalone)
    res["timings_ms"] = {**res.get("timings_ms", {}), "understand": understand_ms}
    res["latency_ms"] = res.get("latency_ms", 0) + understand_ms
    if res.get("status") != "no_question":
        cases.apply(res, message, project)
        engineer.suggest(res, message)
    res["log_id"] = qlog.record(message, res, req.input or "text")
    return res


def _error(status: int, detail, retry_after=None) -> dict:
    out = {"status": status, "detail": detail}
    if status == 429:
        try:
            out["retry_after"] = max(1, int(retry_after or 10))
        except (TypeError, ValueError):
            out["retry_after"] = 10
    return out


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/api/chat/stream")
def chat_stream(req: ChatRequest) -> StreamingResponse:
    _prepare(req)
    q: queue.Queue = queue.Queue()

    def work() -> None:
        try:
            res = run_chat(req, lambda n, i: q.put(("draft", i) if n == "draft" else ("stage", {"stage": n, **i})))
            q.put(("result", res))
        except HTTPException as e:
            q.put(("error", _error(e.status_code, e.detail, (e.headers or {}).get("Retry-After"))))
        except LLMError as e:
            if getattr(e, "status", None) == 429:
                q.put(("error", _error(429, "The language model is busy. Please try again shortly.", e.retry_after or 10)))
            else:
                q.put(("error", {"status": 502, "detail": str(e)}))
        except Exception as e:  # noqa: BLE001 - reported to the client as an event
            q.put(("error", {"status": 500, "detail": f"{type(e).__name__}: {e}"}))
        q.put(None)

    threading.Thread(target=work, daemon=True).start()

    def events() -> Iterator[str]:
        yield ": open\n\n"
        while True:
            try:
                item = q.get(timeout=10)
            except queue.Empty:
                yield ": keep-alive\n\n"
                continue
            if item is None:
                return
            yield _sse(*item)

    return StreamingResponse(events(), media_type="text/event-stream", headers=HEADERS)


@router.post("/api/chat")
def chat(req: ChatRequest) -> dict:
    try:
        return run_chat(req)
    except LLMError as e:
        if getattr(e, "status", None) == 429:
            secs = str(max(1, int(e.retry_after or 10)))
            raise HTTPException(429, "The language model is busy. Please try again shortly.", headers={"Retry-After": secs}) from e
        raise HTTPException(502, str(e)) from e
