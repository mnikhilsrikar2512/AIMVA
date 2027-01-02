"""Which leads are real people and how ready each one is, worked out from what already happens to every lead.

Every new lead gets an instant WhatsApp welcome (agents/concierge.py). What WhatsApp does with it is a free test:
  real   they replied, messaged first, talked to the assistant, booked, or the owner moved them on (qualified / won)
  cold   the welcome reached their phone a day ago and they haven't answered, or they aren't on WhatsApp
  junk   shown as "Fake": the number can't be real (9999999999, 1234567890...) or the owner marked them fake
  None   too early to say

The owner sees a colour with its word and the reason (owner, 2026-12-26):
  green   Ready         booked, asked for a person, ready to buy on a call, or moved forward by the owner
  yellow  Interested    replied, messaged first, talked, or asked about price or a visit
  orange  Not sure yet  just arrived, hasn't answered, isn't on WhatsApp, or the call went nowhere (call_notes.verdict)
  red     Fake          left out of every count; the owner can mark a lead fake, or undo it
Lost, opted-out and test leads get no colour.

What happens to Meta lead-form leads goes back to Meta through the Conversions API, so its targeting learns to find more
people who answer and buy instead of more form-fillers: QualifiedLead (a real person), Won (the owner marked it won, sent
within seconds, with the deal value) and Junk (a fake lead). Needs a Meta dataset: the Meta integration's
`dataset_id`, else the pixel on a page; without one nothing is sent. Setup: docs/META_ADS.md. Each evening the owner gets a short summary in their customers' language, spoken when an Indian-language voice is
set up (agents/nightly.py).
"""
import hashlib
import logging
import re
from datetime import datetime, timedelta
from typing import Optional

import httpx
from sqlalchemy import func, select, false
from sqlalchemy.orm import Session

from . import call_notes
from .config import settings
from .lead_reply import _contacts, asked_again, only_on_list
from .models import Booking, Call, Campaign, CampaignStat, Integration, Lead, LeadEvent, Site, User, WaMessage, utcnow
from .services import SELLING

log = logging.getLogger("aimva.lead_quality")
GRAPH = settings.meta_graph
COLD_AFTER = timedelta(hours=24)
UNDELIVERABLE = "undeliverable"  # WaMessage.status when WhatsApp says the number can't get messages
NO_WHATSAPP_CODES = {131026}  # Meta: "Message undeliverable" (not on WhatsApp, or hasn't accepted its terms)
QUALITY_EVENT = "QualifiedLead"  # the CRM stage name Meta sees for a lead that answered

WHY = {
    "replied": "They replied on WhatsApp",
    "messaged": "They messaged you first",
    "talked": "They talked to your assistant",
    "call_ready": "Asked to go ahead on the call",
    "call_unsure": "Talked on the call, hasn't decided",
    "call_no": "Not interested for now, from the call",
    "call_cut": "Hung up part-way through the call",
    "call_busy": "Was busy when we called",
    "call_missed": "Didn't pick up our call",
    "stage": "You moved them forward",
    "fake_number": "This number can't be real",
    "marked_fake": "You marked them as fake",
    "no_whatsapp": "Not on WhatsApp. Call them",
    "no_answer": "Got your message, hasn't replied",
    "booked": "Booked a visit",
    "callback": "Asked for a call back",
    "person": "Asked to speak to a person",
    "asked": "Asked about price or a visit",
    "selling": "Reads like someone selling to you",
    "new": "Just arrived",
    "again": "Came back and asked again",
    "imported": "From your customer list",
    "quiet": "No answer from them yet",
}
GRADE_OF = {"replied": "real", "messaged": "real", "talked": "real", "stage": "real", "booked": "real", "callback": "real",
            "person": "real", "call_ready": "real", "call_unsure": "real", "call_no": "cold", "fake_number": "junk", "marked_fake": "junk", "no_whatsapp": "cold", "no_answer": "cold"}
WORD_OF = {"green": "Ready", "yellow": "Interested", "orange": "Not sure yet", "red": "Fake"}  # as on the Leads page
COLOUR_OF = {"stage": "green", "booked": "green", "callback": "green", "person": "green", "call_ready": "green",
             "call_unsure": "orange", "call_no": "orange", "call_cut": "orange", "call_busy": "orange", "call_missed": "orange",
             "replied": "yellow", "messaged": "yellow", "talked": "yellow", "asked": "yellow", "again": "yellow",
             "no_whatsapp": "orange", "no_answer": "orange", "selling": "orange", "new": "orange", "quiet": "orange",
             "fake_number": "red", "marked_fake": "red"}
