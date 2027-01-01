"""Calendar: the business's hours and closed times, its bookings and call backs, and the public booking page.

Times travel as ISO strings in UTC ("2026-11-29T05:30:00Z"); the app shows them in the business's time zone.
"""
import re
from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import booking as B, lead_reply
from ..db import get_db
from ..models import Booking, BookingBlock, Lead, User, utcnow
from ..security import client_ip, current_user, rate_limit
from ..services import one_phone

router = APIRouter(tags=["bookings"])


def _utc(v: str) -> datetime:
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(400, "That time isn't valid.")
    return d.astimezone(timezone.utc).replace(tzinfo=None) if d.tzinfo else B.to_utc(d)


def settings_out(db: Session, user: User) -> dict:
    s = B.get_settings(db, user.id)
    db.commit()
    return {"confirmed": s.confirmed, "hours": s.hours, "slot_minutes": s.slot_minutes, "capacity": s.capacity,
            "notice_minutes": s.notice_minutes, "days_ahead": s.days_ahead, "label": s.label,
            "label_shown": B.label_for(user, s), "callback_by": s.callback_by, "assignees": s.assignees or [],
            "page_url": B.page_url(s), "tz_offset_minutes": B.settings.tz_offset_minutes,
            "team": [{"id": p.id, "name": p.name or p.email} for p in B.team(db, user)],
            "slot_choices": list(B.SLOT_CHOICES), "services": B.services_for(user, s)}


