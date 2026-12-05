"""Read question lists (json, jsonl, xml, csv, xlsx, txt) and write answer files (csv, json, xml, xlsx).

Shared by the CLI (src/eval/batch.py) and the web API (batch_api.py).
"""

import csv
import io
import json
import re
import statistics
from datetime import datetime, timedelta, tzinfo
import xml.etree.ElementTree as ET
from pathlib import Path

QUESTION_KEYS = (
    "question",
    "frage",
    "fragestellung",
    "domanda",
    "query",
    "prompt",
    "text",
    "q",
)
ID_KEYS = ("id", "nr", "no", "number", "question_id", "qid")
SUFFIXES = (".json", ".jsonl", ".xml", ".csv", ".xlsx", ".xlsm", ".txt", ".md")

SFS_FIELDS = [
    "id",
    "request",
    "response",
    "outcome",
    "reason",
    "sources",
    "evidence",
    "start_timestamp",
    "end_timestamp",
    "response_time_s",
    "model",
]
FULL_FIELDS = SFS_FIELDS + ["confidence", "retries", "error"]


class InputError(ValueError):
    pass


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].strip().lower()


def _has_question(d: dict) -> bool:
    return any(str(k).lower() in QUESTION_KEYS for k in d)


def _rows_from_json(data) -> list[dict]:
    if isinstance(data, list):
        return [
            {"question": x} if isinstance(x, str) else x
            for x in data
            if isinstance(x, (dict, str))
        ]
    if isinstance(data, dict):
        if _has_question(data):
            return [data]
        for v in data.values():
            if isinstance(v, list) and any(isinstance(x, (dict, str)) for x in v):
                return _rows_from_json(v)
        if data and all(isinstance(v, str) for v in data.values()):
            return [{"id": k, "question": v} for k, v in data.items()]
        for v in data.values():
            if isinstance(v, dict):
                rows = _rows_from_json(v)
                if rows:
                    return rows
    return []


def _xml_fields(el: ET.Element) -> dict:
    fields = {_local(k): v for k, v in el.attrib.items()}
    for child in el:
        if len(child) == 0:
            tag = _local(child.tag)
            text = (child.text or "").strip()
            if text or tag in QUESTION_KEYS:
                fields.setdefault(tag, text)
    return fields


def _is_question_el(fields: dict) -> bool:
    """A question element, or one with an ID and an empty question (kept as input_error)."""
    if any(fields.get(k) for k in QUESTION_KEYS):
        return True
    return any(k in fields for k in QUESTION_KEYS) and any(fields.get(k) for k in ID_KEYS)


def _rows_from_xml(data: bytes) -> list[dict]:
    try:
        root = ET.fromstring(data)
    except ET.ParseError as e:
        raise InputError(f"Invalid XML: {e}") from e
    rows = []
    for el in root.iter():
        fields = _xml_fields(el)
        if el is not root and _is_question_el(fields):
            rows.append(fields)
    if not rows:
        for el in root.iter():
            if _local(el.tag) in QUESTION_KEYS and (el.text or "").strip():
                rows.append(
                    {
                        **{_local(k): v for k, v in el.attrib.items()},
                        "question": el.text.strip(),
                    }
                )
    return rows


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeError:
            continue
    return data.decode("utf-8", "replace")


def _rows_from_xlsx(data: bytes) -> list[dict]:
    import openpyxl

    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        it = wb.worksheets[0].iter_rows(values_only=True)
        head = [str(h or "").strip() for h in next(it)]
        return [dict(zip(head, r)) for r in it if any(r)]
    except Exception as e:  # noqa: BLE001 - any corrupt workbook is an input error
        raise InputError(f"Cannot read the workbook: {e}") from e


def _rows_from_csv(text: str) -> list[dict]:
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return list(csv.DictReader(io.StringIO(text, newline=""), dialect=dialect))


def _lines(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:[-*•]|\d{1,3}[.)])\s+", "", line).strip()
        if line:
            out.append({"question": line})
    return out


