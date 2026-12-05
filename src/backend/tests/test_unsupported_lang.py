import pytest

from app import answer
from app.lang import UNSUPPORTED_TEXT, unsupported

from .conftest import FakeLLM

FOREIGN = [
    ("ru", "Какая длина шурупа нужна для 250 мм изоляции на бетоне?"),
    ("ru", "Можно ли заменить RP50n на RP75n при TIA-T25-6,3×90 и 250 мм?"),
    ("zh", "250毫米保温层需要多长的螺丝？"),
    (
        "ro",
        "Ce lungime de șurub este necesară pentru 250 mm izolație pe beton? Care manșon trebuie folosit?",
    ),
    ("es", "¿Qué tornillo necesito para 250 mm de aislamiento en hormigón?"),
    ("nl", "Welke schroef moet ik gebruiken voor beton?"),
]

SUPPORTED = [
    "Welche Schraube für 250 mm Dämmung auf Beton?",
    "Wie lang mues d Schrube si für 200 mm Dämmig?",
    "Was isch d Setztiefi vo de TIA?",
    "Tge lunghezza ha la BS-6,1?",
    "Tge grossezza minimala sto avair il lain per la BS-6,1?",
    "Quale vite per calcestruzzo?",
    "Quelle vis pour le béton ?",
    "Which BS-6,1 Länge für Holz?",
    "BS-6,1 x 80 Materialnummer",
    "RP50n TIA-T25-6,3×90 250 mm",
    "Is the BS-6,1 suitable for aerated concrete?",
    "Kann ich bei der TIA-T25-6,3×90 statt RP50n die RP75n nehmen, 250 mm Aufbau?",
    "Which sleeve for 250 mm build-up on C20/25 concrete, Setztiefe 30 mm?",
]


@pytest.mark.parametrize("code,q", FOREIGN)
def test_other_languages_are_detected(code, q):
    assert unsupported(q) == code


@pytest.mark.parametrize("q", SUPPORTED)
def test_supported_languages_are_never_unsupported(q):
    assert unsupported(q) is None


def test_unsupported_question_gets_fixed_text_without_model_call():
    class NoCall(FakeLLM):
        def chat(self, *a, **k):
            raise AssertionError("no Apertus call for an unsupported language")

    class R:
        chunks: list = []

    res = answer.ask(FOREIGN[0][1], R(), NoCall(""))
    assert res["status"] == "no_answer" and res["reason"] == "unsupported_language"
    assert res["answer"] == UNSUPPORTED_TEXT and res["language"] == "ru"


def test_spanish_portuguese_catalan_are_unsupported_not_italian():
    from app import lang

    assert lang.unsupported("¿Cuál es la longitud del tornillo BS-6,1?") == "es"
    assert lang.unsupported("Cual es la longitud maxima de la BS-6,1 para la cubierta de acero?") == "es"
    assert lang.unsupported("Puedo usar el BS-6,1 en madera?") == "es"
    assert lang.unsupported("Qual é o comprimento do parafuso BS-6,1?") == "pt"
    assert lang.unsupported("Qual é a espessura mínima da chapa para o BS-6,1?") == "pt"
    assert lang.unsupported("Quina és la llargada del cargol BS-6,1?") == "ca"
    for q in [
        "Qual è la lunghezza della vite BS-6,1?",
        "Quale lunghezza minima deve avere la vite per la lamiera?",
        "Tge lunghezza ha la BS-6,1?",
        "Quala lunghezza minimala sto avair il lain per la BS-6,1?",
        "Quelle est la longueur de la vis BS-6,1 ?",
        "Wie lang ist die BS-6,1?",
    ]:
        assert lang.unsupported(q) is None, q
