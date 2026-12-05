"""Ask an engineer: routing signal, a message preview and the e-mail itself.

The routing signal is rule-based (no LLM). It fires for questions that need an engineer's judgement (calculation, loads,
a deviation or combination beyond the documented systems, a project decision, conflicting sources), never for price,
stock, delivery, out-of-scope or simply missing documents or sizes. Guests may send too.
During the hackathon every message goes to ENGINEER_MAIL_TO; the chosen engineer is named in the subject and body.
SMTP settings come from SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD and MAIL_FROM_NAME and are never logged.
"""

import html
import os
import re
import smtplib
import ssl
import time
import uuid
from email.message import EmailMessage
from email.utils import formataddr

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from . import levers, norm, projects, qlog, question_rules, users

router = APIRouter()
FILE = "engineer.jsonl"
R = re.I

NOT_ENGINEER = re.compile(
    r"\b(price|prices|preis\w*|prix|prezzo|prezzi|cost|kosten|ean|gtin|delivery|lieferzeit\w*|lieferbar\w*|livraison|consegna|"
    r"stock|lagerbestand|lager|availability|verf[üu]gbar\w*|disponibilit\w*|webshop|sap|order number|bestellnummer)\b",
    R,
)
SIGNALS = {
    "calculation": re.compile(
        r"(embedment|verankerungstiefe|profondeur d.ancrage|calculat\w*|berechn\w*|nachweis\w*|statik|statisch\w*|structural|dimensioni\w*|dimensionier\w*|bemess\w*|calcul(er|s)?\b|calcola\w*|how many .{0,40}per (m2|m²|square))",
        R,
    ),
    "loads": re.compile(
        r"(wind ?(load|zone|suction|uplift)s?|windlast\w*|windzone\w*|windsog\w*|snow ?load\w*|schneelast\w*|charge de vent|zone de vent|carico (del )?vento|"
        r"\bwind\b.{0,30}\b(zone|load)|\bzone [1-4]\b|erdbeben|seismic)",
        R,
    ),
    "deviation": re.compile(
        r"(non-?standard|nicht standard\w*|deviat\w*|abweich\w*|sonder(l[öo]sung|fall|konstruktion)|special case|instead of the (documented|specified|standard)|"
        r"anstatt|statt (der|des|dem)|not (listed|documented|approved)|nicht (aufgef[üu]hrt|dokumentiert|zugelassen)|"
        r"(can|could|may) we (use|combine|replace|substitute|omit)|d[üu]rfen wir|k[öo]nnen wir .{0,40}(verwenden|kombinieren|ersetzen|weglassen)|"
        r"combination of .{0,40} and|kombination aus|combinaison de|combinazione di)",
        R,
    ),
    "project": re.compile(
        r"(our (project|roof|building|case)|this (project|roof|building)|unser\w* (projekt|dach|geb[äa]ude)|notre (projet|toit|b[âa]timent)|il nostro (progetto|tetto)|"
        r"should we|sollen wir|devons.nous|dobbiamo|what do you recommend|was empfehlen sie|welche l[öo]sung empfehl\w*)",
        R,
    ),
}
# ENGINEER_PRECISE: a documented value (setting or embedment depth, "structural concrete", Italian "dimensioni" = sizes)
# is no calculation; an embedment depth counts only as a stated requirement with a number.
CALC_PRECISE = re.compile(
    r"((embedment|verankerungs|setting|setz)\w*( depth)?\w* (of|von|de|di) (min\w*\.? )?\d|profondeur d.ancrage (de|d.au moins) \d|"
    r"calculat\w*|berechn\w*|nachweis\w*|statik|statisch\w*|structural (analysis|calculation|design|engineer\w*|verification|check)|"
    r"dimensionier\w*|dimensionn\w*|dimensionament\w*|dimensionare|bemess\w*|calcul(er|s)?\b|calcola\w*|how many .{0,40}per (m2|m²|square))",
    R,
)
DECISION = re.compile(
    r"(should we|can we|could we|sollen wir|d[üu]rfen wir|k[öo]nnen wir|devons.nous|dobbiamo|recommend|empfehl\w*|recommand\w*|consigli\w*|"
    r"which one (to|should)|choose|decide|entscheid\w*|interpret\w*)",
    R,
)
REASON_TEXT = {
    "calculation": {
        "en": "a calculation",
        "de": "eine Berechnung",
        "fr": "un calcul",
        "it": "un calcolo",
    },
    "loads": {
        "en": "loads such as wind or snow",
        "de": "Lasten wie Wind oder Schnee",
        "fr": "des charges comme le vent ou la neige",
        "it": "carichi come vento o neve",
    },
    "deviation": {
        "en": "a deviation or combination beyond the documented systems",
        "de": "eine Abweichung oder Kombination ausserhalb der dokumentierten Systeme",
        "fr": "un écart ou une combinaison hors des systèmes documentés",
        "it": "una deviazione o combinazione oltre i sistemi documentati",
    },
    "project": {
        "en": "a decision for a specific project",
        "de": "eine Entscheidung für ein bestimmtes Projekt",
        "fr": "une décision pour un projet précis",
        "it": "una decisione per un progetto specifico",
    },
    "conflict": {
        "en": "sources that conflict and need interpretation",
        "de": "widersprüchliche Quellen, die Interpretation brauchen",
        "fr": "des sources contradictoires à interpréter",
        "it": "fonti contrastanti da interpretare",
    },
}
STATEMENT = {
    "en": "This needs an engineer's judgement: it involves {r}. Please ask an engineer below.",
    "de": "Das braucht die Einschätzung eines Ingenieurs: Es geht um {r}. Bitte unten einen Ingenieur fragen.",
    "fr": "Cela demande l'avis d'un ingénieur : il s'agit de {r}. Merci de demander à un ingénieur ci-dessous.",
    "it": "Serve il giudizio di un ingegnere: riguarda {r}. Chiedi a un ingegnere qui sotto.",
}
STATEMENT_FR = "Cela demande l'avis d'un ingénieur, car la question porte sur {r}. Merci de demander à un ingénieur ci-dessous."


