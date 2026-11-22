"""Junk-lead shield: which leads are real people, worked out from what already happens to every lead.

Every new lead gets an instant WhatsApp welcome (agents/concierge.py). What WhatsApp does with it is a free test:
  real   they replied, messaged first, talked to the assistant, or the owner moved them on (qualified / won)
  cold   the welcome reached their phone a day ago and they haven't answered
  junk   the number can't be real (9999999999, 1234567890...) or WhatsApp couldn't deliver to it
  None   too early to say (no chip is shown; nothing to act on yet)

Real leads from Meta lead forms go back to Meta through the Conversions API, so its targeting learns to find more people
who answer instead of more form-fillers (needs a Meta dataset: the Meta integration's `dataset_id`, else the pixel on a
page). Each evening the owner gets a short summary in their customers' language, spoken when an Indian-language voice is
set up (agents/nightly.py).
"""
import logging
import re
from datetime import datetime, timedelta
from typing import Optional

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .config import settings
from .lead_reply import _contacts
from .models import Call, Campaign, CampaignStat, Integration, Lead, Site, User, WaMessage, utcnow

log = logging.getLogger("aimva.lead_quality")
GRAPH = "https://graph.facebook.com/v21.0"
COLD_AFTER = timedelta(hours=24)
UNDELIVERABLE = "undeliverable"  # WaMessage.status when WhatsApp says the number can't get messages
NO_WHATSAPP_CODES = {131026}  # Meta: "Message undeliverable" (not on WhatsApp, or hasn't accepted its terms)
QUALITY_EVENT = "QualifiedLead"  # the CRM stage name Meta sees for a lead that answered

WHY = {
    "replied": "They replied on WhatsApp",
    "messaged": "They messaged you first",
    "talked": "They talked to your assistant",
    "stage": "You moved them forward",
    "fake_number": "This number can't be real",
    "no_whatsapp": "This number isn't on WhatsApp",
    "no_answer": "Got your message, hasn't replied",
}
GRADE_OF = {"replied": "real", "messaged": "real", "talked": "real", "stage": "real",
            "fake_number": "junk", "no_whatsapp": "junk", "no_answer": "cold"}
_SEQUENCES = ("0123456789", "1234567890", "9876543210", "0987654321")


def fake_number(phone: str) -> bool:
    """True only when a number cannot belong to anyone. Conservative: a real lead must never be called junk."""
    d = re.sub(r"\D", "", phone or "")
    if not d:
        return False
    cc = settings.default_country_code
    local = d[len(cc):] if len(d) == len(cc) + 10 and d.startswith(cc) else d[1:] if len(d) == 11 and d[0] == "0" else d
    if len(local) < 8:
        return True
    if len(set(local)) <= 2:  # 9999999999, 9999900000
        return True
    if re.search(r"(\d)\1{6,}", local):  # seven of the same digit in a row
        return True
    if any(local in s * 2 for s in _SEQUENCES):  # 1234567890, 9876543210 and their rotations
        return True
    if cc == "91" and len(local) == 10 and local[0] not in "6789" and not (phone or "").strip().startswith("+"):
        return True  # Indian mobiles start 6-9; a landline would have been typed with its code
    return False


def grades(db: Session, user_id: int, leads: list, now: Optional[datetime] = None) -> dict:
    """{lead_id: {"grade": real|cold|junk|None, "why": text}} for many leads in three queries."""
    now = now or utcnow()
    by_contact = {}
    for l in leads:
        for c in _contacts(l.phone):
            by_contact.setdefault(c, []).append(l.id)
    first_in, delivered, undeliverable = {}, {}, set()
    if by_contact:
        for contact, direction, status, at in db.execute(
                select(WaMessage.contact, WaMessage.direction, WaMessage.status, func.min(WaMessage.created_at))
                .where(WaMessage.user_id == user_id, WaMessage.contact.in_(list(by_contact)))
                .group_by(WaMessage.contact, WaMessage.direction, WaMessage.status)).all():
            for lid in by_contact[contact]:
                if direction == "in":
                    first_in[lid] = min(at, first_in.get(lid, at))
                elif status in ("delivered", "read"):
                    delivered[lid] = min(at, delivered.get(lid, at))
                elif status == UNDELIVERABLE:
                    undeliverable.add(lid)
    ids = [l.id for l in leads]
    talked = set(db.scalars(select(Call.lead_id).where(Call.user_id == user_id, Call.lead_id.in_(ids),
                                                       Call.status.in_(("completed", "handoff"))))) if ids else set()
    out = {}
    for l in leads:
        if l.stage in ("qualified", "won"):
            why = "stage"
        elif l.source == "whatsapp":
            why = "messaged"
        elif l.id in first_in:
            why = "replied"
        elif l.id in talked or l.source == "voice":
            why = "talked"
        elif fake_number(l.phone):
            why = "fake_number"
        elif l.id in undeliverable and l.id not in delivered:
            why = "no_whatsapp"
        elif l.id in delivered and delivered[l.id] + COLD_AFTER <= now:
            why = "no_answer"
        else:
            why = None
        out[l.id] = {"grade": GRADE_OF.get(why), "why": WHY.get(why, "")}
    return out


def grade(db: Session, lead: Lead) -> dict:
    return grades(db, lead.user_id, [lead])[lead.id]


def on_status(m: WaMessage, st: dict) -> None:
    """Apply a WhatsApp delivery status, keeping 'this number can't get WhatsApp' apart from other failures
    (a wrong token or a closed 24-hour window is our problem, not a sign the lead is fake)."""
    status = st.get("status") or m.status
    if status == "failed" and any((e or {}).get("code") in NO_WHATSAPP_CODES for e in st.get("errors") or []):
        status = UNDELIVERABLE
    m.status = status


