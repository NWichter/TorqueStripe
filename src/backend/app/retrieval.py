import json
import math
import os
import pickle
import threading
from collections import Counter, defaultdict
from pathlib import Path

from .config import index_dir
from .glossary import expand
from .textnorm import detect_lang, fix_mojibake, is_special, tokenize

K1, B = 1.2, 0.75
SPECIAL_WEIGHT = 2.5
TITLE_REPEAT = 3
ANCHOR_BONUS = 3.0


def doc_tokens(c: dict) -> tuple[list[str], set[str]]:
    anchor = tokenize(c["title"]) + tokenize(c["file"])
    toks = (
        tokenize(c["text"]) + tokenize(c["title"]) * TITLE_REPEAT + tokenize(c["file"])
    )
    return toks, {t for t in anchor if is_special(t)}


class Retriever:
    def __init__(self, chunks: list[dict]):
        self.chunks = chunks
        self.postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self.anchors: dict[str, list[int]] = defaultdict(list)
        self.lengths: list[int] = []
        for i, c in enumerate(chunks):
            toks, anchor = doc_tokens(c)
            self.lengths.append(len(toks))
            for t, n in Counter(toks).items():
                self.postings[t].append((i, n))
            for t in anchor:
                self.anchors[t].append(i)
        self.avgdl = sum(self.lengths) / max(len(self.lengths), 1)
        self.idf = {
            t: math.log(1 + (len(chunks) - len(p) + 0.5) / (len(p) + 0.5))
            for t, p in self.postings.items()
        }

    def search(self, query: str, k: int = 8) -> list[tuple[dict, float]]:
        qtf = Counter(tokenize(query))
        scores: dict[int, float] = defaultdict(float)
        for t, qn in qtf.items():
            post = self.postings.get(t)
            if not post:
                continue
            special = is_special(t)
            w = self.idf[t] * (SPECIAL_WEIGHT if special else 1.0) * min(qn, 2)
            for i, tf in post:
                norm = tf + K1 * (1 - B + B * self.lengths[i] / self.avgdl)
                scores[i] += w * tf * (K1 + 1) / norm
            if special:
                for i in self.anchors.get(t, ()):
                    scores[i] += ANCHOR_BONUS
        top = sorted(scores.items(), key=lambda x: -x[1])[:k]
        return [(self.chunks[i], s) for i, s in top]


def correct_tokens(retriever: "Retriever", text: str, limit: int = 4) -> str:
    """Likely corrections for query words missing from the index vocabulary (typos), as extra query text."""
    import difflib

    vocab = getattr(retriever, "_vocab", None)
    if vocab is None:
        vocab = {}
        for t, post in retriever.postings.items():
            if len(post) >= 3 and t.isalpha() and len(t) >= 4:
                vocab.setdefault(t[0], []).append(t)
        retriever._vocab = vocab
    out: list[str] = []
    for tok in tokenize(text):
        if len(out) >= limit:
            break
        if len(tok) < 5 or not tok.isalpha() or tok in retriever.postings:
            continue
        best, score = None, 0.0
        for cand in vocab.get(tok[0], ()):
            if abs(len(cand) - len(tok)) > 2:
                continue
            r = difflib.SequenceMatcher(None, tok, cand).ratio()
            if r > score:
                best, score = cand, r
        if best and score >= 0.84:
            out.append(best)
    return " ".join(out)


def make_query(question: str, translation: str | None = None) -> str:
    return " ".join(x for x in (question, translation, expand(question)) if x)


def load_chunks(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        chunks = [json.loads(line) for line in f if line.strip()]
    for c in chunks:
        c["title"] = fix_mojibake(c["title"])
    return chunks


def load_retriever(directory: Path | None = None) -> Retriever | None:
    d = Path(directory or index_dir())
    cp = d / "chunks.jsonl"
    if not cp.exists():
        return None
    pk = d / "bm25.pkl"
    st = cp.stat()
    stamp = [st.st_mtime_ns, st.st_size, "titles-fixed"]
    if pk.exists():
        try:
            data = pickle.loads(pk.read_bytes())
            if data["stamp"] == stamp:
                data["retriever"].loaded_from = str(d)
                return data["retriever"]
        except Exception:  # noqa: BLE001 - stale or corrupt cache, rebuild
            pass
    r = Retriever(load_chunks(cp))
    r.loaded_from = str(d)
    try:
        pk.write_bytes(pickle.dumps({"stamp": stamp, "retriever": r}))
    except OSError:
        pass
    return r


class Translator:
    """Question to English through Apertus, cached on disk. Does nothing without a key."""

    def __init__(self, llm, cache_path: Path | None = None):
        self.llm = llm
        self.path = cache_path or (index_dir() / "translations.json")
        self._lock = threading.Lock()
        try:
            self.cache = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.cache = {}

    def to_english(self, question: str) -> tuple[str | None, int, int]:
        """Returns (translation or None, input tokens, output tokens)."""
        if self.llm is None or not self.llm.configured or detect_lang(question) == "en":
            return None, 0, 0
        if question in self.cache:
            return self.cache[question], 0, 0
        try:
            res = self.llm.chat(
                [
                    {
                        "role": "system",
                        "content": "Translate the user's question into English. Keep product names, codes and numbers unchanged. Output only the translation.",
                    },
                    {"role": "user", "content": question},
                ],
                max_tokens=150,
            )
        except Exception:  # noqa: BLE001 - retrieval still works on the original
            return None, 0, 0
        text = res.text.strip().strip('"')
        if text:
            self.save(question, text)
        return text or None, res.input_tokens, res.output_tokens

    def save(self, question: str, text: str) -> None:
        """Write the cache through a temp file and rename, so readers never see a partial file."""
        with self._lock:
            self.cache[question] = text
            tmp = self.path.with_name(f"{self.path.name}.{os.getpid()}.tmp")
            try:
                tmp.write_text(
                    json.dumps(self.cache, ensure_ascii=False), encoding="utf-8"
                )
                os.replace(tmp, self.path)
            except OSError:
                tmp.unlink(missing_ok=True)
