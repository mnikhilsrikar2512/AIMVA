"""Plans, usage limits, trial and payments.

Built but not switched on (owner's call, 2026-11-06):
- BILLING_ENFORCE: on by default in production (plan limits block, 402), off elsewhere (counted and shown only).
- Razorpay: checkout and webhooks are implemented but stay off until RAZORPAY_KEY_ID, RAZORPAY_KEY_SECRET,
  RAZORPAY_WEBHOOK_SECRET and a plan id per paid plan (RAZORPAY_PLAN_STARTER...) are set.
- Pictures (and AI picture edits), videos and call minutes are metered by app/usage.py: checked before the paid
  work, counted after it succeeds. usage.py also holds always-on fair-use caps, so cost is capped even while
  BILLING_ENFORCE is off (early access).

Plan names, prices and limits below are a starting point: change them here (one place) before launch.

One plan per account (owner decision 2026-11-15): a person's plan covers every project they own. A project (a
workspace) is billed to its owner's account, and usage from all of that owner's projects counts against one
allowance. Usage rows still name the project they came from, so a per-project breakdown stays possible.
"""
import hashlib
import hmac
import json
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, object_session

from . import staff
from .db import get_db
from .models import CreditGrant, Subscription, UsageEvent, User, utcnow
from .routers.feedback import require_admin
from .security import current_user

log = logging.getLogger("aimva.billing")
router = APIRouter(tags=["billing"])

TRIAL_DAYS = 14
PERIOD = timedelta(days=30)
# Yearly billing (owner, 2026-12-07): pay YEARLY_MONTHS months for twelve. Allowances still reset every 30 days.
YEARLY_MONTHS = 10
GRACE = timedelta(days=3)  # a failed renewal keeps working this long before limits fall back to the free allowance
METERS = {
    "projects": "Businesses (projects)",
    "seats": "People on the team",
    "sites": "Published websites",
    "images": "AI images and image edits",
    "videos": "AI videos",
    "voice_minutes": "AI voice call minutes",
}
# Standing counts (how many exist right now), not monthly usage: never recorded as UsageEvents.
STANDING = {"projects", "seats", "sites"}
# price_inr is per month, plus GST. None = unlimited. Sample prices (owner 2026-11-23: keep them, plans and limits proper).
# Not metered on any plan, on purpose: answering leads (WhatsApp replies, lead list, follow-ups) is the product's edge,
# and each reply costs well under a rupee. Limits sit on the expensive work: pictures, video and voice minutes.
# Listening to a customer's voice note is free too (about Rs 0.50 a minute; owner, 2026-12-27). Writing is unlimited on
# every plan (same day): ai_actions stays in `limits` as None only so the pricing page can say so; it is not a meter.
PLANS = {
    "trial":   {"name": "Free trial", "price_inr": 0, "public": False,
                "limits": {"projects": 1, "seats": 1, "sites": 1, "images": 30, "videos": 2, "voice_minutes": 15, "ai_actions": None}},
    "starter": {"name": "Starter", "price_inr": 1999, "public": True,
                "limits": {"projects": 1, "seats": 1, "sites": 3, "images": 150, "videos": 5, "voice_minutes": 60, "ai_actions": None}},
    "growth":  {"name": "Growth", "price_inr": 4999, "public": True,
                "limits": {"projects": 3, "seats": 1, "sites": 10, "images": 600, "videos": 25, "voice_minutes": 300, "ai_actions": None}},
    # Key stays "agency" (RAZORPAY_PLAN_AGENCY, existing subscriptions); there is no agency product since 2026-11-15.
    "agency":  {"name": "Pro", "price_inr": 12999, "public": True,
                "limits": {"projects": 10, "seats": 1, "sites": 50, "images": 2000, "videos": 100, "voice_minutes": 1000, "ai_actions": None}},
    # Owner only, no monthly fee: pictures, videos and call minutes are bought as packs (ADDONS) and spent per use.
    "payg":    {"name": "Pay as you go", "price_inr": 0, "public": True,
                "limits": {"projects": 1, "seats": 1, "sites": 1, "images": 0, "videos": 0, "voice_minutes": 0, "ai_actions": None}},
    # Teams: admin, editor and client roles plus client approvals. Priced per deal (price_inr None = contact us);
    # an admin puts the customer on it (set_plan), there is no self-serve checkout.
    "enterprise": {"name": "Enterprise", "price_inr": None, "public": True,
                   "limits": {"projects": None, "seats": None, "sites": None, "images": 5000, "videos": 250, "voice_minutes": 3000, "ai_actions": None}},
    "expired": {"name": "No active plan", "price_inr": 0, "public": False,
                "limits": {"projects": 1, "seats": 1, "sites": 1, "images": 0, "videos": 0, "voice_minutes": 0, "ai_actions": None}},
}

