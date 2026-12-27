"""Spending guard for the work AIMVA pays for: pictures (and picture edits), videos and call-assistant minutes.

Two limits, checked before the work starts and counted only after it succeeds (a failed picture costs nothing):

1. Fair-use caps, ALWAYS on, plan or no plan, early access or not. They stop one account (or one stolen login, or a
   script) from running up the AI bill overnight. Per paying account (all of an owner's projects together), over the
   last 24 hours and over the plan period. Generous for a real business; tune with USAGE_CAP_* in backend/.env.
   A paid plan that promises more than a cap raises it (paid_caps), so nobody is stopped before their plan is used.
2. Plan limits (billing.PLANS), only once BILLING_ENFORCE=true.

Work done on the customer's own connection (their own image or video provider key) is free to AIMVA and not counted.
"""
import math
import os
from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import billing
from .db import get_db
from .models import Call, UsageEvent, User, utcnow
from .security import current_user

# meter -> (per rolling 24 hours, per plan period). Env: USAGE_CAP_IMAGES_DAY, USAGE_CAP_IMAGES_MONTH, ...
DEFAULT_CAPS = {"images": (80, 1500), "videos": (6, 60), "voice_minutes": (120, 1500)}
WORDS = {"images": ("pictures", "picture"), "videos": ("videos", "video"), "voice_minutes": ("call minutes", "call minute")}
CALL_MINUTES_MAX = 30  # one call never counts for more than this (a call left open in a browser tab)


def caps(meter: str) -> tuple:
    day, month = DEFAULT_CAPS[meter]
    env = lambda k, d: int(os.getenv(f"USAGE_CAP_{meter.upper()}_{k}", str(d)) or d)  # noqa: E731
    return env("DAY", day), env("MONTH", month)


def paid_caps(s, meter: str) -> tuple:
    """caps(), raised for a paid plan: the month fits the whole plan, and a day fits a tenth of it."""
    day, month = caps(meter)
    promised = (billing.PLANS[s.plan]["limits"].get(meter) or 0) if s.status == "active" else 0
    return max(day, math.ceil(promised / 10)), max(month, promised)


def _used_since(db: Session, ids: list, meter: str, since) -> int:
    return db.scalar(select(func.coalesce(func.sum(UsageEvent.quantity), 0)).where(
        UsageEvent.user_id.in_(ids), UsageEvent.meter == meter, UsageEvent.created_at >= since)) or 0


def _day_frees_at(db: Session, ids: list, meter: str, now, need: int):
    """Rolling 24 hours: when `need` units will have dropped out of the window (the oldest work ages out first)."""
    q = 0
    for at, n in db.execute(select(UsageEvent.created_at, UsageEvent.quantity).where(
            UsageEvent.user_id.in_(ids), UsageEvent.meter == meter, UsageEvent.created_at >= now - timedelta(hours=24))
            .order_by(UsageEvent.created_at)):
        q += n or 0
        if q >= need:
            return at + timedelta(hours=24)
    return None


def _iso(dt) -> Optional[str]:
    return dt.isoformat() + "Z" if dt else None