@router.get("/api/bookings/settings")
def get_booking_settings(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return settings_out(db, user)


class ServiceIn(BaseModel):
    name: str = Field(max_length=60)
    minutes: int


class SettingsIn(BaseModel):
    services: Optional[list[ServiceIn]] = Field(None, max_length=20)
    hours: Optional[dict] = None
    slot_minutes: Optional[int] = None
    capacity: Optional[int] = Field(None, ge=1, le=50)
    notice_minutes: Optional[int] = Field(None, ge=0, le=7 * 24 * 60)
    days_ahead: Optional[int] = Field(None, ge=1, le=90)
    label: Optional[str] = Field(None, max_length=40)
    callback_by: Optional[Literal["team", "ai"]] = None
    assignees: Optional[list[int]] = None
    confirmed: Optional[bool] = None


@router.put("/api/bookings/settings")
def put_booking_settings(body: SettingsIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = B.get_settings(db, user.id)
    if body.hours is not None:
        s.hours = B.clean_hours(body.hours)
    if body.slot_minutes is not None:
        if body.slot_minutes not in B.SLOT_CHOICES:
            raise HTTPException(400, "Pick a slot length from the list.")
        s.slot_minutes = body.slot_minutes
    for k in ("capacity", "notice_minutes", "days_ahead", "callback_by", "confirmed"):
        if getattr(body, k) is not None:
            setattr(s, k, getattr(body, k))
    if body.services is not None:
        named = {}
        for x in body.services:
            if x.minutes not in B.SLOT_CHOICES:
                raise HTTPException(400, "Pick how long each service takes from the list.")
            if name := " ".join(x.name.split()):
                named[name] = {"name": name, "minutes": x.minutes}
        s.services = list(named.values())
    if body.label is not None:
        s.label = re.sub(r"\s+", " ", body.label).strip().lower()
    if body.assignees is not None:
        ids = {p.id for p in B.team(db, user)}
        s.assignees = [i for i in body.assignees if i in ids]
    s.updated_at = utcnow()
    db.commit()
    return settings_out(db, user)


@router.get("/api/bookings/slots")
def slots(kind: Literal["visit", "callback"] = "visit", start: str = "", days: int = 7, phone: str = "",
          skip: Optional[int] = None, service: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Free times grouped by day, for the app's "Book a time" picker."""
    picked = B.find_service(user, B.get_settings(db, user.id), service)
    free = B.free_slots(db, user.id, kind, start=_utc(start) if start else None, days=max(1, min(days, 31)),
                        phone=phone, skip_id=skip, minutes=picked["minutes"] if picked else None)
    return {"enabled": B.is_on(db, user.id), "days": _by_day(free)}


def _by_day(free: list) -> list:
    out = {}
    for f in free:
        local = B.to_local(f)
        d = out.setdefault(local.date().isoformat(), {"date": local.date().isoformat(),
                                                       "label": B.label(f).split(",")[0], "times": []})
        d["times"].append({"at": f.isoformat() + "Z", "time": local.strftime("%I:%M %p").lstrip("0").lower()})
    return list(out.values())


@router.get("/api/bookings")
def list_bookings(start: str = "", days: int = 14, status: str = "", user: User = Depends(current_user),
                  db: Session = Depends(get_db)):
    t0 = _utc(start) if start else B.to_utc(datetime.combine(B.to_local(B.now()).date(), datetime.min.time()))
    q = select(Booking).where(Booking.user_id == user.id, Booking.starts_at >= t0,
                              Booking.starts_at < t0 + timedelta(days=max(1, min(days, 92))))
    if status:
        q = q.where(Booking.status.in_(status.split(",")))
    rows = list(db.scalars(q.order_by(Booking.starts_at, Booking.id).limit(500)))
    blocks = list(db.scalars(select(BookingBlock).where(BookingBlock.user_id == user.id, BookingBlock.ends_at > t0)
                             .order_by(BookingBlock.starts_at).limit(100)))
    return {"bookings": [B.booking_out(db, b) for b in rows], "blocks": [_block_out(x) for x in blocks],
            "enabled": B.is_on(db, user.id)}


class BookIn(BaseModel):
    at: str
    kind: Literal["visit", "callback"] = "visit"
    lead_id: Optional[int] = None
    name: str = Field("", max_length=160)
    phone: str = Field("", max_length=40)
    note: str = Field("", max_length=500)
    service: str = Field("", max_length=60)
    assigned_to: Optional[int] = None
    tell_lead: bool = True  # send the confirmation on WhatsApp (or draft it)


def _assignee(db: Session, user: User, uid: Optional[int]) -> Optional[int]:
    if uid is None:
        return None
    if uid not in {p.id for p in B.team(db, user)}:
        raise HTTPException(400, "That person isn't on this project's team.")
    return uid


@router.post("/api/bookings")
def create_booking(body: BookIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The team books a time, for a lead or for someone who phoned in."""
    lead = db.get(Lead, body.lead_id) if body.lead_id else None
    if body.lead_id and (not lead or lead.user_id != user.id):
        raise HTTPException(404, "Lead not found.")
    if not lead and not (body.name.strip() or body.phone.strip()):
        raise HTTPException(400, "Add a name or phone number.")
    if not B.is_on(db, user.id):
        raise HTTPException(409, "Set your hours first, so bookings land on times you're open.")
    try:
        b = B.book(db, user, _utc(body.at), body.kind, lead, source="app", name=body.name.strip(),
                   phone=body.phone.strip(), note=body.note.strip(), service=body.service,
                   assigned_to=_assignee(db, user, body.assigned_to))
    except B.SlotTaken:
        raise HTTPException(409, "That time was just taken. Pick another one.")
    told = _tell(db, user, b, "booked") if body.tell_lead and lead else ""
    return {**B.booking_out(db, b), "told": told}


def _tell(db: Session, user: User, b: Booking, key: str) -> str:
    """Tell the lead on WhatsApp: sent, drafted on the lead (no WhatsApp, or the 24-hour window is closed and the
    business has no approved confirmation template) or ""."""
    from .. import opt_out
    from ..services import get_integration
    from .whatsapp import send_whatsapp
    lead = db.get(Lead, b.lead_id) if b.lead_id else None
    if not lead or not lead.phone or opt_out.is_out(db, user.id, lead.phone):
        return ""
    s = B.get_settings(db, user.id)
    language = lead_reply.language_of(db, lead)
    if key == "booked" and b.kind == "callback":
        key = "booked_call"
    text = B.say(db, user, lead, language, key, when=B.label(b.starts_at), what=B._what(user, s, b))
    integ = get_integration(db, user.id, "whatsapp")
    try:
        if integ and lead_reply.window_open(db, user.id, lead.phone):
            send_whatsapp(db, user.id, lead.phone, text, lead.name, sent_by="agent")
            return "sent"
        # Someone who booked on the page has never written to the business, so only an approved template reaches them.
        tpl = lead_reply.named_template(integ, "booking_template", language) if key == "booked" else None
        if tpl:
            send_whatsapp(db, user.id, lead.phone, "", lead.name, tpl["name"], tpl["lang"],
                          [lead_reply.first_name(lead), B.label(b.starts_at)], sent_by="agent")
            return "sent"
    except HTTPException:
        pass
    B._event(db, lead, "Message ready to send", text, draft=True, booking_id=b.id)
    db.commit()
    return "drafted"


class PatchIn(BaseModel):
    status: Optional[Literal["booked", "done", "no_show", "cancelled"]] = None
    at: Optional[str] = None
    assigned_to: Optional[int] = None
    note: Optional[str] = Field(None, max_length=500)
    tell_lead: bool = True


def _own(db: Session, user: User, bid: int) -> Booking:
    b = db.get(Booking, bid)
    if not b or b.user_id != user.id:
        raise HTTPException(404, "Booking not found.")
    return b


@router.patch("/api/bookings/{bid}")
def patch_booking(bid: int, body: PatchIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    b = _own(db, user, bid)
    told, came = "", False
    if body.at:
        if b.status == "cancelled":
            raise HTTPException(400, "This booking was cancelled. Make a new one.")
        try:
            B.move(db, user, b, _utc(body.at))
        except B.SlotTaken:
            raise HTTPException(409, "That time isn't free. Pick another one.")
        told = _tell(db, user, b, "booked") if body.tell_lead else ""
    if body.assigned_to is not None:
        b.assigned_to = _assignee(db, user, body.assigned_to)
    if body.note is not None:
        b.note = body.note.strip()
    if body.status == "cancelled":
        B.cancel(db, b, "Cancelled by the team")
        told = _tell(db, user, b, "cancelled") if body.tell_lead else ""
    elif body.status and body.status != b.status:
        if body.status == "booked" and b.status == "cancelled":
            raise HTTPException(400, "A cancelled booking can't come back. Make a new one.")
        b.status = body.status
        came = body.status == "done" and b.kind == "visit"
        if b.lead_id:
            B._event(db, db.get(Lead, b.lead_id), {"done": "Booking done", "no_show": "Didn't come",
                                                   "booked": "Booking reopened"}[body.status], "", booking_id=b.id)
    b.updated_at = utcnow()
    db.commit()
    if came and b.lead_id:
        from .. import reviews  # everyone who came is asked the same way, a couple of hours later
        reviews.queue(None, db, user.id, db.get(Lead, b.lead_id))
    return {**B.booking_out(db, b), "told": told}


class BlockIn(BaseModel):
    starts_at: str
    ends_at: str
    note: str = Field("", max_length=200)


def _block_out(x: BookingBlock) -> dict:
    return {"id": x.id, "starts_at": x.starts_at.isoformat() + "Z", "ends_at": x.ends_at.isoformat() + "Z", "note": x.note}


@router.post("/api/bookings/blocks")
def add_block(body: BlockIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Close a stretch of time (a holiday, a day off). Bookings already in it stay; the app lists them to move."""
    a, z = _utc(body.starts_at), _utc(body.ends_at)
    if z <= a or z - a > timedelta(days=62):
        raise HTTPException(400, "Pick an end after the start, at most two months later.")
    x = BookingBlock(user_id=user.id, starts_at=a, ends_at=z, note=body.note.strip())
    db.add(x)
    db.commit()
    clash = list(db.scalars(select(Booking).where(Booking.user_id == user.id, Booking.status == "booked",
                                                  Booking.starts_at < z, Booking.ends_at > a)))
    return {**_block_out(x), "clashes": [B.booking_out(db, b) for b in clash]}


@router.delete("/api/bookings/blocks/{xid}")
def remove_block(xid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    x = db.get(BookingBlock, xid)
    if not x or x.user_id != user.id:
        raise HTTPException(404, "Not found.")
    db.delete(x)
    db.commit()
    return {"ok": True}


# ---- public booking page --------------------------------------------------------------------------------------------
def _by_key(db: Session, key: str):
    s = db.scalar(select(B.BookingSettings).where(B.BookingSettings.public_key == key[:24]))
    user = db.get(User, s.user_id) if s else None
    if not s or not user or not s.confirmed:
        raise HTTPException(404, "This booking page isn't open.")
    return s, user


@router.get("/api/public/book/{key}")
def public_page(key: str, request: Request, service: str = "", db: Session = Depends(get_db)):
    rate_limit(f"book-view:{client_ip(request)}", 120, 600)
    s, user = _by_key(db, key)
    picked = B.find_service(user, s, service)
    minutes = picked["minutes"] if picked else s.slot_minutes
    return {"business": user.company or user.name, "what": B.label_for(user, s), "minutes": minutes,
            "services": B.services_for(user, s), "days": _by_day(B.free_slots(db, user.id, "visit", limit=400, minutes=minutes))}


class PublicBookIn(BaseModel):
    at: str
    name: str = Field(min_length=1, max_length=160)
    phone: str = Field(min_length=6, max_length=80)
    note: str = Field("", max_length=500)
    service: str = Field("", max_length=60)
    website: str = Field("", max_length=200)  # honeypot
    captcha: str = Field("", max_length=2048)  # Turnstile answer (app/captcha.py); ignored while it's off


@router.post("/api/public/book/{key}")
def public_book(key: str, body: PublicBookIn, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db)):
    ip = client_ip(request)
    rate_limit(f"book:{key}:{ip}", 5, 3600)
    rate_limit(f"book-ip:{ip}", 15, 3600)
    s, user = _by_key(db, key)
    if body.website:
        return {"ok": True, "label": ""}
    from .. import captcha
    captcha.verify(body.captcha, ip)
    digits = lead_reply.wa_number(one_phone(body.phone))
    if not 10 <= len(digits) <= 15:
        raise HTTPException(400, "Enter your phone number with its area code.")
    phone = "+" + digits
    rate_limit(f"book-num:{key}:{digits[-10:]}", 3, 86400)
    at = _utc(body.at)
    picked = B.find_service(user, s, body.service)
    if not B.is_free(db, user.id, "visit", at, minutes=picked["minutes"] if picked else None):
        raise HTTPException(409, "Sorry, that time was just taken. Pick another one.")
    from .leads import add_event, create_lead
    from .. import consent as C
    lead = create_lead(db, user.id, None, name=body.name.strip(), phone=phone,
                       consent={"notice": C.BOOKING_NOTICE.format(business=user.company or user.name or "the business"), "ref": f"booking page {key}"[:160], "ip": ip,
                                "user_agent": request.headers.get("user-agent", "")},
                       message=(body.note.strip() or f"Booked a {B.label_for(user, s)} on the booking page"),
                       source="booking", source_ref=key)
    add_event(db, lead, "form", "Booked on the booking page", body.note.strip(), source="booking")
    db.commit()
    try:
        b = B.book(db, user, at, "visit", lead, source="page", note=body.note.strip(), service=body.service)
    except B.SlotTaken:
        raise HTTPException(409, "Sorry, that time was just taken. Pick another one.")
    from .. import jobs
    jobs.start(bg, db, "lead_alert", {"lead_id": lead.id}, user_id=user.id, key=f"lead_alert:{lead.id}", max_attempts=2)
    told = _tell(db, user, b, "booked")
    return {"ok": True, "label": B.label(b.starts_at), "what": B.label_for(user, s), "business": user.company or user.name,
            "service": b.service, "told": told == "sent"}


# ---- calendar feed: AIMVA bookings in Google, Apple or Outlook calendars ---------------------------------------
# A secret, read-only link (iCalendar). The owner subscribes to it once in their own calendar app; bookings show
# up there and stay in step as they change. Nothing is written back.


def _ics_text(s: str) -> str:
    """Escape text for an iCalendar field (RFC 5545 3.3.11)."""
    out = (s or "").replace("\r", "")
    for a, b in (("\\", "\\\\"), (";", "\\;"), (",", "\\,"), ("\n", "\\n")):
        out = out.replace(a, b)
    return out


def _ics_time(t: datetime) -> str:
    return t.strftime("%Y%m%dT%H%M%SZ")  # stored in UTC


def _feed_url(db: Session, user: User, reset: bool = False) -> dict:
    import secrets
    from ..config import settings
    s = B.get_settings(db, user.id)
    if reset or not s.feed_key:
        s.feed_key = secrets.token_urlsafe(24)
        db.commit()
    url = f"{settings.public_url}/api/public/calendar/{s.feed_key}.ics"
    return {"url": url, "webcal": re.sub(r"^https?://", "webcal://", url)}


@router.get("/api/bookings/feed")
def feed_link(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _feed_url(db, user)


@router.post("/api/bookings/feed/reset")
def feed_reset(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A new secret link; the old one stops working at once (a link that was shared or leaked)."""
    return _feed_url(db, user, reset=True)


@router.get("/api/public/calendar/{token}.ics")
def calendar_feed(token: str, db: Session = Depends(get_db)):
    from fastapi.responses import Response
    s = db.scalar(select(B.BookingSettings).where(B.BookingSettings.feed_key == token)) if len(token) >= 24 else None
    if not s:
        raise HTTPException(404)
    uid = s.user_id
    now = B.now()
    rows = db.scalars(select(Booking).where(Booking.user_id == uid, Booking.status.in_(("booked", "done")),
                                            Booking.starts_at >= now - timedelta(days=30), Booking.starts_at < now + timedelta(days=180))
                      .order_by(Booking.starts_at).limit(1000))
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//AIMVA//Bookings//EN", "CALSCALE:GREGORIAN", "METHOD:PUBLISH",
             "X-WR-CALNAME:AIMVA bookings", "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H"]
    for b in rows:
        what = "Call back" if b.kind == "callback" else "Visit"
        desc = " · ".join(x for x in (b.service, b.phone, b.note) if x)
        lines += ["BEGIN:VEVENT", f"UID:aimva-booking-{b.id}@aimva", f"DTSTAMP:{_ics_time(b.created_at or now)}",
                  f"DTSTART:{_ics_time(b.starts_at)}", f"DTEND:{_ics_time(b.ends_at)}",
                  f"SUMMARY:{_ics_text(f'{what}: {b.name or b.phone or 'Lead'}')}",
                  *( [f"DESCRIPTION:{_ics_text(desc)}"] if desc else [] ), "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return Response("\r\n".join(lines) + "\r\n", media_type="text/calendar; charset=utf-8",
                    headers={"Cache-Control": "private, max-age=300"})
