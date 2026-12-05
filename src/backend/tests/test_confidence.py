from app import confidence
from app.sentences import split_units


def test_split_units_exact_and_rows():
    text = "Features\n- Fast install. High pull-out values in steel.\nProduct code: X-1. L mm: 35; TL mm: 32; PU: 1000\nProduct code: X-2. L mm: 50; TL mm: 47; PU: 500"
    units = split_units(text)
    assert all(u in text for u in units)
    assert "Product code: X-1. L mm: 35; TL mm: 32; PU: 1000" in units


def test_confidence_label_wording():
    assert confidence.confidence("verified", "de")["line"] == "KI Konfidenz: Hoch"
    assert confidence.confidence("supported", "en")["line"] == "AI confidence: Medium"
    assert confidence.confidence("conflicting", "fr")["level"] == "Faible"
    assert confidence.confidence("unknown", "it")["level"] == "Bassa"


def test_team_note_caps_evidence_at_limited():
    from app import evidence as E

    src = [
        {
            "title": "Note",
            "locator": "n. 1",
            "highlight_mode": "exact",
            "secondary": True,
        }
    ]
    ch = [
        {
            "id": "n",
            "doc_type": "team_note",
            "title": "Note",
            "locator": "n. 1",
            "text": "",
        }
    ]
    out = E.assess(src, ch, conflicts=[])
    assert out["level"] == "limited"
    assert any("team note" in r for r in out["reasons"])
    plain = [{"title": "T", "locator": "p. 1", "highlight_mode": "exact"}]
    assert (
        E.assess(
            plain,
            [
                {
                    "id": "x",
                    "doc_type": "product_sheet",
                    "title": "T",
                    "locator": "p. 1",
                    "text": "",
                }
            ],
            conflicts=[],
        )["level"]
        == "verified"
    )