def reason_for(question: str, res: dict | None = None) -> str | None:
    """The reason an engineer is needed, or None. Price, stock, delivery, out-of-scope and missing documents never qualify."""
    res = res or {}
    if res.get("needs_engineer") or question_rules.reduces_fasteners(question or ""):
        return "loads"
    if res.get("reason") in ("webshop_or_sap", "out_of_scope") or NOT_ENGINEER.search(
        question or ""
    ):
        return None
    precise = levers.on("ENGINEER_PRECISE")
    for name, rx in SIGNALS.items():
        if precise and name == "calculation":
            rx = CALC_PRECISE
        if rx.search(question or ""):
            return name
    if (res.get("evidence") or {}).get("level") == "conflicting" and DECISION.search(question or ""):
        return "conflict"
    return None


def suggest(res: dict, question: str) -> None:
    """Mark the response and say plainly that an engineer is needed. The small ask link needs no flag."""
    why = reason_for(question, res)
    res["engineer"] = {"suggested": bool(why), "reason": why}
    if why and res.get("rule") == "safety:fastener_reduction":
        res["needs_engineer"] = True
        return
    if why:
        lang = res.get("language") if res.get("language") in STATEMENT else "en"
        tpl = STATEMENT_FR if lang == "fr" and levers.on("ENGINEER_PRECISE") else STATEMENT[lang]
        line = tpl.format(r=REASON_TEXT[why][lang])
        res["answer"] = f"{res.get('answer') or ''}\n\n{line}".strip()


class Turn(BaseModel):
    question: str = Field("", max_length=600)
    answer: str = Field("", max_length=1500)
    status: str = ""


class MessageIn(BaseModel):
    question: str = Field(min_length=2, max_length=600)
    chat: list[Turn] = Field(default_factory=list, max_length=8)
    log_id: str | None = None
    project_id: str | None = None
    engineer_id: str
    comment: str = Field("", max_length=500)
    reason: str | None = None


OUTCOME = {
    "answer": "Answer",
    "no_answer": "No answer in the documents",
    "clarify": "Clarification needed",
}
WHY = {
    "calculation": "It needs a calculation or a measure that depends on the exact project.",
    "loads": "It involves loads such as wind or snow that go beyond the documents.",
    "deviation": "It asks for a deviation or combination beyond the documented systems.",
    "project": "It is a decision for a specific project.",
    "conflict": "The sources conflict and need interpretation.",
}


