import json

from PIL import Image

from app.ingest import vision_pipe as vp
from app.llm import LLMResult


class FakeLLM:
    """Answers by prompt: gate, neutral description, whole-image and tile reads."""

    def __init__(self, has_text=True, whole=None, tiles=None, other=None):
        self.has_text, self.whole, self.tiles = has_text, whole or {}, list(tiles or [])
        self.other = other
        self.prompts, self.models = [], []

    def chat(self, messages, model=None, max_tokens=0, temperature=0, retries=0):
        p = messages[0]["content"][0]["text"]
        self.prompts.append(p)
        self.models.append(model)
        if p == vp.GATE_PROMPT:
            out = {"has_text": self.has_text, "where": "label"}
        elif p == vp.NEUTRAL_PROMPT:
            return LLMResult(
                "Image shows: a layered build-up with a fastener-like element."
            )
        elif p == vp.STRUCT_PROMPT:
            out = self.other if (self.other and vp.STRUCT_PROMPT in self.prompts[:-1]) else self.whole
        elif p == vp.TILE_PROMPT:
            out = {"lines": self.tiles.pop(0) if self.tiles else []}
        else:
            return LLMResult("raw")
        return LLMResult(json.dumps(out))


def img(w=400, h=300):
    return Image.new("RGB", (w, h), "white")


def test_gate_no_text_skips_read_and_describes_neutrally():
    llm = FakeLLM(has_text=False)
    res = vp.read_page(llm, img(), vp.Cfg(gate=True, structured=True), vp.Stats())
    assert not res["has_text"]
    assert vp.STRUCT_PROMPT not in llm.prompts
    text = vp.render_text(res)
    assert text.startswith("No visible text.") and "fastener-like" in text


def test_gate_yes_reads_structured():
    llm = FakeLLM(
        has_text=True,
        whole={"has_text": True, "lines": ["Mat.1194724"], "description": "A bag."},
    )
    st = vp.Stats()
    res = vp.read_page(llm, img(), vp.Cfg(gate=True, structured=True), st)
    assert res["lines"] == ["Mat.1194724"] and st.calls == 2
    assert "Image shows: A bag." in vp.render_text(res)


def test_gate_unparseable_keeps_reading():
    class Odd(FakeLLM):
        def chat(self, messages, **kw):
            if messages[0]["content"][0]["text"] == vp.GATE_PROMPT:
                return LLMResult("Probably yes, there is a label")
            return super().chat(messages, **kw)

    assert vp.gate(Odd(), b"x", vp.Stats()) is True


def test_tile_boxes_cover_image_with_overlap():
    boxes = vp.tile_boxes((1000, 800), 2)
    assert len(boxes) == 4
    assert min(b[0] for b in boxes) == 0 and max(b[2] for b in boxes) == 1000
    assert boxes[0][2] > 500 and boxes[1][0] < 500  # overlap
    assert vp.tile_boxes((10, 10), 1) == [(0, 0, 10, 10)]


def test_tile_merge_dedupes_overlap_lines():
    tiles = [
        ['ZA1/4"-DL', "Mat.1194724"],
        ["Mat.1194724", "20.09.2021"],
        [],
        ["[unreadable]"],
    ]
    llm = FakeLLM(
        whole={"has_text": True, "lines": ["20.09.2021"], "description": ""},
        tiles=tiles,
    )
    res = vp.read_page(llm, img(800, 600), vp.Cfg(structured=True, tiles=2), vp.Stats())
    assert res["lines"] == ['ZA1/4"-DL', "Mat.1194724", "20.09.2021"]


def test_consistency_marks_disagreeing_numbers():
    a = ["Mat.1194724", "Date 20.09.2021"]
    b = ["Mat.1654734", "20.09.2021"]
    assert vp.disagreeing(a, b) == ["Mat.1194724"]
    assert vp.disagreeing(a, a) == []
    # comma and dot are not a disagreement
    assert vp.disagreeing(["6,90"], ["6.90"]) == []


