"""Spending guard for the work AIMVA pays for: pictures (and picture edits), videos and call-assistant minutes.

Two limits, checked before the work starts and counted only after it succeeds (a failed picture costs nothing):

1. Fair-use caps, ALWAYS on, plan or no plan, early access or not. They stop one account (or one stolen login, or a
   script) from running up the AI bill overnight. Per paying account (all of an owner's projects together), over the
   last 24 hours and over the plan period. Generous for a real business; tune with USAGE_CAP_* in backend/.env.
2. Plan limits (billing.PLANS), only once BILLING_ENFORCE=true.

Work done on the customer's own connection (their own image or video provider key) is free to AIMVA and not counted.
"""
import math
import os
from datetime import timedelta
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import billing
from .models import Call, UsageEvent, User, utcnow

# meter -> (per rolling 24 hours, per plan period). Env: USAGE_CAP_IMAGES_DAY, USAGE_CAP_IMAGES_MONTH, ...
DEFAULT_CAPS = {"images": (80, 1500), "videos": (6, 60), "voice_minutes": (120, 1500)}
WORDS = {"images": ("pictures", "picture"), "videos": ("videos", "video"), "voice_minutes": ("call minutes", "call minute")}
CALL_MINUTES_MAX = 30  # one call never counts for more than this (a call left open in a browser tab)


def caps(meter: str) -> tuple:
    day, month = DEFAULT_CAPS[meter]
    env = lambda k, d: int(os.getenv(f"USAGE_CAP_{meter.upper()}_{k}", str(d)) or d)  # noqa: E731
    return env("DAY", day), env("MONTH", month)


def _used_since(db: Session, ids: list, meter: str, since) -> int:
    return db.scalar(select(func.coalesce(func.sum(UsageEvent.quantity), 0)).where(
        UsageEvent.user_id.in_(ids), UsageEvent.meter == meter, UsageEvent.created_at >= since)) or 0


def check(db: Session, user: User, meter: str, quantity: int = 1) -> None:
    """Refuse (429 for the fair-use cap, 402 for the plan) when `quantity` more would go over. Records nothing."""
    p = billing.payer(db, user)
    ids = billing.covered_ids(db, p)
    s = billing.subscription(db, p.id)
    day_cap, month_cap = caps(meter)
    plural, _ = WORDS[meter]
    now = utcnow()
    if _used_since(db, ids, meter, now - timedelta(hours=24)) + quantity > day_cap:
        raise HTTPException(429, f"You've made a lot of {plural} today. To keep the service fair for everyone, "
                                 "please try again tomorrow, or write to us if you need more.")
    if _used_since(db, ids, meter, s.period_start) + quantity > month_cap + billing.extra(db, p.id, meter, now):
        raise HTTPException(429, f"You've reached this month's fair-use limit for {plural}. "
                                 "Write to us and we'll raise it for you.")
    if billing.enforce():
        a = billing.allowance(db, user.id, meter, now)
        if a["remaining"] is not None and a["remaining"] < quantity:
            raise HTTPException(402, f"You've used all {a['limit']} {plural} in your plan this month. "
                                     "Upgrade, or see what's left, in Settings → Profile.")


def record(db: Session, user: User, meter: str, quantity: int = 1, ref: str = "") -> None:
    """Count finished work. The caller commits (or this row goes with the next commit)."""
    if quantity > 0:
        db.add(UsageEvent(user_id=user.id if isinstance(user, User) else int(user), meter=meter, quantity=quantity,
                          ref=(ref or "")[:120]))


def aimva_pays(ref: str, served_by: str = "") -> bool:
    """AIMVA's own engines (builtin:*) and the backups that stand in for them cost AIMVA money; a customer's own
    connection (their key) does not."""
    return (ref or "").startswith("builtin:") or bool(served_by)


# ---- calls ---------------------------------------------------------------------------------------------------
def check_call(db: Session, user_or_id, minutes: int = 1) -> None:
    user = user_or_id if isinstance(user_or_id, User) else db.get(User, user_or_id)
    if user:
        check(db, user, "voice_minutes", minutes)


def record_call(db: Session, call: Call, seconds: Optional[int] = None) -> int:
    """Count a finished call's minutes once (rounded up, at most CALL_MINUTES_MAX). Returns the minutes counted."""
    head = call.transcript[0] if call.transcript else None
    if head is None or "metered" in head:
        return 0
    if seconds is None:
        seconds = int((utcnow() - call.created_at).total_seconds())
    talked = [t for t in call.transcript if t.get("role") == "user"]
    if seconds <= 0 or (not talked and seconds < 15):
        minutes = 0  # never connected, or rang out
    else:
        minutes = min(max(math.ceil(seconds / 60), 1), CALL_MINUTES_MAX)
    call.transcript = [{**head, "metered": minutes}, *call.transcript[1:]]
    if minutes:
        db.add(UsageEvent(user_id=call.user_id, meter="voice_minutes", quantity=minutes, ref=f"call:{call.id}"))
    db.commit()
    return minutes