def _plain(text: str) -> str:
    """The answer without the routing sentence that suggest() appended."""
    marks = tuple(v.split("{r}")[0][:22] for v in STATEMENT.values())
    paras = [p for p in (text or "").split("\n\n") if not p.strip().startswith(marks)]
    return "\n\n".join(paras).strip()


def base_url() -> str:
    return os.getenv("PUBLIC_BASE_URL", "https://torquestripe.apertool.ch").rstrip("/")


def _links(entry: dict | None) -> list[dict]:
    out = []
    for s in (entry or {}).get("cited") or []:
        cid = s.get("chunk_id")
        if not cid:
            continue
        ch = norm.chunk(cid) or {}
        part = "page.png" if ch.get("kind") == "pdf" else "text"
        out.append(
            {
                "title": s.get("title") or ch.get("title") or cid,
                "locator": s.get("locator") or "",
                "url": f"{base_url()}/api/source/{cid}/{part}",
            }
        )
    return out


def _build_lines(p: dict | None) -> list[str]:
    r = (p or {}).get("roof") or {}
    out = []
    for label, k in (
        ("Deck", "deck"),
        ("Insulation", "insulation"),
        ("Membrane", "membrane"),
    ):
        layer = r.get(k) or {}
        if layer.get("type"):
            mm = layer.get("thickness_mm")
            out.append(
                f"{label}: {layer['type']}" + (f" {mm:g} mm" if mm is not None else "")
            )
    return out


def mail_mode() -> str:
    """"send" (real SMTP) or "preview" (message shown, nothing sent). Default: send only when SMTP is configured."""
    mode = os.getenv("ENGINEER_MAIL_MODE", "").strip().lower()
    if mode in ("send", "preview"):
        return mode
    return "send" if os.getenv("SMTP_HOST", "").strip() and _recipient() else "preview"


def _compose(body: MessageIn, asker: dict, ref: str = "TS-preview") -> dict:
    eng = users.BY_ID.get(body.engineer_id)
    if not eng or not eng.get("engineer"):
        raise HTTPException(422, "Pick an engineer.")
    proj = projects.get(body.project_id)
    entry = next((e for e in qlog._read("qlog.jsonl") if e["id"] == body.log_id), None) if body.log_id else None
    why = body.reason if body.reason in WHY else reason_for(body.question)
    question = body.question.strip()
    build = _build_lines(proj)
    where = (
        f"{proj['name']} ({proj['location']})"
        if proj and proj.get("location")
        else (proj["name"] if proj else "No project selected")
    )
    level = (entry or {}).get("evidence") or ""
    level = level.get("level") if isinstance(level, dict) else level
    outcome = OUTCOME.get((entry or {}).get("status") or "", "Not available")
    found = _plain((entry or {}).get("answer") or "")
    links = _links(entry)
    log = [f"Q: {t.question}\nA: {_plain(t.answer)[:300]}" for t in body.chat[-3:] if t.question]
    first = eng["name"].split()[0]
    short = question if len(question) <= 70 else question[:70].rsplit(" ", 1)[0] + "..."
    subject = (
        f"[{ref}] [For: {eng['name']}] TorqueStripe: engineering question"
        + (f" for {proj['name']}" if proj else "")
        + f": {short}"
    )
    lines = [
        f"For: {eng['name']} (demo, {'delivered to test inbox' if mail_mode() == 'send' else 'not sent'})",
        "",
        f"Hello {first},",
        "",
        f"{asker['name']} asked TorqueStripe a question that needs an engineer's judgement.",
        "",
        "QUESTION",
        question,
        "",
        "PROJECT",
        where,
        *build,
        "",
        "WHY AN ENGINEER",
        WHY.get(why or "", "The asker wants an engineer to look at this."),
        "",
        "WHAT TORQUESTRIPE FOUND",
        f"Outcome: {outcome}" + (f", evidence level: {level}" if level else ""),
        found or "No answer text available.",
    ]
    if links:
        lines += ["", "SOURCES"] + [f"- {x['title']}, {x['locator']}: {x['url']}" for x in links]
    if log:
        lines += ["", "CHAT LOG (last turns)"] + log
    if body.comment.strip():
        lines += ["", "COMMENT FROM " + asker["name"].upper(), body.comment.strip()]
    if body.log_id:
        lines += ["", f"Conversation reference: {body.log_id}"]
    lines += ["", "Best regards", asker["name"]]
    teams = {
        "title": "Engineering question from TorqueStripe",
        "subtitle": f"{asker['name']} to {eng['name']}",
        "facts": [
            {"k": "Project", "v": where},
            {"k": "Build-up", "v": ", ".join(build) or "Not set"},
            {"k": "Why you", "v": WHY.get(why or "", "Asker request")},
            {"k": "Outcome", "v": outcome + (f", {level}" if level else "")},
        ],
        "question": question,
        "found": found[:500],
        "links": links,
        "comment": body.comment.strip(),
    }
    return {
        "eng": eng,
        "proj": proj,
        "why": why,
        "question": question,
        "subject": subject,
        "text": "\n".join(lines),
        "links": links,
        "teams": teams,
    }


