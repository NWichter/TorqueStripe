"""Confidence label shown under an answer, derived from the evidence level."""

CONFIDENCE = {
    "high": {"en": "High", "de": "Hoch", "fr": "Élevée", "it": "Alta", "rm": "Auta"},
    "medium": {"en": "Medium", "de": "Mittel", "fr": "Moyenne", "it": "Media", "rm": "Mesauna"},
    "low": {"en": "Low", "de": "Niedrig", "fr": "Faible", "it": "Bassa", "rm": "Bassa"},
}
CONFIDENCE_LABEL = {
    "en": "AI confidence",
    "de": "KI Konfidenz",
    "fr": "Confiance IA",
    "it": "Affidabilità IA",
    "rm": "Fidanza IA",
}



def confidence_key(ev: dict | str | None) -> str:
    """The one rule: evidence level (and, for limited, its severity) to high / medium / low.

    verified is high, supported is medium, limited is medium when only minor reasons hold it back and low as soon
    as a major reason is present (or the severity is not known), conflicting is low.
    """
    level = ev.get("level") if isinstance(ev, dict) else ev
    if level == "verified":
        return "high"
    if level == "supported":
        return "medium"
    if level == "limited" and isinstance(ev, dict) and ev.get("severity") == "minor":
        return "medium"
    return "low"


def confidence(ev: dict | str | None, lang: str) -> dict:
    """Label only, no percentage: the wording of the reviewed SFS answers. Takes the evidence dict (or a bare level)."""
    key = confidence_key(ev)
    word = CONFIDENCE[key].get(lang) or CONFIDENCE[key]["en"]
    label = CONFIDENCE_LABEL.get(lang, CONFIDENCE_LABEL["en"])
    return {"key": key, "level": word, "line": f"{label}: {word}"}


def stamp_confidence(res: dict) -> dict:
    """Set the confidence fields of an answer result from its evidence; the only source the clients read."""
    if res.get("status") == "answer" and res.get("evidence"):
        conf = confidence(res["evidence"], res.get("language") or "en")
        res["confidence_level"], res["confidence"] = conf["key"], conf["level"]
    else:
        res.pop("confidence_level", None)
        res.pop("confidence", None)
    return res