# Only read on page forms, where it is the person's own words or a box they filled in ("Budget: 5 lakh").
_ASKED = re.compile(r"\b(price|pricing|cost|quote|budget|buy|book|booking|visit|appointment|demo|preferred date)\b", re.I)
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


def owner_says(l: Lead) -> str:
    """"fake" or "real" when the owner has corrected AIMVA about this lead, else ""."""
    return (l.synced or {}).get("owner_says") or ""


def looks_fake(l: Lead) -> bool:
    """The part of grades() that needs no messages or calls: enough to keep a fake lead out of "waiting on you"."""
    if l.stage in ("qualified", "won"):
        return False
    says = owner_says(l)
    return says == "fake" or (not says and l.source not in ("whatsapp", "voice") and fake_number(l.phone))


def grades(db: Session, user_id: int, leads: list, now: Optional[datetime] = None) -> dict:
    """{lead_id: {"grade": real|cold|junk|None, "colour": green|yellow|orange|red|None, "why": text}} in four queries."""
    now = now or utcnow()
    by_contact = {}
    for l in leads:
        for c in _contacts(l.phone):
            by_contact.setdefault(c, []).append(l.id)
    first_in, last_in, delivered, undeliverable = {}, {}, {}, set()
    if by_contact:
        for contact, direction, status, at, latest in db.execute(
                select(WaMessage.contact, WaMessage.direction, WaMessage.status, func.min(WaMessage.created_at),
                       func.max(WaMessage.created_at))
                .where(WaMessage.user_id == user_id, WaMessage.contact.in_(list(by_contact)))
                .group_by(WaMessage.contact, WaMessage.direction, WaMessage.status)).all():
            for lid in by_contact[contact]:
                if direction == "in":
                    first_in[lid] = min(at, first_in.get(lid, at))
                    last_in[lid] = max(latest, last_in.get(lid, latest))
                elif status in ("delivered", "read"):
                    delivered[lid] = min(at, delivered.get(lid, at))
                elif status == UNDELIVERABLE:
                    undeliverable.add(lid)
    ids = [l.id for l in leads]
    calls = db.execute(select(Call.lead_id, Call.status, Call.kind, Call.created_at, Call.transcript[(0, "notes", "lead")].as_string())
                       .where(Call.user_id == user_id, Call.lead_id.in_(ids)).order_by(Call.id)).all() if ids else []
    talked, wants_person = {c[0] for c in calls if c[1] in ("completed", "handoff")}, {c[0] for c in calls if c[1] == "handoff"}
    # Someone who said no, or "not now", picked up: that number is real.
    answered = talked | {c[0] for c in calls if c[1] in ("declined", "busy", "opted_out")}
    said = {}  # the latest call that says something; a reminder about a booked visit isn't about interest
    for lid, status, kind, at, says in calls:
        if v := call_notes.verdict(status, says or "") if kind != "reminder" else None:
            said[lid] = (v, at)
    booked = {}
    if ids:
        for lid, kind in db.execute(select(Booking.lead_id, Booking.kind).where(
                Booking.user_id == user_id, Booking.lead_id.in_(ids), Booking.status.in_(("booked", "done")))).all():
            if booked.get(lid) != "booked":
                booked[lid] = "callback" if kind == "callback" else "booked"
    out = {}
    for l in leads:
        call, called_at = said.get(l.id, (None, None))
        selling = bool(SELLING.search(l.message or ""))
        asked = l.source == "website" and not selling and _ASKED.search((l.message or "").split("\nCame from: ")[0])
        if only_on_list(l) and l.id not in first_in and l.id not in answered and l.id not in booked and not owner_says(l):
            why = "imported"  # no colour: they didn't ask anything here
        elif l.stage in ("qualified", "won"):
            why = "stage"
        elif owner_says(l) == "fake":
            why = "marked_fake"
        elif looks_fake(l) and l.id not in first_in and l.id not in answered:
            why = "fake_number"
        elif l.id in booked:
            why = booked[l.id]
        elif call == "call_no" and last_in.get(l.id, called_at) <= called_at:  # a message after the "no" reopens it
            why = call
        elif l.id in wants_person:
            why = "person"
        elif call == "call_ready":
            why = call
        elif selling:
            why = "selling"
        elif l.source == "whatsapp":
            why = "messaged"
        elif l.id in first_in:
            why = "replied"
        elif call == "call_unsure":
            why = call
        elif l.id in talked or l.source == "voice":
            why = "talked"
        elif call in ("call_cut", "call_busy") and not asked:
            why = call
        elif (back := asked_again(l)) and back + 3 * COLD_AFTER > now:
            why = "again"
        elif l.id in undeliverable and l.id not in delivered:
            why = "no_whatsapp"
        elif l.id in delivered and delivered[l.id] + COLD_AFTER <= now:
            why = "no_answer"
        elif asked:
            why = "asked"
        elif call == "call_missed":
            why = call
        else:
            why = "new" if l.created_at + COLD_AFTER > now else "quiet"
        shown = l.stage != "lost" and not l.opted_out_at and not l.is_test
        out[l.id] = {"grade": GRADE_OF.get(why), "colour": COLOUR_OF.get(why) if shown else None, "why": WHY[why]}
    return out


