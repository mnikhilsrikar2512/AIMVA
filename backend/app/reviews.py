"""Ask happy customers for a Google review.

When the owner marks a lead as won, AIMVA waits a couple of hours (so the visit or delivery is over), then sends the
customer one WhatsApp message with the business's review link, in the customer's language. Once per lead, never to
someone who replied STOP. The link and the on/off switch are the "review_ask" agent setting.

WhatsApp only takes free text within 24 hours of the customer's last message. Outside that, the business's approved
review template is sent ({{1}} first name, {{2}} link); without one, the message is drafted on the lead so the owner
can send it from their own WhatsApp in one tap.
"""
import logging
import re
from datetime import timedelta

from fastapi import HTTPException

from .agents import is_on, setting
from .models import Lead, User

log = logging.getLogger("aimva.reviews")

DELAY_S = 2 * 3600  # after "won": long enough for the visit to be over, soon enough that they still remember it
LINK = re.compile(r"https://[^\s<>\"']{4,490}")

# {name}, {business}, {link}. Hindi/Telugu/Tamil are Claude translations: native-speaker check before launch.
TEXT = {
    "en": "Hi {name}, thank you for choosing {business}! If you were happy with us, would you leave a quick review? "
          "It really helps us: {link}",
    "hi-IN": "नमस्ते {name}, {business} चुनने के लिए धन्यवाद! अगर आपको हमारी सेवा अच्छी लगी, तो क्या आप एक छोटा सा "
             "रिव्यू लिखेंगे? इससे हमें बहुत मदद मिलती है: {link}",
    "hi-Latn": "Namaste {name}, {business} choose karne ke liye dhanyavaad! Agar aapko hamari service achhi lagi, toh kya "
               "aap ek chhota sa review likhenge? Isse hamein bahut madad milti hai: {link}",
    "te-Latn": "Namaskaram {name}, {business} ni enchukunnanduku dhanyavaadalu! Maa service meeku nachithe, oka chinna "
               "review raayagalara? Adi maaku chaala help avutundi: {link}",
    "ta-Latn": "Vanakkam {name}, {business} ah thernthedutha ungalukku nandri! Engal service pidichirundha, oru chinna "
               "review podunga. Adhu engalukku romba udhavum: {link}",
}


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
    """Called when a lead becomes won: line up the review ask, once per lead. It's due in hours, so the scheduler's
    job sweep sends it; no request thread waits for it."""
    if not lead.phone or not link_for(db, user_id):
        return
    from . import call_hours, jobs
    from .models import utcnow
    now = utcnow()
    # Never a review request at 11 pm: a win marked late in the evening is asked about at 9 am, their time.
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
        if not lead or not user or lead.user_id != user_id or lead.stage != "won" or not lead.phone or not link:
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
        add_event(db, lead, "note", "Asked for a Google review", text[:500], agent="reviews")
        db.commit()
    finally:
        db.close()