def sniff_suffix(data: bytes) -> str:
    if data[:2] == b"PK":
        return ".xlsx"
    head = data[:2048].lstrip(b"\xef\xbb\xbf \t\r\n")
    if head.startswith(b"<"):
        return ".xml"
    if head[:1] in (b"[", b"{"):
        text = _decode(data)
        try:
            json.loads(text)
            return ".json"
        except ValueError:
            pass
        if all(x.strip().startswith("{") for x in text.splitlines() if x.strip()):
            return ".jsonl"
    return ".txt"


def _line_error(n: int, raw: str, reason: str) -> dict:
    m = re.search(r'"(?:id|nr|no|number|question_id|qid)"\s*:\s*"?([^",}\s]+)', raw, re.I)
    return {
        "id": m.group(1) if m else str(n),
        "question": raw.strip()[:2000],
        "input_error": f"line {n}: {reason}",
    }


def _normalize(rows: list[dict]) -> list[dict]:
    out = []
    for n, r in enumerate(rows, 1):
        if not isinstance(r, dict):
            continue
        if r.get("input_error"):
            out.append({k: r[k] for k in ("id", "question", "input_error")})
            continue
        low = {str(k).strip().lower(): v for k, v in r.items() if k is not None}
        rid = next(
            (str(low[k]).strip() for k in ID_KEYS if low.get(k) not in (None, "")),
            "",
        )
        q = next((low[k] for k in QUESTION_KEYS if low.get(k)), None)
        if not q:
            texts = [
                str(v).strip()
                for k, v in low.items()
                if k not in ID_KEYS and isinstance(v, str) and len(v.strip()) > 8
            ]
            q = texts[0] if len(low) <= 2 and texts else None
        if not q or not str(q).strip():
            if rid:
                out.append({"id": rid, "question": "", "input_error": "empty question"})
            continue
        out.append({"id": rid or str(n), "question": str(q).strip()})
    return out


def parse_bytes(
    data: bytes, filename: str = "", suffix: str | None = None
) -> tuple[list[dict], str]:
    """Return ([{id, question}], format suffix such as '.xml')."""
    suffix = (suffix or Path(filename).suffix).lower()
    if suffix not in SUFFIXES:
        suffix = sniff_suffix(data)
    if suffix == ".json":
        try:
            rows = _rows_from_json(json.loads(_decode(data)))
        except ValueError as e:
            raise InputError(f"Invalid JSON: {e}") from e
    elif suffix == ".jsonl":
        rows = []
        for n, x in enumerate(_decode(data).splitlines(), 1):
            if not x.strip():
                continue
            try:
                got = _rows_from_json(json.loads(x))
            except ValueError as e:
                rows.append(_line_error(n, x, f"invalid JSON ({e})"))
                continue
            if not got:
                rows.append(_line_error(n, x, "no question found"))
            for g in got:
                if isinstance(g, dict) and not any(
                    str(k).strip().lower() in ID_KEYS for k in g
                ):
                    g = {**g, "id": str(n)}
                rows.append(g)
    elif suffix == ".xml":
        rows = _rows_from_xml(data)
    elif suffix == ".csv":
        rows = _rows_from_csv(_decode(data))
    elif suffix in (".xlsx", ".xlsm"):
        rows = _rows_from_xlsx(data)
    else:
        suffix, rows = ".txt", _lines(_decode(data))
    return _normalize(rows), suffix


def parse_text(text: str) -> list[dict]:
    return _normalize(_lines(text))


def read_questions(path: Path) -> list[dict]:
    try:
        return parse_bytes(path.read_bytes(), path.name)[0]
    except InputError as e:
        raise SystemExit(str(e)) from e


# ---- rows -------------------------------------------------------------------

_MARKER = re.compile(r"\s*\[P\d+\]")


def clean_answer(text: str) -> str:
    return re.sub(r"\s+([.,;:!?])", r"\1", _MARKER.sub("", text or "")).strip()


def source_label(s: dict) -> str:
    where = f"p. {s['page']}" if s.get("page") else (s.get("locator") or "")
    return " | ".join(
        x
        for x in (s.get("title") or "", str(s.get("version") or "").strip(), where)
        if x
    )


def sources_str(sources: list[dict]) -> str:
    seen, out = set(), []
    for s in sources:
        label = source_label(s)
        if label and label not in seen:
            seen.add(label)
            out.append(label)
    return "; ".join(out)


