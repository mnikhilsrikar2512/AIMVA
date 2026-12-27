"""What the call assistant already knows about the person on the line (owner, 2026-12-20: "the memory to leads who
call back").

When a known lead rings the business, or the assistant rings them, it should talk like someone who remembers them:
greet them by name, not ask again for what they already told us, and know what happened before: their enquiry,
their WhatsApp chat, earlier calls and what was agreed, and any visit they have booked.

`remember(db, user_id, lead, this_call_id)` returns a short plain-text brief for the call prompt ("" for a stranger).
`known_answers(questions, lead, number)` pre-fills the questions the call doesn't need to ask (name, number).
Everything is read from this project's own rows only, and kept short so the prompt stays fast.
"""
import re
from typing import Optional

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .models import Booking, Call, Lead, LeadEvent, WaMessage

MAX_CHARS = 1400        # the brief is a hint for a spoken reply, not a dossier
WA_MESSAGES = 6         # newest WhatsApp messages, both ways
EARLIER_CALLS = 3
NOTES = 3
STAGES = {"new": "new enquiry", "contacted": "we've been in touch", "qualified": "interested, being followed up",
          "won": "already a customer", "lost": "said no earlier"}
NAME_Q = re.compile(r"\bname\b", re.I)
CONTACT_Q = re.compile(r"\b(phone|number|mobile|email|e-mail|reach)\b", re.I)


def _digits(phone: str) -> str:
    return re.sub(r"\D", "", phone or "")[-10:]


def _day(at) -> str:
    from . import booking as B
    if not at:
        return ""
    local = B.to_local(at)
    return f"{local.day} {local:%b}"


def _cut(text: str, n: int) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def _whatsapp(db: Session, lead: Lead) -> list:
    d = _digits(lead.phone)
    if len(d) < 8:
        return []
    from .wa_media import words
    rows = list(db.scalars(select(WaMessage).where(WaMessage.user_id == lead.user_id, WaMessage.contact.like(f"%{d}"),
                                                   WaMessage.body != "")
                           .order_by(WaMessage.created_at.desc(), WaMessage.id.desc()).limit(WA_MESSAGES)))
    return [f"{'They' if m.direction == 'in' else 'We'} ({_day(m.created_at)}): {_cut(words(m.body), 160)}" for m in reversed(rows)]


def _calls(db: Session, lead: Lead, this_call_id: Optional[int]) -> list:
    from . import call_notes
    q = select(Call).where(Call.user_id == lead.user_id, Call.channel == "phone", Call.lead_id == lead.id,
                           Call.status.notin_(("scheduled", "cancelled")))
    if this_call_id:
        q = q.where(Call.id != this_call_id)
    out = []
    for c in db.scalars(q.order_by(Call.created_at.desc(), Call.id.desc()).limit(EARLIER_CALLS)):
        who = "They called us" if (c.kind == "inbound" or (c.transcript and c.transcript[0].get("incoming"))) else "We called them"
        text = call_notes.as_text(call_notes.notes(c)).replace("\n", "; ")
        out.append(f"{who} ({_day(c.created_at)}): {_cut(text, 220) or 'no details'}")
    return list(reversed(out))


def _bookings(db: Session, lead: Lead) -> list:
    from . import booking as B
    conds = [Booking.lead_id == lead.id]
    d = _digits(lead.phone)
    if len(d) >= 8:
        conds.append(Booking.phone.like(f"%{d}"))
    rows = list(db.scalars(select(Booking).where(Booking.user_id == lead.user_id, or_(*conds))
                           .order_by(Booking.starts_at.desc()).limit(4)))
    now, out = B.now(), []
    for b in reversed(rows):
        what = "call back" if b.kind == "callback" else "visit"
        when = B.label(b.starts_at)
        if b.status == "cancelled":
            out.append(f"A {what} for {when} was cancelled.")
        elif b.status == "booked" and b.starts_at >= now:
            out.append(f"Has a {what} booked for {when}.")
        elif b.status == "no_show":
            out.append(f"Missed a {what} on {when}.")
        else:
            out.append(f"Had a {what} on {when}.")
    return out


def _notes(db: Session, lead: Lead) -> list:
    """Notes the team wrote on the lead (not the drafts or the messages AIMVA wrote for them)."""
    rows = db.scalars(select(LeadEvent).where(LeadEvent.lead_id == lead.id, LeadEvent.kind == "note",
                                              LeadEvent.title == "Note added")
                      .order_by(LeadEvent.created_at.desc(), LeadEvent.id.desc()).limit(NOTES))
    return [_cut(e.body, 160) for e in reversed(list(rows)) if (e.body or "").strip()]


def remember(db: Session, user_id: int, lead: Optional[Lead], this_call_id: Optional[int] = None) -> str:
    """A short brief on this lead for the call prompt, oldest first inside each part. "" when there is no lead."""
    if lead is None or lead.user_id != user_id:
        return ""
    head = [f"Name: {lead.name}" if (lead.name or "").strip() else "",
            f"Status: {STAGES.get(lead.stage, lead.stage)}" if lead.stage else "",
            f"First got in touch: {_day(lead.created_at)}" if lead.created_at else ""]
    parts = ["; ".join(h for h in head if h)]
    if (lead.message or "").strip():
        parts.append(f"What they first said or asked: {_cut(lead.message, 240)}")
    for title, lines in (("Bookings", _bookings(db, lead)), ("Earlier calls", _calls(db, lead, this_call_id)),
                         ("WhatsApp chat", _whatsapp(db, lead)), ("Team notes", _notes(db, lead))):
        if lines:
            parts.append(f"{title}: " + " | ".join(lines))
    text = "\n".join(p for p in parts if p)
    return text if len(text) <= MAX_CHARS else text[: MAX_CHARS - 1].rstrip() + "…"


def known_answers(questions: list, lead: Optional[Lead], number: str = "") -> dict:
    """The call's questions we already have answers to, so the assistant doesn't ask a returning lead their name or
    number again. `number` is the line we are on (the caller ID, or the number we dialled)."""
    out = {}
    name = (getattr(lead, "name", "") or "").strip()
    contact = (getattr(lead, "phone", "") or "").strip() or (number if len(_digits(number)) >= 10 else "") \
        or (getattr(lead, "email", "") or "").strip()
    for q in questions or []:
        if NAME_Q.search(q) and name and "name" not in {k for k, _ in out.values()}:
            out[q] = ("name", name)
        elif CONTACT_Q.search(q) and not NAME_Q.search(q) and contact and "contact" not in {k for k, _ in out.values()}:
            out[q] = ("contact", contact)
    return {q: v for q, (_, v) in out.items()}
