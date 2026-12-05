import io
import time
import zipfile

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app import documents, main
from app.documents import extract_zip
from app.ingest import build

from .conftest import FakeLLM


def png_bytes() -> bytes:
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 40, 30))
    pix.clear_with(200)
    return pix.tobytes("png")


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SFS_INDEX_DIR", str(tmp_path / "index"))
    monkeypatch.setenv("SFS_UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("SFS_DOCS_DIR", str(tmp_path / "nodocs"))
    monkeypatch.setenv("ADMIN_TOKEN", "secret")
    monkeypatch.setattr(main, "get_llm", lambda: FakeLLM("Image shows: a Gadget GZ-9 box."))
    main._state["retriever"] = None
    documents._status.update(state="idle")
    return TestClient(main.app)


def wait(client):
    for _ in range(100):
        s = client.get("/api/ingest/status").json()
        if s["state"] in ("done", "error"):
            return s
        time.sleep(0.1)
    raise AssertionError("ingest did not finish")


def test_zip_slip_rejected(tmp_path):
    z = tmp_path / "evil.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("ok.txt", "fine")
        f.writestr("../../escape.txt", "bad")
    with pytest.raises(ValueError):
        extract_zip(z, tmp_path / "dest", 10**6)
    assert not (tmp_path / "escape.txt").exists()
    assert not (tmp_path / "dest" / "ok.txt").exists()


def test_zip_slip_over_http(client, tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as f:
        f.writestr("/abs.txt", "bad")
    r = client.post("/api/documents", files={"files": ("e.zip", buf.getvalue())}, headers={"X-Admin-Token": "secret"})
    assert r.status_code == 400


def test_token_required(client, monkeypatch):
    f = {"files": ("a.txt", b"hello")}
    assert client.post("/api/documents", files=f).status_code == 401
    assert client.post("/api/documents", files=f, headers={"X-Admin-Token": "nope"}).status_code == 401
    monkeypatch.delenv("ADMIN_TOKEN")
    assert client.post("/api/documents", files=f, headers={"X-Admin-Token": "x"}).status_code == 403
    assert client.get("/api/documents").status_code == 200


def test_upload_txt_becomes_searchable_and_deletable(client):
    h = {"X-Admin-Token": "secret"}
    r = client.post("/api/documents", files={"files": ("Gizmo.txt", b"Gizmo GZ-77 weighs exactly 4321 grams.")}, headers=h)
    assert r.status_code == 200 and r.json()["ingest_started"]
    assert wait(client)["state"] == "done"
    docs = client.get("/api/documents", headers={"X-Admin-Token": "secret"}).json()["documents"]
    d = next(x for x in docs if x["file"] == "Gizmo.txt")
    assert d["source"] == "uploaded" and d["status"] == "indexed" and d["chunks"] == 1
    top = main.get_retriever().search("GZ-77 weight", 1)[0][0]
    assert top["file"] == "Gizmo.txt" and top["source"] == "uploaded"
    assert client.delete(f"/api/documents/{d['id']}").status_code == 401
    assert client.delete(f"/api/documents/{d['id']}", headers=h).status_code == 200
    assert wait(client)["state"] in ("done", "error")
    assert not any(x["file"] == "Gizmo.txt" for x in client.get("/api/documents", headers={"X-Admin-Token": "secret"}).json()["documents"])


def test_zip_upload_and_extension_filter(client):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as f:
        f.writestr("sub/a.txt", "Alpha text AB-1")
        f.writestr("sub/run.exe", "nope")
    r = client.post("/api/documents", files={"files": ("pack.zip", buf.getvalue())}, headers={"X-Admin-Token": "secret"})
    assert r.json()["saved"] == ["pack/sub/a.txt"]
    wait(client)


def test_bundled_cannot_be_deleted(client, tmp_path, monkeypatch):
    d = tmp_path / "docs"
    d.mkdir()
    (d / "x.txt").write_text("Bundled content BC-1", encoding="utf-8")
    monkeypatch.setenv("SFS_DOCS_DIR", str(d))
    h = {"X-Admin-Token": "secret"}
    client.post("/api/documents", files={"files": ("u.txt", b"upload")}, headers=h)
    wait(client)
    docs = client.get("/api/documents", headers={"X-Admin-Token": "secret"}).json()["documents"]
    b = next(x for x in docs if x["source"] == "bundled")
    assert client.delete(f"/api/documents/{b['id']}", headers=h).status_code == 403


def test_vision_for_image_and_scanned_pdf(tmp_path):
    d = tmp_path / "docs"
    (d / "FR Images").mkdir(parents=True)
    (d / "FR Images" / "Gadget_GZ-9.png").write_bytes(png_bytes())
    doc = pymupdf.open()
    doc.new_page()
    doc.save(d / "scan.pdf")
    llm = FakeLLM("Gadget GZ-9 box")
    out = tmp_path / "index"
    stats = build(d, out, workers=1, llm=llm)
    assert stats["files_indexed"] == 2 and stats["vision"]["done"] == 2
    from app.retrieval import load_retriever

    chunks = load_retriever(out).chunks
    img = next(c for c in chunks if c["kind"] == "image")
    assert img["via"] == "apertus-vision" and img["title"].startswith("FR Images / ")
    pdf = next(c for c in chunks if c["kind"] == "pdf")
    assert pdf["ocr"] is True and pdf["locator"] == "p. 1"
    calls = llm.calls
    build(d, out, workers=1, llm=llm)
    assert llm.calls == calls


def test_vision_without_key_skips(tmp_path):
    d = tmp_path / "docs"
    d.mkdir()
    (d / "a.png").write_bytes(png_bytes())
    (d / "b.txt").write_text("text", encoding="utf-8")
    stats = build(d, tmp_path / "i", workers=1)
    assert stats["files_failed"] == []
    assert stats["files_skipped_list"][0]["reason"] == "needs LLM key"
