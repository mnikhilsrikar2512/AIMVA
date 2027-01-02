"""Tell the owner the moment a new lead arrives, so the fast reply that wins the sale doesn't wait for them to
happen to open AIMVA. Email today (with a one-tap WhatsApp reply link); phone push once the app is installed.

At most ALERTS_PER_HOUR emails an hour per account: a burst of leads from one ad shouldn't flood an inbox, and the
rest are still waiting at the top of Leads.
"""
import json
import logging
import re
from html import escape
from urllib.parse import quote

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .agents import setting
from .config import settings
from .mailer import send_email
from .models import Lead, User
from .security import rate_limit

log = logging.getLogger("aimva.alerts")
ALERTS_PER_HOUR = 10
SOURCE = {"website": "your page", "meta": "your Meta ad", "google": "your Google ad", "linkedin": "your LinkedIn ad",
          "whatsapp": "WhatsApp", "voice": "a call", "manual": "a manual entry"}


def wa_link(phone: str, text: str) -> str:
    digits = re.sub(r"\D", "", phone or "")
    if len(digits) == 10:  # Indian mobile typed without the country code
        digits = "91" + digits
    return f"https://wa.me/{digits}?text={quote(text)}" if len(digits) >= 11 else ""


def _in_owner_language(db: Session, owner: User, text: str) -> str:
    """The customer's words in the language the owner reads, or "" when they already read it (or no AI now)."""
    from . import owner_lang
    try:
        return owner_lang.for_person(db, owner.id, owner_lang.project_language(db, owner), text or "") or ""
    except Exception:  # an alert must go out even when translation can't
        log.exception("Translating an alert failed")
        return ""


def _push_all(db: Session, s, who: str, lead: Lead, title: str = "", text: str = "") -> int:
    """A phone notification on every device the owner turned alerts on for. Devices that are gone are dropped."""
    return _push(db, s, {"title": title or f"New lead: {who}", "body": (text or lead.message or SOURCE.get(lead.source, lead.source))[:140],
                         "url": f"/app/leads?lead={lead.id}&reply=1", "tag": f"lead-{lead.id}"})


def _push(db: Session, s, message: dict) -> int:
    from . import push
    subs = list((s.config or {}).get("push") or [])
    if not subs:
        return 0
    body = json.dumps(message).encode()
    keep, sent = [], 0
    for sub in subs:
        try:
            status = push.send(sub, body)
        except Exception:  # noqa: BLE001  (one bad device mustn't stop the email)
            log.exception("Push to a device failed")
            keep.append(sub)
            continue
        sent += status < 300
        if status not in (404, 410):
            keep.append(sub)
    if len(keep) != len(subs):
        s.config = {**(s.config or {}), "push": keep}
        db.commit()
    return sent


def on_new_lead(db: Session, lead_id: int, again: str = "") -> bool:
    """Email the owner about one new lead, or one who came back (`again` = where from). True when an email went out."""
    lead = db.get(Lead, lead_id)
    if not lead or (lead.source == "manual" and not again):  # they typed it in themselves
        return False
    owner = db.get(User, lead.user_id)
    s = setting(db, lead.user_id, "lead_alerts")
    db.commit()
    if not owner or not s.enabled:
        return False
    try:
        rate_limit(f"lead-alert:{owner.id}", ALERTS_PER_HOUR, 3600)
    except HTTPException:
        return False
    who = lead.name or lead.phone or lead.email or "Someone"
    # Someone who came back: only what they said this time, not the whole history.
    msg = (((lead.synced or {}).get("asked_again") or {}).get("text") or "" if again else lead.message or "")[:400]
    kind = "Test lead" if lead.is_test else "Asked again" if again else "New lead"
    said = _in_owner_language(db, owner, msg) if msg else ""
    _push_all(db, s, who, lead, title=f"{kind}: {who}", text=said or msg)
    if not (s.config or {}).get("email", True):
        return False
    first = (lead.name or "").split(" ")[0] or "there"
    business = owner.company or owner.name or "us"
    open_url = f"{settings.frontend_url}/app/leads?lead={lead.id}&reply=1"
    wa = wa_link(lead.phone, f"Hi {first}, thanks for contacting {business}! ")
    src = SOURCE.get(again or lead.source, again or lead.source)
    asked = "is back and asked again" if again else "just asked"
    lines = [f"{who} {asked} through {src}.", ""]
    if msg:
        lines += [f"“{msg}”"] + ([f"In your language: {said}"] if said else []) + [""]
    lines += [x for x in (f"Phone: {lead.phone}" if lead.phone else "", f"Email: {lead.email}" if lead.email else "") if x]
    lines += ["", f"Reply on WhatsApp: {wa}" if wa else "", f"Open in AIMVA: {open_url}", "",
              "Leads answered in the first 5 minutes are far more likely to buy.",
              "Turn these emails off in AIMVA under Settings, Lead alerts."]
    btn = "display:inline-block;padding:10px 16px;border-radius:8px;text-decoration:none;font-weight:600;margin-right:8px"
    html = (f"<p style='font-size:16px'><b>{escape(who)}</b> {asked} through {escape(src)}.</p>"
            + (f"<blockquote style='margin:0 0 12px;padding:8px 12px;border-left:3px solid #f4a21c;color:#333'>{escape(msg)}"
               + (f"<br><span style='color:#555'>{escape(said)}</span>" if said else "") + "</blockquote>" if msg else "")
            + (f"<p style='color:#555'>{escape(lead.phone)}{' · ' + escape(lead.email) if lead.email else ''}</p>" if lead.phone else
               f"<p style='color:#555'>{escape(lead.email)}</p>" if lead.email else "")
            + (f"<a href='{escape(wa)}' style='{btn};background:#1f7a4d;color:#fff'>Reply on WhatsApp</a>" if wa else "")
            + f"<a href='{escape(open_url)}' style='{btn};background:#0f2b2d;color:#fff'>Open in AIMVA</a>"
            + "<p style='color:#777;font-size:12px;margin-top:16px'>Leads answered in the first 5 minutes are far more likely to buy. "
              "Turn these emails off in AIMVA under Settings, Lead alerts.</p>")
    sent = send_email(owner.email, f"{kind}: {who}" + (f" ({src})" if src else ""), "\n".join(l for l in lines if l is not None), html)
    log.info("Lead alert for lead %s: %s", lead.id, "sent" if sent else "not sent (no mail server)")
    return sent