def keen_waiting(db: Session, user_id: int, leads: list, now: Optional[datetime] = None) -> list:
    """The green and yellow leads who are waiting on the business, readiest and longest waiting first."""
    from .lead_reply import activity, needs_first
    act = activity(db, user_id, leads)
    waiting = [l for l in leads if act[l.id]["needs_reply"]]
    g = grades(db, user_id, waiting, now)
    return [l for l in needs_first(waiting, act, g) if g[l.id]["colour"] in ("green", "yellow")]


def call_mark(call: Call) -> Optional[dict]:
    """The colour and reason one call earned, for the call's own row. The lead's colour also weighs everything else."""
    v = call_notes.verdict(call.status, call_notes.notes(call).get("lead") or "")
    return {"colour": COLOUR_OF[v], "why": WHY[v]} if v else None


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


WON_EVENT = "Won"    # the owner marked the lead won: the strongest "find more people like this" signal
JUNK_EVENT = "Junk"  # the number can't be real, or the owner marked the lead fake: "find fewer like this"
SIGNAL_WINDOW = timedelta(days=28)  # how old a lead can be for its outcome to still go to Meta
JUNK_AFTER = timedelta(hours=24)  # leaves the owner a day to undo a wrong "Fake" before Meta hears it


def _sent(l: Lead, event: str) -> bool:
    synced = l.synced or {}
    return event in (synced.get("meta_events") or []) or (event == QUALITY_EVENT and bool(synced.get("meta_quality")))


def _mark(l: Lead, event: str) -> None:
    synced = dict(l.synced or {})
    synced["meta_events"] = sorted(set(synced.get("meta_events") or []) | {event})
    if event == QUALITY_EVENT:
        synced["meta_quality"] = QUALITY_EVENT
    l.synced = synced


# Leads from AIMVA's own pages (ads that send people to a landing page): the same outcomes go to Meta as website events,
# matched to the person with hashed contact details and the page's Meta cookies, and to the browser pixel's own Lead
# event by a shared event id so Meta counts it once. Dormant until the owner adds a dataset or page pixel id.
WEB_LEAD = "Lead"
WEB_WON = "Purchase"
_sha = lambda v: hashlib.sha256(v.encode()).hexdigest()  # noqa: E731


def remember_web(l: Lead, eid: str = "", fbp: str = "", fbc: str = "", ip: str = "", ua: str = "", url: str = "") -> None:
    """Keep what Meta needs to match a page lead (never shown to anyone): the pixel's event id and cookies."""
    clean = lambda v, n: re.sub(r"[^\w.:/?=&%-]", "", v or "")[:n]  # noqa: E731
    web = {k: v for k, v in {"eid": clean(eid, 64), "fbp": clean(fbp, 200), "fbc": clean(fbc, 300), "ip": (ip or "")[:64],
                              "ua": (ua or "")[:400], "url": (url or "")[:500]}.items() if v}
    synced = dict(l.synced or {})
    synced["meta_web"] = web
    synced["meta_events"] = [e for e in synced.get("meta_events") or [] if e != WEB_LEAD]  # a new form fill is a new Lead
    l.synced = synced


def _web_event(l: Lead, event: str, at: int, currency: str) -> dict:
    web = (l.synced or {}).get("meta_web") or {}
    user = {"external_id": [_sha(f"aimva-lead-{l.id}")]}
    if l.email:
        user["em"] = [_sha(l.email.strip().lower())]
    if l.phone and re.sub(r"\D", "", l.phone):
        user["ph"] = [_sha(re.sub(r"\D", "", l.phone))]
    for k, field in (("ip", "client_ip_address"), ("ua", "client_user_agent"), ("fbp", "fbp"), ("fbc", "fbc")):
        if web.get(k):
            user[field] = web[k]
    name = WEB_WON if event == WON_EVENT else event
    out = {"event_name": name, "event_time": at, "action_source": "website", "user_data": user,
           "event_id": web.get("eid") if name == WEB_LEAD and web.get("eid") else f"aimva-{name.lower()}-{l.id}"}
    if web.get("url"):
        out["event_source_url"] = web["url"]
    if name == WEB_WON:
        out["custom_data"] = {"value": round(float(l.value or 0), 2), "currency": currency}
    return out


