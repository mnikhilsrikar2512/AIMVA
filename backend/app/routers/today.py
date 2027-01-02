"""Home is about today: what came in since the owner last looked, who is waiting on them, and what AIMVA will do
by itself before the day ends. The 30-day numbers live on Results; this only answers "what do I do now?".

`since` is the owner's last visit, kept by the browser (no column needed); without it, the last 24 hours.
"""
from datetime import datetime, timedelta, timezone
from statistics import median
from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy import func, select, false
from sqlalchemy.orm import Session

from .. import lead_reply
from ..db import get_db
from ..lead_quality import grades, looks_fake
from ..models import Call, FollowUp, Lead, LeadEvent, User, WaMessage, utcnow
from ..security import current_user
from .leads import welcomes

router = APIRouter(prefix="/api/today", tags=["today"])


def _since(raw: Optional[str], now: datetime) -> datetime:
    try:
        t = datetime.fromisoformat((raw or "").replace("Z", "+00:00"))
        if t.tzinfo:  # the database keeps naive UTC
            t = t.astimezone(timezone.utc).replace(tzinfo=None)
    except ValueError:
        return now - timedelta(hours=24)
    return max(now - timedelta(days=30), min(t, now))


def _festival() -> Optional[dict]:
    """The next festival within 10 days, for Home's "make the ad" card (owner, 2026-12-13); None when there's none."""
    from ..ad_insights import upcoming
    soon = upcoming(days=10)
    return {"name": soon[0][0], "days": soon[0][1]} if soon else None


def _brief(l: Lead, act: dict) -> dict:
    a = act.get(l.id, {})
    return {"id": l.id, "name": l.name or l.phone or l.email or "Someone", "source": l.source, "phone": l.phone,
            "message": (l.message or "")[:140], "waiting_since": a.get("waiting_since"),
            "language_name": lead_reply.LANGUAGES.get(l.language or "", "") if l.language not in ("", "en") else ""}


def _speed(db: Session, uid: int, now: datetime) -> dict:
    """Speed to lead: minutes from a lead arriving to the first message or call out (AIMVA's welcome counts),
    this week vs last week. A lead nobody has answered counts against the 5-minute share."""
    t_this, t_prev = now - timedelta(days=7), now - timedelta(days=14)
    leads = list(db.scalars(select(Lead).where(Lead.user_id == uid, Lead.is_test.is_(false()), Lead.created_at >= t_prev).limit(2000)))
    first = {}
    by_contact = {}
    for l in leads:
        for c in lead_reply._contacts(l.phone):
            by_contact.setdefault(c, []).append(l)
    if by_contact:
        for contact, at in db.execute(select(WaMessage.contact, WaMessage.created_at).where(
                WaMessage.user_id == uid, WaMessage.direction == "out", WaMessage.contact.in_(list(by_contact)),
                WaMessage.created_at >= t_prev, WaMessage.status.notin_(("failed", "undeliverable")))).all():
            for l in by_contact[contact]:
                if at >= l.created_at and (l.id not in first or at < first[l.id]):
                    first[l.id] = at
    by_id = {l.id: l for l in leads}
    if by_id:
        for lid, at in db.execute(select(Call.lead_id, Call.created_at).where(
                Call.user_id == uid, Call.lead_id.in_(list(by_id)), Call.status != "failed", Call.created_at >= t_prev)).all():
            if at >= by_id[lid].created_at and (lid not in first or at < first[lid]):
                first[lid] = at

    def stats(group: list) -> dict:
        mins = [(first[l.id] - l.created_at).total_seconds() / 60 for l in group if l.id in first]
        return {"leads": len(group), "answered": len(mins), "median_min": round(median(mins), 1) if mins else None,
                "within_5_pct": round(100 * sum(m <= 5 for m in mins) / len(group)) if group else None}

    return {"this_week": stats([l for l in leads if l.created_at >= t_this]),
            "last_week": stats([l for l in leads if l.created_at < t_this])}

