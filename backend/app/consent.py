"""What each lead agreed to, when, and where: the consent record (India's DPDP Act 2023, TRAI rules for calls).

Every row is written once and never edited. A withdrawal (they replied STOP, or the business marked them as not to be
contacted) is a new row with granted=False, so the history reads like a ledger:

    contact  yes  landing page form "Diwali offer"   2026-11-29 10:02   "By sending this form you agree ..."
    call     yes  ticked "Call me now"                2026-11-29 10:02   "Call me now: our assistant will ring ..."
    all      no   replied "STOP" on WhatsApp          2026-12-03 18:40

Purposes: "contact" (reply to this enquiry by phone, WhatsApp or email), "call" (an automated call back from the call
assistant), "all" (used for withdrawals: covers every purpose).

Evidence is kept small on purpose (data minimisation): the page or form it came from, a one-way hash of the visitor's
IP address (proves two submissions came from the same place without storing the address) and a short user agent.
"""
import hashlib
import hmac
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import Lead, LeadConsent

# The exact words a visitor saw. Kept here (and rendered from here) so the record always matches the page.
FORM_NOTICE = ("By sending this, you agree that we may contact you about this enquiry by phone, WhatsApp or email. "
               "You can ask us to stop at any time.")
FORM_CHECKBOX = "I agree to be contacted about this enquiry by phone, WhatsApp or email."
CALL_CHECKBOX = "Call me now: our assistant will ring you within a minute"
BOOKING_NOTICE = ("By booking, you agree that {business} may contact you about this booking on this number. "
                  "Reply STOP on WhatsApp any time.")  # frontend/src/pages/Book.jsx shows the same words
META_NOTICE = "Submitted the business's lead form on Facebook or Instagram (the form links the business's privacy notice)."
META_CALL = "Answered “Yes” to “Can we call you back about this?” on the lead form."
WHATSAPP_NOTICE = "They messaged the business first on WhatsApp."
VOICE_NOTICE = "They spoke with the business's call assistant."
TALK_NOTICE = "They shared their phone number in the business's website chat (Ask us) to be contacted about their question."
MANUAL_NOTICE = "Added by the business by hand. The business is responsible for having their agreement."

PURPOSES = {"contact": "Contact about this enquiry", "call": "Automated call back", "all": "All contact"}
SOURCES = {"website": "landing page form", "meta": "Meta lead form", "booking": "booking page",
           "whatsapp": "WhatsApp", "voice": "phone call", "manual": "added by hand", "google": "Google lead form",
           "linkedin": "LinkedIn lead form"}
_DEFAULT_NOTICE = {"website": FORM_NOTICE, "meta": META_NOTICE, "booking": BOOKING_NOTICE.format(business="the business"), "whatsapp": WHATSAPP_NOTICE,
                   "voice": VOICE_NOTICE, "manual": MANUAL_NOTICE}


def ip_hash(ip: str) -> str:
    """A keyed one-way hash: the same IP always gives the same value, but the address can't be read back."""
    if not ip or ip == "unknown":
        return ""
    return hmac.new(settings.secret_key.encode(), ip.encode(), hashlib.sha256).hexdigest()[:24]


def record(db: Session, lead: Lead, purpose: str, granted: bool, source: str, notice: str = "", ref: str = "",
           ip: str = "", user_agent: str = "") -> LeadConsent:
    """Add one row to the lead's consent ledger. The caller commits."""
    row = LeadConsent(user_id=lead.user_id, lead_id=lead.id, purpose=purpose, granted=granted, source=source[:20],
                      notice=(notice or _DEFAULT_NOTICE.get(source, ""))[:600], ref=(ref or "")[:160],
                      ip_hash=ip_hash(ip), user_agent=(user_agent or "")[:200])
    db.add(row)
    return row


def on_new_lead(db: Session, lead: Lead, source: str, consent: Optional[dict] = None) -> None:
    """Called once when a lead first arrives. `consent` lets the caller say what was actually shown and agreed:
    {"notice": ..., "ref": ..., "ip": ..., "user_agent": ..., "call": bool, "call_notice": ...}. "contact": False when the form never asked."""
    c = consent or {}
    base = dict(source=source, ref=c.get("ref", ""), ip=c.get("ip", ""), user_agent=c.get("user_agent", ""))
    record(db, lead, "contact", c.get("contact", True), notice=c.get("notice", ""), **base)
    if c.get("call"):
        record(db, lead, "call", True, notice=c.get("call_notice") or CALL_CHECKBOX, **base)


