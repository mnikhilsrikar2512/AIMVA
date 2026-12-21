"""Autopilot's eyes: fresh Meta numbers every few hours, and a spend guard on each project.

Before this, spend and clicks only came in when the owner pressed Sync, so the 9 am Autopilot judged whatever was last
pulled. Now every live Meta campaign is pulled every PULL_EVERY (scheduler tick), and the time of the last good pull is
kept on the campaign (lead_form["meta"]["pulled_at"]). Budget moves are only made on numbers newer than STALE_AFTER.

Spend guard: after each pull, a project whose spend today passes its daily ceiling is logged as "would have paused"
(an AutopilotAction with status would_pause). It pauses nothing yet: safety pauses switch on in a later phase, once
real campaigns have shown the ceiling is right (docs/AUTOPILOT.md). Ceiling: the owner's own figure
(autopilot config daily_ceiling, in rupees) or CEILING_X × the project's live daily budgets.
"""
import logging
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import setting
from ..config import settings
from ..models import AutopilotAction, Campaign, utcnow

log = logging.getLogger("aimva.agents")
PULL_EVERY = timedelta(hours=3)
AFTER_PAUSE = timedelta(hours=24)  # a paused ad is pulled for a day more: Meta reports the last hours' spend late
STALE_AFTER = timedelta(hours=6)
CEILING_X = 1.5
_last_pull: Optional[datetime] = None


def pulled_at(c: Campaign) -> Optional[datetime]:
    v = ((c.lead_form or {}).get("meta") or {}).get("pulled_at")
    try:
        return datetime.fromisoformat(v) if v else None
    except ValueError:
        return None


def fresh(c: Campaign, now: Optional[datetime] = None) -> bool:
    """Numbers recent enough to move money on. Campaigns outside Meta take results by hand and count as fresh."""
    if c.platform != "meta" or not c.external_id:
        return True
    at = pulled_at(c)
    return bool(at and (now or utcnow()) - at <= STALE_AFTER)


def _mark_pulled(c: Campaign, now: datetime) -> None:
    lf = dict(c.lead_form or {})
    meta = {**(lf.get("meta") or {}), "pulled_at": now.isoformat()}
    if c.status == "active":
        meta["live_at"] = now.isoformat()
    lf["meta"] = meta
    c.lead_form = lf  # a new dict, so the JSON column is saved


def _recently_live(c: Campaign, now: datetime) -> bool:
    """Paused, but seen running within AFTER_PAUSE. Without this the spend between the last pull and the pause was
    never counted, so Results showed less money spent (and cheaper leads) than Meta charged."""
    v = ((c.lead_form or {}).get("meta") or {}).get("live_at")
    try:
        return bool(v) and now - datetime.fromisoformat(v) <= AFTER_PAUSE
    except ValueError:
        return False


def ceiling(db: Session, user_id: int) -> float:
    own = (setting(db, user_id, "autopilot").config or {}).get("daily_ceiling")
    if own:
        return float(own)
    budgets = db.scalars(select(Campaign.daily_budget).where(Campaign.user_id == user_id, Campaign.status == "active"))
    return round(CEILING_X * sum(b or 0 for b in budgets), 2)


def guard(db: Session, user_id: int, now: Optional[datetime] = None) -> Optional[AutopilotAction]:
    """Log-only spend guard for one project. Returns the new row the first time today's spend passes the ceiling."""
    from ..lead_quality import spend_today
    now = now or utcnow()
    limit = ceiling(db, user_id)
    spent = round(spend_today(db, user_id, now), 2)
    if not limit or spent <= limit:
        return None
    day = (now + timedelta(minutes=settings.tz_offset_minutes)).date().isoformat()
    row = AutopilotAction(user_id=user_id, key=f"ceiling:{day}", rule="spend_ceiling", status="would_pause", via="auto",
                          title=f"Would have paused this project's ads: ₹{spent:,.0f} spent today",
                          why=f"Today's spend passed the ₹{limit:,.0f} daily ceiling. Safety pauses aren't switched on yet, so nothing was changed.",
                          numbers={"spent_today": spent, "ceiling": limit})
    db.add(row)
    try:
        db.commit()
    except IntegrityError:  # already logged today
        db.rollback()
        return None
    return row


def pull_all(now: Optional[datetime] = None, force: bool = False) -> int:
    """Scheduler: pull every live Meta campaign (and ones paused in the last day) every PULL_EVERY, then run the spend
    guard on each project touched."""
    global _last_pull
    from ..db import SessionLocal
    from ..routers.campaigns import pull_insights
    from ..routers.integrations import oauth_access_token
    now = now or utcnow()
    if not force and _last_pull and now - _last_pull < PULL_EVERY:
        return 0
    _last_pull = now
    db = SessionLocal()
    done, projects = 0, set()
    try:
        for c in list(db.scalars(select(Campaign).where(Campaign.platform == "meta", Campaign.status.in_(("active", "paused")),
                                                        Campaign.external_id != ""))):
            if c.status == "paused" and not _recently_live(c, now):
                continue
            try:
                if pull_insights(db, c, oauth_access_token(db, c.user_id, "meta")):
                    _mark_pulled(c, now)
                    done += 1
                    projects.add(c.user_id)
                db.commit()
            except Exception as e:  # noqa: BLE001  one account's problem mustn't stop the others
                db.rollback()
                log.warning("Insights pull for campaign %s failed: %s", c.id, e)
        for uid in projects:
            try:
                guard(db, uid, now)
            except Exception:  # noqa: BLE001
                db.rollback()
                log.exception("Spend guard failed for project %s", uid)
    finally:
        db.close()
    return done