GST = 0.18  # Meta India adds 18% GST on top of the ad budget


def rupees(n: float) -> str:
    n = int(round(n or 0))
    s = str(n)
    if len(s) > 3:  # Indian grouping: 1,00,000
        head, tail = s[:-3], s[-3:]
        head = ",".join([head[max(0, i - 2):i] for i in range(len(head), 0, -2)][::-1])
        s = f"{head},{tail}"
    return f"₹{s}"


def charged_line(daily_budget: float) -> str:
    """What Meta really charges a day (owner pilot rule 2026-12-22, design.md 12.1a): budget plus 18% GST."""
    b = int(round(daily_budget or 0))
    return f"{rupees(b)}/day + 18% GST = {rupees(round(b * (1 + GST)))}/day charged by Meta. Pause anytime."


def on_launch(campaign_id: int) -> None:
    """Job (queued when the owner launches a Meta ad): confirm it by email and phone notification, with what Meta
    will really charge. There is no WhatsApp channel to the owner, so these two carry it."""
    from .db import SessionLocal
    from .models import Campaign
    db = SessionLocal()
    try:
        c = db.get(Campaign, campaign_id)
        owner = db.get(User, c.user_id) if c else None
        if not c or not owner or c.platform != "meta":
            return
        line = charged_line(c.daily_budget)
        s = setting(db, owner.id, "lead_alerts")
        db.commit()
        url = f"/app/results?campaign={c.id}"
        _push(db, s, {"title": f"Your ad is with Meta: {c.name}"[:80], "body": line, "url": url, "tag": f"launch-{c.id}"})
        review = "Meta reviews new ads before they show, usually within a day. We'll tell you if it needs anything."
        text = "\n".join([f"{c.name} is sent to Meta.", "", line, "", review, "",
                          f"Open in AIMVA: {settings.frontend_url}{url}"])
        html = (f"<p style='font-size:16px'><b>{escape(c.name)}</b> is sent to Meta.</p>"
                f"<p style='font-size:16px'><b>{escape(line)}</b></p><p style='color:#555'>{escape(review)}</p>"
                f"<a href='{escape(settings.frontend_url + url)}' style='display:inline-block;padding:10px 16px;border-radius:8px;"
                f"text-decoration:none;font-weight:600;background:#0f2b2d;color:#fff'>Open in AIMVA</a>")
        send_email(owner.email, f"Your ad is with Meta: {c.name}"[:150], text, html)
    finally:
        db.close()


def on_call_handoff(call_id: int) -> None:
    """Job (queued when a phone call ends with the caller needing a person): tell the owner straight away."""
    from .db import SessionLocal
    from .models import Call, VoiceAgent
    db = SessionLocal()
    try:
        c = db.get(Call, call_id)
        lead = db.get(Lead, c.lead_id) if c and c.lead_id else None
        if not lead:
            return
        agent = db.get(VoiceAgent, c.agent_id) if c.agent_id else None
        said = next((t.get("text") or "" for t in reversed(c.transcript or []) if t.get("role") == "user"), "")
        on_handoff(db, lead, said, where="on a call", then=(
            f"The assistant tried to put them through to {agent.handoff_number}. If you didn't speak, please ring them."
            if agent and agent.handoff_number else "The assistant said your team will ring them back."))
    finally:
        db.close()


def on_attachment(db: Session, lead: Lead, what: str) -> None:
    """A customer sent a photo, a file, or a voice note AIMVA couldn't make out: the owner has to look at it."""
    s = setting(db, lead.user_id, "lead_alerts")
    db.commit()
    if s.enabled:
        who = lead.name or lead.phone or "A lead"
        _push_all(db, s, who, lead, title=f"{who} sent a {what}", text="Open the chat to see it and reply.")