_SRC_KEYS = (
    "id",
    "title",
    "file",
    "version",
    "doc_lang",
    "locator",
    "page",
    "quote",
    "chunk_id",
    "kind",
    "highlight",
    "highlight_mode",
    "via",
    "doc_type",
)


class _Zurich(tzinfo):
    """Europe/Zurich by EU rules, used when the tz database is missing (never UTC)."""

    @staticmethod
    def _last_sunday(year: int, month: int) -> datetime:
        d = datetime(year, month, 31, 1)
        return d - timedelta(days=(d.weekday() + 1) % 7)

    def _dst(self, dt: datetime) -> bool:
        naive = dt.replace(tzinfo=None)
        start = self._last_sunday(naive.year, 3) + timedelta(hours=1)
        end = self._last_sunday(naive.year, 10) + timedelta(hours=2)
        return start <= naive < end

    def utcoffset(self, dt):
        return timedelta(hours=2 if self._dst(dt) else 1)

    def dst(self, dt):
        return timedelta(hours=1 if self._dst(dt) else 0)

    def tzname(self, dt):
        return "CEST" if self._dst(dt) else "CET"

    def fromutc(self, dt):
        naive = dt.replace(tzinfo=None)
        start = self._last_sunday(naive.year, 3) + timedelta(hours=1)
        end = self._last_sunday(naive.year, 10) + timedelta(hours=1)
        return dt + timedelta(hours=2 if start <= naive < end else 1)


def _tz():
    try:
        from zoneinfo import ZoneInfo

        return ZoneInfo("Europe/Zurich")
    except Exception:  # noqa: BLE001 - tzdata missing
        return _Zurich()


def now_iso() -> str:
    return datetime.now(_tz()).isoformat(timespec="milliseconds")


def error_row(item: dict, reason: str) -> dict:
    """Row for an input that cannot be answered (unparseable line, empty question)."""
    now = now_iso()
    return {
        "id": item["id"],
        "question": item.get("question", ""),
        "request": item.get("question", ""),
        "answer": "",
        "response": "",
        "answer_cited": "",
        "outcome": "input_error",
        "reason": reason,
        "sources": "",
        "evidence": "",
        "confidence": "",
        "confidence_level": "",
        "model": "",
        "start_timestamp": now,
        "end_timestamp": now,
        "response_time_s": 0.0,
        "retries": 0,
        "error": "",
        "source_list": [],
    }


def make_row(
    item: dict,
    res: dict | None,
    seconds: float,
    retries: int = 0,
    error: str = "",
    start_iso: str | None = None,
) -> dict:
    """One flat answer row from an answer.ask() result, or from an error when res is None.

    start_timestamp/end_timestamp are ISO 8601 with offset; end = start + response_time_s.
    """
    start = datetime.fromisoformat(start_iso) if start_iso else datetime.now(_tz()) - timedelta(seconds=seconds)
    end = start + timedelta(seconds=seconds)
    base = {
        "id": item["id"],
        "question": item["question"],
        "request": item["question"],
        "start_timestamp": start.isoformat(timespec="milliseconds"),
        "end_timestamp": end.isoformat(timespec="milliseconds"),
        "response_time_s": round(seconds, 2),
        "retries": retries,
    }
    if res is None:
        return {
            **base,
            "answer": "",
            "response": "",
            "answer_cited": "",
            "outcome": "error",
            "reason": "",
            "sources": "",
            "evidence": "",
            "confidence": "",
            "confidence_level": "",
            "model": "",
            "error": error,
            "source_list": [],
        }
    srcs = res.get("sources") or []
    ev = res.get("evidence") or {}
    answer = clean_answer(res.get("answer", ""))
    return {
        **base,
        "answer": answer,
        "response": answer,
        "answer_cited": res.get("answer", ""),
        "outcome": res.get("status", ""),
        "reason": res.get("reason") or "",
        "sources": sources_str(srcs),
        "evidence": ev.get("level", "") if res.get("status") == "answer" else "",
        "evidence_reasons": ev.get("reasons") or [],
        "confidence": res.get("confidence", "") if res.get("status") == "answer" else "",
        "confidence_level": res.get("confidence_level", "") if res.get("status") == "answer" else "",
        "model": res.get("model", ""),
        "error": "",
        "language": res.get("language"),
        "source_list": [{k: s.get(k) for k in _SRC_KEYS} for s in srcs],
    }


