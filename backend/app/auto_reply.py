"""WhatsApp auto-reply: a lead who messages the business gets an answer in their language within seconds, without
the owner opening AIMVA. (Form and ad leads get the Concierge welcome instead, agents/concierge.py.)

The job for each incoming message (app/jobs.py, kind wa_reply) runs a few seconds after it arrives, so three
messages typed in a row get one reply to the last of them. AIMVA stays quiet when:
- a person from the business wrote to this contact in the last HUMAN_QUIET hours (they've taken the chat over),
- the lead asked for a person in the last 24 hours (handoff: AIMVA says so once, then alerts the owner),
- the lead replied STOP, is closed (qualified, won, lost), or already got MAX_PER_DAY auto-replies today,
- the owner turned the Lead Concierge off, or its auto_reply option off,
- there is no AI writer and this isn't the first message of the chat: a canned reply to a real question reads as
  a bot that didn't listen, so the reply is drafted on the lead for the owner instead.
"""
import logging
import re
from datetime import timedelta
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import lead_reply, opt_out, reviews, wa_media
from .agents import record, setting
from .agents.concierge import CLOSED
from .db import SessionLocal
from .models import Lead, LeadEvent, User, WaMessage, utcnow

log = logging.getLogger("aimva.auto_reply")
HUMAN_QUIET = timedelta(hours=12)
HANDOFF_QUIET = timedelta(hours=24)
MAX_PER_DAY = 8

# "I want a person": checked on the whole message, lower-cased. Kept narrow so "can you call me at 5" still gets
# an answer from AIMVA (which offers the call); a false positive only means the owner answers instead.
HUMAN_ASKS = re.compile("|".join([
    r"\b(real|actual)\s+(person|human)\b", r"\bhuman\b", r"\b(talk|speak|chat)\s+(to|with)\s+(a\s+|the\s+|some\s*one|"
    r"somebody|your\s+)?(person|human|owner|manager|staff|someone|somebody|team|agent|executive)\b",
    r"\bare\s+you\s+a\s+(bot|robot|machine)\b", r"\bnot\s+a\s+bot\b", r"\b(customer\s+care|executive)\s+(se|ko)\b",
    r"\binsaan\b", r"\binsan\b", r"\baadmi\s+se\b", r"\bkisi\s+se\s+baat\b", r"\bowner\s+se\s+baat\b",
    r"इंसान", r"किसी\s*से\s*बात", r"असली\s*व्यक्ति", r"\bmanishi\s*tho\b", r"\bmanushan\b", r"\bnijamaina\b",
]), re.I)

HANDOFF = {  # what the lead is told when they ask for a person. {business} = business name
    "en": "Sure, I've asked the {business} team to reply to you personally. They'll message you here shortly.",
    "hi-IN": "ज़रूर, मैंने {business} टीम से कहा है कि वे आपको खुद जवाब दें। वे जल्द ही यहीं आपको मैसेज करेंगे।",
    "hi-Latn": "Zaroor, maine {business} team ko bola hai ki woh aapko khud reply karein. Woh jaldi yahin message karenge.",
    "te-Latn": "Tappakunda, {business} team ni meeku personal ga reply cheyamani cheppanu. Twaralo ikkade message chestaru.",
    "ta-Latn": "Kandippa, {business} team kitta ungalukku nerla reply panna sonnen. Seekiram inga message panniduvanga.",
}  # written by Claude, not yet checked by a native speaker; other languages are translated when an AI writer is set up


def wants_person(text: str) -> bool:
    return bool(text and HUMAN_ASKS.search(text))


def run(user_id: int, message_id: int, lead_id: Optional[int] = None) -> None:
    """Job entry point (app/jobs.py). Raises on unexpected errors so the job is retried."""
    db = SessionLocal()
    try:
        outcome = reply(db, user_id, message_id, lead_id)
        log.info("Auto-reply for message %s: %s", message_id, outcome)
    finally:
        db.close()


def _lead_for(db: Session, user_id: int, contact: str, lead_id: Optional[int]) -> Optional[Lead]:
    lead = db.get(Lead, lead_id) if lead_id else None
    if lead and lead.user_id == user_id:
        return lead
    contacts = lead_reply._contacts(contact)
    return next((l for l in db.scalars(select(Lead).where(Lead.user_id == user_id, Lead.phone != "").order_by(Lead.id))
                 if lead_reply._contacts(l.phone) & contacts), None)


