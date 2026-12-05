import openpyxl
import pytest

from app.ingest import build
from app.llm import LLMResult
from app.retrieval import load_retriever


@pytest.fixture(autouse=True)
def _no_rate_limit(monkeypatch):
    monkeypatch.setenv("RATE_LIMIT", "0")
    for flag in ("CACHE", "CONF_LINE", "ANSWER_CACHE"):
        monkeypatch.setenv(f"APERTUS_{flag}", "0")
    from app import answer_cache, levers

    levers.clear_cache()
    answer_cache.clear()


class FakeLLM:
    model = "fake"
    configured = True

    def __init__(self, reply: str):
        self.reply = reply
        self.calls = 0

    def chat(self, messages, model=None, **kw):
        self.calls += 1
        return LLMResult(self.reply, 100, 20)


@pytest.fixture
def docs(tmp_path):
    d = tmp_path / "docs"
    d.mkdir()
    (d / "Product Sheet_X.txt").write_text(
        "Widget WX-6,1 is available from 35 mm to 300 mm. Material number 2656413 for the 300 mm length.\n"
        "Installation speed in wood: 300-700 rpm.",
        encoding="utf-8",
    )
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Values"
    ws.append(["Membrane", "Thickness", "Pull-through"])
    ws.append(["PVC", "1.5", "540 N"])
    wb.save(d / "Values.xlsx")
    (d / "empty.pdf").write_bytes(b"not a pdf")
    (d / "photo.jpg").write_bytes(b"\xff\xd8")
    return d


@pytest.fixture
def index(docs, tmp_path):
    out = tmp_path / "index"
    stats = build(docs, out, workers=1)
    return out, stats, load_retriever(out)