def test_second_read_flags_in_output():
    whole = {
        "has_text": True,
        "lines": ["Mat.1194724", "20.09.2021"],
        "description": "",
    }
    other = {
        "has_text": True,
        "lines": ["Mat.1654734", "20.09.2021"],
        "description": "",
    }
    llm = FakeLLM(whole=whole, other=other)
    res = vp.read_page(llm, img(), vp.Cfg(structured=True, second="alt"), vp.Stats())
    assert set(llm.models) == {None}
    text = vp.render_text(res)
    assert "Mat.1194724[?]" in text and "20.09.2021[?]" not in text
    assert res["uncertain"] == ["Mat.1194724"]


def test_snap_suggests_unique_neighbour_without_replacing():
    vocab = {"1194724", "1538613", "1538614"}
    assert vp.snap(["Mat.1154724"], vocab) == {"1154724": "1194724"}
    assert vp.snap(["Mat.1538618"], vocab) == {}  # two neighbours: ambiguous
    assert vp.snap(["Mat.1194724"], vocab) == {}  # exact: nothing to suggest
    res = {
        "has_text": True,
        "lines": ["Mat.1154724"],
        "possible": {"1154724": "1194724"},
        "uncertain": [],
    }
    text = vp.render_text(res)
    assert "Mat.1154724" in text and "1154724 -> 1194724" in text


def test_edit1():
    assert vp.edit1("1234567", "1234667") and vp.edit1("123456", "1234567")
    assert not vp.edit1("1234567", "1234567") and not vp.edit1("1234567", "1243567")


def test_clean_lines_drops_noise():
    assert vp.clean_lines(["No visible text", " ", "[unreadable]", "A 1"]) == ["A 1"]


def test_rotate_and_orientation():
    im = Image.new("RGB", (40, 20))
    assert vp.rotate(im, 90).size == (20, 40) and vp.rotate(im, 180).size == (40, 20)

    class R(FakeLLM):
        def chat(self, messages, **kw):
            return LLMResult('{"rotate_clockwise": 90}')

    assert vp.orientation(R(), im, vp.Stats()) == 90


# ---- Docling text as primary reader

MD = '<!-- image -->\n\nwww.sfs.biz\n\nZA1/4"-DL\n\nMat.1194724 20.09.2021\n'


def test_clean_docling_drops_markers_cjk_and_table_rules():
    out = vp.clean_docling("<!-- image -->\n|a|b|\n|---|---|\n一二 abc\nMat.1194724\nx")
    assert out == ["|a|b|", "Mat.1194724"]


def test_docling_text_kept_and_conflicting_number_marked_not_replaced():
    whole = {
        "has_text": True,
        "lines": ["Mat.1154724", "20.09.2021"],
        "description": "A bag with a label.",
    }
    llm = FakeLLM(whole=whole)
    cfg = vp.Cfg(structured=True, dverify="conflict")
    res = vp.read_page(llm, img(), cfg, vp.Stats(), dtext=MD)
    text = vp.render_text(res)
    assert "Mat.1194724[?] 20.09.2021" in text  # Docling value kept, marked
    assert "1154724" not in text.replace("[?]", "") and res["alt"] == {
        "Mat.1194724": "Mat.1154724"
    }
    assert "Image shows: A bag with a label." in text


def test_docling_agreeing_numbers_are_not_marked():
    whole = {
        "has_text": True,
        "lines": ["Mat.1194724", "20.09.2021"],
        "description": "",
    }
    res = vp.read_page(
        FakeLLM(whole=whole),
        img(),
        vp.Cfg(structured=True, dverify="conflict"),
        vp.Stats(),
        dtext=MD,
    )
    assert res["uncertain"] == []


def test_docling_noise_on_photo_is_overruled_by_gate():
    llm = FakeLLM(has_text=False)
    res = vp.read_page(
        llm,
        img(),
        vp.Cfg(structured=True, dverify="whole"),
        vp.Stats(),
        dtext="<!-- image -->\nab 1\n",
    )
    assert not res["has_text"] and vp.render_text(res).startswith("No visible text.")