def _note(db: Session, lead: Lead, title: str, body: str, **meta) -> None:
    from .routers.leads import add_event
    add_event(db, lead, "note", title, body, agent="concierge", **meta)
    db.commit()


def reply(db: Session, user_id: int, message_id: int, lead_id: Optional[int] = None, attached: str = "") -> str:
    """Answer one incoming WhatsApp message if nothing above says to stay quiet. Returns what happened (for logs/tests).
    `attached`: it came with a file and no words to answer (app/wa_media.py says why)."""
    from .routers.whatsapp import send_whatsapp
    m = db.get(WaMessage, message_id)
    if not m or m.user_id != user_id or m.direction != "in":
        return "gone"
    contacts = lead_reply._contacts(m.contact)
    mine = (WaMessage.user_id == user_id, WaMessage.contact.in_(contacts))
    if db.scalar(select(WaMessage.id).where(*mine, WaMessage.direction == "in", WaMessage.id > m.id).limit(1)):
        return "newer message"  # its own job answers the latest message
    if db.scalar(select(WaMessage.id).where(*mine, WaMessage.direction == "out", WaMessage.id > m.id).limit(1)):
        return "already answered"  # by a person, or by an earlier attempt of this job
    user = db.get(User, user_id)
    s = setting(db, user_id, "concierge")
    db.commit()
    if not user or not s.enabled or (s.config or {}).get("auto_reply", True) is False:
        return "off"
    if opt_out.is_out(db, user_id, m.contact):
        return "opted out"
    lead = _lead_for(db, user_id, m.contact, lead_id)
    if not lead or lead.opted_out_at:
        return "no open lead"
    if lead.stage in CLOSED:
        # A closed lead (often "qualified" after booking) can still move or cancel what they booked.
        done = _booking_only(db, user, lead, m)
        return done or ("feedback" if reviews.take_feedback(db, lead, wa_media.words(m.body)) else "no open lead")
    now = utcnow()
    if db.scalar(select(WaMessage.id).where(*mine, WaMessage.direction == "out", WaMessage.sent_by == "",
                                            WaMessage.created_at > now - HUMAN_QUIET).limit(1)):
        return "owner is chatting"
    if db.scalar(select(LeadEvent.id).where(LeadEvent.lead_id == lead.id, LeadEvent.kind == "handoff",
                                            LeadEvent.created_at > now - HANDOFF_QUIET).limit(1)):
        return "handed off"
    sent_today = db.scalar(select(func.count()).select_from(WaMessage).where(
        *mine, WaMessage.direction == "out", WaMessage.sent_by == "agent", WaMessage.created_at > now - timedelta(days=1)))
    if sent_today >= MAX_PER_DAY:
        return "daily limit"
    language = lead_reply.language_of(db, lead)
    business = user.company or user.name or "our"

    said = wa_media.words(m.body)
    if attached:
        key = "unheard" if attached == "unheard" else "got"
        text = ATTACHED[key].get(language) or lead_reply.translate(db, user, ATTACHED[key]["en"], language) or ATTACHED[key]["en"]
        text = text.replace("{business}", business)
        if db.scalar(select(WaMessage.id).where(*mine, WaMessage.direction == "out", WaMessage.body == text,
                                                WaMessage.created_at > now - timedelta(hours=1)).limit(1)):
            return "already told"  # five photos in a row get one answer
        return "attachment noted" if _send(db, user, lead, m, text, send_whatsapp) else "failed"

    if wants_person(said):
        text = HANDOFF.get(language)
        if not text:
            text = lead_reply.translate(db, user, HANDOFF["en"], language) or HANDOFF["en"]
        text = text.replace("{business}", business)
        from .routers.leads import add_event
        add_event(db, lead, "handoff", "Asked to talk to a person", said[:400], agent="concierge")
        db.commit()
        _send(db, user, lead, m, text, send_whatsapp)
        from .alerts import on_handoff
        try:
            on_handoff(db, lead, said)
        except Exception:
            log.exception("Handoff alert failed for lead %s", lead.id)
        record(db, user_id, "concierge", f"{lead.name or lead.phone} asked for a person: told you, paused replies",
               {"lead_id": lead.id, "outcome": "handoff"})
        return "handoff"

    from . import booking
    handled = booking.handle_message(db, user, lead, said, language)
    if handled:
        text, outcome = handled
        return f"booking: {outcome}" if _send(db, user, lead, m, text, send_whatsapp) else "failed"

    if reviews.take_feedback(db, lead, said):
        return "feedback"  # a person answers, not the AI writer

    first_touch = not db.scalar(select(WaMessage.id).where(*mine, WaMessage.direction == "out").limit(1))
    if _send_asked(db, user, lead, m, language, business, mine, send_whatsapp) and len(said.split()) <= 10:
        return "sent what they asked for"  # a longer message usually asks something else too: that still gets its reply
    d = lead_reply.draft(db, user, lead, "reply")
    if d["by"] != "ai" and not first_touch:
        _note(db, lead, "Reply ready to send", d["text"] + "\n\nAIMVA didn't send this on its own: it is a standard "
              "message and they asked something specific. Edit it or write your own.", draft=True)
        return "drafted"
    if d["by"] != "ai":
        d["text"] = lead_reply.ready_made(language, "welcome", lead, user.company or "")
    if not _send(db, user, lead, m, d["text"], send_whatsapp):
        return "failed"
    record(db, user_id, "concierge", f"Replied to {lead.name or lead.phone} on WhatsApp",
           {"lead_id": lead.id, "outcome": "sent", "by": d["by"]})
    return "sent"


