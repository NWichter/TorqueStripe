import re
import unicodedata

# compound tokens such as "bs-6,1", "2656413", "12,5", "isotak"
TOKEN_RE = re.compile(r"[A-Za-z0-9À-ÖØ-öø-ÿ]+(?:[-,.][A-Za-z0-9À-ÖØ-öø-ÿ]+)*")
NUM_RE = re.compile(r"\d+(?:[.,]\d+)*")

STOP = set(
    """a an the of to in on for and or is are be it its this that with as at by from
    der die das den dem des ein eine einen einem einer und oder ist sind mit für von zu im am auf bei aus nach
    le la les un une des du de et ou est sont pour par sur dans avec
    il lo gli i un uno una di da del della dei e o è sono per con su nel nella
    what which how does do can wie was welche welcher welches qui quel quelle quels quelles come quale""".split()
)


def fold(s: str) -> str:
    s = unicodedata.normalize("NFKD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    return s.replace("ß", "ss")


X_SPLIT = re.compile(r"(?<=[0-9])x(?=[0-9])")


def tokenize(text: str) -> list[str]:
    """Compound tokens plus their parts: 'BS-6,1x300' -> bs-6.1x300, bs-6.1, bs, 6, 1, 300."""
    out: list[str] = []
    for m in TOKEN_RE.finditer(fold(text.replace("×", "x"))):
        tok = m.group(0).replace(",", ".")
        pieces = [tok]
        if X_SPLIT.search(tok):
            idx = [mm.start() for mm in X_SPLIT.finditer(tok)][-1]
            pieces = [tok, tok[:idx], tok[idx + 1 :]]
        for piece in pieces:
            parts = [p for p in re.split(r"[-.]", piece) if p]
            if len(parts) > 1 or piece is not tok:
                out.append(piece)
            for p in parts:
                if p not in STOP and (piece is tok or len(parts) == 1 or p not in out[-3:]):
                    out.append(p)
    return out


def is_special(tok: str) -> bool:
    """Product codes and material numbers: contain a digit and are compound or long."""
    if not any(c.isdigit() for c in tok):
        return False
    if tok.isdigit():
        return len(tok) >= 5
    return "-" in tok or (any(c.isalpha() for c in tok) and len(tok) >= 3)


def canon_number(n: str) -> str:
    return n.replace(",", ".")


THOUSANDS = re.compile(r"^\d{1,3}(?:\.\d{3})+$")


def numbers(text: str) -> set[str]:
    """Numbers in canonical form: 6,0 == 6.0 == 6; '1 000', "1'000" and '1.000' read as 1000, but 6.1 is never 61."""
    t = text.replace(" ", " ").replace(" ", " ").replace("'", "")
    t = re.sub(r"(?<=\d) (?=\d{3}(?!\d))", "", t)
    out: set[str] = set()
    for m in NUM_RE.finditer(t):
        n = canon_number(m.group(0))
        out.add(n)
        if "." in n:
            tr = n.rstrip("0").rstrip(".") if n.split(".")[-1].strip("0") == "" else n
            out.add(tr)
            if THOUSANDS.match(m.group(0).replace(",", ".")) or THOUSANDS.match(m.group(0)):
                out.add(n.replace(".", ""))
    return out


_LANG_WORDS = {
    "de": "der die das und ist nicht kostet mit für von zu den dem ein eine welche wie bei muss wird kann auf im sind werden oder ich wir sie auch gibt es bis wo was".split(),
    "en": "the and is not with for of to which what how are must can be on or does do an there i we you also".split(),
    "fr": "le la les et est pas avec pour de du des une un quelle quel comment sont dans sur ou que il y a aussi".split(),
    "it": "il lo gli la le e è non con per di del della dei una un quale come sono nel su che o in ho si anche".split(),
    "rm": "il la ils las e da dal dals en che è èn na betg cun per ina in ed sco tge nua cura jau nus vus ella el quai quest questa pli sin sper".split(),
}
# words that settle the language on their own; shared function words only count once
_STRONG = {
    "de": set("welche welcher welches nicht muss kann gibt wieviel wieviele ich wir bitte schraube schrauben länge".split()),
    "en": set("which what how does the with must there please length screw".split()),
    "fr": set("quelle quel quels quelles comment avec pour est sont dans aussi vis longueur".split()),
    "it": set("quale quali come sono nel nella della dei anche perché vite lunghezza".split()),
    "rm": set("betg tge jau quai ina cun èn dals nua mintga davart sper tgenin quant tgi vul vulan pon".split()),
}
# Swiss German markers: words that Standard German does not use
_GSW = set(
    """chli isch nöd nüd ned öppis gits gaht chunnt hät hend mues muess chöi chönd cha chan bruuchi bruucht
    grüezi sali gseh luege gschwind dänn wänn mini dini unseri ghört wöli söli meh zäme uufe abe öpper
    nume au scho aso eifach dr de's em's""".split()
)
_WORD = re.compile(r"[a-zàâçéèêëîïìíôòóûùúüÿäöœß]+")


def detect_lang_detail(text: str) -> dict:
    """{'code': de|en|fr|it|rm, 'dialect': gsw|None, 'confident': bool, 'scores': {...}}.

    Swiss German is reported as dialect of 'de'; the answer language stays Standard German.
    """
    t = text.lower().replace("’", "'")
    words = _WORD.findall(t)[:400]
    if not words:
        return {"code": "en", "dialect": None, "confident": False, "scores": {}}
    sets = {k: set(v) for k, v in _LANG_WORDS.items()}
    scores = {
        lang: sum(1 for w in words if w in sets[lang])
        + 2 * sum(1 for w in words if w in _STRONG[lang])
        for lang in sets
    }
    gsw = sum(1 for w in words if w in _GSW)
    if gsw:
        scores["de"] += 2 * gsw
    ranked = sorted(scores.items(), key=lambda x: -x[1])
    best, top = ranked[0]
    second = ranked[1][1]
    if top == 0:
        return {"code": "en", "dialect": None, "confident": False, "scores": scores}
    dialect = "gsw" if best == "de" and gsw >= 1 and gsw * 2 >= top - gsw * 2 else None
    confident = top >= 3 and top - second >= 2
    return {"code": best, "dialect": dialect, "confident": confident, "scores": scores}


def detect_lang(text: str) -> str:
    return detect_lang_detail(text)["code"]


_MOJI = re.compile(r"[├┬┤┼╗╝╚╔║═┌┐└┘│─╤╥╧╨]|Ã[-¿]|Â[-¿]")


def fix_mojibake(s: str) -> str:
    """Undo UTF-8 bytes that were decoded as cp437 or latin-1 (typical for zip file names)."""
    if not s or not _MOJI.search(s):
        return s
    for enc in ("cp437", "cp1252", "latin-1"):
        try:
            return s.encode(enc).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
    return s
