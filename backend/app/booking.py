"""Bookings: the business's hours, free slots, and visits or call backs booked into them, by a lead on WhatsApp, on the
public booking page, or by the team in the app.

Rules that keep this honest:
- Nothing is offered until the owner has confirmed their hours once (BookingSettings.confirmed). Until then the WhatsApp
  replies behave as before ("the team will confirm a time"), because default hours would be inventing availability.
- A lead is only ever offered times that are free right now: inside the weekly hours, outside closed times, at least
  `notice_minutes` away, and with a seat left. Booking checks again, and the database's unique seat stops two people
  taking the last seat at the same moment.
- Call backs also stay inside calling hours (9 am to 9 pm in the lead's time, app/call_hours.py), and go to a person on
  the team unless the owner chose the AI voice agent.
- Times are shown in the business's time zone (TZ_OFFSET_MINUTES, IST by default), which is the lead's too in India.

WhatsApp flow (app/auto_reply.py calls handle_message before writing a normal reply):
  lead asks to book / visit / be called      -> three free times, numbered
  lead answers "2", "Saturday 11", "kal 5 baje" -> booked if free, else the nearest free times
  lead writes CHANGE or CANCEL               -> new times offered, or the booking is cancelled
Reminders (durable jobs, app/jobs.py): the lead the day before and 2 hours before; the person it's assigned to shortly
before it starts.
"""
import logging
import re
import secrets
from datetime import date, datetime, time, timedelta
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import call_hours
from .config import settings
from .models import Booking, BookingBlock, BookingSettings, Lead, LeadEvent, Membership, User, utcnow

log = logging.getLogger("aimva.booking")

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
DEFAULT_HOURS = {d: [["10:00", "19:00"]] for d in DAYS[:6]} | {"sun": []}
ACTIVE = ("booked",)
CALLBACK_MINUTES = 15
OFFER_KEEP = timedelta(days=3)  # "2" means the second time offered, if it was offered in the last 3 days
SLOT_CHOICES = (15, 20, 30, 45, 60, 90, 120)
LABELS = {"real_estate": "site visit", "healthcare": "appointment", "education": "demo class", "restaurant": "table booking",
          "fitness": "trial session", "salon": "appointment", "beauty": "appointment"}
REMIND_LEAD = (("day_before", timedelta(hours=24), timedelta(hours=26)), ("soon", timedelta(hours=2), timedelta(hours=3)))
REMIND_TEAM = {"visit": timedelta(minutes=60), "callback": timedelta(minutes=10)}


class SlotTaken(Exception):
    """The time isn't free (any more)."""


# ---- settings ---------------------------------------------------------------------------------------------------
def get_settings(db: Session, user_id: int) -> BookingSettings:
    s = db.scalar(select(BookingSettings).where(BookingSettings.user_id == user_id))
    if not s:
        s = BookingSettings(user_id=user_id, hours={k: [list(w) for w in v] for k, v in DEFAULT_HOURS.items()},
                            public_key=secrets.token_urlsafe(12)[:16], assignees=[])
        db.add(s)
        try:
            db.flush()
        except IntegrityError:  # made by another request a moment ago
            db.rollback()
            s = db.scalar(select(BookingSettings).where(BookingSettings.user_id == user_id))
    return s


def is_on(db: Session, user_id: int) -> bool:
    s = db.scalar(select(BookingSettings).where(BookingSettings.user_id == user_id))
    return bool(s and s.confirmed)


def page_url(s: BookingSettings) -> str:
    return f"{settings.frontend_url}/book/{s.public_key}"


def label_for(user: User, s: BookingSettings) -> str:
    if s.label:
        return s.label
    from .quality import match_playbook
    return LABELS.get(match_playbook("", user.industry or ""), LABELS.get(user.industry or "", "meeting"))


def _hm(v: str) -> Optional[time]:
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", str(v or "").strip())
    return time(int(m.group(1)), int(m.group(2))) if m else None


def clean_hours(raw: dict) -> dict:
    """Validated weekly hours: up to 3 windows a day, each start before end, sorted and not overlapping."""
    out = {}
    for d in DAYS:
        wins = []
        for w in (raw or {}).get(d) or []:
            if not isinstance(w, (list, tuple)) or len(w) != 2:
                raise HTTPException(400, "Each opening time needs a start and an end.")
            a, b = _hm(w[0]), _hm(w[1])
            if not a or not b or a >= b:
                raise HTTPException(400, f"Check the hours on {d.title()}: the start must be before the end.")
            wins.append((a, b))
        wins.sort()
        for (_, b1), (a2, _) in zip(wins, wins[1:]):
            if a2 < b1:
                raise HTTPException(400, f"The hours on {d.title()} overlap.")
        if len(wins) > 3:
            raise HTTPException(400, "Up to three opening times a day.")
        out[d] = [[a.strftime("%H:%M"), b.strftime("%H:%M")] for a, b in wins]
    return out


def services_for(user: User, s: BookingSettings) -> list:
    """[{"name", "minutes"}] a customer can pick on the booking page: the owner's list, else what they ticked at sign-up."""
    if s.services is not None:
        return s.services
    ticked = ((user.onboarding_answers or {}).get("profile") or {}).get("services") or []
    return [{"name": str(n)[:60], "minutes": s.slot_minutes} for n in ticked if str(n).strip()]


def find_service(user: User, s: BookingSettings, name: str) -> Optional[dict]:
    """The service with this name, or None when none was picked. Raises for one the business doesn't offer."""
    if not name:
        return None
    found = next((x for x in services_for(user, s) if x["name"] == name), None)
    if not found:
        raise HTTPException(400, "That service isn't offered any more. Pick another one.")
    return found


# ---- time helpers -------------------------------------------------------------------------------------------------
def _off() -> timedelta:
    return timedelta(minutes=settings.tz_offset_minutes)


def to_local(at: datetime) -> datetime:
    return at + _off()