def _is_web(l: Lead) -> bool:
    return l.source == "website" and bool((l.synced or {}).get("meta_web"))


def _event(l: Lead, event: str, at: int, currency: str) -> dict:
    if _is_web(l):
        return _web_event(l, event, at, currency)
    out = {"event_name": event, "event_time": at, "action_source": "system_generated",
           "user_data": {"lead_id": int(l.source_ref)},
           "custom_data": {"event_source": "crm", "lead_event_source": "AIMVA"}}
    if event == WON_EVENT and (l.value or 0) > 0:
        out["custom_data"].update(value=round(float(l.value), 2), currency=currency)
    return out


def _post(db: Session, user_id: int, pairs: list, now: Optional[datetime] = None) -> int:
    """Send [(lead, event)] to the owner's Meta dataset in one call and mark each sent. Returns how many Meta took.
    0 without a dataset or Meta connection. Raises httpx.HTTPError, or RuntimeError when Meta refuses."""
    from .routers.integrations import oauth_access_token
    # Only leads from the last 28 days: older outcomes teach Meta little and risk the batch being refused. (event_time is
    # always now, so Meta's 7-day limit on event_time is met.) Dropped here, not sent.
    cutoff = (now or utcnow()) - SIGNAL_WINDOW
    pairs = [(l, e) for l, e in pairs if l.created_at and l.created_at >= cutoff]
    if not pairs:
        return 0
    ds, token = dataset_id(db, user_id), oauth_access_token(db, user_id, "meta")
    if not (ds and token):
        return 0
    integ = db.scalar(select(Integration).where(Integration.user_id == user_id, Integration.provider == "meta"))
    currency = str(((integ.meta if integ else None) or {}).get("currency") or "INR")
    at = int((now or utcnow()).timestamp())
    events = [_event(l, e, at, currency) for l, e in pairs]
    r = httpx.post(f"{GRAPH}/{ds}/events", json={"data": events, "access_token": token}, timeout=30)
    if r.status_code >= 400:
        raise RuntimeError(f"Meta refused the lead signal: {r.text[:300]}")
    for l, e in pairs:
        _mark(l, e)
    db.commit()
    return len(pairs)


def send_quality(db: Session, user: User, leads: Optional[list] = None, now: Optional[datetime] = None) -> int:
    """Tell Meta what happened to each Meta lead-form lead, once per signal: QualifiedLead for real people, Won for
    leads the owner won (a backup for the instant send_won), Junk for fake leads. Returns how many
    signals Meta accepted. Quietly does nothing without a Meta connection or a dataset: the grades still work."""
    now = now or utcnow()
    if leads is None:
        leads = list(db.scalars(select(Lead).where(Lead.user_id == user.id, Lead.is_test.is_(false()), Lead.source == "meta", Lead.source_ref != "",
                                                   Lead.created_at >= now - SIGNAL_WINDOW)))
    todo = [l for l in leads if l.source == "meta" and l.source_ref.isdigit()]
    if not todo:
        return 0
    g = grades(db, user.id, todo, now)
    pairs = []
    for l in todo:
        if g[l.id]["grade"] == "real" and not _sent(l, QUALITY_EVENT):
            pairs.append((l, QUALITY_EVENT))
        if l.stage == "won" and not _sent(l, WON_EVENT):
            pairs.append((l, WON_EVENT))
        if (g[l.id]["grade"] == "junk" and l.created_at + JUNK_AFTER <= now
                and l.stage not in ("qualified", "won") and not _sent(l, JUNK_EVENT)):
            pairs.append((l, JUNK_EVENT))
    try:
        return _post(db, user.id, pairs, now)
    except (httpx.HTTPError, RuntimeError) as e:
        db.rollback()
        log.warning("Meta lead signals failed: %s", str(e)[:300] if isinstance(e, RuntimeError) else type(e).__name__)
        return 0


def wants_signals(db: Session, lead: Lead) -> bool:
    """True when this lead's outcome can go back to Meta: it came from a Meta lead form and the owner set a dataset.
    Never for a test lead: Meta would learn from a person who isn't a customer."""
    if lead.is_test:
        return False
    return ((lead.source == "meta" and lead.source_ref.isdigit()) or _is_web(lead)) and bool(dataset_id(db, lead.user_id))


