import json
import threading
import zipfile

from fastapi.testclient import TestClient

from app import main, ratelimit, viewer
from app.documents import zip_name
from app.retrieval import Translator
from app.textnorm import fix_mojibake


def test_bucket_blocks_then_refills(monkeypatch):
    b = ratelimit.Bucket(per_min=60, burst=2)
    assert b.take("a") == 0 and b.take("a") == 0
    wait = b.take("a")
    assert 0 < wait <= 1.01
    assert b.take("b") == 0


def test_rate_limit_429_with_retry_after(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT", "1")
    lim = ratelimit.Limiter()
    lim.expensive = ratelimit.Bucket(60, 1)
    assert lim.check("/api/ask", "1.1.1.1", "POST") == 0
    assert lim.check("/api/ask", "1.1.1.1", "POST") > 0
    assert lim.check("/api/stats", "1.1.1.1", "GET") == 0


def test_middleware_returns_429(tmp_path, monkeypatch):
    from fastapi import FastAPI

    app = FastAPI()
    lim = ratelimit.install(app)
    lim.expensive = ratelimit.Bucket(60, 1)

    @app.post("/api/ask")
    def ask():
        return {"ok": 1}

    monkeypatch.setenv("RATE_LIMIT", "1")
    c = TestClient(app)
    assert c.post("/api/ask").status_code == 200
    r = c.post("/api/ask")
    assert r.status_code == 429 and int(r.headers["retry-after"]) >= 1


def test_mojibake_fixed():
    assert fix_mojibake("catalogue etanch├⌐it├⌐") == "catalogue etanchéité"
    assert fix_mojibake("Straße plain") == "Straße plain"


def test_zip_name_cp437_recovered():
    info = zipfile.ZipInfo("étanchéité.txt".encode("utf-8").decode("cp437"))
    assert zip_name(info) == "étanchéité.txt"
    info.flag_bits = 0x800
    info.filename = "étanchéité.txt"
    assert zip_name(info) == "étanchéité.txt"


def test_documents_public_counts_only(tmp_path, monkeypatch):
    monkeypatch.setenv("SFS_INDEX_DIR", str(tmp_path))
    monkeypatch.setenv("ADMIN_TOKEN", "secret")
    (tmp_path / "files.json").write_text(
        json.dumps([{"id": "a", "file": "x.pdf", "kind": "pdf", "status": "indexed", "source": "bundled"}])
    )
    c = TestClient(main.app)
    pub = c.get("/api/documents").json()
    assert "documents" not in pub and pub["counts"]["total"] == 1
    adm = c.get("/api/documents", headers={"X-Admin-Token": "secret"}).json()
    assert adm["documents"][0]["file"] == "x.pdf"


def test_viewer_page_window():
    c = {"page": 5}
    assert viewer.page_range(c, 10) == (4, 6)
    assert viewer.page_index(c, None, 10) == 5
    assert viewer.page_index(c, 6, 10) == 6
    import pytest
    from fastapi import HTTPException

    with pytest.raises(HTTPException) as e:
        viewer.page_index(c, 9, 10)
    assert e.value.status_code == 403


def test_translator_cache_atomic(tmp_path):
    t = Translator(None, tmp_path / "t.json")
    threads = [threading.Thread(target=t.save, args=(f"q{i}", f"a{i}")) for i in range(20)]
    [x.start() for x in threads]
    [x.join() for x in threads]
    assert len(json.loads((tmp_path / "t.json").read_text(encoding="utf-8"))) == 20
    assert not list(tmp_path.glob("*.tmp"))


def test_deep_health(monkeypatch):
    from .conftest import FakeLLM

    monkeypatch.setattr(main, "get_llm", lambda: FakeLLM("ok"))
    r = TestClient(main.app).get("/api/health?deep=1").json()
    assert r["llm_ok"] is True and "llm_latency_ms" in r


def _req(xff=None, peer="10.0.0.9"):
    from starlette.requests import Request

    headers = [(b"x-forwarded-for", xff.encode())] if xff is not None else []
    return Request({"type": "http", "headers": headers, "client": (peer, 1234), "method": "GET", "path": "/"})


def test_client_ip_ignores_forged_first_hop(monkeypatch):
    monkeypatch.delenv("TRUSTED_PROXY_HOPS", raising=False)
    # forged, real client (added by Traefik), Traefik (added by Next)
    assert ratelimit.client_ip(_req("6.6.6.6, 203.0.113.7, 172.18.0.2")) == "203.0.113.7"
    assert ratelimit.client_ip(_req("203.0.113.7, 172.18.0.2")) == "203.0.113.7"
    assert ratelimit.client_ip(_req("203.0.113.7")) == "10.0.0.9"
    assert ratelimit.client_ip(_req()) == "10.0.0.9"
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "1")
    assert ratelimit.client_ip(_req("6.6.6.6, 203.0.113.7")) == "203.0.113.7"
    monkeypatch.setenv("TRUSTED_PROXY_HOPS", "0")
    assert ratelimit.client_ip(_req("6.6.6.6, 1.1.1.1")) == "10.0.0.9"


def test_batch_job_creation_limited_per_ip(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT", "1")
    lim = ratelimit.Limiter()
    assert [lim.check("/api/batch", "1.1.1.1", "POST") for _ in range(6)] == [0] * 6
    assert lim.check("/api/batch", "1.1.1.1", "POST") > 200
    assert lim.check("/api/batch", "2.2.2.2", "POST") == 0
    assert lim.check("/api/batch", "1.1.1.1", "GET") == 0
    assert lim.check("/api/batch/xyz", "1.1.1.1", "GET") == 0


def test_shared_venue_ip_gets_120_chats_in_10_minutes(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT", "1")
    b = ratelimit.Limiter().expensive
    assert b.burst + 10 * b.rate * 60 >= 120
