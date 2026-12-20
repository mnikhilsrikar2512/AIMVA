"""Is a launched Meta ad really running? And will the owner's Meta connection keep working?

After Launch, AIMVA said "active" whatever Meta did next. Meta can reject the ad, stop the account for a failed or
missing payment (prepaid INR accounts run dry), or the owner can pause it in Ads Manager. sync_status asks Meta and keeps
the answer on the campaign (campaign.lead_form["meta"]["health"], shown on the Campaigns page); the owner gets an email
the first time something needs them. The scheduler checks live campaigns every CHECK_EVERY, and the Sync button checks
one straight away.

remind_tokens: Meta's long-lived login lasts about 60 days. Ten days before it runs out, the owner is emailed to press
Connect again, once per connection.
"""
import logging
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import Campaign, Integration, User, utcnow

log = logging.getLogger("aimva.meta_health")
CHECK_EVERY = timedelta(minutes=30)
REMIND_BEFORE = timedelta(days=10)
_last_check: Optional[datetime] = None
_last_remind: Optional[datetime] = None

# Ad account status (Marketing API) -> what AIMVA shows. 1 is active.
_ACCOUNT = {2: ("account_disabled", "Meta has disabled your ad account, so your ads have stopped. Open Meta Ads Manager to see why."),
            3: ("payment", "Meta couldn't charge your payment method, so your ads have stopped. Add funds or fix the payment in Meta Ads Manager → Billing."),
            7: ("account_review", "Meta is reviewing your ad account. Ads wait until the review is done."),
            8: ("payment", "Meta is waiting for a payment to settle before your ads run again."),
            9: ("payment", "Your Meta ad account is in its grace period: add funds in Ads Manager → Billing so the ads don't stop."),
            100: ("account_disabled", "Your Meta ad account is being closed."),
            101: ("account_disabled", "Your Meta ad account is closed.")}
ALERT_STATES = {"rejected", "payment", "account_disabled", "issues", "deleted_on_meta"}
LABEL = {"ok": "Running", "paused": "Paused", "deleted_on_meta": "Deleted in Meta Ads Manager", "in_review": "Meta is reviewing the ad", "rejected": "Meta rejected the ad",
         "paused_on_meta": "Paused in Meta Ads Manager", "issues": "Meta reports a problem",
         "payment": "Stopped: payment needed", "account_review": "Meta is reviewing your ad account",
         "account_disabled": "Stopped: ad account disabled"}


def _feedback(ad: dict) -> str:
    fb = (ad.get("ad_review_feedback") or {}).get("global") or {}
    return "; ".join(str(v) for v in fb.values())[:400] if isinstance(fb, dict) else ""


ON_META = {"ACTIVE", "IN_PROCESS", "WITH_ISSUES"}  # campaign effective_status values that mean it is switched on


def health_of(camp: dict, ads: list, account: dict, status: str = "active") -> tuple:
    """(state, why) from Meta's answers about a campaign, its ads and the ad account. status is what AIMVA shows."""
    if camp.get("effective_status") in ("DELETED", "ARCHIVED"):
        return "deleted_on_meta", "This campaign was deleted in Meta Ads Manager, so it no longer runs. Make a new campaign to run it again."
    if camp.get("effective_status") == "PAUSED" and status == "paused":
        return "paused", ""  # paused from AIMVA (or after Launch, before it was switched on): nothing to report
    st = account.get("account_status")
    if st in _ACCOUNT:
        return _ACCOUNT[st]
    if any(a.get("effective_status") == "PENDING_BILLING_INFO" for a in ads):
        return "payment", "Meta needs a payment method before the ad can run. Add one in Meta Ads Manager → Billing."
    bad = [a for a in ads if a.get("effective_status") == "DISAPPROVED"]
    if bad:
        why = _feedback(bad[0])
        return "rejected", ("Meta rejected the ad" + (f": {why}" if why else ".") +
                            " Change the picture or text and make a new campaign, or appeal in Meta Ads Manager.")
    if camp.get("effective_status") == "PAUSED":
        return "paused_on_meta", "The campaign was paused in Meta Ads Manager."
    issues = camp.get("issues_info") or []
    if camp.get("effective_status") == "WITH_ISSUES" or any(a.get("effective_status") == "WITH_ISSUES" for a in ads) or issues:
        why = (issues[0].get("error_summary") or issues[0].get("error_message")) if issues else ""
        return "issues", (f"Meta reports a problem: {why}" if why else "Meta reports a problem with this ad. Open Meta Ads Manager to see it.")
    if any(a.get("effective_status") in ("PENDING_REVIEW", "IN_PROCESS") for a in ads):
        return "in_review", "Meta is reviewing the ad. That usually takes up to a day."
    return "ok", ""


