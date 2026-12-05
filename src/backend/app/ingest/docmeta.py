"""Per-document metadata: type, product codes, version and date, language group."""

import re
from pathlib import PurePosixPath

OFFICIAL_TYPES = {
    "product_sheet",
    "dop",
    "eta",
    "epd",
    "catalogue",
    "operating_instructions",
    "recommendation",
}

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".gif", ".tif", ".tiff", ".bmp", ".webp"}

CODE_RE = re.compile(
    r"(?<![A-Za-z0-9])([A-Z][A-Za-z0-9]{0,5}(?:-[A-Za-z0-9]{1,5}){0,3}[-,.]\d(?:[,.]\d)?[A-Za-z]?)(?![A-Za-z0-9])"
)
LANG_TOK = re.compile(r"(?i)[_\- .](en|de|fr|it|dt)(?=[_\- .]|$)")
VER_TOK = re.compile(r"(?<![A-Za-z0-9])[Vv](\d+(?:\.\d+)+|\d+)(?![A-Za-z0-9])")
DATE_RES = (
    re.compile(r"(?<!\d)(20\d{2})[_\-.](\d{2})[_\-.](\d{2})(?!\d)"),
    re.compile(r"(?<!\d)(\d{2})[.](\d{2})[.](20\d{2})(?!\d)"),
    re.compile(r"(?<!\d)(20\d{2})(\d{2})(\d{2})(?!\d)"),
)
YEAR_RE = re.compile(r"(?<!\d)(20[12]\d)(?!\d)")


def doc_type(rel: str, kind: str, first_text: str = "") -> str:
    p = rel.replace("\\", "/")
    low = p.lower()
    name = PurePosixPath(low).name
    if kind == "image" or PurePosixPath(low).suffix in IMAGE_EXT:
        return "image"
    if kind == "srt" or ".transcript." in name:
        return "transcript"
    folder = low.split("/")[0]
    if folder.startswith("product sheets"):
        return "product_sheet"
    if folder.startswith("dops") or "declaration of performance" in name:
        return "dop"
    if folder.startswith("eta"):
        return "eta"
    if folder.startswith("epd"):
        return "epd"
    if folder.startswith("catalogue"):
        return "catalogue"
    if folder.startswith("warrant"):
        return "warranty"
    if folder.startswith("fm coc") or "fm approval" in name:
        return "fm_approval"
    if folder.startswith("operating"):
        return "operating_instructions"
    if folder.startswith("hardboard") or "recommendation" in name:
        return "recommendation"
    head = first_text[:600].lower()
    if "product sheet" in name or "product sheet" in head[:120]:
        return "product_sheet"
    if "declaration of performance" in head or "leistungserkl" in head:
        return "dop"
    if "environmental product declaration" in head:
        return "epd"
    return "other"


def normalize_code(code: str) -> str:
    """BS-6,1 == BS-6.1 == BS6,1; length marks x and × agree."""
    c = code.lower().replace("×", "x").replace(",", ".").replace("_", ".")
    return re.sub(r"[^a-z0-9.]", "", c)


def find_codes(text: str, limit: int = 12) -> list[str]:
    out: list[str] = []
    for m in CODE_RE.finditer(text):
        raw = m.group(1).rstrip(".,")
        if len(raw) < 4 or not any(c.isalpha() for c in raw):
            continue
        n = normalize_code(raw)
        if n not in out:
            out.append(n)
        if len(out) >= limit:
            break
    return out


def parse_date(*texts: str) -> str | None:
    """First date found as ISO (YYYY-MM-DD), else a bare year (YYYY)."""
    for t in texts:
        for i, rx in enumerate(DATE_RES):
            m = rx.search(t)
            if not m:
                continue
            y, mo, d = (m[1], m[2], m[3]) if i != 1 else (m[3], m[2], m[1])
            if 1 <= int(mo) <= 12 and 1 <= int(d) <= 31:
                return f"{y}-{mo}-{d}"
    for t in texts:
        m = YEAR_RE.search(t)
        if m:
            return m[1]
    return None


def version_sort_key(version: str | None, date: str | None) -> tuple:
    """Comparable key: (version numbers, date). Missing parts sort lowest."""
    nums = tuple(int(x) for x in re.findall(r"\d+", version or ""))
    return (nums, date or "")


def language_group(rel: str) -> str:
    """Same document in several languages or versions shares this id (folder + stem without lang, version, date)."""
    p = PurePosixPath(rel.replace("\\", "/"))
    stem = p.stem
    stem = re.sub(r"(?i)\.transcript$", "", stem)
    stem = LANG_TOK.sub("", " " + stem + " ")
    stem = VER_TOK.sub("", stem)
    for rx in DATE_RES:
        stem = rx.sub("", stem)
    stem = YEAR_RE.sub("", stem)
    stem = re.sub(r"[^a-z0-9]+", "", stem.lower())
    folder = "/".join(p.parts[:-1]).lower()
    return f"{folder}/{stem}"


def build_meta(rel: str, kind: str, meta: dict, first_text: str) -> dict:
    """Extra metadata keys for the document (kept next to title/version/doc_lang)."""
    name = PurePosixPath(rel.replace("\\", "/")).name
    stem = PurePosixPath(name).stem
    version = meta.get("version")
    date = parse_date(stem, rel, first_text[:1500])
    codes = find_codes(f"{stem} {meta.get('title', '')}")
    if len(codes) < 3:
        codes = (codes + [c for c in find_codes(first_text[:1500]) if c not in codes])[
            :8
        ]
    return {
        "doc_type": doc_type(rel, kind, first_text),
        "product_codes": codes,
        "version_date": date,
        "language_group_id": language_group(rel),
        "version": version,
    }
