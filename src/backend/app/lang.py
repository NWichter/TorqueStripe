"""Question language: word heuristics first, a one-word Apertus call when they are unsure."""

import re
import time
from collections import OrderedDict

from .textnorm import detect_lang_detail

LANGS = ("en", "de", "fr", "it", "rm")

# what the answer prompt names; Swiss German questions are answered in Standard German
ANSWER_NAME = {
    "de": "German (Standard German, also when the question is in Swiss German dialect)",
    "en": "English",
    "fr": "French",
    "it": "Italian",
    "rm": "Romansh (Rumantsch Grischun)",
}

_LLM_WORDS = {
    "german": ("de", None),
    "swiss german": ("de", "gsw"),
    "swissgerman": ("de", "gsw"),
    "french": ("fr", None),
    "italian": ("it", None),
    "romansh": ("rm", None),
    "english": ("en", None),
}
_cache: OrderedDict[str, tuple[str, str | None]] = OrderedDict()

DETECT_PROMPT = (
    "Identify the language of the user's text. Product codes and numbers do not count. "
    "Answer with exactly one of: German, SwissGerman, French, Italian, Romansh, English."
)


def words_only(question: str) -> str:
    """The question without tokens that contain digits: a code such as 'IR2-S-4,8' (decimal comma) reads as German."""
    text = " ".join(re.sub(r"\S*\d\S*", " ", question).split())
    return text if len(text) >= 3 else question.strip()


def _ask_llm(llm, question: str) -> tuple[str, str | None] | None:
    text = words_only(question)
    key = text.lower()
    if key in _cache:
        return _cache[key]
    try:
        res = llm.chat(
            [
                {"role": "system", "content": DETECT_PROMPT},
                {"role": "user", "content": text[:300]},
            ],
            max_tokens=6,
            retries=0,
            timeout=8,
        )
    except Exception:  # noqa: BLE001 - the heuristic result still works
        return None
    word = res.text.strip().strip(".\"'").lower().replace("_", " ")
    hit = _LLM_WORDS.get(word) or next(
        (v for k, v in _LLM_WORDS.items() if k in word), None
    )
    if hit:
        _cache[key] = hit
        while len(_cache) > 500:
            _cache.popitem(last=False)
    return hit


UNSUPPORTED_TEXT = "This language is not supported. Please ask in German, French, Italian, Romansh or English."

# letters of other scripts: (first, last code point, language reported)
_SCRIPTS = (
    (0x0400, 0x04FF, "ru"),  # Cyrillic (reported as Russian)
    (0x0370, 0x03FF, "el"),
    (0x0590, 0x05FF, "he"),
    (0x0600, 0x06FF, "ar"),
    (0x0900, 0x097F, "hi"),
    (0x0E00, 0x0E7F, "th"),
    (0x3040, 0x30FF, "ja"),
    (0xAC00, 0xD7AF, "ko"),
    (0x4E00, 0x9FFF, "zh"),
)

# function words that the supported languages (incl. Swiss German, Romansh) do not use
_FOREIGN = {
    "ro": set(
        "este pentru și şi sunt trebuie poate această acest care folosit șurub șuruburi lungimea grosimea înlocui cât câte unde".split()
    ),
    "es": set(
        "qué cuál cuáles cuántos cuánto tornillo tornillos longitud necesito puedo cómo está están también usar hormigón".split()
    ),
    "pt": set(
        "qual quais parafuso parafusos comprimento não você preciso posso usar concreto também".split()
    ),
    "nl": set(
        "welke schroef schroeven lengte hoeveel moet kan ik het een voor beton gebruiken niet".split()
    ),
    "pl": set(
        "jaka jaki jakie śruba śruby długość jest czy dla mogę użyć betonu".split()
    ),
    "tr": set("hangi vida uzunluğu için nedir mı mi beton kullanabilir".split()),
}
_WORDS = re.compile(r"[^\W\d_]+")

# Spanish, Portuguese and Catalan look like Italian to the word counts (la, del, per, qual). These words and
# letters do not occur in German, French, Italian, Romansh or English questions, so they decide even when the
# Italian score is high ("qual é" is Portuguese, "qual è" Italian).
_IBERIAN = {
    "es": set(
        "cuál cuáles qué cuánto cuánta cuántos cuántas cómo dónde cuándo longitud tornillo tornillos hormigón "
        "necesito necesita puedo puede debo madera acero chapa espesor aislamiento cubierta taladro anclaje "
        "también está están arandela tuerca mínima máxima utilizar sirve hay".split()
    ),
    "pt": set(
        "é não você comprimento parafuso parafusos betão aço madeira espessura isolamento telhado cobertura "
        "furo preciso posso devo também está utilizar arruela porca qual-é mínima máxima".split()
    ),
    "ca": set(
        "és llargada cargol cargols formigó necessito puc fusta gruix acer teulada "
        "coberta aïllament amb també mínima màxima".split()
    ),
}
_IBERIAN_CHARS = {"es": "¿¡ñ", "pt": "ãõ", "ca": "·"}


def _iberian(question: str) -> str | None:
    low = question.lower().replace("’", "'")
    words = [w.split("'")[-1] for w in re.findall(r"[^\W\d_]+(?:'[^\W\d_]+)?", low)]
    best = None
    for code, vocab in _IBERIAN.items():
        hits = sum(1 for w in words if w in vocab) + 2 * sum(
            1 for ch in low if ch in _IBERIAN_CHARS[code]
        )
        if hits >= 2 and (best is None or hits > best[1]):
            best = (code, hits)
    return best[0] if best else None


def unsupported(question: str) -> str | None:
    """Language code of a question in a language we do not answer, else None (rules only, no model call).

    Product codes, numbers and Latin-script words of the supported languages never make a question unsupported.
    """
    letters = [ch for ch in question if ch.isalpha()]
    if not letters:
        return None
    counts: dict[str, int] = {}
    for ch in letters:
        o = ord(ch)
        for lo, hi, code in _SCRIPTS:
            if lo <= o <= hi:
                counts[code] = counts.get(code, 0) + 1
                break
    if counts:
        code, n = max(counts.items(), key=lambda kv: kv[1])
        if n >= 0.3 * len(letters):
            return code
    ib = _iberian(question)
    if ib:
        return ib
    d = detect_lang_detail(question)
    if d["confident"]:
        return None
    words = [w.lower() for w in _WORDS.findall(question)]
    top = max(d["scores"].values(), default=0)
    best = None
    for code, vocab in _FOREIGN.items():
        hits = sum(1 for w in words if w in vocab)
        if hits >= 2 and hits > top and (best is None or hits > best[1]):
            best = (code, hits)
    return best[0] if best else None


def resolve(question: str, llm=None) -> dict:
    """{'code': answer language, 'dialect': 'gsw'|None, 'source': heuristic|llm|default, 'ms': int}."""
    t0 = time.perf_counter()
    d = detect_lang_detail(question)
    source = "heuristic" if d["confident"] else "default"
    code, dialect = d["code"], d["dialect"]
    if not d["confident"] and llm is not None and getattr(llm, "configured", False):
        hit = _ask_llm(llm, question)
        if hit:
            code, dialect, source = hit[0], hit[1], "llm"
    return {
        "code": code,
        "dialect": dialect,
        "source": source,
        "scores": d["scores"],
        "ms": round((time.perf_counter() - t0) * 1000),
    }


def answer_name(code: str) -> str:
    return ANSWER_NAME.get(code, ANSWER_NAME["en"])