ATTACHED = {
    "got": {"en": "Thank you, we got it. The {business} team will take a look and reply to you here.",
            "hi-Latn": "Dhanyavaad, humein mil gaya. {business} team dekh kar aapko yahin reply karegi."},
    "unheard": {"en": "Sorry, I couldn't hear that voice note clearly. Could you type it, or send it once more?",
                "hi-Latn": "Maaf kijiye, voice note saaf sunai nahi diya. Kya aap type kar sakte hain, ya ek baar phir bhej sakte hain?"}}
SENT = {"en": "Here you go, from {business}. Any questions, just ask.", "hi-Latn": "Yeh lijiye, {business} ki taraf se. Koi sawal ho to poochhiye."}


def _send_asked(db: Session, user: User, lead: Lead, m: WaMessage, language: str, business: str, mine: tuple, send_whatsapp) -> bool:
    """The brochure or website they asked for: only files the owner allowed, and never the same one twice a day."""
    from .routers import share
    thing = share.asked_for(db, user.id, wa_media.words(m.body))
    if not thing:
        return False
    url = thing if isinstance(thing, str) else share.link(thing)
    if db.scalar(select(WaMessage.id).where(*mine, WaMessage.direction == "out", WaMessage.created_at > utcnow() - timedelta(days=1),
                                            WaMessage.body.contains(url, autoescape=True)).limit(1)):
        return False
    text = (SENT.get(language) or lead_reply.translate(db, user, SENT["en"], language) or SENT["en"]).replace("{business}", business)
    try:
        send_whatsapp(db, user.id, m.contact, text if not isinstance(thing, str) else f"{text}\n{url}", lead.name or m.contact_name,
                      sent_by="agent", file=None if isinstance(thing, str) else thing)
    except HTTPException as e:  # refused: the normal reply still goes
        _note(db, lead, "File not sent", f"{e.detail}\n\n{url}", draft=True)
        return False
    record(db, user.id, "concierge", f"Sent {lead.name or lead.phone} what they asked for", {"lead_id": lead.id, "outcome": "file"})
    return True


def _booking_only(db: Session, user: User, lead: Lead, m: WaMessage) -> Optional[str]:
    from . import booking
    from .routers.whatsapp import send_whatsapp
    handled = booking.handle_message(db, user, lead, wa_media.words(m.body), lead_reply.language_of(db, lead), closed=True)
    if not handled:
        return None
    text, outcome = handled
    return f"booking: {outcome}" if _send(db, user, lead, m, text, send_whatsapp) else "failed"


def _send(db: Session, user: User, lead: Lead, m: WaMessage, text: str, send_whatsapp) -> bool:
    try:
        send_whatsapp(db, user.id, m.contact, text, lead.name or m.contact_name, sent_by="agent")
        return True
    except HTTPException as e:  # WhatsApp refused it: retrying won't help, so the owner gets the text instead
        _note(db, lead, "Auto-reply not sent", f"{e.detail}\n\n{text}", draft=True)
        return False
