import json

import httpx

from app import draft, llm as llm_mod
from app.llm import LLM

from .test_chat import ANSWER, SeqLLM, _client, _events


def test_partial_answer_only_for_answer_status():
    assert draft.partial_answer('{"status": "no_answer", "answer": "Not in') is None
    assert draft.partial_answer('{"status": "ans') is None
    assert (
        draft.partial_answer(
            '{"status": "answer", "answer": "WX-6,1 is 300 mm [P1]. It \\"fits'
        )
        == 'WX-6,1 is 300 mm. It "fits'
    )
    assert (
        draft.partial_answer(
            '{"status": "answer", "answer": "Speed 300\\u2013700 rpm [P'
        )
        == "Speed 300–700 rpm"
    )
    assert (
        draft.partial_answer('{"status": "answer", "answer": "done [P2]", "cited": []}')
        == "done"
    )


def test_hook_is_silent_without_listener(monkeypatch):
    monkeypatch.setenv("APERTUS_STREAM_DRAFT", "1")
    assert draft.hook(None) == {}
    seen = []
    kw = draft.hook(lambda n, i: seen.append((n, i)))
    kw["on_delta"]('{"status": "answer", "answer": "300')
    kw["on_delta"]('{"status": "answer", "answer": "300 mm')
    assert seen == [("draft", {"text": "300"})]


class StreamLLM(SeqLLM):
    def chat(self, messages, model=None, on_delta=None, **kw):
        if on_delta is not None:
            on_delta('{"status": "answer", "answer": "300 mm')
        return super().chat(messages, model, **kw)


def test_stream_sends_draft_before_result(monkeypatch, index):
    monkeypatch.setenv("APERTUS_STREAM_DRAFT", "1")
    c = _client(monkeypatch, index, StreamLLM([ANSWER]))
    with c.stream(
        "POST",
        "/api/chat/stream",
        json={"message": "Which length has WX-6,1 with 2656413?", "history": []},
    ) as r:
        ev = _events("".join(r.iter_text()))
    names = [e for e, _ in ev]
    assert "draft" in names and names.index("draft") < names.index("result")
    assert dict(ev)["draft"]["text"] == "300 mm"
    stages = [d["stage"] for e, d in ev if e == "stage"]
    assert "draft" not in stages and stages[-1] == "done"
    assert ev[-1][1]["answer"].startswith("300 mm")


def test_plain_chat_does_not_stream(monkeypatch, index):
    seen = []

    class Spy(SeqLLM):
        def chat(self, messages, model=None, **kw):
            seen.append("on_delta" in kw)
            return super().chat(messages, model, **kw)

    c = _client(monkeypatch, index, Spy([ANSWER]))
    r = c.post(
        "/api/chat",
        json={"message": "Which length has WX-6,1 with 2656413?", "history": []},
    )
    assert r.status_code == 200
    assert seen and not any(seen)


def _sse(*chunks):
    lines = [f"data: {json.dumps(c)}" for c in chunks] + ["data: [DONE]"]
    return ("\n\n".join(lines) + "\n\n").encode()


def test_llm_stream_matches_plain(monkeypatch):
    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        usage = {"prompt_tokens": 7, "completion_tokens": 3}
        if body.get("stream"):
            return httpx.Response(
                200,
                content=_sse(
                    {"choices": [{"delta": {"content": '{"a": '}}]},
                    {"choices": [{"delta": {"content": "1}"}}]},
                    {"choices": [], "usage": usage},
                ),
            )
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": '{"a": 1}'}}], "usage": usage},
        )

    monkeypatch.setattr(
        llm_mod, "_client", httpx.Client(transport=httpx.MockTransport(handler))
    )
    m = LLM("http://x/v1", "m", "k")
    seen = []
    a = m.chat([{"role": "user", "content": "q"}])
    b = m.chat([{"role": "user", "content": "q"}], on_delta=seen.append)
    assert (a.text, a.input_tokens, a.output_tokens) == (
        b.text,
        b.input_tokens,
        b.output_tokens,
    )
    assert seen == ['{"a": ', '{"a": 1}']


def test_llm_stream_error_is_not_retried_on_400(monkeypatch):
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(400, text="bad")

    monkeypatch.setattr(
        llm_mod, "_client", httpx.Client(transport=httpx.MockTransport(handler))
    )
    try:
        LLM("http://x/v1", "m", "k").chat(
            [{"role": "user", "content": "q"}], on_delta=lambda t: None
        )
    except llm_mod.LLMError as e:
        assert e.status == 400 and "bad" in str(e)
    else:
        raise AssertionError("expected LLMError")
    assert len(calls) == 1


def test_client_is_shared():
    assert llm_mod.client() is llm_mod.client()


def test_repeated_question_comes_from_the_answer_cache(monkeypatch, index):
    monkeypatch.setenv("APERTUS_ANSWER_CACHE", "1")
    llm = SeqLLM([ANSWER])
    c = _client(monkeypatch, index, llm)
    body = {"message": "Which length has WX-6,1 with 2656413?", "history": []}
    a = c.post("/api/chat", json=body).json()
    n = llm.calls
    b = c.post(
        "/api/chat",
        json={**body, "message": "  Which length has WX-6,1   with 2656413? "},
    ).json()
    assert llm.calls == n and b["cache"] == "hit" and b["cached"] is True and "cached" not in a
    assert (b["status"], b["answer"], b["sources"]) == (
        a["status"],
        a["answer"],
        a["sources"],
    )
    assert b["log_id"] != a["log_id"]
    with c.stream("POST", "/api/chat/stream", json=body) as r:
        ev = _events("".join(r.iter_text()))
    assert [d["stage"] for e, d in ev if e == "stage"] == ["done"]
    assert ev[-1][1]["answer"] == a["answer"]
    c.post("/api/chat", json={**body, "detail": "short"})
    assert llm.calls > n
    monkeypatch.setenv("APERTUS_GUARDS", "0")
    m = llm.calls
    c.post("/api/chat", json=body)
    assert llm.calls > m


def test_fresh_skips_the_cache_read_but_still_writes(monkeypatch, index):
    monkeypatch.setenv("APERTUS_ANSWER_CACHE", "1")
    llm = SeqLLM([ANSWER])
    c = _client(monkeypatch, index, llm)
    body = {"message": "Which length has WX-6,1 with 2656413?", "history": []}
    c.post("/api/chat", json=body)
    n = llm.calls
    b = c.post("/api/chat", json={**body, "fresh": True}).json()
    assert llm.calls > n and "cache" not in b
    m = llm.calls
    d = c.post("/api/chat", json=body).json()
    assert llm.calls == m and d["cache"] == "hit"


def test_errors_are_not_cached_and_flag_switches_off(monkeypatch):
    from app import answer_cache

    monkeypatch.setenv("APERTUS_ANSWER_CACHE", "1")
    k = answer_cache.key("q", None, None, "m", object())
    answer_cache.put(k, {"status": "error"})
    assert answer_cache.get(k) is None
    monkeypatch.setenv("APERTUS_ANSWER_CACHE", "0")
    assert answer_cache.key("q", None, None, "m", object()) is None
