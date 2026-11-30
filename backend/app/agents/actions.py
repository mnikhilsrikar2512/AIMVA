"""The Autopilot's action log: what it proposed or changed, with the campaign values before and after, and Undo.

Every recommendation run through `run_logged` (by Autopilot itself or by the owner's tap in Results) saves the budget and
status of each campaign it touches, then the values after. `undo` puts the "before" values back through the same
campaign update a hand edit uses, so Meta gets the same call. It's refused when someone changed the campaign since,
unless the owner confirms (force)."""
from datetime import timedelta
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import AutopilotAction, Campaign, User, utcnow

UNDO_FOR = timedelta(days=7)
MONEY_MOVES = {"pause_campaign", "scale_budget", "move_budget", "trim_budgets"}


def _touched(db: Session, user: User, r: dict) -> list:
    a, t = r["action"], r["action"]["type"]
    ids = []
    if t in ("pause_campaign", "scale_budget"):
        ids = [r.get("campaign_id")]
    elif t == "move_budget":
        ids = [a.get("from"), a.get("to")]
    elif t == "trim_budgets":
        ids = list(db.scalars(select(Campaign.id).where(Campaign.user_id == user.id, Campaign.product_id == a.get("product_id"),
                                                        Campaign.status == "active")))
    out = []
    for i in ids:
        c = db.get(Campaign, int(i)) if str(i).isdigit() else None
        if c and c.user_id == user.id:
            out.append(c)
    return out


def _state(cs: list) -> dict:
    return {str(c.id): {"daily_budget": c.daily_budget, "status": c.status} for c in cs}


def _row(db: Session, user: User, r: dict) -> AutopilotAction:
    key = f"{r['key']}:{utcnow().date()}"[:160]
    row = db.scalar(select(AutopilotAction).where(AutopilotAction.user_id == user.id, AutopilotAction.key == key))
    if not row:
        row = AutopilotAction(user_id=user.id, key=key, rule=r["action"]["type"][:40], title=r["title"][:300],
                              why=(r.get("why") or "")[:500], status="proposed", numbers={"impact": r.get("impact", "")})
        db.add(row)
    return row


def propose(db: Session, user: User, r: dict) -> None:
    """A suggestion waiting for the owner (suggest mode), logged once a day."""
    if r["action"]["type"] in MONEY_MOVES:
        _row(db, user, r)
        db.commit()


def run_logged(db: Session, user: User, r: dict, via: str = "auto", person_id: Optional[int] = None) -> str:
    """Run a recommendation, recording before/after for the campaigns it touches. Raises what `execute` raises."""
    from ..routers.command import execute
    if r["action"]["type"] not in MONEY_MOVES:
        return execute(db, user, r)
    cs = _touched(db, user, r)
    before = _state(cs)
    row = _row(db, user, r)
    db.flush()
    try:
        result = execute(db, user, r)
    except HTTPException as e:
        row.status, row.result, row.via = "failed", str(e.detail)[:500], via
        db.commit()
        raise
    for c in cs:
        db.refresh(c)
    row.before, row.after, row.result, row.via = before, _state(cs), result[:500], via
    row.status, row.done_at, row.decided_by = "done", utcnow(), person_id
    db.commit()
    return result


def out(a: AutopilotAction) -> dict:
    can = a.status == "done" and bool(a.before) and a.done_at and utcnow() - a.done_at <= UNDO_FOR
    return {"id": a.id, "rule": a.rule, "title": a.title, "why": a.why, "status": a.status, "via": a.via, "result": a.result,
            "numbers": a.numbers, "can_undo": bool(can), "created_at": a.created_at.isoformat(),
            "done_at": a.done_at.isoformat() if a.done_at else None,
            "undone_at": a.undone_at.isoformat() if a.undone_at else None}


def undo(db: Session, user: User, action_id: int, force: bool = False) -> dict:
    from ..routers.campaigns import CampaignPatch, update_campaign
    a = db.get(AutopilotAction, action_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "That change isn't in this project's log.")
    if not out(a)["can_undo"]:
        raise HTTPException(400, "This change can't be undone any more.")
    cs = {str(c.id): c for c in (db.get(Campaign, int(i)) for i in a.before) if c and c.user_id == user.id}
    if not force:
        moved = [c.name for i, c in cs.items() if _state([c])[i] != a.after.get(i)]
        if moved:
            raise HTTPException(409, f"“{moved[0]}” was changed after this. Undo anyway to put back the values from before.")
    for i, c in cs.items():
        b = a.before[i]
        update_campaign(c.id, CampaignPatch(daily_budget=b["daily_budget"], status=b["status"]), user, db)
    a.status, a.undone_at = "undone", utcnow()
    db.commit()
    return out(a)