# Add-ons sit on top of a paid plan (sample prices, plus GST). Each one becomes a CreditGrant on its meter, so it is
# spent after the plan's own allowance. "pack" = one-time, usable for `days`; "monthly" = renews with the plan.
# A pack fills one gap; needing several kinds every month is cheaper on the next plan up.
ADDONS = {
    "pictures_100": {"name": "100 more pictures", "meter": "images", "quantity": 100, "price_inr": 599, "kind": "pack", "days": 60},
    "videos_10":    {"name": "10 more videos", "meter": "videos", "quantity": 10, "price_inr": 999, "kind": "pack", "days": 60},
    "minutes_100":  {"name": "100 more call minutes", "meter": "voice_minutes", "quantity": 100, "price_inr": 899, "kind": "pack", "days": 60},
    "business_1":   {"name": "One more business", "meter": "projects", "quantity": 1, "price_inr": 999, "kind": "monthly", "days": 30},
    "seat_1":       {"name": "One helper (editor)", "meter": "seats", "quantity": 1, "price_inr": 299, "kind": "monthly", "days": 30},
    "pages_5":      {"name": "5 more live pages", "meter": "sites", "quantity": 5, "price_inr": 499, "kind": "monthly", "days": 30},
}


# Plans for teams (owner decision 2026-12-07). Every other plan is for the owner working alone, plus at most one
# helper (an editor, through the seat_1 add-on); Pay as you go is owner only.
TEAM_PLANS = {"enterprise"}
SOLO_SEAT_CAP = {"payg": 1}  # most seats (owner included) a non-team plan can reach with add-ons; default 2


def enforce() -> bool:
    """Plan limits block work. Default on in production, off elsewhere; BILLING_ENFORCE overrides either way."""
    from .config import settings
    default = "true" if settings.environment == "production" else "false"
    return os.getenv("BILLING_ENFORCE", default).strip().lower() == "true"


# ---- Who pays ----------------------------------------------------------------------------------------------
def payer(db: Session, account: User) -> User:
    """The account whose plan covers this one: a person pays for themselves; a project is paid for by its owner
    (the first owner, when several people own it). A project with no owner left pays for itself."""
    if account.kind != "workspace":
        return account
    from .models import Membership
    owner_id = db.scalar(select(Membership.member_id).where(Membership.workspace_id == account.id, Membership.role == "owner")
                         .order_by(Membership.id).limit(1))
    owner = db.get(User, owner_id) if owner_id else None
    return owner if owner and owner.kind == "person" else account


def covered_ids(db: Session, p: User) -> list:
    """Every account one plan covers: the payer and each project it owns (first owner)."""
    if p.kind == "workspace":
        return [p.id]
    from .models import Membership
    ids = [p.id]
    for wid in db.scalars(select(Membership.workspace_id).join(User, User.id == Membership.workspace_id)
                          .where(Membership.member_id == p.id, Membership.role == "owner", User.kind == "workspace")):
        if payer(db, db.get(User, wid)).id == p.id:
            ids.append(wid)
    return ids


# ---- Subscription state ------------------------------------------------------------------------------------
def subscription(db: Session, user_id: int, now: Optional[datetime] = None) -> Subscription:
    """The user's subscription, created as a trial on first use, rolled to the next period when one ends."""
    now = now or utcnow()
    s = db.scalar(select(Subscription).where(Subscription.user_id == user_id))
    if not s:
        s = Subscription(user_id=user_id, plan="trial", status="trialing", period_start=now,
                         period_end=now + timedelta(days=TRIAL_DAYS))
        db.add(s)
        try:
            db.commit()
        except IntegrityError:  # created by a parallel request
            db.rollback()
            s = db.scalar(select(Subscription).where(Subscription.user_id == user_id))
    changed = False
    if s.status == "trialing" and now >= s.period_end:
        s.plan, s.status, s.period_start, s.period_end = "expired", "expired", s.period_end, s.period_end + PERIOD
        changed = True
    if s.status == "active" and s.processor == "manual":
        while now >= s.period_end:  # invoiced customers: the period rolls on until an admin changes the plan
            s.period_start, s.period_end = s.period_end, s.period_end + PERIOD
            changed = True
    if s.status == "active" and s.processor == "razorpay" and now >= s.period_end + GRACE:
        s.status = "past_due"  # the renewal webhook didn't come
        changed = True
    if s.status == "expired":
        while now >= s.period_end:
            s.period_start, s.period_end = s.period_end, s.period_end + PERIOD
            changed = True
    if changed:
        db.commit()
    return s


