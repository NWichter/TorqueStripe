import re

from . import prompts
from .llm import LLM
from .textnorm import is_special, tokenize

MAX_TURNS = 3
SHORT_WORDS = 7

FOLLOWUP_WORDS = re.compile(
    r"\b(it|its|that|this|those|these|them|they|the same|also|and|what about|how about|"
    r"es|das|dies|diese[rnms]?|dazu|davon|damit|auch|und|was ist mit|wie ist es mit|"
    r"ça|cela|celui|celle|aussi|et|quant à|"
    r"questo|quello|anche|e|invece)\b",
    re.I,
)


def _has_code(text: str) -> bool:
    return any(is_special(t) for t in tokenize(text))


# Greetings, thanks, goodbyes and acknowledgements (DE, Swiss German, FR, IT, Romansh, EN). A message made only
# of these words is small talk: it never becomes a product question.
SMALLTALK = {
    "de": r"hallo|hallöchen|guten (morgen|tag|abend)|moin|servus|hi|hey|danke( schön| sehr| vielmals)?|vielen dank|"
    r"tschüss|tschüs|auf wiedersehen|bis bald|alles klar|ok(ay)?|super|prima|gut|wie geht'?s|grüss gott",
    "gsw": r"grüezi( mitenand)?|grüessech|hoi|sali|salü|merci vilmal|danke vilmal|ade|uf widerluege|tschau",
    "fr": r"bonjour|bonsoir|salut|coucou|merci( beaucoup| bien)?|au revoir|à bientôt|bonne journée|d'accord|ça va",
    "it": r"buongiorno|buonasera|ciao|salve|grazie( mille| tante)?|arrivederci|a presto|va bene|come va",
    "rm": r"allegra|bun di|buna saira|grazia( fitg)?|a revair|adieu|co vai",
    "en": r"hello|hi( there)?|hey|good (morning|afternoon|evening)|thanks?( a lot| you( very much)?)?|thank you|"
    r"bye|goodbye|see you|cheers|ok(ay)?|great|how are you",
}
_SMALLTALK_RE = {
    k: re.compile(
        rf"^(?:(?:{v})(?:\s+(?:team|all|zusammen|tous|tutti|leute|everyone|sfs|torquestripe))?[\s,.!?;:)(-]*)+$",
        re.I,
    )
    for k, v in SMALLTALK.items()
}
SMALLTALK_REPLY = {
    "de": "Hallo! Wobei kann ich helfen? Fragen Sie z. B. nach einem Produkt, einer Klemmlänge, einer Kombination oder einem Fehlerbild auf der Baustelle.",
    "gsw": "Hallo! Wobei kann ich helfen? Fragen Sie z. B. nach einem Produkt, einer Klemmlänge, einer Kombination oder einem Fehlerbild auf der Baustelle.",
    "fr": "Bonjour ! Comment puis-je vous aider ? Posez par exemple une question sur un produit, une longueur de serrage, une combinaison ou un problème sur le chantier.",
    "it": "Buongiorno! Come posso aiutarla? Chieda per esempio di un prodotto, di una lunghezza di serraggio, di una combinazione o di un problema in cantiere.",
    "rm": "Allegra! Co poss jau gidar? Dumandai per exempel suenter in product, ina lunghezza da serrar, ina cumbinaziun u in problem sin il plazzal.",
    "en": "Hello! How can I help? Ask for example about a product, a clamping length, a combination or a problem on site.",
}


def smalltalk(message: str) -> str | None:
    """Language code of a pure greeting / thanks / goodbye message, else None."""
    m = " ".join(message.strip().split())
    if not m or len(m.split()) > 6 or any(ch.isdigit() for ch in m):
        return None
    for lang, rx in _SMALLTALK_RE.items():
        if rx.match(m):
            return "de" if lang == "gsw" else lang
    return None