def _html(text: str, links: list[dict]) -> str:
    """Plain text as simple HTML: headings in bold, source URLs as links."""
    out = []
    for line in text.split("\n"):
        esc = html.escape(line)
        if line and line == line.upper() and any(c.isalpha() for c in line):
            out.append(f"<p><b>{esc}</b></p>")
        elif not line:
            continue
        else:
            for x in links:
                u = html.escape(x["url"])
                esc = esc.replace(u, f'<a href="{u}">{u}</a>')
            out.append(f"<div>{esc}</div>")
    return '<div style="font-family:Segoe UI,Arial,sans-serif;font-size:14px;line-height:1.45">' + "".join(out) + "</div>"


@router.post("/api/engineer/message")
def message(body: MessageIn, x_demo_user: str | None = Header(None)) -> dict:
    """The message an engineer would get, as e-mail text and as a compact Teams card. Records nothing, sends nothing."""
    m = _compose(body, users.current(x_demo_user))
    return {"mode": mail_mode(), "to": _to(m), "subject": m["subject"], "email": m["text"], "teams": m["teams"]}


@router.get("/api/engineer/mode")
def mode() -> dict:
    return {"mode": mail_mode()}


def _to(m: dict) -> str:
    """Who the message is for: the test inbox when sending, the engineer in preview mode."""
    if mail_mode() == "send" and _recipient():
        return _recipient()
    return f"{m['eng']['name']} <{m['eng']['id']}@sfs.example>"


def _recipient() -> str:
    return os.getenv("ENGINEER_MAIL_TO", "").strip()


def _smtp_config() -> dict:
    cfg = {
        "host": os.getenv("SMTP_HOST", "").strip(),
        "port": int(os.getenv("SMTP_PORT", "").strip() or 587),
        "user": os.getenv("SMTP_USER", "").strip(),
        "password": os.getenv("SMTP_PASSWORD", ""),
        "to": _recipient(),
        "name": os.getenv("MAIL_FROM_NAME", "").strip() or "TorqueStripe",
    }
    if not cfg["host"] or not cfg["to"]:
        raise HTTPException(503, "E-mail not configured. Set SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD and ENGINEER_MAIL_TO on the server.")
    return cfg