# ---- tell Meta which leads were real ---------------------------------------------------------------------------
_DATASET = re.compile(r"\d{6,20}")  # Meta dataset / pixel ids are digits only


def dataset_id(db: Session, user_id: int) -> str:
    """The Meta dataset to send quality signals to. Only an all-digits id is used: it goes into the Graph URL path
    next to the owner's token, and the integration's settings accept any text."""
    integ = db.scalar(select(Integration).where(Integration.user_id == user_id, Integration.provider == "meta"))
    found = str(((integ.meta if integ else None) or {}).get("dataset_id") or "").strip()
    if _DATASET.fullmatch(found):
        return found
    for brief in db.scalars(select(Site.brief).where(Site.user_id == user_id).order_by(Site.id.desc())):
        pixel = str((brief or {}).get("meta_pixel_id") or "").strip()
        if _DATASET.fullmatch(pixel):
            return pixel
    return ""


def send_quality(db: Session, user: User, leads: Optional[list] = None, now: Optional[datetime] = None) -> int:
    """Send each real Meta lead-form lead to Meta once, as a qualified lead. Returns how many Meta accepted.
    Quietly does nothing without a Meta connection or a dataset: the grades still work without it."""
    from .routers.integrations import oauth_access_token
    if leads is None:
        leads = list(db.scalars(select(Lead).where(Lead.user_id == user.id, Lead.source == "meta", Lead.source_ref != "",
                                                   Lead.created_at >= utcnow() - timedelta(days=28))))
    todo = [l for l in leads if l.source == "meta" and l.source_ref.isdigit() and not (l.synced or {}).get("meta_quality")]
    if not todo:
        return 0
    g = grades(db, user.id, todo, now)
    todo = [l for l in todo if g[l.id]["grade"] == "real"]
    if not todo:
        return 0
    ds, token = dataset_id(db, user.id), oauth_access_token(db, user.id, "meta")
    if not (ds and token):
        return 0
    at = int((now or utcnow()).timestamp())
    events = [{"event_name": QUALITY_EVENT, "event_time": at, "action_source": "system_generated",
               "user_data": {"lead_id": int(l.source_ref)},
               "custom_data": {"event_source": "crm", "lead_event_source": "AIMVA"}} for l in todo]
    try:
        r = httpx.post(f"{GRAPH}/{ds}/events", json={"data": events, "access_token": token}, timeout=30)
    except httpx.HTTPError as e:
        log.warning("Meta quality signal failed: %s", type(e).__name__)
        return 0
    if r.status_code >= 400:
        log.warning("Meta refused the quality signal: %s", r.text[:300])
        return 0
    for l in todo:
        l.synced = {**(l.synced or {}), "meta_quality": QUALITY_EVENT}
    db.commit()
    return len(todo)


# ---- the day in numbers ----------------------------------------------------------------------------------------
def local_day_start(now: datetime) -> datetime:
    off = timedelta(minutes=settings.tz_offset_minutes)
    return ((now + off).replace(hour=0, minute=0, second=0, microsecond=0)) - off


def spend_today(db: Session, user_id: int, now: datetime) -> float:
    """Today's ad spend from the daily snapshots of each campaign's running total."""
    today = (now + timedelta(minutes=settings.tz_offset_minutes)).date()
    total = 0.0
    for cid in db.scalars(select(Campaign.id).where(Campaign.user_id == user_id)):
        rows = dict(db.execute(select(CampaignStat.day, CampaignStat.spend).where(
            CampaignStat.campaign_id == cid, CampaignStat.day <= today.isoformat())
            .order_by(CampaignStat.day.desc()).limit(2)).all())
        if today.isoformat() in rows:
            before = [v for d, v in rows.items() if d != today.isoformat()]
            total += max(0.0, rows[today.isoformat()] - (before[0] if before else 0.0))
    return total


def day_numbers(db: Session, user: User, now: Optional[datetime] = None) -> dict:
    now = now or utcnow()
    start = local_day_start(now)
    today = list(db.scalars(select(Lead).where(Lead.user_id == user.id, Lead.created_at >= start)))
    # Grade the last week too: a lead from Monday who answered today is today's good news.
    week = list(db.scalars(select(Lead).where(Lead.user_id == user.id, Lead.created_at >= start - timedelta(days=6))))
    g = grades(db, user.id, week, now)
    counts = {"real": 0, "cold": 0, "junk": 0}
    for l in today:
        k = g[l.id]["grade"]
        if k:
            counts[k] += 1
    won = db.scalar(select(func.count(Lead.id)).where(Lead.user_id == user.id, Lead.stage == "won",
                                                      Lead.created_at >= start - timedelta(days=6))) or 0
    return {"leads": len(today), **counts, "won_this_week": won, "spend": round(spend_today(db, user.id, now), 2)}


def summary_text(n: dict) -> str:
    from .routers.command import money
    if not n["leads"]:
        s = "No new leads today."
        if n["spend"]:
            s = f"Today {money(n['spend'])} spent, no new leads yet."
    else:
        s = (f"Today {money(n['spend'])} spent, " if n["spend"] else "Today ") + \
            f"{n['leads']} new lead{'s' if n['leads'] != 1 else ''}: {n['real']} real"
        if n["junk"]:
            s += f", {n['junk']} junk"
        s += "."
    if n["won_this_week"]:
        s += f" {n['won_this_week']} won this week."
    return s


def owner_language(user: User) -> str:
    """The language the owner hears the summary in: the first Indian language their customers speak, else English."""
    from .lead_reply import LANGUAGES
    ans = user.onboarding_answers or {}
    langs = (ans.get("profile") or {}).get("customer_languages") or ans.get("customer_languages") or []
    return next((l for l in langs if l in LANGUAGES and l != "en"), "en")