# Not a question at all: greetings / thanks (above), keyboard mash, emoji or punctuation only. A bare product code
# ("BS-6,1") is not in this class: it is a question without the ask and gets a clarifying question.
NOT_A_QUESTION_REPLY = {
    "de": "Das sieht nicht nach einer Frage zu SFS-Produkten aus. Fragen Sie nach einem Produkt, einem Untergrund oder einem Aufbau.",
    "fr": "Cela ne ressemble pas à une question sur les produits SFS. Posez une question sur un produit, un support ou un complexe de toiture.",
    "it": "Non sembra una domanda sui prodotti SFS. Chieda di un prodotto, di un supporto o di una stratigrafia.",
    "rm": "Quai na para betg ina dumonda davart products SFS. Dumandai suenter in product, in fundament u ina construcziun.",
    "en": "This doesn't look like a question about SFS products. Ask about a product, a substrate or a build-up.",
}
_KEY_ROWS = ("qwertzuiopü", "qwertyuiop", "azertyuiop", "asdfghjklöä", "qsdfghjklm", "yxcvbnm", "zxcvbnm", "wxcvbn")
_VOWELS = set("aeiouyäöüàâéèêëîïôùûœ")


def _mash(tok: str) -> bool:
    """A token typed without meaning: a run of 4+ neighbouring keys ('asdf', 'jklö'), one letter repeated, or 5+
    letters without a vowel. Product codes carry digits and never match; short codes (TPR, RP) are too short."""
    t = tok.lower()
    if not t.isalpha() or len(t) < 3:
        return False
    if len(set(t)) == 1:
        return True
    if len(t) >= 4 and any(t[i : i + 4] in row for row in _KEY_ROWS for i in range(len(t) - 3)):
        return True
    return len(t) >= 5 and not (set(t) & _VOWELS)


def not_a_question(message: str) -> tuple[str, str] | None:
    """(language code, kind) for a message that is not a question at all, else None. kind: 'smalltalk' (greeting,
    thanks, goodbye) or 'noise' (keyboard mash, emoji or punctuation only). Rules only, no model call."""
    m = " ".join(message.strip().split())
    if not m:
        return None
    lang = smalltalk(m)
    if lang:
        return lang, "smalltalk"
    if not any(ch.isalnum() for ch in m):
        return "en", "noise"
    toks = re.findall(r"\w+", m)
    if toks and len(toks) <= 4 and all(_mash(t) for t in toks):
        return "en", "noise"
    return None


FRAGMENT = re.compile(
    r"\d|\b(mm|cm|kn|steel|stahl|acier|acciaio|holz|timber|bois|legno|beton|concrete|béton|calcestruzzo)\b",
    re.I,
)


def is_followup(message: str, history: list[dict]) -> bool:
    """Only a fragment that answers a pending clarifying question, or a message that clearly refers to the
    previous answer, is merged with the history. Greetings and arbitrary short messages are not."""
    if not history or not_a_question(message):
        return False
    words = message.split()
    if history[-1].get("status") == "clarify" and not smalltalk(
        history[-1].get("question", "")
    ):
        return len(words) <= SHORT_WORDS or bool(FOLLOWUP_WORDS.search(message))
    if len(words) <= SHORT_WORDS and (
        FOLLOWUP_WORDS.search(message) or FRAGMENT.search(message)
    ):
        return True
    return (
        bool(FOLLOWUP_WORDS.search(message))
        and not _has_code(message)
        and len(words) <= 14
    )


def _turn_text(t: dict) -> str:
    titles = ", ".join(t.get("titles") or [])
    out = f"User: {t.get('question', '')}\nAssistant ({t.get('status', '')}): {t.get('answer', '')}"
    return out + (f"\nSources: {titles}" if titles else "")


def rewrite(
    message: str, history: list[dict], llm: LLM, model: str | None = None
) -> tuple[str, int, int]:
    """Standalone version of a follow-up message; the original on any failure."""
    convo = "\n\n".join(_turn_text(t)[:1200] for t in history[-MAX_TURNS:])
    try:
        res = llm.chat(
            [
                {"role": "system", "content": prompts.text("REWRITE")},
                {
                    "role": "user",
                    "content": f"Earlier turns:\n{convo}\n\nLast message: {message}\n\nStandalone question:",
                },
            ],
            model=model,
            max_tokens=200,
            retries=0,
        )
    except Exception:  # noqa: BLE001 - the original message still works
        return message, 0, 0
    text = res.text.strip().strip('"').strip()
    text = text.splitlines()[0].strip() if text else ""
    if not text or len(text) > 600:
        return message, res.input_tokens, res.output_tokens
    return text, res.input_tokens, res.output_tokens