@router.post("/api/engineer/send")
def send(body: MessageIn, x_demo_user: str | None = Header(None)) -> dict:
    """Send the message by SMTP (STARTTLS). Every message goes to ENGINEER_MAIL_TO; the engineer is named in the text."""
    asker = users.current(x_demo_user)
    mid = uuid.uuid4().hex[:10]
    if mail_mode() == "preview":
        m = _compose(body, asker, f"TS-{mid}")
        qlog._append(
            FILE,
            {
                "id": mid,
                "status": "prepared",
                "prepared_at": users.now_iso(),
                "ts": int(time.time()),
                "engineer_id": m["eng"]["id"],
                "engineer_name": m["eng"]["name"],
                "asked_by": asker["name"],
                "question": m["question"],
                "log_id": body.log_id,
                "project_id": m["proj"]["id"] if m["proj"] else None,
                "reason": m["why"],
            },
        )
        users.audit("engineer_prepared", asker, f"for {m['eng']['name']}: {m['question']}", m["proj"]["id"] if m["proj"] else None, mid)
        return {"sent": False, "mode": "preview", "id": mid, "engineer_name": m["eng"]["name"], "to": _to(m), "subject": m["subject"], "email": m["text"]}
    cfg = _smtp_config()
    m = _compose(body, asker, f"TS-{mid}")
    sender = cfg["user"] if "@" in cfg["user"] else cfg["to"]
    msg = EmailMessage()
    msg["Subject"], msg["To"], msg["From"] = m["subject"], cfg["to"], formataddr((cfg["name"], sender))
    msg.set_content(m["text"])
    msg.add_alternative(_html(m["text"], m["links"]), subtype="html")
    try:
        with smtplib.SMTP(cfg["host"], cfg["port"], timeout=20) as srv:
            srv.ehlo()
            srv.starttls(context=ssl.create_default_context())
            srv.ehlo()
            if cfg["user"]:
                srv.login(cfg["user"], cfg["password"])
            srv.mail(sender)
            srv.rcpt(cfg["to"])
            code, _resp = srv.data(msg.as_bytes())
    except (smtplib.SMTPException, OSError) as e:
        raise HTTPException(502, f"The e-mail could not be sent ({type(e).__name__}).") from None
    if code != 250:
        raise HTTPException(502, f"The mail server answered {code}.")
    qlog._append(
        FILE,
        {
            "id": mid,
            "status": "sent",
            "sent_at": users.now_iso(),
            "ts": int(time.time()),
            "to": cfg["to"],
            "engineer_id": m["eng"]["id"],
            "engineer_name": m["eng"]["name"],
            "asked_by": asker["name"],
            "question": m["question"],
            "log_id": body.log_id,
            "project_id": m["proj"]["id"] if m["proj"] else None,
            "reason": m["why"],
            "smtp_code": code,
        },
    )
    users.audit("engineer_sent", asker, f"to {m['eng']['name']}: {m['question']}", m["proj"]["id"] if m["proj"] else None, mid)
    return {"sent": True, "mode": "send", "id": mid, "engineer_name": m["eng"]["name"], "smtp_code": code}


REPLY = {
    "calculation": "Please send me the deck type and the wind zone of this roof. I will confirm the exact fastener and sleeve length after checking the embedment and the build-up.",
    "loads": "The documents do not cover this load case. Please send me the roof geometry and the wind zone; I will check it and come back with a fastening pattern.",
    "deviation": "A replacement is only possible if the alternative keeps the approval and the load values of the documented system. Please send me its data sheet and I will check it before you order.",
    "project": "I would not decide this without the project data. Please send me the drawings and I will give you a recommendation.",
    "conflict": "The two sources differ. The newer document applies; I will check the older one with product management and confirm.",
}


@router.post("/api/engineer/{mid}/simulate-reply")
def simulate_reply(mid: str, x_admin_token: str | None = Header(None), x_demo_user: str | None = Header(None)) -> dict:
    """Demo only: a short example reply from the chosen engineer, stored as a project note. Real replies are a next step."""
    who = users.writer(x_admin_token, x_demo_user)
    rows = qlog._read(FILE)
    sent = next((r for r in rows if r["id"] == mid and r.get("status") in ("sent", "prepared")), None)
    if sent is None:
        raise HTTPException(404, "Unknown request.")
    if not sent.get("project_id"):
        raise HTTPException(422, "Select a project so the reply can be stored as a project note.")
    if any(r.get("status") == "simulated_reply" and r.get("ref") == mid for r in rows):
        raise HTTPException(409, "A reply was already simulated for this request.")
    reply = REPLY.get(sent.get("reason") or "", "Thanks for the details. I will look at this and come back to you.")
    now = users.now_iso()
    note = projects.add_note_fields(
        sent["project_id"],
        {
            "text": f"Q: {sent['question']} A: {reply}",
            "author": sent["engineer_name"],
            "engineer": True,
            "simulated": True,
            "asked_by": sent["asked_by"],
            "asked_at": sent.get("sent_at") or sent.get("prepared_at"),
            "answered_by": sent["engineer_name"],
            "answered_at": now,
            "request": mid,
        },
    )
    qlog._append(FILE, {"id": uuid.uuid4().hex[:10], "ref": mid, "status": "simulated_reply", "ts": int(time.time()), "note_id": note["id"]})
    users.audit("engineer_reply_simulated", who, f"{sent['engineer_name']} (simulated): {reply}", sent["project_id"], mid)
    return {"note_id": note["id"], "engineer_name": sent["engineer_name"], "simulated": True}


def stats() -> dict:
    rows = qlog._read(FILE)
    return {"sent": sum(1 for r in rows if r.get("status") == "sent"), "prepared": sum(1 for r in rows if r.get("status") == "prepared")}
