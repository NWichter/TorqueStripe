"""Does an answer hold a conditional clause? Such an answer is never rated High.

Plain wording lists in DE / EN / FR / IT; no product names. A condition is a restriction on the stated
value ("only if", "otherwise", "unless", "depending on", a clause that opens with "with ..." or "without ...").
"""

import re

CONDITION = re.compile(
    r"\b(?:"
    # EN
    r"only\s+(?:if|when|where|for|with|without|in\s+case)|in\s+all\s+other\s+cases|in\s+other\s+cases|otherwise|"
    r"unless|provided\s+that|as\s+long\s+as|depend(?:s|ing)\s+on|subject\s+to|except\s+(?:for|when|if)|"
    r"if\s+(?:not|no|the|a|an|there|it|you|they)\b|"
    # DE
    r"nur\s+(?:wenn|falls|bei|mit|ohne|für|sofern|dann)|in\s+allen\s+(?:anderen|übrigen)\s+f[äa]llen|sonst|ansonsten|"
    r"andernfalls|sofern|au(?:ß|ss)er(?:\s+(?:wenn|bei|für))?|abh[äa]ngig\s+von|vorausgesetzt|"
    r"falls|solange|je\s+nach|wenn\s+(?:nicht|kein|die|der|das|ein|eine|es|man|sie)\b|"
    # FR
    r"seulement\s+si|uniquement\s+(?:si|lorsque|avec|sans|pour)|dans\s+tous\s+les\s+autres\s+cas|sinon|"
    r"sauf\s+(?:si|pour|en)|[àa]\s+condition\s+(?:que|de)|en\s+fonction\s+de|d[ée]pend(?:ant)?\s+de|"
    r"lorsque|pourvu\s+que|si\s+(?:non|aucun|le|la|les|un|une|il|on)\b|"
    # IT
    r"solo\s+(?:se|quando|con|senza|per)|soltanto\s+se|in\s+tutti\s+gli\s+altri\s+casi|altrimenti|"
    r"a\s+meno\s+che|tranne\s+(?:se|per)|eccetto|purch[ée]|a\s+condizione\s+che|dipend\w+\s+da|"
    r"se\s+(?:non|il|la|le|i|un|una|c'?)\b"
    r")",
    re.I,
)
# a clause that opens with with/without: "With cover plate: 15 mm", "Ohne Deckplatte gilt ..."
CLAUSE_HEAD = re.compile(
    r"(?:^|[.;:!?\n]\s*|[-•*]\s*)(?:with|without|mit|ohne|avec|sans|con|senza)\s+"
    r"(?:the\s+|a\s+|an\s+|der\s+|die\s+|das\s+|dem\s+|den\s+|einer?\s+|einem\s+|le\s+|la\s+|les\s+|un\s+|une\s+|"
    r"il\s+|lo\s+|i\s+|gli\s+|l')?[\w\-äöüéèàç]+(?:\s+[\w\-äöüéèàç]+){0,3}\s*(?:[:,]|\s(?:is|are|ist|sind|est|sont|è|sono|gilt|applies)\b)",
    re.I,
)
MARKER = re.compile(r"\[P\d+(?:\.\d+)?\]")


# "check if the battery is connected" asks the reader to find something out, it does not restrict the value
INSTRUCTION = re.compile(
    r"(?:check|verify|ensure|see|ask|determine|whether|confirm|test|ob|pr[üu]f\w*|kontrolli\w*|v[ée]rifi\w*|"
    r"controll\w*|verific\w*|assurez|s'assurer)\W+(?:\w+\W+){0,2}$",
    re.I,
)


def has_condition(answer: str) -> bool:
    text = MARKER.sub("", answer or "")
    for m in CONDITION.finditer(text):
        word = m.group(0).lower()
        if word.startswith(
            ("if", "si ", "se ", "wenn", "falls")
        ) and INSTRUCTION.search(text[max(0, m.start() - 30) : m.start()]):
            continue
        return True
    return bool(CLAUSE_HEAD.search(text))