def on_handoff(db: Session, lead: Lead, said: str, where: str = "on WhatsApp",
               then: str = "AIMVA has stopped auto-replying to them for 24 hours.",
               title: str = "wants to talk to you", did: str = "asked to talk to a person") -> bool:
    """A lead asked to talk to a person, on WhatsApp or on a call (or `did` something else a person should answer, like
    sending feedback): tell the owner straight away. `then` is what AIMVA did.
    Not rate limited like new-lead alerts: these are rare and someone is waiting. True when an email went out."""
    owner = db.get(User, lead.user_id)
    s = setting(db, lead.user_id, "lead_alerts")
    db.commit()
    if not owner or not s.enabled:
        return False
    who = lead.name or lead.phone or "A lead"
    shown = _in_owner_language(db, owner, said[:400])
    _push_all(db, s, who, lead, title=f"{who} {title}", text=shown or said)
    if not (s.config or {}).get("email", True):
        return False
    open_url = f"{settings.frontend_url}/app/leads?lead={lead.id}&reply=1"
    wa = wa_link(lead.phone, "")
    text = "\n".join(x for x in [
        f"{who} {did} {where}. {then}", "",
        f"Phone: {lead.phone}" if lead.phone else None,
        f"“{said[:400]}”", f"In your language: {shown}" if shown else None, "", f"Reply on WhatsApp: {wa}" if wa else "", f"Open in AIMVA: {open_url}"] if x is not None)
    html = (f"<p style='font-size:16px'><b>{escape(who)}</b> {escape(did)} {escape(where)}.</p>"
            + (f"<p style='color:#555'>{escape(lead.phone)}</p>" if lead.phone else "") +
            f"<blockquote style='margin:0 0 12px;padding:8px 12px;border-left:3px solid #f4a21c;color:#333'>{escape(said[:400])}"
            + (f"<br><span style='color:#555'>{escape(shown)}</span>" if shown else "") + "</blockquote>"
            f"<p style='color:#555'>{escape(then)}</p>"
            f"<a href='{escape(open_url)}' style='display:inline-block;padding:10px 16px;border-radius:8px;text-decoration:none;"
            "font-weight:600;background:#0f2b2d;color:#fff'>Open in AIMVA</a>")
    return bool(send_email(owner.email, f"{who} {title}", text, html))


def on_reminder(db: Session, lead: Lead) -> bool:
    """The day the owner picked to follow a lead up has come (routers/leads.remind). True when an email went out."""
    owner = db.get(User, lead.user_id)
    s = setting(db, lead.user_id, "lead_alerts")
    db.commit()
    if not owner or not s.enabled or lead.opted_out_at:
        return False
    who = lead.name or lead.phone or lead.email or "A lead"
    _push_all(db, s, who, lead, title=f"Follow up with {who} today", text="You asked to be reminded.")
    if not (s.config or {}).get("email", True):
        return False
    open_url = f"{settings.frontend_url}/app/leads?lead={lead.id}&reply=1"
    text = f"You asked to be reminded to follow up with {who} today.\n\n" + (f"Phone: {lead.phone}\n" if lead.phone else "") + f"Open in AIMVA: {open_url}"
    html = (f"<p style='font-size:16px'>You asked to be reminded to follow up with <b>{escape(who)}</b> today.</p>"
            + (f"<p style='color:#555'>{escape(lead.phone)}</p>" if lead.phone else "")
            + f"<a href='{escape(open_url)}' style='display:inline-block;padding:10px 16px;border-radius:8px;text-decoration:none;"
              "font-weight:600;background:#0f2b2d;color:#fff'>Open in AIMVA</a>")
    return bool(send_email(owner.email, f"Follow up with {who} today", text, html))


# ---- phone alerts: devices ---------------------------------------------------------------------------------
from fastapi import APIRouter, Depends  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

from .db import get_db  # noqa: E402
from .security import current_user  # noqa: E402

router = APIRouter(prefix="/api/alerts", tags=["alerts"])


class Keys(BaseModel):
    p256dh: str = Field(min_length=20, max_length=200)
    auth: str = Field(min_length=8, max_length=100)


class DeviceIn(BaseModel):
    endpoint: str = Field(min_length=10, max_length=1000)
    keys: Keys


@router.get("/push-key")
def push_key(user: User = Depends(current_user)):
    from . import push
    return {"key": push.public_key()}


@router.post("/devices")
def add_device(body: DeviceIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from . import push
    if not push.allowed_endpoint(body.endpoint):
        raise HTTPException(400, "That browser's push service isn't supported.")
    s = setting(db, user.id, "lead_alerts")
    subs = [x for x in (s.config or {}).get("push") or [] if x.get("endpoint") != body.endpoint]
    subs = (subs + [body.model_dump()])[-push.MAX_DEVICES:]
    s.config = {**(s.config or {}), "push": subs}
    s.enabled = True
    db.commit()
    return {"devices": len(subs)}


@router.post("/devices/remove")
def remove_device(body: DeviceIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = setting(db, user.id, "lead_alerts")
    subs = [x for x in (s.config or {}).get("push") or [] if x.get("endpoint") != body.endpoint]
    s.config = {**(s.config or {}), "push": subs}
    db.commit()
    return {"devices": len(subs)}