def send_won(user_id: int, lead_id: int) -> None:
    """Job (queued when the owner marks a Meta lead won): tell Meta within seconds, so the ads learn from it today.
    Raises on a Meta error so the job is retried; the nightly send_quality is the last backup."""
    from .db import SessionLocal
    db = SessionLocal()
    try:
        l = db.get(Lead, lead_id)
        if not l or l.user_id != user_id or l.stage != "won" or _sent(l, WON_EVENT) or not (l.source_ref.isdigit() or _is_web(l)):
            return
        _post(db, user_id, [(l, WON_EVENT)])
    finally:
        db.close()


def send_web_lead(user_id: int, lead_id: int) -> None:
    """Job (queued when someone fills an AIMVA page form and the owner has a dataset): the server copy of the Lead
    event, so Meta still counts it when the browser pixel was blocked. Raises on a Meta error so the job is retried."""
    from .db import SessionLocal
    db = SessionLocal()
    try:
        l = db.get(Lead, lead_id)
        if l and l.user_id == user_id and _is_web(l) and not _sent(l, WEB_LEAD):
            _post(db, user_id, [(l, WEB_LEAD)])
    finally:
        db.close()


# ---- the day in numbers ----------------------------------------------------------------------------------------
def local_day_start(now: datetime) -> datetime:
    off = timedelta(minutes=settings.tz_offset_minutes)
    return ((now + off).replace(hour=0, minute=0, second=0, microsecond=0)) - off


def local_today(now: Optional[datetime] = None) -> str:
    """The business's local date (settings.tz_offset_minutes, IST by default) as YYYY-MM-DD.
    Campaign day snapshots are stamped with it, so "today" means the same day everywhere."""
    return ((now or utcnow()) + timedelta(minutes=settings.tz_offset_minutes)).date().isoformat()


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


def won_at(db: Session, leads: list) -> dict:
    """{lead_id: when it was marked won} for the won ones. Without a record of that, the day the lead arrived."""
    won = {l.id: l.created_at for l in leads if l.stage == "won"}
    if won:
        won.update(db.execute(select(LeadEvent.lead_id, func.max(LeadEvent.created_at)).where(
            LeadEvent.lead_id.in_(list(won)), LeadEvent.kind == "stage", LeadEvent.title.like("%→ won"))
            .group_by(LeadEvent.lead_id)).all())
    return won


def sales(db: Session, leads: list) -> dict:
    """{lead_id: [(when, amount)]} for the won ones, oldest first: one sale, or each of them when they bought again."""
    by_id = {l.id: l for l in leads}
    out = {}
    for i, at in won_at(db, leads).items():
        again = (by_id[i].synced or {}).get("sales") or []
        out[i] = [(datetime.fromisoformat(s["at"]), s["amount"]) for s in again] or [(at, by_id[i].value or 0)]
    return out


def day_numbers(db: Session, user: User, now: Optional[datetime] = None) -> dict:
    now = now or utcnow()
    start = local_day_start(now)
    today = list(db.scalars(select(Lead).where(Lead.user_id == user.id, Lead.is_test.is_(false()), Lead.created_at >= start)))
    g = grades(db, user.id, today, now)
    junk = sum(g[l.id]["grade"] == "junk" for l in today)
    sold = sales(db, list(db.scalars(select(Lead).where(Lead.user_id == user.id, Lead.is_test.is_(false()), Lead.stage == "won"))))
    won = sum(any(at >= start - timedelta(days=6) for at, _ in s) for s in sold.values())
    return {"leads": len(today), "real": len(today) - junk, "junk": junk, "won_this_week": won, "spend": round(spend_today(db, user.id, now), 2)}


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
            s += f", {n['junk']} fake"
        s += "."
    if n["won_this_week"]:
        s += f" {n['won_this_week']} won this week."
    return s


def owner_language(user: User) -> str:
    """The language the owner hears the summary in: the reading language they picked in Settings; before they pick
    one, the first Indian language their customers speak, else English."""
    from .lead_reply import LANGUAGES
    ans = user.onboarding_answers or {}
    if ans.get("reading_language"):
        from .owner_lang import reading_language
        return reading_language(user)
    langs = (ans.get("profile") or {}).get("customer_languages") or ans.get("customer_languages") or []
    return next((l for l in langs if l in LANGUAGES and l != "en"), "en")