def test_docling_empty_goes_through_gate_then_apertus_pipeline():
    llm = FakeLLM(
        has_text=True,
        whole={"has_text": True, "lines": ["TDA-S-6,5x60-R5"], "description": ""},
    )
    res = vp.read_page(
        llm, img(), vp.Cfg(structured=True), vp.Stats(), dtext="<!-- image -->"
    )
    assert res["lines"] == ["TDA-S-6,5x60-R5"] and vp.GATE_PROMPT in llm.prompts
    llm2 = FakeLLM(has_text=False)
    res2 = vp.read_page(llm2, img(), vp.Cfg(structured=True), vp.Stats(), dtext="")
    assert not res2["has_text"] and vp.STRUCT_PROMPT not in llm2.prompts


def test_transcribe_uses_docling_cache_and_cache_key_changes(tmp_path, monkeypatch):
    import json as _json

    from app.ingest import vision

    f = tmp_path / "label.png"
    img().save(f)
    monkeypatch.setenv("SFS_INDEX_DIR", str(tmp_path / "idx"))
    monkeypatch.setattr(vision, "_vocab", set())
    llm = FakeLLM(whole={"has_text": True, "lines": [], "description": "A bag."})
    a = vision.transcribe_full(llm, f, "d1", tmp_path / "vc")
    assert a and "No visible text" in a[0]["text"]  # no worker cache: Apertus-only path

    import hashlib

    h = hashlib.sha256(f.read_bytes()).hexdigest()[:20]
    d = tmp_path / "idx" / "docling_cache" / "docling"
    d.mkdir(parents=True)
    (d / f"{h}.{vision.DOCLING_PIPELINE}.json").write_text(
        _json.dumps(
            {"pipeline": vision.DOCLING_PIPELINE, "rotation": 0, "pages": {"0": MD}}
        ),
        encoding="utf-8",
    )
    llm2 = FakeLLM(
        whole={"has_text": True, "lines": ["Mat.1194724"], "description": "A bag."}
    )
    b = vision.transcribe_full(llm2, f, "d1", tmp_path / "vc")
    assert "Mat.1194724" in b[0]["text"] and b[0]["uncertain"] == []

    monkeypatch.setenv("SFS_VISION_MODE", "v1")
    assert vision.prompt_version() == "v1"


CHROME = "<!-- image -->\nView Start 12:51 09.06.2016\n"


def test_docling_incomplete_page_is_completed_by_apertus_tiles():
    long = [f"Row {i * 3} value {1000 + i * 7}" for i in range(12)]
    whole = {"has_text": True, "lines": long, "description": "A table."}
    llm = FakeLLM(whole=whole)
    res = vp.read_page(
        llm, img(), vp.Cfg(structured=True, dverify="whole"), vp.Stats(), dtext=CHROME
    )
    assert res["reader"] == "docling+apertus"
    assert (
        res["lines"][0] == "View Start 12:51 09.06.2016"
        and "Row 3 value 1007" in res["lines"]
    )


def test_docling_complete_page_is_not_extended():
    lines = ["Mat.1194724", "20.09.2021", 'ZA1/4"-DL']
    llm = FakeLLM(whole={"has_text": True, "lines": lines, "description": "A bag."})
    res = vp.read_page(
        llm, img(), vp.Cfg(structured=True, dverify="whole"), vp.Stats(), dtext=MD
    )
    assert (
        res["reader"] == "docling"
        and res["lines"][0] == "www.sfs.biz"
        and res["uncertain"] == []
    )


def test_repetition_loop_is_cut_but_table_rows_survive():
    loop = [f"DIN ISO 965-{n}" for n in range(1, 40)]
    assert len(vp.clean_lines(loop)) < 8
    rows = [f"{1300 + n * 3} 5,{n}0" for n in range(20)]
    assert len(vp.clean_lines(rows)) == 20


# ---- incremental ingest: content-hash cache, time budget, stopgap

def _setup(tmp_path, monkeypatch):
    from app.ingest import vision

    monkeypatch.setenv("SFS_INDEX_DIR", str(tmp_path / "idx"))
    monkeypatch.setattr(vision, "_vocab", set())
    f = tmp_path / "a.png"
    img().save(f)
    return vision, f