def effective_plan(s: Subscription) -> str:
    """The plan whose limits apply now: the paid or trial plan while it's in good standing, else the free allowance."""
    return s.plan if s.status in ("trialing", "active") else "expired"


def used(db: Session, ids: list, meter: str, since: datetime) -> int:
    """Usage across every account in `ids` (one plan's projects)."""
    if meter == "projects":  # standing counts from here down, not monthly ones
        return len(ids)
    if meter == "seats":  # everyone who can work in any of these projects, the payer included
        from .models import Membership
        members = set(db.scalars(select(Membership.member_id).where(Membership.workspace_id.in_(ids))))
        return len(members | {ids[0]})
    if meter == "sites":
        from .models import Site
        return db.scalar(select(func.count()).select_from(Site).where(Site.user_id.in_(ids), Site.published.is_(True))) or 0
    return db.scalar(select(func.coalesce(func.sum(UsageEvent.quantity), 0)).where(
        UsageEvent.user_id.in_(ids), UsageEvent.meter == meter, UsageEvent.created_at >= since)) or 0


def extra(db: Session, user_id: int, meter: str, now: datetime) -> int:
    return db.scalar(select(func.coalesce(func.sum(CreditGrant.quantity), 0)).where(
        CreditGrant.user_id == user_id, CreditGrant.meter == meter, CreditGrant.expires_at > now)) or 0


