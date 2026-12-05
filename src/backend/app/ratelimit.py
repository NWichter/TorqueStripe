"""Per-IP token buckets for the public endpoints that cost LLM calls or CPU."""

import os
import threading
import time

from fastapi import Request
from fastapi.responses import JSONResponse

EXPENSIVE = ("/api/ask", "/api/chat", "/api/batch/parse")
BATCH = "/api/batch"
RENDER = ("/api/source/",)
MAX_KEYS = 5000


def _num(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return default


class Bucket:
    def __init__(self, per_min: float, burst: float):
        self.rate, self.burst = per_min / 60.0, burst
        self.state: dict[str, tuple[float, float]] = {}
        self.lock = threading.Lock()

    def take(self, key: str) -> float:
        """0 if allowed, else seconds until a token is available."""
        now = time.monotonic()
        with self.lock:
            tokens, last = self.state.get(key, (self.burst, now))
            tokens = min(self.burst, tokens + (now - last) * self.rate)
            if tokens >= 1:
                self.state[key] = (tokens - 1, now)
                if len(self.state) > MAX_KEYS:
                    self.state.pop(next(iter(self.state)))
                return 0.0
            self.state[key] = (tokens, now)
            return (1 - tokens) / self.rate if self.rate else 60.0


class Limiter:
    def __init__(self) -> None:
        self.expensive = Bucket(_num("RATE_ASK_PER_MIN", 30), _num("RATE_ASK_BURST", 40))
        self.render = Bucket(_num("RATE_RENDER_PER_MIN", 120), _num("RATE_RENDER_BURST", 40))
        self.mail = Bucket(_num("RATE_MAIL_PER_MIN", 6), _num("RATE_MAIL_BURST", 3))
        self.writes = Bucket(_num("RATE_WRITE_PER_MIN", 60), _num("RATE_WRITE_BURST", 30))
        self.batch = Bucket(_num("RATE_BATCH_PER_HOUR", 12) / 60.0, _num("RATE_BATCH_BURST", 6))

    def check(self, path: str, ip: str, method: str) -> float:
        if os.getenv("RATE_LIMIT", "1") == "0" or method == "OPTIONS":
            return 0.0
        if path == BATCH and method == "POST":
            return self.batch.take(ip)
        if path.startswith(EXPENSIVE):
            return self.expensive.take(ip)
        if path.startswith(RENDER):
            return self.render.take(ip)
        if path == "/api/engineer/send" and method == "POST":
            return self.mail.take(ip)
        if method in ("POST", "PUT", "DELETE") and path.startswith(("/api/projects", "/api/cases", "/api/feedback", "/api/engineer", "/api/drafts")):
            return self.writes.take(ip)
        return 0.0


def client_ip(request: Request) -> str:
    """Client IP from the trusted proxy chain only.

    Assumption (Coolify): Traefik appends the real peer to X-Forwarded-For, and the Next.js
    rewrite appends Traefik's address, so the backend sees "<client-supplied...>, <real client>,
    <traefik>". Every hop to the left of the trusted ones can be forged by the client.
    TRUSTED_PROXY_HOPS (default 2: Traefik + Next) says how many entries from the right were
    added by our own proxies; the entry just before them is the client. If the header has fewer
    entries than that, the request did not come through the chain and the socket peer is used.
    """
    peer = request.client.host if request.client else "unknown"
    try:
        trusted = int(os.getenv("TRUSTED_PROXY_HOPS", "2"))
    except ValueError:
        trusted = 2
    if trusted <= 0:
        return peer
    hops = [h.strip() for h in request.headers.get("x-forwarded-for", "").split(",") if h.strip()]
    if len(hops) >= trusted:
        return hops[-trusted]
    return peer


def install(app) -> Limiter:
    limiter = Limiter()

    @app.middleware("http")
    async def limit(request: Request, call_next):
        wait = limiter.check(request.url.path, client_ip(request), request.method)
        if wait:
            secs = max(1, int(wait + 0.999))
            return JSONResponse(
                {"detail": f"Too many requests. Try again in {secs} s."},
                status_code=429,
                headers={"Retry-After": str(secs)},
            )
        return await call_next(request)

    return limiter
