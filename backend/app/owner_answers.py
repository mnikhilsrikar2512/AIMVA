"""Questions AIMVA can't answer, passed to the owner (owner, 2027-01-02).

The reply writer may only use known facts, so it tells a customer "the team will confirm" when something is missing.
It marks such a reply with a last line the customer never sees (ASK_OWNER). AIMVA then keeps the question on the lead
(a LeadEvent of kind "question"), alerts the owner, and keeps the lead on the waiting list until it is answered. The
owner's answer goes to the customer in their language and, when the owner agrees, is remembered for everyone who asks
later: replies, calls and the page's chat all read it through routers/voice.business_facts.
Remembered answers live in the concierge's config ("answers": [{"q", "a"}]), which the WhatsApp page can edit.
"""
import re
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .agents import setting
from .models import AgentSetting, Lead, LeadEvent, User, WaMessage, utcnow

KIND = "question"
MAX_SAVED, Q_MAX, A_MAX = 50, 300, 600
FACTS_MAX = 3000

ASK_RULE = ("If your message says the team will confirm something, add one last line the customer never sees: "
            "'ASK_OWNER all: ' and that question in plain English, without the customer's name or details; or "
            "'ASK_OWNER one: ' if it is only about this customer's own order, booking or case. Otherwise add no such line.")
_LINE = re.compile(r"[ \t]*\**ASK_OWNER\b\**[ \t]*\(?(all|one)?\)?\**[ \t]*:?\**[ \t]*(.*)", re.I)
# The writer forgot the line but still promised: English and Hinglish wording only.
_PROMISED = re.compile(r"\bteam\b.{0,40}\b(?:confirm|check and|get back|let you know)|\bconfirm (?:kar(?:ke|egi|enge)|chest|pann)", re.I)


def split(text: Optional[str], said: str = "") -> tuple:
    """(the message for the customer, the question for the owner or None) from what the writer returned.
    `said`: the customer's own words, used when the writer promised an answer but didn't say to what."""
    text = text or ""
    m = _LINE.search(text)
    message = _LINE.sub("", text).strip()
    q = " ".join((m.group(2) if m else "").split()).strip(" \"'*")[:Q_MAX]
    if q and q.lower().strip(".") not in ("none", "no", "n/a"):
        return message, {"q": q, "general": (m.group(1) or "").lower() == "all"}
    if _PROMISED.search(message) and said.strip():
        return message, {"q": " ".join(said.split())[:Q_MAX], "general": False}
    return message, None


def _same(a: str, b: str) -> bool:
    return re.sub(r"\W+", "", a.lower()) == re.sub(r"\W+", "", b.lower())


def open_for(db: Session, user_id: int, leads: list) -> dict:
    """{lead_id: [open question events, oldest first]}. A person who wrote to the customer since has dealt with it."""
    from .lead_reply import _contacts
    by_id = {l.id: l for l in leads}
    rows = [e for e in db.scalars(select(LeadEvent).where(LeadEvent.user_id == user_id, LeadEvent.kind == KIND, LeadEvent.lead_id.in_(list(by_id)))
                                  .order_by(LeadEvent.id)) if (e.meta or {}).get("status") == "open"] if by_id else []
    if not rows:
        return {}
    contacts = {c: lid for lid in {e.lead_id for e in rows} for c in _contacts(by_id[lid].phone)}
    wrote = {}
    for contact, at in db.execute(select(WaMessage.contact, func.max(WaMessage.created_at)).where(
            WaMessage.user_id == user_id, WaMessage.contact.in_(list(contacts)), WaMessage.direction == "out", WaMessage.sent_by == "",
            WaMessage.status.notin_(("failed", "undeliverable"))).group_by(WaMessage.contact)).all():
        lid = contacts[contact]
        wrote[lid] = max(at, wrote.get(lid, at))
    out = {}
    for e in rows:
        if e.lead_id not in wrote or wrote[e.lead_id] <= e.created_at:
            out.setdefault(e.lead_id, []).append(e)
    return out


def questions_out(db: Session, lead: Lead) -> list:
    return [{"id": e.id, "text": e.body, "general": bool(e.meta.get("general")), "at": e.created_at.isoformat()}
            for e in open_for(db, lead.user_id, [lead]).get(lead.id, [])]


def ask(db: Session, lead: Lead, question: dict) -> bool:
    """Keep the question on the lead and tell the owner. False when the same one is already waiting for them."""
    from .alerts import on_handoff
    from .routers.leads import add_event
    if any(_same(e.body, question["q"]) for e in open_for(db, lead.user_id, [lead]).get(lead.id, [])):
        return False
    add_event(db, lead, KIND, "Asked something AIMVA couldn't answer", question["q"], status="open", general=question["general"], agent="concierge")
    db.commit()
    on_handoff(db, lead, question["q"], title="asked something only you can answer", did="asked something AIMVA doesn't know",
               then="AIMVA told them your team will confirm. Open AIMVA and type the answer: it goes to them in their language.")
    return True


def in_their_language(db: Session, user: User, lead: Lead, answer: str) -> str:
    """The owner's answer in the customer's language, or as they typed it when it already is (or can't be translated)."""
    from . import lead_reply as R
    want, typed = R.language_of(db, lead), R.detect(answer) or "en"
    if typed == want:
        return answer
    out = R._clean(R._write(db, user, f"Translate this WhatsApp message into {R.language_instruction(want)}. Keep names, the business "
                                      f"name, numbers and links exactly as they are.\n\n{answer}",
                            "You translate short business WhatsApp messages. Reply with the translated message only."))
    return out if out and R.fits_language(out, want) and not R.unbacked_number(out, answer) else answer


def close(db: Session, e: LeadEvent, status: str, answer: str = "") -> None:
    e.meta = {**(e.meta or {}), "status": status, "answer": answer, "closed_at": utcnow().isoformat()}


def clean(rows) -> list:
    """Remembered answers as they may be stored: whole pairs only, within the limits. ValueError when it isn't a list."""
    if not isinstance(rows, list):
        raise ValueError("answers")
    out = [{"q": " ".join(str(r.get("q") or "").split())[:Q_MAX], "a": str(r.get("a") or "").strip()[:A_MAX]} for r in rows if isinstance(r, dict)]
    return [r for r in out if r["q"] and r["a"]][-MAX_SAVED:]


def remember(db: Session, user_id: int, q: str, a: str) -> None:
    s = setting(db, user_id, "concierge")
    kept = [r for r in (s.config or {}).get("answers") or [] if not _same(r["q"], q)]
    s.config = {**(s.config or {}), "answers": clean([*kept, {"q": q, "a": a}])}


def facts(db: Session, user_id: int) -> str:
    """The remembered answers for a writer's facts, newest first."""
    cfg = db.scalar(select(AgentSetting.config).where(AgentSetting.user_id == user_id, AgentSetting.kind == "concierge")) or {}
    out = ""
    for r in reversed(cfg.get("answers") or []):
        line = f"Q: {r['q']} A: {r['a']}; "
        if len(out) + len(line) > FACTS_MAX:
            break
        out += line
    return out.rstrip("; ")