def usage_since(s: Subscription, now: datetime) -> datetime:
    """Start of the current 30-day allowance month. A yearly period is cut into months, so limits stay monthly."""
    if s.period_end - s.period_start <= PERIOD + timedelta(days=10) or now < s.period_start:
        return s.period_start
    return s.period_start + PERIOD * ((now - s.period_start) // PERIOD)


def yearly_price(plan: str) -> Optional[int]:
    p = PLANS[plan]["price_inr"]
    return p * YEARLY_MONTHS if p else None


def allowance(db: Session, user_id: int, meter: str, now: Optional[datetime] = None) -> dict:
    """What's left of one meter on the plan that covers this account (all of its owner's projects together)."""
    now = now or utcnow()
    account = db.get(User, user_id)
    p = payer(db, account) if account else None
    pid = p.id if p else user_id
    s = subscription(db, pid, now)
    limit = PLANS[effective_plan(s)]["limits"].get(meter)
    u = used(db, covered_ids(db, p) if p else [user_id], meter, usage_since(s, now))
    if limit is None:
        return {"meter": meter, "label": METERS[meter], "limit": None, "used": u, "remaining": None}
    total = limit + extra(db, pid, meter, now)
    if meter == "seats" and effective_plan(s) not in TEAM_PLANS:
        total = min(total, SOLO_SEAT_CAP.get(effective_plan(s), 2))
    return {"meter": meter, "label": METERS[meter], "limit": total, "used": u, "remaining": max(total - u, 0)}


def charge(db: Session, user: User, meter: str, quantity: int = 1, ref: str = "") -> None:
    """Record metered work. With BILLING_ENFORCE=true, refuse (402) when the plan has no room left."""
    if meter not in METERS:
        raise ValueError(f"unknown meter {meter}")
    a = allowance(db, user.id, meter)
    if enforce() and a["remaining"] is not None and a["remaining"] < quantity:
        raise HTTPException(402, f"You've used all your {a['label'].lower()} in your plan this month. "
                                 "Choose a bigger plan, or see what's left, in Settings → Plan and usage.")
    if meter not in STANDING:
        db.add(UsageEvent(user_id=user.id, meter=meter, quantity=quantity, ref=ref[:120]))
        db.commit()


def check_business(db: Session, person: User) -> None:
    """Before a new business (project): it needs room on its owner's plan (when enforced). Existing ones always stay."""
    a = allowance(db, person.id, "projects")
    if enforce() and a["remaining"] is not None and a["remaining"] < 1:
        n = a["limit"]
        raise HTTPException(402, f"Your plan covers {n} business{'' if n == 1 else 'es'}, and you have {a['used']}. "
                                 "To add another, choose a bigger plan in Settings → Plan and usage, or ask us to add one more business.")


# ---- Teams: Enterprise only ---------------------------------------------------------------------------------
def team_plan(db: Session, account_id: int) -> bool:
    """Is the plan that covers this account a team plan (Enterprise)?"""
    account = db.get(User, account_id)
    p = payer(db, account) if account else None
    return effective_plan(subscription(db, p.id if p else account_id)) in TEAM_PLANS


def agency_on(ws: User) -> bool:
    """Client role and client approvals: on for Enterprise accounts, or everywhere with AGENCY_FEATURES=true."""
    from .config import settings
    if settings.agency_features:
        return True
    db = object_session(ws)
    return bool(db) and team_plan(db, ws.id)


def member_role(db: Session, workspace_id: int, member_id: int, role: Optional[str]) -> Optional[str]:
    """The role a member can use now. Enterprise keeps every role. On other plans (only while limits are enforced)
    the earliest members that fit the plan's seats keep access as editors and clients have none; the rest keep
    their membership and history, and get access back when the plan allows them again. Nothing is deleted."""
    if not role or role == "owner" or not enforce() or team_plan(db, workspace_id):
        return role
    if role == "client":
        return None
    from .models import Membership
    account = db.get(User, workspace_id)
    p = payer(db, account) if account else None
    ids = covered_ids(db, p) if p else [workspace_id]
    keep = max((allowance(db, workspace_id, "seats")["limit"] or 1) - 1, 0)
    order = db.scalars(select(Membership.member_id).where(Membership.workspace_id.in_(ids), Membership.member_id != ids[0],
                                                          Membership.role != "owner").order_by(Membership.id))
    allowed = list(dict.fromkeys(order))[:keep]
    return "editor" if member_id in allowed else None


def check_invite(db: Session, workspace_id: int, role: str, email: str = "") -> None:
    """Before adding someone: admins and clients need Enterprise; any plan needs a free seat (when enforced)."""
    if role == "client" and not agency_on(db.get(User, workspace_id)):
        raise HTTPException(400, "Invite people as an admin or an editor.")
    if not enforce() or team_plan(db, workspace_id):
        return
    if role != "editor":
        raise HTTPException(402, "Admins and client logins come with the Enterprise plan. "
                                 "On your plan you can add one helper as an editor.")
    if allowance(db, workspace_id, "seats")["remaining"] < 1:
        raise HTTPException(402, "Your plan has no free seat. Add a helper seat, or move to Enterprise for a team.")


def billing_out(db: Session, user: User) -> dict:
    p = payer(db, user)
    s = subscription(db, p.id)
    plan = effective_plan(s)
    projects = covered_ids(db, p)
    return {"account_id": p.id, "projects_covered": len(projects), "pays_here": p.id == user.id,
            "plan": s.plan, "plan_name": PLANS[s.plan]["name"], "status": s.status, "effective_plan": plan,
            "period_start": s.period_start.isoformat() + "Z", "period_end": s.period_end.isoformat() + "Z",
            "trial_days_left": max((s.period_end - utcnow()).days, 0) if s.status == "trialing" else None,
            "processor": s.processor, "enforced": enforce(), "payments_enabled": razorpay_ready(),
            "usage": [allowance(db, user.id, m) for m in METERS]}


# ---- Razorpay -------------------------------------------------------------------------------------------------
RAZORPAY = "https://api.razorpay.com/v1"


def _rz(name: str) -> str:
    return os.getenv(name, "").strip()


def razorpay_ready() -> bool:
    from .config import settings
    return settings.feature_payments and bool(_rz("RAZORPAY_KEY_ID") and _rz("RAZORPAY_KEY_SECRET") and _rz("RAZORPAY_WEBHOOK_SECRET"))


def _razorpay_plan(plan: str, yearly: bool = False) -> str:
    return _rz(f"RAZORPAY_PLAN_{plan.upper()}" + ("_YEARLY" if yearly else ""))


def apply_razorpay_event(db: Session, event: dict) -> Optional[Subscription]:
    """Move a subscription along from a verified Razorpay webhook. Unknown or unrelated events are ignored."""
    kind = event.get("event", "")
    ent = ((event.get("payload") or {}).get("subscription") or {}).get("entity") or {}
    sub_id = ent.get("id", "")
    if not sub_id or not kind.startswith("subscription."):
        return None
    s = db.scalar(select(Subscription).where(Subscription.processor_subscription_id == sub_id))
    if not s:
        log.warning("Razorpay event %s for unknown subscription %s", kind, sub_id)
        return None
    plan = (ent.get("notes") or {}).get("aimva_plan") or s.plan
    if kind in ("subscription.activated", "subscription.charged", "subscription.resumed"):
        s.plan, s.status, s.processor = plan if plan in PLANS else s.plan, "active", "razorpay"
        if ent.get("current_start") and ent.get("current_end"):
            s.period_start = datetime.fromtimestamp(int(ent["current_start"]), timezone.utc).replace(tzinfo=None)
            s.period_end = datetime.fromtimestamp(int(ent["current_end"]), timezone.utc).replace(tzinfo=None)
    elif kind in ("subscription.halted", "subscription.pending"):
        s.status = "past_due"
    elif kind in ("subscription.cancelled", "subscription.completed"):
        s.status = "cancelled"
    db.commit()
    return s


class CheckoutIn(BaseModel):
    plan: str
    yearly: bool = False  # Razorpay plan RAZORPAY_PLAN_<PLAN>_YEARLY, billed once a year


@router.get("/api/billing/plans")
def plans():
    return [{"id": k, "name": p["name"], "price_inr": p["price_inr"], "price_yearly_inr": yearly_price(k), "limits": p["limits"]}
            for k, p in PLANS.items() if p["public"]]


@router.get("/api/billing/addons")
def addons():
    return [{"id": k, **{f: a[f] for f in ("name", "meter", "quantity", "price_inr", "kind", "days")}} for k, a in ADDONS.items()]


@router.get("/api/billing")
def my_billing(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return billing_out(db, user)


@router.post("/api/billing/checkout")
def checkout(body: CheckoutIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Start a Razorpay subscription for the account that pays for this project; the frontend opens the returned
    short_url (or Razorpay Checkout with its id). Only that account's own person can change its plan."""
    user = payer(db, user)
    if user.id != request.state.person.id:
        raise HTTPException(403, "Only the project's owner can change the plan.")
    if body.plan not in PLANS or not PLANS[body.plan]["public"]:
        raise HTTPException(400, "Pick one of the plans.")
    if body.plan == "enterprise":
        raise HTTPException(409, "Enterprise is set up with our team. Contact us and we'll switch you over.")
    if body.plan == "payg":  # no fee, so no payment: switch straight away
        s = subscription(db, user.id)
        if s.status == "active" and s.processor == "razorpay":
            raise HTTPException(409, "Cancel your current plan first, then switch to Pay as you go.")
        now = utcnow()
        s.plan, s.status, s.processor, s.period_start, s.period_end = "payg", "active", "manual", now, now + PERIOD
        db.commit()
        return {"plan": "payg", "status": "active"}
    from .config import settings
    if not settings.feature_payments:  # untested live: hidden (PILOT_HIDE_UNTESTED)
        raise HTTPException(409, "Online payments are coming soon. Contact us to upgrade.")
    if not razorpay_ready() or not _razorpay_plan(body.plan, body.yearly):
        raise HTTPException(503, "Online payments aren't switched on yet. Contact us to upgrade.")
    r = httpx.post(f"{RAZORPAY}/subscriptions", auth=(_rz("RAZORPAY_KEY_ID"), _rz("RAZORPAY_KEY_SECRET")), timeout=30,
                   json={"plan_id": _razorpay_plan(body.plan, body.yearly), "total_count": 10 if body.yearly else 120,
                         "customer_notify": 1,
                         "notes": {"aimva_user_id": str(user.id), "aimva_plan": body.plan,
                                   "aimva_interval": "yearly" if body.yearly else "monthly"}})
    if r.status_code >= 400:
        raise HTTPException(502, "The payment provider didn't accept the request. Please try again.")
    data = r.json()
    s = subscription(db, user.id)
    s.processor_subscription_id = data["id"]
    db.commit()
    return {"subscription_id": data["id"], "short_url": data.get("short_url"), "key_id": _rz("RAZORPAY_KEY_ID")}


@router.post("/api/public/billing/razorpay/webhook")
async def razorpay_webhook(request: Request, db: Session = Depends(get_db)):
    raw = await request.body()
    secret = _rz("RAZORPAY_WEBHOOK_SECRET")
    if not secret:
        raise HTTPException(403, "Payments aren't switched on.")
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, request.headers.get("x-razorpay-signature", "")):
        raise HTTPException(403, "Invalid webhook signature.")
    try:
        event = json.loads(raw)
    except ValueError:
        raise HTTPException(400, "Invalid JSON.")
    apply_razorpay_event(db, event if isinstance(event, dict) else {})
    return {"ok": True}


# ---- Admin: invoiced customers and goodwill credits --------------------------------------------------------
class AdminPlanIn(BaseModel):
    plan: str
    note: str = Field("", max_length=300)


class GrantIn(BaseModel):
    meter: str
    quantity: int = Field(gt=0, le=100_000)
    days: int = Field(30, gt=0, le=365)
    note: str = Field("", max_length=300)


def set_plan(db: Session, admin: User, user_id: int, plan: str, note: str = "") -> dict:
    """Put a customer on a plan you invoice yourself (no card needed). Logged in the staff log."""
    if plan not in PLANS or plan in ("expired",):
        raise HTTPException(400, "Unknown plan.")
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "User not found.")
    target = payer(db, target)  # a project's plan is its owner's
    user_id = target.id
    s = subscription(db, user_id)
    before = s.plan
    now = utcnow()
    if plan == "trial":
        s.plan, s.status, s.period_start, s.period_end = "trial", "trialing", now, now + timedelta(days=TRIAL_DAYS)
    else:
        s.plan, s.status, s.processor, s.period_start, s.period_end = plan, "active", "manual", now, now + PERIOD
    s.note = note or f"Set by {admin.email}"
    staff.record(db, admin, "plan.change", target, note, {"from": before, "to": plan})
    db.commit()
    return billing_out(db, target)


def grant_credits(db: Session, admin: User, user_id: int, meter: str, quantity: int, days: int, note: str = "") -> dict:
    if meter not in METERS or meter == "sites":
        raise HTTPException(400, "Unknown meter.")
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "User not found.")
    target = payer(db, target)
    user_id = target.id
    db.add(CreditGrant(user_id=user_id, meter=meter, quantity=quantity,
                       expires_at=utcnow() + timedelta(days=days), note=note or f"Granted by {admin.email}"))
    staff.record(db, admin, "credits.grant", target, note, {"meter": meter, "quantity": quantity, "days": days})
    db.commit()
    return billing_out(db, target)