def windows(db: Session, user: User, meter: str, now=None) -> list:
    """Every limit on one meter right now, in the order they're checked: today (rolling 24h, fair use), this month
    (fair use) and, once BILLING_ENFORCE is on, the plan. Each: window, used, limit, left, resets_at."""
    now = now or utcnow()
    p = billing.payer(db, user)
    ids = billing.covered_ids(db, p)
    s = billing.subscription(db, p.id, now)
    since = billing.usage_since(s, now)
    month_end = min(since + billing.PERIOD, s.period_end) if s.period_end > since else since + billing.PERIOD
    day_cap, month_cap = paid_caps(s, meter)
    out = []
    used = _used_since(db, ids, meter, now - timedelta(hours=24))
    out.append({"window": "day", "used": used, "limit": day_cap,
                "resets_at": _iso(_day_frees_at(db, ids, meter, now, max(used - day_cap + 1, 1)))})
    out.append({"window": "month", "used": _used_since(db, ids, meter, since),
                "limit": month_cap + billing.extra(db, p.id, meter, now), "resets_at": _iso(month_end)})
    if billing.enforce():
        a = billing.allowance(db, user.id, meter, now)
        if a["limit"] is not None:
            trial = s.status == "trialing"
            out.append({"window": "trial" if trial else "plan", "used": a["used"], "limit": a["limit"],
                        "resets_at": None if trial else _iso(month_end)})
    for w in out:
        w["left"] = max(w["limit"] - w["used"], 0)
        # Owners see percentages, never counts (owner 2026-12-20). Rounded down so 99.6% doesn't read as full.
        w["pct"] = 100 if w["left"] <= 0 else min(int(w["used"] * 100 // w["limit"]), 99) if w["limit"] else 100
    return out


def level(w: dict) -> str:
    """ok, low (about a fifth left, at least one) or out."""
    if w["left"] <= 0:
        return "out"
    return "low" if w["left"] <= max(math.ceil(w["limit"] * 0.2), 1) else "ok"


def meter_status(db: Session, user: User, meter: str, now=None) -> dict:
    """One meter as owners see it: the limit that is closest to stopping them, plus the others for context."""
    ws = windows(db, user, meter, now)
    # Tightest first: fewest left, then most used. The plan wins a tie (its way out is a plan, not waiting).
    order = {"plan": 0, "trial": 0, "month": 1, "day": 2}
    top = min(ws, key=lambda w: (w["left"], -(w["used"] / w["limit"] if w["limit"] else 1), order[w["window"]]))
    plural, one = WORDS[meter]
    return {"meter": meter, "label": plural, "one": one, **top, "level": level(top),
            "others": [{k: w[k] for k in ("window", "used", "limit", "left", "pct")} for w in ws if w is not top]}


class LimitReached(HTTPException):
    """A metered limit stopped the work. The body also carries `limit` (meter_status) so the app can say when more
    opens up, in the owner's own time zone, and what to do next."""
    def __init__(self, code: int, detail: str, limit: dict):
        headers = None
        if limit.get("resets_at"):
            from datetime import datetime
            at = datetime.fromisoformat(limit["resets_at"].rstrip("Z"))
            headers = {"Retry-After": str(max(int((at - utcnow()).total_seconds()), 1))}
        super().__init__(code, detail, headers=headers)
        self.limit = limit


def check(db: Session, user: User, meter: str, quantity: int = 1) -> None:
    """Refuse (429 for the fair-use cap, 402 for the plan) when `quantity` more would go over. Records nothing."""
    plural, _ = WORDS[meter]
    for w in windows(db, user, meter):
        if w["used"] + quantity <= w["limit"]:
            continue
        status = {**meter_status(db, user, meter), **w, "level": "out" if w["left"] <= 0 else level(w)}
        status["others"] = []
        if w["window"] == "day":
            raise LimitReached(429, f"You've made a lot of {plural} today. To keep the service fair for everyone, "
                                    "please try again tomorrow, or write to us if you need more.", status)
        if w["window"] == "month":
            raise LimitReached(429, f"You've reached this month's fair-use limit for {plural}. "
                                    "Write to us and we'll raise it for you.", status)
        raise LimitReached(402, f"You've used all your {plural} "
                                f"{'in your free trial' if w['window'] == 'trial' else 'in your plan this month'}. "
                                "Choose a plan, or see what's left, in Settings → Plan and usage.", status)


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


# ---- what owners see -------------------------------------------------------------------------------------------
router = APIRouter(tags=["usage"])


@router.get("/api/usage")
def my_usage(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Pictures, videos and call minutes: how much is used, the limit nearest to stopping, and when it opens up again.
    Account-wide: every project the owner has counts together."""
    p = billing.payer(db, user)
    s = billing.subscription(db, p.id)
    return {"plan_name": billing.PLANS[s.plan]["name"], "status": s.status, "enforced": billing.enforce(),
            "trial_days_left": max((s.period_end - utcnow()).days, 0) if s.status == "trialing" else None,
            "pays_here": p.id == user.id, "payments_enabled": billing.razorpay_ready(),
            "meters": [meter_status(db, user, m) for m in DEFAULT_CAPS]}