def summary(rows: list[dict]) -> dict:
    done = [r for r in rows if r.get("outcome")]
    times = [float(r["response_time_s"]) for r in done]
    outcomes: dict[str, int] = {}
    for r in done:
        outcomes[r["outcome"]] = outcomes.get(r["outcome"], 0) + 1
    return {
        "n": len(rows),
        "answered": len(done),
        "median_s": round(statistics.median(times), 2) if times else None,
        "max_s": round(max(times), 2) if times else None,
        "outcomes": outcomes,
    }


def summary_line(rows: list[dict]) -> str:
    s = summary(rows)
    oc = ", ".join(f"{k} {v}" for k, v in sorted(s["outcomes"].items()))
    return f"{s['answered']}/{s['n']} answered, median {s['median_s']} s, max {s['max_s']} s ({oc})"


# ---- writers ----------------------------------------------------------------


def to_csv(rows: list[dict], fields: list[str] = SFS_FIELDS) -> bytes:
    buf = io.StringIO(newline="")
    w = csv.DictWriter(
        buf, fieldnames=fields, extrasaction="ignore", lineterminator="\r\n"
    )
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def to_json(rows: list[dict]) -> bytes:
    return json.dumps(rows, ensure_ascii=False, indent=2).encode("utf-8")


def to_xml(rows: list[dict]) -> bytes:
    root = ET.Element("answers")
    for r in rows:
        a = ET.SubElement(
            root,
            "answer",
            id=str(r["id"]),
            status=str(r["outcome"]),
            response_time_s=str(r["response_time_s"]),
        )
        ET.SubElement(a, "request").text = r["question"]
        ET.SubElement(a, "response").text = r["answer"]
        for tag in ("reason", "evidence", "start_timestamp", "end_timestamp", "model", "error"):
            if r.get(tag):
                ET.SubElement(a, tag).text = str(r[tag])
        srcs = ET.SubElement(a, "sources")
        for s in r.get("source_list") or []:
            attrs = {
                k: str(v)
                for k, v in s.items()
                if v
                and k in ("title", "file", "version", "doc_lang", "locator", "page")
            }
            ET.SubElement(srcs, "source", attrs).text = s.get("quote") or ""
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


_MIRROR = ("request", "response", "outcome", "reason", "sources", "evidence",
           "start_timestamp", "end_timestamp", "response_time_s", "model")


def _set_child(el: ET.Element, tag: str, text: str) -> None:
    for c in el:
        if _local(c.tag) == tag:
            c.text = text
            return
    ET.SubElement(el, tag).text = text


def mirror_xml(source: bytes, rows: list[dict]) -> bytes | None:
    """Their XML with the answer fields added to each question element; None when it cannot be mapped."""
    try:
        root = ET.fromstring(source)
    except ET.ParseError:
        return None
    by_id = {str(r["id"]): r for r in rows}
    n = hit = 0
    for el in root.iter():
        fields = _xml_fields(el)
        if el is root or not _is_question_el(fields):
            continue
        n += 1
        rid = next((str(fields[k]).strip() for k in ID_KEYS if fields.get(k)), str(n))
        r = by_id.get(rid)
        if r is None:
            continue
        hit += 1
        for tag in _MIRROR:
            _set_child(el, tag, str(r.get(tag, "")))
    if not hit:
        return None
    ET.indent(root)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _cell(v):
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        return "'" + v
    return v


def to_xlsx(rows: list[dict], fields: list[str] = SFS_FIELDS) -> bytes:
    import openpyxl
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Answers"
    ws.append(fields)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append([_cell(r.get(f)) for f in fields])
    widths = {"id": 8, "request": 50, "response": 80, "sources": 60, "reason": 18}
    for i, f in enumerate(fields, 1):
        ws.column_dimensions[get_column_letter(i)].width = widths.get(f, 16)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def write_outputs(rows: list[dict], out: Path, as_xml: bool = False) -> None:
    """CLI helper: csv at `out`, plus .json next to it and .xml when asked."""
    out.write_bytes(to_csv(rows, FULL_FIELDS))
    out.with_suffix(".json").write_bytes(to_json(rows))
    if as_xml:
        out.with_suffix(".xml").write_bytes(to_xml(rows))