class AddonIn(BaseModel):
    addon: str
    note: str = Field("", max_length=300)


def apply_addon(db: Session, admin: User, user_id: int, addon: str, note: str = "") -> dict:
    """Give a customer an add-on you invoiced yourself (until online payments are on). Only on top of a paid plan."""
    a = ADDONS.get(addon)
    if not a:
        raise HTTPException(400, "Unknown add-on.")
    target = db.get(User, user_id)
    if not target:
        raise HTTPException(404, "User not found.")
    target = payer(db, target)
    s = subscription(db, target.id)
    if s.status != "active" or not PLANS[s.plan]["public"]:
        raise HTTPException(400, "Add-ons go on top of a paid plan. Put the customer on a plan first.")
    db.add(CreditGrant(user_id=target.id, meter=a["meter"], quantity=a["quantity"],
                       expires_at=utcnow() + timedelta(days=a["days"]), note=note or f"Add-on {addon} by {admin.email}"))
    staff.record(db, admin, "addon.grant", target, note, {"addon": addon, "meter": a["meter"], "quantity": a["quantity"]})
    db.commit()
    return billing_out(db, target)


@router.post("/api/admin/billing/{user_id}/addon")
def admin_addon(user_id: int, body: AddonIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return apply_addon(db, admin, user_id, body.addon, body.note)


@router.post("/api/admin/billing/{user_id}/plan")
def admin_set_plan(user_id: int, body: AdminPlanIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return set_plan(db, admin, user_id, body.plan, body.note)


@router.post("/api/admin/billing/{user_id}/credits")
def admin_grant(user_id: int, body: GrantIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return grant_credits(db, admin, user_id, body.meter, body.quantity, body.days, body.note)
