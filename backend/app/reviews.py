"""Ask every customer for a Google review, the same way, after their visit or purchase.

When the owner marks a visit as done, or a lead as won, AIMVA waits a couple of hours, then sends the customer one
WhatsApp message with the business's review link, in the customer's language. Once per lead, never to someone who
replied STOP. The link and the on/off switch are the "review_ask" agent setting.

Google's rules (support.google.com/contributionpolicy/answer/7400114): no rewards for a review, no discouraging bad ones,
no asking only the happy customers. So the wording never depends on how the visit went, and the same message invites
everyone to reply privately. A private reply goes to a person, never to the AI writer (app/auto_reply.py).

WhatsApp only takes free text within 24 hours of the customer's last message. Outside that, the business's approved
review template is sent ({{1}} first name, {{2}} link); without one, the message is drafted on the lead so the owner
can send it from their own WhatsApp in one tap.
"""
import logging
import re
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select

from .agents import is_on, setting
from .models import Booking, Lead, LeadEvent, User, utcnow

log = logging.getLogger("aimva.reviews")

DELAY_S = 2 * 3600  # after "won" or "done": long enough for the visit to be over, soon enough that they still remember it
SENT_TITLE = "Asked for a Google review"
LINK = re.compile(r"https://[^\s<>\"']{4,490}")

# {name}, {business}, {link}. Hindi/Telugu/Tamil are Claude translations: native-speaker check before launch.
TEXT = {
    "en": "Hi {name}, thank you for choosing {business}! How did it go? You can leave an honest review here: {link}\n"
          "Or reply to this message to tell us privately. Our team reads every reply.",
    "hi-IN": "नमस्ते {name}, {business} चुनने के लिए धन्यवाद! आपका अनुभव कैसा रहा? आप यहाँ अपना सच्चा रिव्यू लिख सकते हैं: {link}\n"
             "या हमें निजी तौर पर बताने के लिए इसी मैसेज का जवाब दें। हमारी टीम हर जवाब पढ़ती है।",
    "hi-Latn": "Namaste {name}, {business} choose karne ke liye dhanyavaad! Aapka anubhav kaisa raha? Aap yahan apna sachcha "
               "review likh sakte hain: {link}\nYa humein privately batane ke liye isi message ka reply kijiye. Hamari team har "
               "reply padhti hai.",
    "te-Latn": "Namaskaram {name}, {business} ni enchukunnanduku dhanyavaadalu! Mee anubhavam ela undi? Mee nijamaina review "
               "ikkada raayavachu: {link}\nLeda maaku private ga cheppadaniki ee message ki reply ivvandi. Maa team prathi "
               "reply chaduvutundi.",
    "ta-Latn": "Vanakkam {name}, {business} ah thernthedutha ungalukku nandri! Unga anubavam eppadi irundhuchu? Unga unmaiyana "
               "review inga ezhudhalaam: {link}\nIlla engalukku private ah solla indha message ku reply pannunga. Enga team "
               "ella reply um padikkum.",
}
FEEDBACK_DAYS = 3  # a reply this soon after the request is read as feedback


def clean_link(v) -> str:
    """The review link as saved: an https address, or "" to clear it. Raises ValueError for anything else."""
    v = str(v or "").strip()
    if not v:
        return ""
    if not LINK.fullmatch(v):
        raise ValueError("bad link")
    return v


def link_for(db, user_id: int) -> str:
    if not is_on(db, user_id, "review_ask"):
        return ""
    s = setting(db, user_id, "review_ask")
    return str((s.config or {}).get("link") or "")


def queue(bg, db, user_id: int, lead: Lead) -> None:
    """Called when a lead becomes won or their visit is done: line up the review ask, once per lead. It's due in hours, so the scheduler's
    job sweep sends it; no request thread waits for it."""
    if not lead.phone or not link_for(db, user_id):
        return
    from . import call_hours, jobs
    from .models import utcnow
    now = utcnow()
    # Never a review request at 11 pm: one marked late in the evening is asked about at 9 am, their time.
    due = call_hours.next_open(lead.phone, now + timedelta(seconds=DELAY_S))
    jobs.start(None, db, "review_ask", {"user_id": user_id, "lead_id": lead.id}, user_id=user_id,
               key=f"review_ask:{lead.id}", delay_s=(due - now).total_seconds(), max_attempts=3)