def to_utc(local: datetime) -> datetime:
    return local - _off()


def now() -> datetime:
    """Naive UTC. Tests replace this to pin the clock."""
    return utcnow()


def label(at: datetime, ref: Optional[datetime] = None) -> str:
    """'Today, 5:00 pm' / 'Tomorrow, 11:30 am' / 'Sat 29 Nov, 11:00 am', in business time."""
    local, today = to_local(at), to_local(ref or now()).date()
    t = local.strftime("%I:%M %p").lstrip("0").lower()
    if local.date() == today:
        return f"Today, {t}"
    if local.date() == today + timedelta(days=1):
        return f"Tomorrow, {t}"
    return f"{local.strftime('%a')} {local.day} {local.strftime('%b')}, {t}"


# ---- free slots ---------------------------------------------------------------------------------------------------
def _length(s: BookingSettings, kind: str, minutes: Optional[int] = None) -> timedelta:
    return timedelta(minutes=CALLBACK_MINUTES if kind == "callback" else minutes or s.slot_minutes)


def _kept_minutes(b: Optional[Booking]) -> Optional[int]:
    """A booking for a service keeps its own length when it moves."""
    return int((b.ends_at - b.starts_at).total_seconds() // 60) if b and b.service else None


def _taken(db: Session, user_id: int, kind: str, start: datetime, end: datetime, skip_id: Optional[int] = None) -> int:
    q = select(func.count()).select_from(Booking).where(
        Booking.user_id == user_id, Booking.kind == kind, Booking.status.in_(ACTIVE),
        Booking.starts_at < end, Booking.ends_at > start)
    if skip_id:
        q = q.where(Booking.id != skip_id)
    return db.scalar(q) or 0


def free_slots(db: Session, user_id: int, kind: str = "visit", start: Optional[datetime] = None, days: Optional[int] = None,
               limit: int = 200, phone: str = "", skip_id: Optional[int] = None, minutes: Optional[int] = None) -> list:
    """Free start times (naive UTC, ascending) from `start` for `days` days. Empty until the owner confirmed hours."""
    s = db.scalar(select(BookingSettings).where(BookingSettings.user_id == user_id))
    if not s or not s.confirmed:
        return []
    t0 = now()
    earliest = max(start or t0, t0 + timedelta(minutes=s.notice_minutes))
    horizon = to_local(t0).date() + timedelta(days=s.days_ahead)
    first_day = to_local(earliest).date()
    last_day = min(horizon, first_day + timedelta(days=days - 1)) if days else horizon
    if skip_id and not minutes:
        minutes = _kept_minutes(db.scalar(select(Booking).where(Booking.id == skip_id, Booking.user_id == user_id)))
    length = _length(s, kind, minutes)
    step = timedelta(minutes=s.slot_minutes)
    window_end_utc = to_utc(datetime.combine(last_day + timedelta(days=1), time()))
    blocks = list(db.execute(select(BookingBlock.starts_at, BookingBlock.ends_at).where(
        BookingBlock.user_id == user_id, BookingBlock.ends_at > earliest, BookingBlock.starts_at < window_end_utc)))
    busy = list(db.execute(select(Booking.starts_at, Booking.ends_at).where(
        Booking.user_id == user_id, Booking.kind == kind, Booking.status.in_(ACTIVE), Booking.ends_at > earliest,
        Booking.starts_at < window_end_utc, *( [Booking.id != skip_id] if skip_id else []))))
    cap = 1 if kind == "callback" else max(1, s.capacity)
    out, day = [], first_day
    while day <= last_day and len(out) < limit:
        for a, b in (s.hours or {}).get(DAYS[day.weekday()], []):
            ta, tb = _hm(a), _hm(b)
            if not ta or not tb:
                continue
            slot, close = datetime.combine(day, ta), datetime.combine(day, tb)
            while slot + length <= close and len(out) < limit:
                u, e = to_utc(slot), to_utc(slot) + length
                if u >= earliest and not any(bs < e and be > u for bs, be in blocks) \
                        and sum(1 for bs, be in busy if bs < e and be > u) < cap \
                        and (kind != "callback" or call_hours.is_open(phone, u)):
                    out.append(u)
                slot += step
        day += timedelta(days=1)
    return out


def is_free(db: Session, user_id: int, kind: str, at: datetime, phone: str = "", skip_id: Optional[int] = None,
            minutes: Optional[int] = None) -> bool:
    return at in free_slots(db, user_id, kind, start=at, days=1, phone=phone, skip_id=skip_id, minutes=minutes)


def spread(slots: list, n: int = 3) -> list:
    """A few varied choices: the first free time, then the next one at least 3 hours later or on another day."""
    picked = []
    for s in slots:
        if not picked or all(abs(s - p) >= timedelta(hours=3) for p in picked):
            picked.append(s)
        if len(picked) == n:
            break
    for s in slots:  # a day with very few gaps: fill with what there is
        if len(picked) == n:
            break
        if s not in picked:
            picked.append(s)
    return sorted(picked)


def nearest(slots: list, want: datetime, n: int = 3) -> list:
    return sorted(sorted(slots, key=lambda s: abs(s - want))[:n])


# ---- team -----------------------------------------------------------------------------------------------------------
def team(db: Session, workspace: User) -> list:
    """People who can take a booking: the account holder (a person) plus owners, admins and editors of the project."""
    people = [workspace] if workspace.kind == "person" else []
    rows = db.scalars(select(User).join(Membership, Membership.member_id == User.id).where(
        Membership.workspace_id == workspace.id, Membership.role.in_(("owner", "admin", "editor"))).order_by(User.id))
    for u in rows:
        if all(u.id != p.id for p in people):
            people.append(u)
    return people


def pick_assignee(db: Session, workspace: User, s: BookingSettings, at: datetime) -> Optional[int]:
    """Whoever has the fewest bookings that week, among the people the owner chose (everyone by default)."""
    people = [p for p in team(db, workspace) if not s.assignees or p.id in s.assignees] or team(db, workspace)
    if not people:
        return None
    week = (at - timedelta(days=3), at + timedelta(days=4))
    load = dict(db.execute(select(Booking.assigned_to, func.count()).where(
        Booking.user_id == workspace.id, Booking.status.in_(ACTIVE), Booking.starts_at.between(*week))
        .group_by(Booking.assigned_to)).all())
    return min(people, key=lambda p: (load.get(p.id, 0), p.id)).id


# ---- booking ------------------------------------------------------------------------------------------------------
def _event(db: Session, lead: Optional[Lead], title: str, body: str = "", **meta) -> None:
    if lead:
        db.add(LeadEvent(user_id=lead.user_id, lead_id=lead.id, kind="booking", title=title[:200], body=body, meta=meta))


def book(db: Session, user: User, at: datetime, kind: str = "visit", lead: Optional[Lead] = None, source: str = "app",
         name: str = "", phone: str = "", note: str = "", assigned_to: Optional[int] = None, check: bool = True, service: str = "") -> Booking:
    """Book `at` (naive UTC). Raises SlotTaken when it isn't free. Commits."""
    if kind not in ("visit", "callback"):
        raise ValueError(kind)
    s = get_settings(db, user.id)
    phone = phone or (lead.phone if lead else "")
    picked = find_service(user, s, service) if kind == "visit" else None
    minutes = picked["minutes"] if picked else None
    if check and not is_free(db, user.id, kind, at, phone, minutes=minutes):
        raise SlotTaken()
    end = at + _length(s, kind, minutes)
    cap = 1 if kind == "callback" else max(1, s.capacity)
    b = None
    for seat in range(cap):
        b = Booking(user_id=user.id, lead_id=lead.id if lead else None, kind=kind, starts_at=at, ends_at=end, seat=seat,
                    source=source, name=(name or (lead.name if lead else ""))[:160], phone=phone[:40], note=note[:500],
                    service=picked["name"] if picked else "", assigned_to=assigned_to or pick_assignee(db, user, s, at))
        sp = db.begin_nested()
        db.add(b)
        try:
            sp.commit()
            break
        except IntegrityError:
            sp.rollback()
            b = None
    if b is None:
        raise SlotTaken()
    if _taken(db, user.id, kind, at, end) > cap:  # a booking of another length overlaps (the slot length was changed)
        db.delete(b)
        db.commit()
        raise SlotTaken()
    _event(db, lead, f"{'Call back' if kind == 'callback' else label_for(user, s).capitalize()} booked: {label(at)}",
           "\n".join(x for x in (b.service, note) if x), booking_id=b.id, source=source)
    if lead:
        from .agents.concierge import cancel as stop_follow_ups
        stop_follow_ups(db, lead.id, "Booked a time")  # no "just following up" after they booked
        if lead.stage == "new":
            lead.stage = "contacted"
    db.commit()
    schedule_reminders(db, b)
    from . import live
    live.publish(user.id, "booking", {"type": "booked", "booking": booking_out(db, b)})
    return b


def cancel(db: Session, b: Booking, why: str = "", by: str = "team") -> Booking:
    if b.status == "cancelled":
        return b
    b.status, b.seat, b.updated_at = "cancelled", None, utcnow()
    if why:
        b.note = (b.note + f"\nCancelled: {why}").strip()[:500]
    lead = db.get(Lead, b.lead_id) if b.lead_id else None
    _event(db, lead, f"Booking cancelled ({label(b.starts_at)})", why, booking_id=b.id, by=by)
    db.commit()
    from . import live
    live.publish(b.user_id, "booking", {"type": "cancelled", "booking": booking_out(db, b)})
    return b


def move(db: Session, user: User, b: Booking, at: datetime, by: str = "team") -> Booking:
    """Reschedule to `at` (must be free). The old seat is released in the same step."""
    s = get_settings(db, user.id)
    if not is_free(db, user.id, b.kind, at, b.phone, skip_id=b.id):
        raise SlotTaken()
    old, length = b.starts_at, _length(s, b.kind, _kept_minutes(b))
    cap = 1 if b.kind == "callback" else max(1, s.capacity)
    b.seat = None
    db.flush()
    for seat in range(cap):
        sp = db.begin_nested()
        b.starts_at, b.ends_at, b.seat = at, at + length, seat
        try:
            db.flush()
            sp.commit()
            break
        except IntegrityError:
            sp.rollback()
            b.seat = None
    else:
        db.rollback()
        raise SlotTaken()
    b.status, b.updated_at = "booked", utcnow()
    lead = db.get(Lead, b.lead_id) if b.lead_id else None
    _event(db, lead, f"Booking moved: {label(old)} → {label(at)}", "", booking_id=b.id, by=by)
    db.commit()
    schedule_reminders(db, b)
    from . import live
    live.publish(user.id, "booking", {"type": "moved", "booking": booking_out(db, b)})
    return b


def upcoming_for(db: Session, user_id: int, lead: Lead) -> Optional[Booking]:
    from .lead_reply import _contacts
    conds = [Booking.lead_id == lead.id]
    if lead.phone:
        conds.append(Booking.phone.in_([lead.phone] + ["+" + c for c in _contacts(lead.phone)] + list(_contacts(lead.phone))))
    return db.scalar(select(Booking).where(Booking.user_id == user_id, Booking.status.in_(ACTIVE),
                                           Booking.starts_at > now() - timedelta(minutes=30), or_(*conds))
                     .order_by(Booking.starts_at).limit(1))


def booking_out(db: Session, b: Booking) -> dict:
    who = db.get(User, b.assigned_to) if b.assigned_to else None
    return {"id": b.id, "kind": b.kind, "starts_at": b.starts_at.isoformat() + "Z", "ends_at": b.ends_at.isoformat() + "Z",
            "label": label(b.starts_at), "status": b.status, "lead_id": b.lead_id, "name": b.name, "phone": b.phone,
            "service": b.service, "note": b.note, "source": b.source, "assigned_to": b.assigned_to,
            "assignee": (who.name or who.email) if who else "", "created_at": b.created_at.isoformat() + "Z"}


# ---- reminders ----------------------------------------------------------------------------------------------------
def schedule_reminders(db: Session, b: Booking) -> None:
    """Queue this booking's reminders as durable jobs. Moving the booking queues new ones; old ones see the time
    changed and do nothing."""
    from . import jobs
    t0, stamp = now(), b.starts_at.strftime("%Y%m%d%H%M")
    steps = [(step, b.starts_at - before) for step, before, min_ahead in REMIND_LEAD if b.starts_at - t0 >= min_ahead]
    steps.append(("team", b.starts_at - REMIND_TEAM[b.kind]))
    for step, at in steps:
        jobs.enqueue(db, "booking_remind", {"booking_id": b.id, "step": step, "at": stamp}, user_id=b.user_id,
                     key=f"booking_remind:{b.id}:{step}:{stamp}", delay_s=max(0.0, (at - t0).total_seconds()), max_attempts=3)
    s = db.scalar(select(BookingSettings).where(BookingSettings.user_id == b.user_id))
    if b.kind == "callback" and s and s.callback_by == "ai":
        jobs.enqueue(db, "booking_call", {"booking_id": b.id, "at": stamp}, user_id=b.user_id,
                     key=f"booking_call:{b.id}:{stamp}", delay_s=max(0.0, (b.starts_at - t0).total_seconds()), max_attempts=2)


def remind(booking_id: int, step: str, at: str) -> None:
    """Job entry point (app/jobs.py, kind booking_remind)."""
    from .db import SessionLocal
    db = SessionLocal()
    try:
        b = db.get(Booking, booking_id)
        if not b or b.status not in ACTIVE or b.starts_at.strftime("%Y%m%d%H%M") != at:
            return  # cancelled or moved
        user = db.get(User, b.user_id)
        if not user:
            return
        if step == "team":
            _remind_team(db, user, b)
        else:
            _remind_lead(db, user, b, step)
    finally:
        db.close()


def _remind_lead(db: Session, user: User, b: Booking, step: str) -> None:
    from . import lead_reply, opt_out
    from .routers.whatsapp import send_whatsapp
    from .services import get_integration
    lead = db.get(Lead, b.lead_id) if b.lead_id else None
    if not lead or not lead.phone or opt_out.is_out(db, user.id, lead.phone):
        return
    s = get_settings(db, user.id)
    language = lead_reply.language_of(db, lead)
    text = say(db, user, lead, language, "reminder", when=label(b.starts_at), what=_what(user, s, b))
    integ = get_integration(db, user.id, "whatsapp")
    title = "Reminder ready to send" if step == "soon" else "Day-before reminder ready to send"
    if not integ:
        _event(db, lead, title, text + "\n\nNot sent: your WhatsApp number isn't connected yet. Press WhatsApp on this lead to send it from your own phone.", draft=True)
        db.commit()
        return
    try:
        if lead_reply.window_open(db, user.id, lead.phone):
            send_whatsapp(db, user.id, lead.phone, text, lead.name, sent_by="agent")
        else:
            tpl = lead_reply.named_template(integ, "reminder_template", language)  # in the lead's language when approved
            if not tpl:
                _event(db, lead, title, text + "\n\nWhatsApp only lets a business message someone who hasn't written in "
                       "24 hours with an approved template. Add a reminder template in WhatsApp settings and AIMVA will "
                       "send these itself.", draft=True)
                db.commit()
                return
            send_whatsapp(db, user.id, lead.phone, "", lead.name, tpl["name"], tpl["lang"],
                          [lead_reply.first_name(lead), label(b.starts_at)], sent_by="agent")
    except Exception as e:  # refused or unreachable: draft it rather than retry a send that may have gone out
        why = e.detail if isinstance(e, HTTPException) else "Couldn't reach WhatsApp just now."
        _event(db, lead, "Reminder not sent", f"{why}\n\n{text}", draft=True)
        db.commit()


def _remind_team(db: Session, user: User, b: Booking) -> None:
    from .agents import setting
    from .alerts import _push_all
    from .mailer import send_email
    who = db.get(User, b.assigned_to) if b.assigned_to else None
    lead = db.get(Lead, b.lead_id) if b.lead_id else None
    s = get_settings(db, user.id)
    what = "Call back" if b.kind == "callback" else label_for(user, s).capitalize()
    person = b.name or b.phone or "a lead"
    subject = f"{what} with {person} at {label(b.starts_at).split(', ')[-1]}"
    lines = [f"{what} with {person}: {label(b.starts_at)}.", f"Phone: {b.phone}" if b.phone else "",
             f"For: {b.service}" if b.service else "", f"Note: {b.note}" if b.note else "", f"Open in AIMVA: {settings.frontend_url}/app/calendar?booking={b.id}"]
    if lead:
        a = setting(db, user.id, "lead_alerts")
        db.commit()
        if a.enabled:
            try:
                _push_all(db, a, person, lead, title=subject)
            except Exception:
                log.exception("Booking push failed")
    to = who.email if who and who.kind == "person" else None
    if to:
        send_email(to, subject, "\n".join(x for x in lines if x))


def ai_call(booking_id: int, at: str) -> None:
    """Job entry point (kind booking_call): the AI voice agent calls the lead at the time they chose."""
    from .db import SessionLocal
    from .models import VoiceAgent
    from .routers.voice import place_phone_call
    db = SessionLocal()
    try:
        b = db.get(Booking, booking_id)
        if not b or b.status not in ACTIVE or b.starts_at.strftime("%Y%m%d%H%M") != at:
            return
        user, lead = db.get(User, b.user_id), db.get(Lead, b.lead_id) if b.lead_id else None
        agent = db.scalar(select(VoiceAgent).where(VoiceAgent.user_id == b.user_id, VoiceAgent.enabled.is_(True)).order_by(VoiceAgent.id))
        if not agent:
            _event(db, lead, "Call back is yours", "No AI call assistant is switched on, so call them yourself.", booking_id=b.id)
            db.commit()
            return
        try:
            place_phone_call(db, user, agent, b.phone, lead_id=b.lead_id)
            b.status = "done"
            db.commit()
        except HTTPException as e:
            _event(db, lead, "AI call back didn't start", f"{e.detail} Call them yourself.", booking_id=b.id)
            db.commit()
    finally:
        db.close()


# ---- reminder calls -------------------------------------------------------------------------------------------------
REMIND_CALL = (timedelta(hours=2), timedelta(hours=26))  # the AI call assistant rings when the visit is this far away


def _reminder_marked(db: Session, b: Booking, stamp: str) -> bool:
    return any((ev.meta or {}).get("booking_id") == b.id and (ev.meta or {}).get("at") == stamp
               for ev in db.scalars(select(LeadEvent).where(LeadEvent.lead_id == b.lead_id, LeadEvent.kind == "reminder_call")))


def place_reminder_calls(db: Session, at: Optional[datetime] = None) -> int:
    """Scheduler tick: one reminder call per booked visit, 2 to 26 hours before it, from the first switched-on call
    assistant that has reminder calls on. Skipped quietly (and tried again next tick) while no assistant is on or no
    phone line is connected; never for someone who replied STOP. place_phone_call checks the plan's minutes and
    holds the call until the lead's calling hours open. A moved visit gets its own reminder (marker = booking + time)."""
    from . import opt_out
    from .models import VoiceAgent
    from .routers.sites import _e164
    from .routers.voice import _twilio, call_type, place_phone_call
    at = at or now()
    placed = 0
    due = db.scalars(select(Booking).where(Booking.status.in_(ACTIVE), Booking.kind == "visit", Booking.lead_id.is_not(None),
                                           Booking.starts_at > at + REMIND_CALL[0], Booking.starts_at <= at + REMIND_CALL[1])
                     .order_by(Booking.starts_at))
    for b in list(due):
        stamp = b.starts_at.strftime("%Y%m%d%H%M")
        if _reminder_marked(db, b, stamp):
            continue
        user, lead = db.get(User, b.user_id), db.get(Lead, b.lead_id)
        number = _e164(b.phone or (lead.phone if lead else "") or "", "+91")
        if not (user and lead and number):
            continue
        agent = next((a for a in db.scalars(select(VoiceAgent).where(VoiceAgent.user_id == b.user_id, VoiceAgent.enabled.is_(True))
                                            .order_by(VoiceAgent.id)) if call_type(a, "reminder")["on"]), None)
        if not agent:
            continue
        try:
            _twilio(db, b.user_id)
        except HTTPException:
            continue  # no phone line yet: the WhatsApp reminder still goes
        mark = dict(booking_id=b.id, at=stamp)
        if opt_out.is_out(db, b.user_id, number):
            db.add(LeadEvent(user_id=b.user_id, lead_id=lead.id, kind="reminder_call", title="No reminder call: they asked not to be contacted", meta=mark))
            db.commit()
            continue
        try:
            place_phone_call(db, user, agent, number, lead_id=lead.id, kind="reminder")
            db.add(LeadEvent(user_id=b.user_id, lead_id=lead.id, kind="reminder_call",
                             title=f"Reminder call for the {label(b.starts_at)} visit", meta=mark))
            placed += 1
        except HTTPException as e:  # plan minutes used up, DND, provider refused: say why once, don't retry every minute
            db.rollback()
            db.add(LeadEvent(user_id=b.user_id, lead_id=lead.id, kind="reminder_call", title="Reminder call not placed",
                             body=str(e.detail), meta=mark))
        db.commit()
    return placed


# ---- what the lead is told ------------------------------------------------------------------------------------------
TEXT = {  # {name} first name, {what} "site visit", {when} "Sat 29 Nov, 11:00 am", {business}, {list} numbered times
    "en": {
        "offer": "Hi {name}! These times are free for a {what} at {business}:\n{list}\nReply 1, 2 or 3 to book, or tell me another day.",
        "offer_call": "Sure {name}, when should we call you?\n{list}\nReply 1, 2 or 3, or send a time that suits you.",
        "taken": "Sorry {name}, that time isn't free. The nearest free times are:\n{list}\nReply 1, 2 or 3 to book.",
        "none": "Sorry {name}, there are no free times in the next few days. The {business} team will message you with a time.",
        "booked": "Done {name}! Your {what} at {business} is booked for {when}. We'll remind you before. Reply CHANGE for another time or CANCEL to cancel.",
        "booked_call": "Done {name}! We'll call you {when}. Reply CHANGE for another time.",
        "cancelled": "Your {what} on {when} is cancelled, {name}. Message us any time to book again.",
        "reminder": "Hi {name}, a reminder: your {what} at {business} is {when}. Reply CHANGE if you need another time.",
    },
    "hi-Latn": {
        "offer": "Namaste {name}! {business} mein {what} ke liye yeh time free hain:\n{list}\nBook karne ke liye 1, 2 ya 3 reply kijiye, ya koi aur din bataiye.",
        "offer_call": "Zaroor {name}, aapko kab call karein?\n{list}\n1, 2 ya 3 reply kijiye, ya apna time bataiye.",
        "taken": "Sorry {name}, woh time free nahi hai. Sabse paas ke free time:\n{list}\nBook karne ke liye 1, 2 ya 3 reply kijiye.",
        "none": "Sorry {name}, agle kuch din koi time free nahi hai. {business} team aapko time ke saath message karegi.",
        "booked": "Ho gaya {name}! {business} mein aapka {what} {when} ke liye book hai. Hum pehle yaad dila denge. Time badalne ke liye CHANGE, cancel ke liye CANCEL reply kijiye.",
        "booked_call": "Ho gaya {name}! Hum aapko {when} call karenge. Time badalne ke liye CHANGE reply kijiye.",
        "cancelled": "{name}, {when} ka aapka {what} cancel ho gaya hai. Dobara book karne ke liye kabhi bhi message kijiye.",
        "reminder": "Namaste {name}, yaad dila rahe hain: {business} mein aapka {what} {when} hai. Time badalna ho toh CHANGE reply kijiye.",
    },
}  # Hinglish written by Claude, not yet checked by a native speaker; other languages are translated when an AI writer is set up


def _what(user: User, s: BookingSettings, b: Optional[Booking] = None) -> str:
    if b is not None and b.kind == "callback":
        return "call back"
    return f"{label_for(user, s)} ({b.service})" if b is not None and b.service else label_for(user, s)


def numbered(slots: list) -> str:
    return "\n".join(f"{i}) {label(s)}" for i, s in enumerate(slots, 1))


def say(db: Session, user: User, lead: Lead, language: str, key: str, **values) -> str:
    """One of the messages above in the lead's language. Times, numbers and the business name are kept as they are."""
    from . import lead_reply
    values = {"name": lead_reply.first_name(lead), "business": user.company or user.name or "us", **values}
    table = TEXT.get(language)
    english = TEXT["en"][key].format(**values)
    if table:
        return table[key].format(**values)
    if language != "en":
        out = lead_reply.translate(db, user, english, language)
        if out:
            return out
    return english


# ---- reading what the lead wrote ------------------------------------------------------------------------------------
_W = r"(?<![a-z])"
CALLBACK = re.compile("|".join([
    r"call\s*(me\s*)?back", r"callback", r"\bcall\s+me\b", r"\bgive\s+(me\s+)?a\s+(call|ring)\b", r"\bring\s+me\b",
    r"\bphone\s+me\b", r"\bcall\s+(karo|kijiye|kariye|karein|kar\s*do|kar\s*dijiye|karna)\b", r"\bphone\s+(karo|kijiye|karein)\b",
    r"\bcall\s+(cheyandi|cheyyandi|cheyi|chey)\b", r"\bcall\s+(pannunga|pannu|panunga)\b", r"\bcan\s+(you|someone)\s+call\b",
    r"कॉल\s*(करो|करें|कीजिए|कर\s*दो)", r"फ़ोन\s*(करो|करें|कीजिए)", r"फोन\s*(करो|करें|कीजिए)",
]), re.I)
WANTS_BOOKING = re.compile("|".join([
    # Clear asks only: "booking amount?" or "I visited your site" are questions for the normal reply, not bookings.
    r"\bbook\s+(?:a\s+|an\s+|my\s+|the\s+|me\s+)?(?:site\s+)?(?:visit|appointment|slot|time|demo|table|session|class|"
    r"consultation|meeting|call|seat|trial)", r"\b(?:can|could|may)\s+i\s+book\b", r"\b(?:want|like|need)\s+to\s+book\b",
    r"\bbook\s+(?:it|now|karna|karo|kar\s*do|cheyandi|pannunga)\b", r"\bappointment\b", r"\bslots?\b", r"\bsite\s+visit\b",
    r"\b(?:want|like|plan|planning|can\s+i|could\s+i|wish)\s+(?:to\s+)?(?:come\s+(?:and\s+|for\s+a\s+)?)?visit\b",
    r"\bvisit\s+(?:the\s+|your\s+)?(?:site|flat|property|office|clinic|showroom|project|store|shop)\b", r"\bschedule\s+(?:a|an|my|the)\b",
    r"\bfix\s+(?:a\s+)?(?:time|visit|meeting|appointment)\b", r"\btime\s+(?:fix|milega|mil\s+sakta)", r"\bdemo\s+class\b",
    r"\bwhen\s+(?:can|could|should)\s+i\s+(?:come|visit|meet)\b", r"\bmilna\s+(?:hai|chahta|chahti|chahenge)\b",
    r"\bkab\s+aa\s+sakt", r"\bvisit\s+(?:karna|cheyali|pannanum)\b", r"अपॉइंटमेंट", r"बुक\s*कर", r"मिलना\s*है", r"विज़िट|विजिट",
]), re.I)
NOT_CALL = re.compile(r"\b(?:don'?t|do\s+not|dont|no|never|not)\s+(?:\w+\s+){0,2}(?:call|phone|ring)|\b(?:call|phone)\s+(?:mat|na)\b|"
                      r"\bmat\s+(?:call|phone)\b|\bcall\s+(?:vaddu|venam|venda)\b", re.I)
CANCEL = re.compile(r"^\s*(please\s+)?(cancel|cancel\s+(it|my\s+\w+|the\s+\w+|booking|appointment|visit)|cancel\s+karo|"
                    r"cancel\s+kar\s*do|cancel\s+cheyandi|cancel\s+pannunga|रद्द\s*करो|कैंसिल\s*करो)\s*(please|pls|plz)?[.!\s]*$", re.I)
CHANGE = re.compile(r"\b(change|reschedule|re-schedule|another\s+time|different\s+time|other\s+time|postpone|prepone|"
                    r"can'?t\s+(come|make\s+it)|cannot\s+come|time\s+badal|badalna|time\s+change)\b", re.I)
PICK = re.compile(r"^\s*(?:option\s*|no\.?\s*|number\s*|#)?([1-9])(?:st|nd|rd|th)?\s*(?:one|option|wala|vala|please|pls|plz|ok|okay|"
                  r"is\s+fine|works|chalega|theek\s+hai)?\s*[.!👍]*\s*$", re.I)
ORDINAL = {"first": 1, "second": 2, "third": 3, "pehla": 1, "pehli": 1, "pahla": 1, "doosra": 2, "dusra": 2, "doosri": 2,
           "dusri": 2, "teesra": 3, "tisra": 3, "teesri": 3, "modhati": 1, "rendava": 2, "moodava": 3}
_DAYWORDS = {
    0: ("today", "aaj", "ivala", "ivvala", "eeroju", "inniku", "innaiku", "innaikku", "tonight", "आज"),
    1: ("tomorrow", "tmrw", "tmr", "tomo", "kal", "repu", "naalaikku", "nalaiku", "naalaiku", "nalaikku", "कल"),
    2: ("day after tomorrow", "parso", "parson", "ellundi", "nalaanniki", "naalanniki", "परसों"),
}
_WEEKDAYS = {
    0: ("monday", "mon", "somvar", "somwar", "सोमवार"), 1: ("tuesday", "tue", "tues", "mangalvar", "mangalwar", "मंगलवार"),
    2: ("wednesday", "wed", "budhvar", "budhwar", "बुधवार"), 3: ("thursday", "thu", "thur", "thurs", "guruvar", "guruwar", "गुरुवार"),
    4: ("friday", "fri", "shukravar", "shukrawar", "शुक्रवार"), 5: ("saturday", "sat", "shanivar", "shaniwar", "शनिवार"),
    6: ("sunday", "sun", "ravivar", "raviwar", "itvaar", "रविवार"),
}
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_PM_ONLY = r"(evening|shaam|sham|saam|sayantram|saayantram|maalai|night|raat|afternoon|dopahar|dopehar|शाम|रात|दोपहर)"
_AM_ONLY = r"(morning|subah|subha|poddunna|podduna|kaalaila|kalaila|सुबह)"
_PM_WORDS = _PM_ONLY
_AM_WORDS = _AM_ONLY


def _has(text: str, words) -> bool:
    return any(re.search(rf"(?<![\w]){re.escape(w)}(?![\w])", text) for w in words)


def parse_when(text: str, ref: Optional[datetime] = None) -> tuple:
    """(day, minutes after midnight) the lead named, in business time. Either may be None. Best effort, never guesses a
    time of day the lead didn't give ("Saturday" gives the day only)."""
    t = " " + (text or "").lower().replace("’", "'") + " "
    today = to_local(ref or now()).date()
    day = None
    for d, words in sorted(_DAYWORDS.items(), reverse=True):  # "day after tomorrow" before "tomorrow"
        if _has(t, words):
            day = today + timedelta(days=d)
            break
    if day is None:
        for wd, words in _WEEKDAYS.items():
            if _has(t, words):
                ahead = (wd - today.weekday()) % 7
                day = today + timedelta(days=ahead or (7 if re.search(r"\bnext\b", t) else 0))
                break
    if day is None:
        m = re.search(r"\b([0-3]?\d)(?:st|nd|rd|th)?\s*(?:of\s+)?(" + "|".join(_MONTHS) + r")[a-z]*\b", t) or \
            re.search(r"\b([0-3]?\d)[/.-](1[0-2]|0?[1-9])\b(?![/.-]\d)", t)
        if m:
            dd = int(m.group(1))
            mm = _MONTHS.index(m.group(2)[:3]) + 1 if not m.group(2).isdigit() else int(m.group(2))
            for y in (today.year, today.year + 1):
                try:
                    cand = date(y, mm, dd)
                except ValueError:
                    break
                if cand >= today:
                    day = cand
                    break
    return day, _minutes(t)


_SUFFIX_AM = r"am|a\.m\."
_SUFFIX_PM = r"pm|p\.m\."
_NEUTRAL = r"baje|bje|बजे|o'?clock|gantalaki|gantala|gantaki|manikku|mani"


def _minutes(t: str) -> Optional[int]:
    """Minutes after midnight for "5pm", "5:30", "17:00", "5 baje", "shaam 5", "at 6". None if no time is given."""
    suffix = None
    m = re.search(rf"(?<![\d:.])([01]?\d|2[0-3])[:.]([0-5]\d)(?![\d])\s*({_SUFFIX_AM}|{_SUFFIX_PM})?", t)
    if m:
        h, mi, suffix = int(m.group(1)), int(m.group(2)), m.group(3)
    else:
        m = re.search(rf"(?<![\d:./])(1[0-2]|0?[1-9])\s*({_SUFFIX_AM}|{_SUFFIX_PM}|{_NEUTRAL})(?![a-z])", t)
        if m:
            h, mi, suffix = int(m.group(1)), 0, m.group(2)
        else:
            m = re.search(rf"(?:{_AM_WORDS}|{_PM_WORDS})\s*(?:ko\s+|at\s+|around\s+)?(1[0-2]|0?[1-9])(?![\d:./])", t) or \
                re.search(r"\b(?:at|around|by)\s+(1[0-2]|0?[1-9])(?![\d:./])", t)
            if not m:
                return None
            h, mi = int([g for g in m.groups() if g and g.isdigit()][-1]), 0
    pm = bool(suffix and re.fullmatch(_SUFFIX_PM, suffix))
    am = bool(suffix and re.fullmatch(_SUFFIX_AM, suffix))
    if not (am or pm):
        pm = bool(re.search(_PM_ONLY, t))
        am = not pm and bool(re.search(_AM_ONLY, t))
    if h < 12 and pm:
        h += 12
    elif h == 12 and am:
        h = 0
    elif not (am or pm) and 1 <= h <= 7:  # "5 baje", "call me at 6": inside business hours, so the evening
        h += 12
    return h * 60 + mi


def part_of_day(text: str) -> Optional[tuple]:
    t = (text or "").lower()
    if re.search(r"morning|subah|subha|poddunna|kaalaila|सुबह", t):
        return (0, 12 * 60)
    if re.search(r"afternoon|dopahar|dopehar|दोपहर", t):
        return (12 * 60, 16 * 60)
    if re.search(r"evening|shaam|sham\b|sayantram|saayantram|maalai|शाम|night|raat", t):
        return (16 * 60, 24 * 60)
    return None


def _last_offer(db: Session, lead: Lead) -> Optional[dict]:
    e = db.scalar(select(LeadEvent).where(LeadEvent.lead_id == lead.id, LeadEvent.kind == "slots_offered",
                                          LeadEvent.created_at > utcnow() - OFFER_KEEP).order_by(LeadEvent.id.desc()).limit(1))
    return (e.meta or {}) if e else None


def _offered(db: Session, lead: Lead, kind: str, slots: list, booking_id: Optional[int] = None) -> None:
    db.add(LeadEvent(user_id=lead.user_id, lead_id=lead.id, kind="slots_offered", title="Offered free times",
                     body="\n".join(label(s) for s in slots),
                     meta={"kind": kind, "slots": [s.strftime("%Y-%m-%dT%H:%M") for s in slots], "booking_id": booking_id}))


def _pick_number(text: str) -> Optional[int]:
    m = PICK.match(text or "")
    if m:
        return int(m.group(1))
    words = re.findall(r"[a-z]+", (text or "").lower())
    hits = [ORDINAL[w] for w in words if w in ORDINAL]
    return hits[0] if hits and len(words) <= 5 else None


def handle_message(db: Session, user: User, lead: Lead, text: str, language: str, closed: bool = False) -> Optional[tuple]:
    """If this WhatsApp message is about a time (booking, call back, change, cancel), work it out and return
    (reply text, outcome). None = not about booking; the normal reply goes out instead."""
    if not is_on(db, user.id) or not text:
        return None
    s = get_settings(db, user.id)
    current = upcoming_for(db, user.id, lead)
    offer = _last_offer(db, lead)
    wants_call = bool(CALLBACK.search(text)) and not NOT_CALL.search(text)
    kind_hint = (offer or {}).get("kind") or ("callback" if wants_call else "visit")
    phone = lead.phone

    if current and CANCEL.match(text):
        cancel(db, current, "The lead cancelled on WhatsApp", by="lead")
        return say(db, user, lead, language, "cancelled", when=label(current.starts_at), what=_what(user, s, current)), "cancelled"
    if closed and not current:
        return None

    wants_change = bool(current and CHANGE.search(text))
    moving = current if (wants_change or (offer and offer.get("booking_id") and current and offer["booking_id"] == current.id)) else None
    kind = moving.kind if moving else kind_hint

    # A number answers the last list of times we sent.
    n = _pick_number(text)
    if n and offer and offer.get("slots"):
        slots = [datetime.strptime(x, "%Y-%m-%dT%H:%M") for x in offer["slots"]]
        if 1 <= n <= len(slots):
            return _take(db, user, lead, language, s, kind, slots[n - 1], moving, phone)

    day, minutes = parse_when(text)
    asks = bool(wants_call or WANTS_BOOKING.search(text) or wants_change)
    if minutes is not None and (day is not None or asks or offer):
        d = day or to_local(now()).date()
        want = to_utc(datetime.combine(d, time()) + timedelta(minutes=minutes))
        if day is None and want < now():
            want += timedelta(days=1)
        return _take(db, user, lead, language, s, kind, want, moving, phone)
    if day is not None and (asks or offer):
        free = free_slots(db, user.id, kind, start=to_utc(datetime.combine(day, time())), days=1, phone=phone,
                          skip_id=moving.id if moving else None)
        part = part_of_day(text)
        if part:
            free = [f for f in free if part[0] <= to_local(f).hour * 60 + to_local(f).minute < part[1]] or free
        if not free:
            free = free_slots(db, user.id, kind, start=to_utc(datetime.combine(day, time())), phone=phone,
                              skip_id=moving.id if moving else None)
            return _offer(db, user, lead, language, kind, spread(free), "taken", moving)
        return _offer(db, user, lead, language, kind, spread(free), None, moving)
    if asks:
        free = free_slots(db, user.id, kind, phone=phone, skip_id=moving.id if moving else None)
        part = part_of_day(text)
        if part:
            free = [f for f in free if part[0] <= to_local(f).hour * 60 + to_local(f).minute < part[1]] or free
        return _offer(db, user, lead, language, kind, spread(free), None, moving)
    return None


def _offer(db: Session, user: User, lead: Lead, language: str, kind: str, slots: list, why: Optional[str],
           moving: Optional[Booking]) -> tuple:
    s = get_settings(db, user.id)
    if not slots:
        db.commit()
        return say(db, user, lead, language, "none", what=label_for(user, s)), "no free times"
    _offered(db, lead, kind, slots, moving.id if moving else None)
    db.commit()
    key = why or ("offer_call" if kind == "callback" else "offer")
    return say(db, user, lead, language, key, list=numbered(slots), what=label_for(user, s)), "offered"


def _take(db: Session, user: User, lead: Lead, language: str, s: BookingSettings, kind: str, at: datetime,
          moving: Optional[Booking], phone: str) -> tuple:
    try:
        if moving:
            b = move(db, user, moving, at, by="lead")
        else:
            b = book(db, user, at, kind, lead, source="whatsapp")
    except SlotTaken:
        db.rollback()
        free = free_slots(db, user.id, kind, phone=phone, skip_id=moving.id if moving else None)
        return _offer(db, user, lead, language, kind, nearest(free, at), "taken", moving)
    key = "booked_call" if b.kind == "callback" else "booked"
    from .agents import record
    record(db, user.id, "concierge", f"{lead.name or lead.phone} booked {'a call back' if b.kind == 'callback' else label_for(user, s)}"
           f" for {label(b.starts_at)}", {"lead_id": lead.id, "outcome": "booked", "booking_id": b.id})
    return say(db, user, lead, language, key, when=label(b.starts_at), what=_what(user, s, b)), "booked"


def offer_line(db: Session, user_id: int, kind: str = "visit") -> str:
    """For the AI writer: the real free times, so a reply that mentions timing names only those."""
    free = spread(free_slots(db, user_id, kind))
    return "; ".join(label(f) for f in free)
