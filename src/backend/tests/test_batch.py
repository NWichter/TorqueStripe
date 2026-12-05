import io
import json
import time
import xml.etree.ElementTree as ET

import openpyxl
import pytest
from fastapi.testclient import TestClient

from app import batch_api, batchio, main
from app.llm import LLMError

from .conftest import FakeLLM

ANSWER = json.dumps(
    {"status": "answer", "answer": "From 35 mm to 300 mm [P1].", "cited": ["P1"]}
)
Q = "What lengths does WX-6,1 have?"


def _xlsx(rows):
    wb = openpyxl.Workbook()
    for r in rows:
        wb.active.append(r)
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


@pytest.mark.parametrize(
    "name,data",
    [
        (
            "q.json",
            json.dumps(
                [{"ID": "A1", "Question": "one?"}, {"ID": "A2", "Question": "two?"}]
            ),
        ),
        ("q.json", json.dumps({"questions": ["one?", "two?"]})),
        (
            "q.jsonl",
            '{"id": "A1", "question": "one?"}\n{"id": "A2", "question": "two?"}\n',
        ),
        ("q.csv", "id;question\nA1;one?\nA2;two?\n"),
        (
            "q.xml",
            "<qs><q id='A1'><question>one?</question></q><q id='A2'><question>two?</question></q></qs>",
        ),
        ("q.txt", "1. one?\n\n2. two?\n"),
        ("q.bin", '["one?", "two?"]'),
    ],
)
def test_parse_formats(name, data):
    rows, _ = batchio.parse_bytes(data.encode(), name)
    assert [r["question"] for r in rows] == ["one?", "two?"]


def test_parse_ids_and_xlsx():
    rows, suffix = batchio.parse_bytes(
        _xlsx([["Nr", "Frage"], ["7", "eins?"], ["8", "zwei?"]]), "q.xlsx"
    )
    assert suffix == ".xlsx" and rows == [
        {"id": "7", "question": "eins?"},
        {"id": "8", "question": "zwei?"},
    ]
    assert batchio.parse_bytes(_xlsx([["Question"], ["x?"]]), "noext")[1] == ".xlsx"


def test_parse_errors():
    with pytest.raises(batchio.InputError):
        batchio.parse_bytes(b"<a><b>", "q.xml")
    with pytest.raises(batchio.InputError):
        batchio.parse_bytes(b"{nope", "q.json")


def test_training_set_parses():
    from pathlib import Path

    p = (
        Path(__file__).resolve().parents[3]
        / "practice_set"
        / "SFS_extra_training_set_10.jsonl"
    )
    rows, _ = batchio.parse_bytes(p.read_bytes(), p.name)
    assert len(rows) == 10 and rows[0]["id"] == "FS-X01"


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "ftp://example.com/x",
        "http://localhost/q.json",
        "http://127.0.0.1:8000/q.json",
        "http://10.0.0.5/q",
        "http://192.168.1.1/q",
        "http://169.254.169.254/latest/meta-data",
        "http://[::1]/q",
        "http://user:pw@example.com/q",
    ],
)
def test_url_guard_rejects(url):
    with pytest.raises(batch_api.HTTPException) as e:
        batch_api.check_url(url)
    assert e.value.status_code == 422


def test_url_guard_allows_public(monkeypatch):
    monkeypatch.setattr(
        batch_api.socket,
        "getaddrinfo",
        lambda *a, **k: [(2, 1, 6, "", ("93.184.216.34", 443))],
    )
    assert (
        batch_api.check_url("https://example.com/q.json")
        == "https://example.com/q.json"
    )
    monkeypatch.setattr(
        batch_api.socket,
        "getaddrinfo",
        lambda *a, **k: [(2, 1, 6, "", ("10.1.2.3", 443))],
    )
    with pytest.raises(batch_api.HTTPException):
        batch_api.check_url("https://rebind.example.com/q.json")