def message(db, user: User, lead: Lead, link: str) -> str:
    from . import lead_reply
    from .made import _business
    language = lead_reply.language_of(db, lead)
    first = lead_reply.first_name(lead)
    first = "" if first == "there" else first
    fill = lambda t: t.format(name=first, business=_business(user), link=link).replace(" ,", ",").replace("  ", " ")
    if language in TEXT:
        return fill(TEXT[language])
    out = lead_reply.translate(db, user, fill(TEXT["en"]), language)
    return out if out and link in out else fill(TEXT["en"])  # a translation that lost or changed the link is no use


def _asked(db, lead: Lead):
    """The event left by an earlier request to this lead (sent or drafted), or None."""
    return next((e for e in db.scalars(select(LeadEvent).where(LeadEvent.lead_id == lead.id, LeadEvent.kind == "note")
                                       .order_by(LeadEvent.id.desc())) if (e.meta or {}).get("agent") == "reviews"), None)


def _was_customer(db, lead: Lead) -> bool:
    return lead.stage == "won" or db.scalar(select(Booking.id).where(
        Booking.lead_id == lead.id, Booking.kind == "visit", Booking.status == "done").limit(1)) is not None


def take_feedback(db, lead: Lead, said: str) -> bool:
    """A reply to the review request: hand it to a person and tell the owner. False when it isn't one."""
    e = _asked(db, lead)
    if not e or e.title != SENT_TITLE or e.created_at < utcnow() - timedelta(days=FEEDBACK_DAYS):
        return False
    from .alerts import on_handoff
    from .routers.leads import add_event
    known = db.scalar(select(LeadEvent.id).where(LeadEvent.lead_id == lead.id, LeadEvent.kind == "handoff",
                                                 LeadEvent.id > e.id).limit(1))
    if known is None:  # a second message from them adds to the chat, not another alert
        add_event(db, lead, "handoff", "Feedback after their visit", said[:400], agent="reviews")
        db.commit()
        try:
            on_handoff(db, lead, said, title="sent you feedback", did="replied to your review request",
                       then="AIMVA hasn't answered, so you can reply yourself.")
        except Exception:
            log.exception("Feedback alert failed for lead %s", lead.id)
    return True


def ask(user_id: int, lead_id: int) -> None:
    """Job: send (or draft) the review request. Quietly does nothing when it no longer applies."""
    from . import lead_reply, opt_out
    from .db import SessionLocal
    from .routers.leads import add_event
    from .routers.whatsapp import send_whatsapp
    from .services import get_integration
    db = SessionLocal()
    try:
        lead, user = db.get(Lead, lead_id), db.get(User, user_id)
        link = link_for(db, user_id)
        if not lead or not user or lead.user_id != user_id or not lead.phone or not link \
                or not _was_customer(db, lead) or _asked(db, lead):
            return
        if opt_out.is_out(db, user_id, lead.phone):
            return
        text = message(db, user, lead, link)
        integ = get_integration(db, user_id, "whatsapp")
        try:
            if integ and lead_reply.window_open(db, user_id, lead.phone):
                send_whatsapp(db, user_id, lead.phone, text, lead.name, sent_by="agent")
            elif integ and (tpl := lead_reply.named_template(integ, "review_template", lead_reply.language_of(db, lead))):
                send_whatsapp(db, user_id, lead.phone, "", lead.name, tpl["name"], tpl["lang"],
                              [lead_reply.first_name(lead), link], sent_by="agent")
            else:
                why = ("Add a review template in WhatsApp settings and AIMVA will send these itself." if integ else
                       "Your WhatsApp number isn't connected yet.")
                add_event(db, lead, "note", "Review request ready to send",
                          f"{text}\n\n{why} Press WhatsApp on this lead to send it from your own phone.", agent="reviews", draft=True)
                db.commit()
                return
        except Exception as e:  # refused, or WhatsApp unreachable: don't retry blindly (it may have gone out), draft it
            why = e.detail if isinstance(e, HTTPException) else "Couldn't reach WhatsApp just now."
            add_event(db, lead, "note", "Review request not sent", f"{why}\n\n{text}", agent="reviews", draft=True)
            db.commit()
            return
        add_event(db, lead, "note", SENT_TITLE, text[:500], agent="reviews")
        db.commit()
    finally:
        db.close()