@router.get("")
def today(since: Optional[str] = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    uid, now = user.id, utcnow()
    t0 = _since(since, now)
    open_leads = list(db.scalars(select(Lead).where(Lead.user_id == uid, Lead.is_test.is_(false()), Lead.stage.notin_(("won", "lost")),
                                                    Lead.opted_out_at.is_(None))
                                 .order_by(Lead.created_at.desc()).limit(300)))
    have = {l.id for l in open_leads}  # past customers who asked again, or a follow-up day that has come
    open_leads += [l for l in lead_reply.resurfaced(db, uid) if l.id not in have and not l.is_test and not l.opted_out_at]
    act = lead_reply.activity(db, uid, open_leads)
    waiting = [l for l in lead_reply.needs_first(open_leads, act, grades(db, uid, open_leads)) if act[l.id]["needs_reply"]]
    # Nobody has written to them yet: the welcome is only a draft (WhatsApp not connected) or failed, and no
    # message or call has gone out since, even if a time was booked. Home must not say "nobody is waiting" then
    # (layman walkthrough 2026-11-29).
    drafts = welcomes(db, uid, [l for l in open_leads if not act[l.id]["needs_reply"] and not act[l.id]["last_out_at"]])
    for l in open_leads:
        if (drafts.get(l.id) or {}).get("status") in ("drafted", "failed") and not looks_fake(l):
            act[l.id] = {**act[l.id], "waiting_since": l.created_at.isoformat(), "needs_reply": True}
            waiting.append(l)

    new = list(db.scalars(select(Lead).where(Lead.user_id == uid, Lead.is_test.is_(false()), Lead.created_at >= t0).order_by(Lead.created_at.desc())))
    new = [l for l in new if not looks_fake(l)]
    wel = welcomes(db, uid, new)
    unsent = [l for l in new if (wel.get(l.id) or {}).get("status") in ("drafted", "failed")]
    won_ids = set(db.scalars(select(LeadEvent.lead_id).where(LeadEvent.user_id == uid, LeadEvent.kind == "stage",
                                                              LeadEvent.created_at >= t0, LeadEvent.title.like("%→ won"))))
    won = [l for l in db.scalars(select(Lead).where(Lead.id.in_(won_ids), Lead.is_test.is_(false()))) if l.stage == "won"] if won_ids else []
    calls = db.scalar(select(func.count(Call.id)).where(Call.user_id == uid, Call.created_at >= t0,
                                                        Call.status.in_(("completed", "handoff")))) or 0

    end_of_day = now + timedelta(hours=24 - now.hour)
    due = db.scalar(select(func.count(FollowUp.id)).where(FollowUp.user_id == uid, FollowUp.status == "pending", FollowUp.step != lead_reply.OWNER_STEP,
                                                          FollowUp.due_at <= end_of_day)) or 0
    scheduled_calls = db.scalar(select(func.count(Call.id)).where(Call.user_id == uid, Call.status == "scheduled")) or 0

    return {
        "since": t0.isoformat(),
        "new": {"count": len(new), "leads": [_brief(l, act) for l in new[:5]],
                "by_source": dict(sorted(((s, sum(1 for l in new if l.source == s)) for s in {l.source for l in new}),
                                         key=lambda kv: -kv[1]))},
        "waiting": {"count": len(waiting), "leads": [_brief(l, act) for l in waiting[:8]]},
        "welcome_not_sent": {"count": len(unsent), "lead_id": unsent[0].id if unsent else None,
                             "why": (wel.get(unsent[0].id) or {}).get("note", "") if unsent else ""},
        "won": {"count": len(won), "value": round(sum(l.value or 0 for l in won), 2)},
        "calls": calls,
        "later": {"follow_ups": due, "calls": scheduled_calls},
        "speed": _speed(db, uid, now),
        "festival": _festival(),
    }