def _client(monkeypatch, index, llm):
    out, _, _ = index
    monkeypatch.setenv("SFS_INDEX_DIR", str(out))
    monkeypatch.setattr(main, "_state", {"retriever": None, "translator": None})
    monkeypatch.setattr(main, "get_llm", lambda: llm)
    monkeypatch.setattr(batch_api, "_jobs", {})
    monkeypatch.setattr(batch_api, "_active", {})
    return TestClient(main.app)


def _wait(c, job_id):
    for _ in range(200):
        j = c.get(f"/api/batch/{job_id}").json()
        if j["state"] not in ("queued", "running"):
            return j
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_parse_endpoint(monkeypatch, index):
    c = _client(monkeypatch, index, FakeLLM(ANSWER))
    r = c.post(
        "/api/batch/parse", files={"file": ("q.csv", b"id,question\n1,a?\n2,b?\n")}
    )
    assert (
        r.json()["questions"][1] == {"id": "2", "question": "b?"}
        and r.json()["format"] == "csv"
    )
    r = c.post("/api/batch/parse", data={"text": "a?\nb?\nc?"})
    assert len(r.json()["questions"]) == 3
    assert (
        c.post("/api/batch/parse", data={"url": "http://localhost/x"}).status_code
        == 422
    )
    assert c.post("/api/batch/parse", data={"text": " "}).status_code == 422
    big = "\n".join(f"q{i}?" for i in range(201))
    assert c.post("/api/batch/parse", data={"text": big}).json()["too_many"] is True


def test_job_lifecycle_and_downloads(monkeypatch, index):
    c = _client(monkeypatch, index, FakeLLM(ANSWER))
    qs = [
        {"id": "A1", "question": Q},
        {"id": "A2", "question": Q},
        {"id": "A3", "question": "  "},
    ]
    job_id = c.post(
        "/api/batch", json={"questions": qs, "source_format": "xml"}
    ).json()["id"]
    j = _wait(c, job_id)
    assert j["state"] == "done" and len(j["items"]) == 3
    assert j["items"][2]["outcome"] == "input_error" and j["items"][2]["reason"] == "empty question"
    it = j["items"][0]
    assert (
        it["status"] == "done"
        and it["outcome"] == "answer"
        and it["response_time_s"] >= 0
    )
    assert (
        it["evidence"]
        and it["sources"].startswith("Product Sheet_X")
        and "[P1]" not in it["answer"]
    )
    assert it["source_list"][0]["chunk_id"]
    assert j["summary"]["outcomes"] == {"answer": 2, "input_error": 1} and j["summary"]["n"] == 3

    r = c.get(f"/api/batch/{job_id}/download?format=sfs")
    assert r.headers["content-disposition"].startswith(
        'attachment; filename="torquestripe-answers-'
    )
    head = r.content.decode("utf-8-sig").splitlines()[0]
    assert (
        head
        == "id,request,response,outcome,reason,sources,evidence,start_timestamp,end_timestamp,response_time_s,model"
    )
    assert len(r.content.decode("utf-8-sig").splitlines()) == 4

    js = c.get(f"/api/batch/{job_id}/download?format=json").json()
    assert js[0]["id"] == "A1" and js[0]["outcome"] == "answer"
    wb = openpyxl.load_workbook(
        io.BytesIO(c.get(f"/api/batch/{job_id}/download?format=xlsx").content)
    )
    assert [c_.value for c_ in wb.active[1]][:4] == [
        "id",
        "request",
        "response",
        "outcome",
    ]
    xml = ET.fromstring(c.get(f"/api/batch/{job_id}/download?format=xml").content)
    assert (
        xml.tag == "answers" and xml[0].get("id") == "A1" and xml[0].find("response").text
    )
    assert (
        c.get(f"/api/batch/{job_id}/download?format=csv")
        .headers["content-disposition"]
        .endswith('-full.csv"')
    )
    assert c.get(f"/api/batch/{job_id}/download?format=pdf").status_code == 422
    assert c.get("/api/batch/nope").status_code == 404

    batch_api._jobs.clear()
    assert c.get(f"/api/batch/{job_id}").json()["state"] == "done"


