
import pytest
from fastapi.testclient import TestClient

from app import documents, main

from .conftest import FakeLLM
from .test_upload import wait

STL = b"""solid t
facet normal 0 0 1
outer loop
vertex 0 0 0
vertex 10 0 0
vertex 0 10 0
endloop
endfacet
endsolid t
"""
H = {"X-Admin-Token": "secret"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("SFS_INDEX_DIR", str(tmp_path / "index"))
    monkeypatch.setenv("SFS_UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setenv("SFS_DOCS_DIR", str(tmp_path / "nodocs"))
    monkeypatch.setenv("ADMIN_TOKEN", "secret")
    monkeypatch.setattr(main, "get_llm", lambda: FakeLLM("x"))
    main._state["retriever"] = None
    documents._status.update(state="idle")
    return TestClient(main.app)


def test_extensions_allowed():
    assert {".glb", ".gltf", ".stl", ".obj"} <= documents.ALLOWED_EXT


def test_model_registered_not_indexed_as_text(client):
    r = client.post("/api/documents", files={"files": ("BS-6,1x300.stl", STL)}, headers=H)
    assert r.status_code == 200 and r.json()["saved"] == ["BS-6,1x300.stl"]
    assert wait(client)["state"] == "done"
    docs = client.get("/api/documents", headers=H).json()["documents"]
    d = next(x for x in docs if x["file"] == "BS-6,1x300.stl")
    assert d["kind"] == "model3d" and d["status"] == "indexed" and d["chunks"] == 0
    assert "bs6.1x300" in d["product_codes"]
    listed = client.get("/api/models3d", params={"match": "Is BS-6,1×300 long enough?"}).json()["models"]
    assert [m["id"] for m in listed] == [d["id"]]
    assert client.get("/api/models3d", params={"match": "TS-6,0x80"}).json()["models"] == []
    f = client.get(f"/api/models3d/{d['id']}/file")
    assert f.status_code == 200 and f.content == STL


def test_model_size_limit(client, monkeypatch):
    monkeypatch.setattr(documents, "MAX_MODEL_BYTES", 100)
    r = client.post("/api/documents", files={"files": ("big.glb", b"x" * 200)}, headers=H)
    assert r.status_code == 413
    assert not list((documents.upload_dir()).glob("big.glb"))


def test_unknown_model_404(client):
    assert client.get("/api/models3d/deadbeef/file").status_code == 404
    assert client.post("/api/models3d/spec", json={"texts": ["BS-6,1x300"]}).json() == {"spec": None}