def on_call_request(db: Session, lead: Lead, source: str, notice: str, ref: str = "", ip: str = "",
                    user_agent: str = "") -> None:
    """An existing lead asked for a call back (they filled the form again and ticked the box)."""
    record(db, lead, "call", True, source, notice, ref, ip, user_agent)


def withdraw(db: Session, lead: Lead, source: str, note: str = "") -> None:
    notice = {"whatsapp": f"Replied “{note}” on WhatsApp." if note else "Asked to stop on WhatsApp.",
              "manual": "The business marked them as not to be contacted" + (f": {note}" if note else "."),
              "voice": "Asked not to be called again on a call."}.get(source, note)
    record(db, lead, "all", False, source, notice)


def restore(db: Session, lead: Lead, source: str) -> None:
    record(db, lead, "contact", True, source, "Replied START on WhatsApp." if source == "whatsapp" else
           "The business resumed messages and calls after the customer asked them to.")


def history(db: Session, lead: Lead) -> list:
    rows = db.scalars(select(LeadConsent).where(LeadConsent.lead_id == lead.id).order_by(LeadConsent.id))
    return [out(r) for r in rows]


def may_message(db: Session, lead: Lead) -> bool:
    """May AIMVA message this lead by itself? No only when they came through a form that never asked them (web_form.py)."""
    row = db.scalar(select(LeadConsent).where(LeadConsent.lead_id == lead.id, LeadConsent.purpose.in_(("contact", "all")))
                    .order_by(LeadConsent.id.desc()).limit(1))
    return row is None or row.granted


def can_call(db: Session, lead: Lead) -> bool:
    """True when the newest call-related row says yes (a later withdrawal cancels an earlier yes)."""
    rows = list(db.scalars(select(LeadConsent).where(LeadConsent.lead_id == lead.id,
                                                      LeadConsent.purpose.in_(("call", "all")))
                           .order_by(LeadConsent.id.desc()).limit(1)))
    return bool(rows and rows[0].granted)


MISSED_CALL_TITLE = "Called you and nobody answered"  # routers/voice.py MISSED_TITLE
NO_CALL_CONSENT = ("They haven't agreed to an automated call, so the assistant won't ring them. Send them a WhatsApp, "
                   "or call them yourself.")


def may_ring(db: Session, lead: Lead) -> bool:
    """May the call assistant ring this lead? (owner rule 2026-11-29: an ad lead is called only with consent.)

    Yes when they said yes to a call (ticked "Call me now", "Yes" on the ad form's call question), when they booked
    a visit or call back on this number (the booking notice covers calls about it), when they rang the business
    themselves, or when the business added them by hand (it vouches for their agreement). A later withdrawal (STOP, "don't call me") always wins. Everyone else gets a WhatsApp or a person."""
    from .models import Booking, Call
    newest = db.scalar(select(LeadConsent).where(LeadConsent.lead_id == lead.id, LeadConsent.purpose.in_(("call", "all")))
                       .order_by(LeadConsent.id.desc()).limit(1))
    if newest is not None:
        if newest.granted:
            return True
        if newest.purpose == "all":
            return False
    if lead.source == "manual":
        return True  # the business added them by hand and vouches for their agreement (MANUAL_NOTICE)
    if db.scalar(select(Booking.id).where(Booking.lead_id == lead.id).limit(1)) is not None:
        return True
    for c in db.scalars(select(Call).where(Call.lead_id == lead.id, Call.channel == "phone").limit(50)):
        if c.kind == "inbound" or (c.transcript and (c.transcript[0] or {}).get("incoming")):
            return True  # they rang the business and the assistant answered
    from .models import LeadEvent
    missed = db.scalar(select(LeadEvent.id).where(LeadEvent.lead_id == lead.id, LeadEvent.title == MISSED_CALL_TITLE).limit(1))
    return missed is not None  # they rang and nobody answered


def out(r: LeadConsent) -> dict:
    return {"id": r.id, "purpose": r.purpose, "purpose_label": PURPOSES.get(r.purpose, r.purpose), "granted": r.granted,
            "source": r.source, "source_label": SOURCES.get(r.source, r.source), "notice": r.notice, "ref": r.ref,
            "at": r.created_at.isoformat()}
