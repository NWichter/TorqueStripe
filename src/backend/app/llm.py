import json
import os
import re
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx

from .config import llm_config

RETRY_STATUS = {429, 500, 502, 503, 504}
# a pooled connection the gateway closed while idle: reconnect at once instead of backing off
STALE = (httpx.RemoteProtocolError, httpx.ReadError, httpx.WriteError)


_client: httpx.Client | None = None
_client_lock = threading.Lock()


def client() -> httpx.Client:
    """One pooled client per process: keep-alive saves the TLS handshake on every Apertus call."""
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                _client = httpx.Client(
                    limits=httpx.Limits(max_connections=50, max_keepalive_connections=20, keepalive_expiry=60)
                )
    return _client


class LLMError(RuntimeError):
    def __init__(self, msg: str = "", status: int | None = None, retry_after: int | None = None):
        super().__init__(msg)
        self.status = status
        self.retry_after = retry_after


class LLMNotConfigured(LLMError):
    pass


@dataclass
class LLMResult:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


class LLM:
    """Apertus through an OpenAI-compatible /chat/completions endpoint."""

    def __init__(self, base_url: str, model: str, key: str, timeout: float = 120):
        self.base_url, self.model, self.key, self.timeout = (
            base_url,
            model,
            key,
            timeout,
        )

    @classmethod
    def from_env(cls) -> "LLM":
        return cls(*llm_config())

    @property
    def configured(self) -> bool:
        return bool(self.key)

    def chat(
        self,
        messages: list[dict],
        model: str | None = None,
        max_tokens: int = 700,
        temperature: float = 0.0,
        retries: int = 3,
        timeout: float | None = None,
        response_format: dict | None = None,
        on_delta: Callable[[str], None] | None = None,
    ) -> LLMResult:
        """`on_delta` streams the reply: it gets the text so far while tokens arrive; the result is the same."""
        if not self.key:
            raise LLMNotConfigured("LLM_API_KEY is not set.")
        payload = {
            "model": model or self.model,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if response_format:
            payload["response_format"] = response_format
        last = ""
        status: int | None = None
        retry_after: int | None = None
        for attempt in range(retries + 1):
            try:
                if on_delta is not None:
                    got = self._stream(payload, timeout or self.timeout, on_delta)
                    if isinstance(got, LLMResult):
                        return got
                    r = got
                else:
                    post = client().post if os.getenv("APERTUS_KEEPALIVE", "1") != "0" else httpx.post
                    r = post(
                        f"{self.base_url.rstrip('/')}/chat/completions",
                        headers={"Authorization": f"Bearer {self.key}"},
                        json=payload,
                        timeout=timeout or self.timeout,
                    )
                if r.status_code == 200:
                    d = r.json()
                    u = d.get("usage") or {}
                    return LLMResult(
                        d["choices"][0]["message"].get("content") or "",
                        int(u.get("prompt_tokens") or 0),
                        int(u.get("completion_tokens") or 0),
                    )
                last = f"{r.status_code}: {r.text[:200]}"
                status = r.status_code
                ra = r.headers.get("Retry-After", "")
                retry_after = int(ra) if ra.strip().isdigit() else None
                if r.status_code not in RETRY_STATUS:
                    break
            except httpx.HTTPError as e:
                last = f"{type(e).__name__}: {e}"
                if attempt == 0 and retries and isinstance(e, STALE):
                    continue
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
        raise LLMError(f"LLM request failed ({last})", status, retry_after)

    def _stream(self, payload: dict, timeout: float, on_delta: Callable[[str], None]) -> "LLMResult | httpx.Response":
        """Server-sent chunks; returns the finished result, or the error response for the retry logic."""
        body = {**payload, "stream": True, "stream_options": {"include_usage": True}}
        with client().stream(
            "POST",
            f"{self.base_url.rstrip('/')}/chat/completions",
            headers={"Authorization": f"Bearer {self.key}"},
            json=body,
            timeout=timeout,
        ) as r:
            if r.status_code != 200:
                r.read()
                return r
            parts: list[str] = []
            usage: dict = {}
            for line in r.iter_lines():
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    d = json.loads(data)
                except ValueError:
                    continue
                usage = d.get("usage") or usage
                for ch in d.get("choices") or []:
                    piece = (ch.get("delta") or {}).get("content")
                    if piece:
                        parts.append(piece)
                        try:
                            on_delta("".join(parts))
                        except Exception:  # noqa: BLE001 - a display hook never breaks the answer
                            pass
        return LLMResult(
            "".join(parts),
            int(usage.get("prompt_tokens") or 0),
            int(usage.get("completion_tokens") or 0),
        )


def extract_json(text: str) -> dict | None:
    """Parse the first JSON object in a model reply, tolerating fences, prose and braces inside strings."""
    text = re.sub(r"```(?:json)?", "", text)
    dec = json.JSONDecoder(strict=False)
    start = text.find("{")
    while start != -1:
        try:
            obj, _ = dec.raw_decode(text, start)
            if isinstance(obj, dict):
                return obj
        except ValueError:
            pass
        start = text.find("{", start + 1)
    return None
