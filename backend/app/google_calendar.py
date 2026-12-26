"""Bookings AIMVA makes, copied into the owner's Google Calendar (one way, AIMVA -> Google).

Uses the narrowest Calendar access Google has, calendar.app.created: AIMVA makes its own calendar in the owner's
account ("<business> · Bookings") and can only touch events in that calendar. The owner's other calendars and events
stay out of reach. A visit booked, moved or cancelled in AIMVA is created, moved or removed there within a minute
(job "gcal_sync", queued from google_sheets.nudge when a booking is saved).

Hidden behind FEATURE_GOOGLE_CALENDAR until Google has verified AIMVA's use of this access.
"""
import logging
from datetime import timedelta
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import Booking, Integration, Lead, User, utcnow

log = logging.getLogger("aimva.gcal")

API = "https://www.googleapis.com/calendar/v3"
SCOPE = "https://www.googleapis.com/auth/calendar.app.created"
TIMEOUT = 30
BACKFILL = timedelta(days=60)  # on connect, upcoming bookings (and none older than this) are copied


class CalendarError(Exception):
    pass


def _integ(db: Session, user_id: int) -> Optional[Integration]:
    return db.scalar(select(Integration).where(Integration.user_id == user_id, Integration.provider == "google"))


def is_on(integ: Optional[Integration]) -> bool:
    from .google_sheets import has_scope
    return settings.feature_google_calendar and has_scope(integ, SCOPE) and bool((integ.meta or {}).get("calendar_on"))


def status(integ: Optional[Integration]) -> dict:
    return {"available": settings.feature_google_calendar, "on": is_on(integ)}


def queue(db: Session, user_id: int, booking_id: int, bg=None) -> None:
    from . import jobs
    import time
    try:
        jobs.start(bg, db, "gcal_sync", {"user_id": user_id, "booking_id": booking_id}, user_id=user_id,
                   key=f"gcal_sync:{booking_id}:{int(time.time() // 60)}", delay_s=10, max_attempts=3)
    except Exception:  # noqa: BLE001
        log.info("gcal: couldn't queue booking %s", booking_id, exc_info=True)


def queue_all(db: Session, user_id: int, bg=None) -> int:
    """Right after connecting: copy what's coming up."""
    n = 0
    for bid in db.scalars(select(Booking.id).where(Booking.user_id == user_id, Booking.status != "cancelled",
                                                   Booking.starts_at >= utcnow() - BACKFILL)):
        queue(db, user_id, bid, bg)
        n += 1
    return n


def event_id(b: Booking) -> str:
    """Google event ids use the letters a-v and digits; this one is the same every time for a booking."""
    return f"aimva{b.user_id}b{b.id}"


def _tz() -> str:
    return "Asia/Kolkata" if settings.tz_offset_minutes == 330 else "UTC"


def _call(method: str, url: str, token: str, **kw) -> httpx.Response:
    return httpx.request(method, url, headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT, **kw)


def ensure_calendar(db: Session, integ: Integration, token: str, ws: User) -> str:
    cid = (integ.meta or {}).get("calendar_id")
    if cid:
        return cid
    from .projects import project_name
    r = _call("POST", f"{API}/calendars", token, json={"summary": f"{project_name(ws)} · Bookings"[:100],
                                                       "timeZone": _tz()})
    if r.status_code >= 400:
        raise CalendarError(f"calendar {r.status_code}")
    integ.meta = {**(integ.meta or {}), "calendar_id": r.json()["id"]}
    db.commit()
    return integ.meta["calendar_id"]


def body(db: Session, b: Booking, ws: User) -> dict:
    from . import booking as B
    what = "Call back" if b.kind == "callback" else B.label_for(ws, B.get_settings(db, b.user_id)).capitalize()
    who = b.name or "a lead"
    lead = db.get(Lead, b.lead_id) if b.lead_id else None
    asked = " ".join((lead.message or "").split("\nCame from: ")[0].split())[:400] if lead else ""
    lines = [x for x in (f"Phone: {b.phone}" if b.phone else "", f"They asked: {asked}" if asked else "", b.note,
                         f"Open in AIMVA: {settings.frontend_url}/app/leads?lead={lead.id}" if lead else "") if x]
    return {"id": event_id(b), "summary": f"{what}: {who}", "description": "\n".join(lines),
            "start": {"dateTime": b.starts_at.isoformat() + "Z", "timeZone": _tz()},
            "end": {"dateTime": b.ends_at.isoformat() + "Z", "timeZone": _tz()},
            "status": "confirmed", "transparency": "opaque"}


def sync_booking(db: Session, user_id: int, booking_id: int) -> str:
    """Create, update or remove the event for one booking. Returns what was done (for tests and logs)."""
    from .routers.integrations import oauth_access_token
    integ = _integ(db, user_id)
    b = db.get(Booking, booking_id)
    ws = db.get(User, user_id)
    if not ws or not is_on(integ) or (b and b.user_id != user_id):
        return "off"
    token = oauth_access_token(db, user_id, "google")
    integ = _integ(db, user_id)
    if not token or (integ.meta or {}).get("needs_reconnect"):
        return "off"
    cid = ensure_calendar(db, integ, token, ws)
    base = f"{API}/calendars/{cid}/events"
    if b is None or b.status == "cancelled":
        eid = event_id(b) if b else f"aimva{user_id}b{booking_id}"
        r = _call("DELETE", f"{base}/{eid}", token)
        if r.status_code in (200, 204, 404, 410):
            return "removed"
        raise CalendarError(f"delete {r.status_code}")
    ev = body(db, b, ws)
    r = _call("PUT", f"{base}/{ev['id']}", token, json=ev)
    if r.status_code == 404:  # first time: make it with our own id
        r = _call("POST", base, token, json=ev)
    if r.status_code == 401:
        integ.meta = {**(integ.meta or {}), "needs_reconnect": True}
        db.commit()
        return "off"
    if r.status_code == 404 or (r.status_code == 403 and "calendar" in r.text.lower() and "notfound" in r.text.lower()):
        integ.meta = {**(integ.meta or {}), "calendar_id": ""}  # the owner deleted our calendar: a new one next time
        db.commit()
        raise CalendarError("calendar gone")
    if r.status_code >= 400:
        raise CalendarError(f"event {r.status_code}")
    return "saved"


def run(user_id: int, booking_id: int) -> None:
    from .db import SessionLocal
    db = SessionLocal()
    try:
        sync_booking(db, user_id, booking_id)
    finally:
        db.close()
