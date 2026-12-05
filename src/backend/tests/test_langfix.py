from app import answer as A
from app import main
from app.textnorm import detect_lang_detail

from .test_guards import Seq, reply
from .test_quality import make_retriever


def test_english_question_with_german_product_terms_stays_english():
    for q in (
        "Which Hülse fits the RP50n and how long is the Hülse?",
        "What is the Hülse length of the RP50n?",
        "Can I use the Hülse + RP50n for the BS-4,8?",
    ):
        assert detect_lang_detail(q)["code"] == "en"


def test_romansh_question_is_not_italian():
    for q in (
        "Tge èsi la differenza tranter isofast ed isotak?",
        "Tge velocitad da rotaziun vegn recumandada per la BS-6,1 en lain?",
        "Pos jau duvrar la tgaglia RP50n cun la BS-4,8?",
    ):
        assert detect_lang_detail(q)["code"] == "rm"


def test_answer_in_the_wrong_language_is_rewritten_once():
    german = "Für Holz werden 300-700 rpm empfohlen und das Gerät muss mit einem Akkuschrauber gesetzt werden [P1]."
    english = "For wood 300-700 rpm is recommended [P1]."
    llm = Seq(reply(german), reply(english))
    res = A.ask(
        "What speed in wood is recommended for the ZZ-1,0?", make_retriever(), llm
    )
    assert res["status"] == "answer" and res["answer"].startswith("For wood")
    assert res.get("language_fixed") is True


def test_answer_in_the_right_language_is_kept():
    llm = Seq(reply("For wood 300-700 rpm is recommended [P1]."))
    res = A.ask(
        "What speed in wood is recommended for the ZZ-1,0?", make_retriever(), llm
    )
    assert res["status"] == "answer" and "language_fixed" not in res


def test_detection_prompt_gets_no_product_codes():
    from app import lang

    lang._cache.clear()
    seen = []

    class Stub:
        def chat(self, messages, **kw):
            seen.append(messages[-1]["content"])
            return type("R", (), {"text": "English"})()

    assert lang._ask_llm(Stub(), "drill bit IR2-S-4,8 steel") == ("en", None)
    assert seen == ["drill bit steel"]
    assert lang.words_only("4,8") == "4,8"


def test_warm_is_safe_without_index(monkeypatch):
    monkeypatch.setattr(main, "get_retriever", lambda: None)
    main.warm()