def test_cache_survives_touch_and_identical_copies_share_it(tmp_path, monkeypatch):
    import os
    import shutil

    vision, f = _setup(tmp_path, monkeypatch)
    llm = FakeLLM(whole={"has_text": False, "lines": [], "description": "A plate."})
    vision.transcribe_full(llm, f, "d1", tmp_path / "vc")
    calls = len(llm.prompts)
    assert calls > 0
    os.utime(f, (1, 1))  # new mtime, same content
    copy = tmp_path / "b.png"
    shutil.copy(f, copy)
    vision.transcribe_full(llm, f, "d1", tmp_path / "vc")
    vision.transcribe_full(llm, copy, "d2", tmp_path / "vc")
    assert len(llm.prompts) == calls


def test_deadline_stops_new_calls_and_resumes_later(tmp_path, monkeypatch):
    import time

    vision, f = _setup(tmp_path, monkeypatch)
    llm = FakeLLM(whole={"has_text": False, "lines": [], "description": "A plate."})
    st: dict = {}
    out = vision.transcribe_full(llm, f, "d1", tmp_path / "vc", deadline=time.monotonic() - 1, status=st)
    assert out == [] and st["complete"] is False and llm.prompts == []
    st2: dict = {}
    out2 = vision.transcribe_full(llm, f, "d1", tmp_path / "vc", status=st2)
    assert st2["complete"] is True and out2 and llm.prompts


def test_timeout_falls_back_to_v1_cache_text(tmp_path, monkeypatch):
    import json as _json
    import time

    vision, f = _setup(tmp_path, monkeypatch)
    (tmp_path / "vc").mkdir()
    (tmp_path / "vc" / "d1.json").write_text(
        _json.dumps({"stamp": ["v1", 1, 2], "pages": {"0": "Mat.1194724"}}), encoding="utf-8"
    )
    st: dict = {}
    out = vision.transcribe_full(FakeLLM(), f, "d1", tmp_path / "vc", deadline=time.monotonic() - 1, status=st)
    assert out and out[0]["text"] == "Mat.1194724" and out[0]["reader"] == "apertus-v1" and st["complete"] is False


def test_build_marks_pending_file_without_failing(tmp_path, monkeypatch):
    import importlib

    b = importlib.import_module("app.ingest.build")
    vision, f = _setup(tmp_path, monkeypatch)
    r = {"file": "a.png", "source": "bundled", "doc_id": "d1", "abs": str(f), "kind": "image"}
    res = b.process_vision(r, FakeLLM(), tmp_path / "vc", deadline=-1)
    assert res["ok"] is False and res["pending"] is True


def test_walker_ignores_dot_folders_and_cache_is_seeded_without_overwrite(tmp_path):
    import importlib

    b = importlib.import_module("app.ingest.build")
    docs = tmp_path / "docs"
    seed = tmp_path / "seed"
    (seed / "vision" / "by-hash").mkdir(parents=True)
    (seed / "docling").mkdir(parents=True)
    (seed / "vision" / "by-hash" / "aa.json").write_text("new")
    (seed / "vision" / "by-hash" / "bb.json").write_text("new")
    (seed / "docling" / "cc.docling-1.json").write_text("d")
    (docs / ".hidden").mkdir(parents=True)
    (docs / ".hidden" / "x.txt").write_text("z")
    (docs / "a.txt").write_text("x")
    (docs / "sub").mkdir()
    (docs / "sub" / "b.txt").write_text("y")
    assert [p.name for p in b.list_files(docs)] == ["a.txt", "b.txt"]
    out = tmp_path / "idx"
    (out / "vision_cache" / "by-hash").mkdir(parents=True)
    (out / "vision_cache" / "by-hash" / "aa.json").write_text("mine")
    assert b.seed_caches(seed, out) == 2
    assert (out / "vision_cache" / "by-hash" / "aa.json").read_text() == "mine"
    assert (out / "vision_cache" / "by-hash" / "bb.json").read_text() == "new"
    assert (out / "docling_cache" / "docling" / "cc.docling-1.json").exists()