def test_retry_and_error(monkeypatch, index):
    monkeypatch.setattr(batch_api.time, "sleep", lambda s: None)
    calls = {"n": 0}

    class Flaky(FakeLLM):
        def chat(self, *a, **k):
            calls["n"] += 1
            if calls["n"] <= 2:
                raise LLMError("LLM request failed (502)")
            return super().chat(*a, **k)

    c = _client(monkeypatch, index, Flaky(ANSWER))
    job_id = c.post(
        "/api/batch", json={"questions": [{"id": "1", "question": Q}]}
    ).json()["id"]
    j = _wait(c, job_id)
    assert j["items"][0]["outcome"] == "answer" and j["items"][0]["retries"] >= 1

    class Dead(FakeLLM):
        def chat(self, *a, **k):
            raise LLMError("down")

    c = _client(monkeypatch, index, Dead(""))
    j = _wait(
        c,
        c.post("/api/batch", json={"questions": [{"id": "1", "question": Q}]}).json()[
            "id"
        ],
    )
    it = j["items"][0]
    assert (
        it["status"] == "error"
        and it["outcome"] == "error"
        and it["retries"] == 3
        and "down" in it["error"]
    )
    assert j["summary"]["outcomes"] == {"error": 1}


def test_limits(monkeypatch, index):
    c = _client(monkeypatch, index, FakeLLM(ANSWER))
    many = [{"id": str(i), "question": Q} for i in range(201)]
    assert c.post("/api/batch", json={"questions": many}).status_code == 422
    assert c.post("/api/batch", json={"questions": []}).status_code == 422

    gate = {"open": False}

    class Slow(FakeLLM):
        def chat(self, *a, **k):
            while not gate["open"]:
                time.sleep(0.02)
            return super().chat(*a, **k)

    c = _client(monkeypatch, index, Slow(ANSWER))
    body = {"questions": [{"id": "1", "question": Q}]}
    first = c.post("/api/batch", json=body)
    assert first.status_code == 200
    assert c.post("/api/batch", json=body).status_code == 429
    gate["open"] = True
    _wait(c, first.json()["id"])
    second = c.post("/api/batch", json=body)
    assert second.status_code == 200
    _wait(c, second.json()["id"])


def test_cli_roundtrip(tmp_path):
    rows = [
        batchio.make_row(
            {"id": "1", "question": "q?"},
            {
                "status": "answer",
                "answer": "A [P1].",
                "sources": [
                    {"title": "Sheet", "version": "v2", "page": 3, "locator": "p. 3"}
                ],
                "evidence": {"level": "verified", "reasons": []},
                "model": "m",
            },
            1.234,
        )
    ]
    assert rows[0]["sources"] == "Sheet | v2 | p. 3" and rows[0]["answer"] == "A."
    out = tmp_path / "a.csv"
    batchio.write_outputs(rows, out, as_xml=True)
    assert (
        out.exists()
        and out.with_suffix(".json").exists()
        and out.with_suffix(".xml").exists()
    )


def test_timestamps_and_xml_mirror(monkeypatch, index):
    from datetime import datetime

    c = _client(monkeypatch, index, FakeLLM(ANSWER))
    src = (
        b'<?xml version="1.0"?><questions><item id="Q7"><question>' + Q.encode() +
        b'</question><response/></item><item id="Q8"><question>' + Q.encode() + b'</question></item></questions>'
    )
    p = c.post("/api/batch/parse", files={"file": ("q.xml", src)}).json()
    assert p["format"] == "xml" and p["source_token"]
    body = {"questions": p["questions"], "source_format": "xml", "source_token": p["source_token"]}
    j = _wait(c, c.post("/api/batch", json=body).json()["id"])
    it = j["items"][0]
    s, e = datetime.fromisoformat(it["start_timestamp"]), datetime.fromisoformat(it["end_timestamp"])
    assert s.utcoffset() is not None and abs((e - s).total_seconds() - it["response_time_s"]) < 0.01
    assert "source_xml" not in j
    root = ET.fromstring(c.get(f"/api/batch/{j['id']}/download?format=xml").content)
    assert root.tag == "questions" and root[0].get("id") == "Q7"
    assert root[0].find("question").text == Q and root[0].find("response").text.startswith("From 35 mm")
    assert root[1].find("start_timestamp").text and root[1].find("end_timestamp").text
    assert len(root[0].findall("response")) == 1


