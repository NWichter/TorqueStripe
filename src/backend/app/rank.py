"""Post-retrieval ranking: language copies and document versions."""


from .ingest.docmeta import version_sort_key
from .textnorm import numbers

PREFERRED_FALLBACK = "en"


def _signature(c: dict) -> tuple:
    nums = sorted(numbers(c["text"]))[:14]
    return (c.get("language_group_id"), c.get("page"), tuple(nums))


def dedupe_languages(
    hits: list[tuple[dict, float]], prefer: str
) -> list[tuple[dict, float]]:
    """Of hits that are the same passage in several languages keep the question's language, else EN."""
    groups: dict[tuple, list[int]] = {}
    for i, (c, _) in enumerate(hits):
        if not c.get("language_group_id") or len(numbers(c["text"])) < 3:
            continue
        groups.setdefault(_signature(c), []).append(i)
    drop: set[int] = set()
    for idxs in groups.values():
        if len(idxs) < 2:
            continue
        langs = {hits[i][0].get("doc_lang") for i in idxs}
        if len(langs) < 2:
            continue

        def rank(i: int) -> tuple:
            lang = hits[i][0].get("doc_lang")
            return (
                0 if lang == prefer else 1 if lang == PREFERRED_FALLBACK else 2,
                -hits[i][1],
            )

        keep = min(idxs, key=rank)
        drop |= set(idxs) - {keep}
    return [h for i, h in enumerate(hits) if i not in drop]


def _versions(retriever) -> dict:
    """group id -> {version key -> list of chunks}, only groups with more than one version."""
    cached = getattr(retriever, "_versions", None)
    if cached is not None:
        return cached
    groups: dict[str, dict[tuple, list[dict]]] = {}
    for c in retriever.chunks:
        g = c.get("language_group_id")
        if not g:
            continue
        key = version_sort_key(c.get("version"), c.get("version_date"))
        if key == ((), ""):
            continue
        groups.setdefault(g, {}).setdefault((key, c.get("doc_id")), []).append(c)
    out = {}
    for g, byver in groups.items():
        keys = {k[0] for k in byver}
        if len(keys) > 1:
            out[g] = byver
    retriever._versions = out
    return out


def prefer_newest(
    hits: list[tuple[dict, float]], retriever
) -> tuple[list[tuple[dict, float]], dict[str, dict]]:
    """Swap older-version hits for the same page of the newest version.

    Returns (hits, newer) where newer maps chunk id -> {title, version, locator, file} of a newer
    version that could not be substituted (older chunk stays, flagged).
    """
    versions = _versions(retriever)
    if not versions:
        return hits, {}
    out, newer, seen = [], {}, set()
    for c, s in hits:
        g = c.get("language_group_id")
        byver = versions.get(g)
        if not byver:
            out.append((c, s))
            continue
        mine = version_sort_key(c.get("version"), c.get("version_date"))
        # a version is only "newer" in the same language
        cand = [
            (k, chunks)
            for k, chunks in byver.items()
            if k[0] > mine and chunks[0].get("doc_lang") == c.get("doc_lang")
        ]
        if not cand:
            out.append((c, s))
            continue
        k, chunks = max(cand, key=lambda kv: kv[0][0])
        same = [
            x
            for x in chunks
            if x.get("page") == c.get("page") and x["locator"] == c["locator"]
        ]
        if same:
            sub = same[0]
            if sub["id"] not in seen:
                out.append((sub, s))
                seen.add(sub["id"])
            continue
        out.append((c, s))
        first = chunks[0]
        newer[c["id"]] = {
            "title": first["title"],
            "version": first.get("version") or first.get("version_date"),
            "locator": first["locator"],
            "file": first["file"],
            "chunk_id": first["id"],
        }
    # drop exact duplicates introduced by substitution
    uniq, ids = [], set()
    for c, s in out:
        if c["id"] not in ids:
            ids.add(c["id"])
            uniq.append((c, s))
    return uniq, newer


def newer_for(chunk: dict, retriever) -> dict | None:
    """Newest same-language version of the chunk's document, as {title, version, locator}, if any."""
    _, newer = prefer_newest([(chunk, 0.0)], retriever)
    return newer.get(chunk["id"])


def diversify(hits: list[tuple[dict, float]], per_page: int = 3) -> list[tuple[dict, float]]:
    """At most `per_page` chunks of the same table/page, so one big table does not crowd out other passages."""
    seen: dict[tuple, int] = {}
    out = []
    for c, s_ in hits:
        key = (c.get("doc_id"), c.get("page"), bool(c.get("table")))
        seen[key] = seen.get(key, 0) + 1
        if seen[key] <= per_page or c.get("page") is None:
            out.append((c, s_))
    return out