def sync_status(db: Session, c: Campaign, token: str, now: Optional[datetime] = None) -> dict:
    """Ask Meta how a launched campaign is doing and keep the answer. Returns the health dict. Raises MetaError."""
    from .meta_ads import _act, _call
    from .meta_leads import mark_paused
    from .services import get_integration
    now = now or utcnow()
    camp = _call("GET", c.external_id, token, "campaign status", params={"fields": "effective_status,issues_info"})
    ads = _call("GET", f"{c.external_id}/ads", token, "ad status",
                params={"fields": "effective_status,ad_review_feedback", "limit": 25}).get("data", [])
    integ = get_integration(db, c.user_id, "meta")
    account_id = (integ.meta or {}).get("ad_account_id") if integ else ""
    account = _call("GET", _act(account_id), token, "ad account status",
                    params={"fields": "account_status,disable_reason"}) if account_id else {}
    if c.status == "paused" and camp.get("effective_status") in ON_META:
        c.status = "active"  # switched on in Ads Manager: AIMVA must not say "paused" while Meta spends
    state, why = health_of(camp, ads, account, c.status)
    meta = dict((c.lead_form or {}).get("meta") or {})
    before = (meta.get("health") or {}).get("state")
    meta["health"] = {"state": state, "why": why, "label": LABEL.get(state, "Stopped by Meta"), "checked_at": now.isoformat()}
    c.lead_form = {**(c.lead_form or {}), "meta": meta}
    if state in ("paused_on_meta", "deleted_on_meta") and c.status == "active":
        c.status = "paused"  # AIMVA must not say "active" while Meta isn't running it
        mark_paused(c, now)
    if state in ALERT_STATES and state != before:
        _email(db, c, why)
    return meta["health"]


def after_switch(c: Campaign, status: str) -> None:
    """The owner paused or resumed the campaign from AIMVA: the last answer from Meta (say "Paused in Meta Ads
    Manager") no longer holds. The next check, within CHECK_EVERY, fills it in again."""
    meta = dict((c.lead_form or {}).get("meta") or {})
    if meta.pop("health", None) is not None:
        c.lead_form = {**(c.lead_form or {}), "meta": meta}


def _email(db: Session, c: Campaign, why: str) -> None:
    from .mailer import send_email
    owner = db.get(User, c.user_id)
    if not owner:
        return
    url = f"{settings.frontend_url}/app/campaigns/meta"
    send_email(owner.email, f"Your Meta ad needs you: {c.name}"[:150], f"{why}\n\nOpen in AIMVA: {url}")


def sync_all(now: Optional[datetime] = None) -> int:
    """Scheduler: check every live Meta campaign (and ones still in review) every CHECK_EVERY. Returns how many."""
    global _last_check
    from .db import SessionLocal
    from .routers.integrations import oauth_access_token
    now = now or utcnow()
    if _last_check and now - _last_check < CHECK_EVERY:
        return 0
    _last_check = now
    db = SessionLocal()
    done = 0
    try:
        # Paused ones too: a campaign switched back on in Ads Manager spends while AIMVA would still say "paused".
        for c in list(db.scalars(select(Campaign).where(Campaign.platform == "meta", Campaign.status.in_(("active", "paused")),
                                                        Campaign.external_id != ""))):
            try:
                sync_status(db, c, oauth_access_token(db, c.user_id, "meta"), now)
                db.commit()
                done += 1
            except Exception as e:  # noqa: BLE001  one account's problem mustn't stop the others
                db.rollback()
                log.warning("Meta status check for campaign %s failed: %s", c.id, e)
    finally:
        db.close()
    return done


def expires_at(integ: Integration) -> Optional[datetime]:
    from .security import decrypt_json
    try:
        tok = decrypt_json(integ.secret)
    except Exception:  # noqa: BLE001
        return None
    secs = int(tok.get("expires_in") or 0)
    return integ.connected_at + timedelta(seconds=secs) if secs and integ.connected_at else None


def remind_tokens(now: Optional[datetime] = None) -> int:
    """Email owners whose Meta connection runs out within REMIND_BEFORE, once per connection. Every 6 hours at most."""
    global _last_remind
    from .db import SessionLocal
    from .mailer import send_email
    now = now or utcnow()
    if _last_remind and now - _last_remind < timedelta(hours=6):
        return 0
    _last_remind = now
    db = SessionLocal()
    sent = 0
    try:
        for integ in list(db.scalars(select(Integration).where(Integration.provider == "meta"))):
            end = expires_at(integ)
            stamp = integ.connected_at.isoformat() if integ.connected_at else ""
            if not end or end - now > REMIND_BEFORE or (integ.meta or {}).get("expiry_reminded") == stamp:
                continue
            owner = db.get(User, integ.user_id)
            if not owner:
                continue
            days = max(0, (end - now).days)
            when = "has stopped working" if end <= now else (f"stops working in {days} day{'s' if days != 1 else ''}" if days else "stops working today")
            url = f"{settings.frontend_url}/app/settings?tab=integrations"
            send_email(owner.email, "Reconnect Meta to keep your ads and leads working",
                       f"Your Meta connection {when}. Without it, new leads from your Meta ads stop arriving in AIMVA and "
                       f"you can't launch or pause ads from here.\n\nPress Connect next to Meta: {url}\n\nIt takes a few seconds.")
            integ.meta = {**(integ.meta or {}), "expiry_reminded": stamp}
            db.commit()
            sent += 1
    finally:
        db.close()
    return sent