def test_cap_is_200():
    assert batch_api.MAX_QUESTIONS == 200


def test_jsonl_bad_lines_become_rows():
    data = (
        b'{"id":"a","question":"one?"}\n'
        b'{"id":"b","question": oops\n'
        b'not json at all\n'
        b'{"question":"four?"}\n'
    )
    rows, suffix = batchio.parse_bytes(data, "q.jsonl")
    assert suffix == ".jsonl" and [r["id"] for r in rows] == ["a", "b", "3", "4"]
    assert rows[1]["input_error"].startswith("line 2: invalid JSON")
    assert rows[2]["input_error"].startswith("line 3: invalid JSON")
    assert "input_error" not in rows[0] and rows[3]["question"] == "four?"


def test_empty_question_kept_in_all_formats():
    r = batchio.parse_bytes(b'[{"id":"1","question":""},{"id":"2","question":"x?"}]', "q.json")[0]
    assert r[0] == {"id": "1", "question": "", "input_error": "empty question"}
    r = batchio.parse_bytes(b"id,question\n1,\n2,x?\n", "q.csv")[0]
    assert r[0]["id"] == "1" and r[0]["input_error"] == "empty question"
    r = batchio.parse_bytes(b'<q><item id="1"><question/></item><item id="2"><question>x?</question></item></q>', "q.xml")[0]
    assert [x["id"] for x in r] == ["1", "2"] and r[0]["input_error"] == "empty question"


def test_job_with_input_errors_runs(monkeypatch, index):
    c = _client(monkeypatch, index, FakeLLM(ANSWER))
    data = b'{"id":"a","question":"' + Q.encode() + b'"}\n{"id":"b", broken\n{"id":"c","question":" "}\n'
    p = c.post("/api/batch/parse", files={"file": ("q.jsonl", data)})
    assert p.status_code == 200
    j = _wait(c, c.post("/api/batch", json={"questions": p.json()["questions"]}).json()["id"])
    assert j["state"] == "done"
    assert [(i["id"], i["outcome"]) for i in j["items"]] == [("a", "answer"), ("b", "input_error"), ("c", "input_error")]
    assert "invalid JSON" in j["items"][1]["reason"] and j["items"][2]["reason"] == "empty question"
    for fmt in ("sfs", "csv", "json", "xlsx", "xml"):
        r = c.get(f"/api/batch/{j['id']}/download?format={fmt}")
        assert r.status_code == 200
    rows = json.loads(c.get(f"/api/batch/{j['id']}/download?format=json").content)
    assert [r["id"] for r in rows] == ["a", "b", "c"]


def test_hundred_questions_one_job(monkeypatch, index):
    c = _client(monkeypatch, index, FakeLLM(ANSWER))
    qs = [{"id": str(i), "question": Q} for i in range(100)]
    r = c.post("/api/batch", json={"questions": qs})
    assert r.status_code == 200
    assert len(_wait(c, r.json()["id"])["items"]) == 100


def test_timestamps_are_zurich():
    from datetime import datetime, timedelta, timezone
    from zoneinfo import ZoneInfo

    zur = batchio._Zurich()
    ref = ZoneInfo("Europe/Zurich")
    t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    while t.year == 2026:
        assert t.astimezone(zur).utcoffset() == t.astimezone(ref).utcoffset(), t
        t += timedelta(minutes=30)
    row = batchio.make_row({"id": "1", "question": "q?"}, None, 1.0, 0, "x")
    for k in ("start_timestamp", "end_timestamp"):
        d = datetime.fromisoformat(row[k])
        assert d.utcoffset() == d.astimezone(ref).utcoffset() and d.utcoffset() != timedelta(0)
    err = batchio.error_row({"id": "1", "question": ""}, "empty question")
    assert datetime.fromisoformat(err["start_timestamp"]).utcoffset() != timedelta(0)
    assert batchio._tz().utcoffset(datetime(2026, 7, 1)) == timedelta(hours=2)
