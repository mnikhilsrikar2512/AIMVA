"""Offers: one sentence ("Diwali offer: 20% off facials till Sunday") sent on WhatsApp to past customers.

Who gets it: people who already talked with the business (they messaged, replied, spoke on a call, or the owner
moved them to qualified or won), or only the ones who bought. Cold and junk leads never get offers, nor anyone who
replied STOP, and nobody gets more than one offer a week, so the business's WhatsApp quality rating stays healthy.

WhatsApp only lets a business start a chat with a template Meta approved, so offers always go out as the business's
offer template ({{1}} first name, {{2}} the offer). Each message is a WaScheduled row with the same batch id: the
scheduler sends them (now or at the chosen time), and the owner can cancel what hasn't gone yet.
"""
import uuid
from datetime import datetime, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .. import lead_quality, lead_reply, opt_out
from ..db import get_db
from ..models import Lead, User, WaScheduled, utcnow
from ..security import current_user, rate_limit
from ..services import get_integration
from .whatsapp import MAX_AHEAD, _to_utc

router = APIRouter(prefix="/api/offers", tags=["offers"])

MAX_PER_OFFER = 1000
GAP = timedelta(days=7)  # at most one offer per person a week
Who = Literal["talked", "customers"]

NOT_CONNECTED = "Connect your WhatsApp number first. Offers go out from your business number."
NO_TEMPLATE = ("WhatsApp only lets a business message past customers with a template Meta approved. Create an offer "
               "template in WhatsApp Manager (for example: Hi {{1}}, {{2}}) and add its name in WhatsApp → Approved templates.")


def _audience(db: Session, user_id: int, who: str, now: datetime) -> list:
    """[(contact, lead)] who may get an offer now, one per number."""
    q = select(Lead).where(Lead.user_id == user_id, Lead.phone != "", Lead.stage != "lost")
    if who == "customers":
        q = q.where(Lead.stage == "won")
    leads = list(db.scalars(q.order_by(Lead.id.desc()).limit(5000)))
    graded = lead_quality.grades(db, user_id, leads, now) if who == "talked" else {}
    recent = set(db.scalars(select(WaScheduled.contact).where(
        WaScheduled.user_id == user_id, WaScheduled.batch != "", WaScheduled.status.in_(("scheduled", "sending", "sent")),
        WaScheduled.send_at >= now - GAP)))
    out, seen = [], set()
    for l in leads:
        if who == "talked" and graded.get(l.id, {}).get("grade") != "real":
            continue
        contact = lead_reply.wa_number(l.phone)
        if not contact or contact in seen or contact in recent or opt_out.is_out(db, user_id, l.phone):
            continue
        seen.add(contact)
        out.append((contact, l))
    return out


def _ready(db: Session, user_id: int) -> tuple:
    """(integration, template name, problem or "")."""
    integ = get_integration(db, user_id, "whatsapp")
    name = str(((integ.meta or {}) if integ else {}).get("offer_template") or "")
    if not integ:
        return None, "", NOT_CONNECTED
    if not lead_reply.named_template(integ, "offer_template", "en"):
        return integ, "", NO_TEMPLATE
    return integ, name, ""


@router.get("/audience")
def audience(who: Who = "talked", user: User = Depends(current_user), db: Session = Depends(get_db)):
    _, _, problem = _ready(db, user.id)
    return {"count": len(_audience(db, user.id, who, utcnow())), "problem": problem}


class OfferIn(BaseModel):
    text: str = Field(min_length=5, max_length=600)
    who: Who = "talked"
    send_at: Optional[datetime] = None  # empty = now
    agreed: bool = False  # the owner confirms these people agreed to hear from the business


@router.post("")
def send_offer(body: OfferIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not body.agreed:
        raise HTTPException(400, "Confirm that these customers agreed to hear from you.")
    integ, name, problem = _ready(db, user.id)
    if problem:
        raise HTTPException(409, problem)
    now = utcnow()
    send_at = _to_utc(body.send_at) if body.send_at else now
    if send_at < now - timedelta(minutes=1):
        raise HTTPException(400, "Pick a time from now on.")
    if send_at > now + MAX_AHEAD:
        raise HTTPException(400, "You can plan an offer up to 90 days ahead.")
    rate_limit(f"offers:{user.id}", 5, 86400)
    people = _audience(db, user.id, body.who, now)[:MAX_PER_OFFER]
    if not people:
        raise HTTPException(400, "Nobody can get this offer yet: it goes to people who talked with you, and each person "
                                 "gets at most one offer a week.")
    text = " ".join(body.text.split())
    batch = uuid.uuid4().hex[:12]
    for contact, lead in people:
        tpl = lead_reply.named_template(integ, "offer_template", lead_reply.language_of(db, lead))
        db.add(WaScheduled(user_id=user.id, contact=contact, contact_name=lead.name, body=text, template=name,
                           template_lang=tpl["lang"], params=[lead_reply.first_name(lead), text], send_at=send_at, batch=batch))
    db.commit()
    return _batch_out(db, user.id, batch)


def _batch_out(db: Session, user_id: int, batch: str) -> dict:
    rows = db.execute(select(WaScheduled.status, func.count(), func.min(WaScheduled.send_at), func.min(WaScheduled.body))
                      .where(WaScheduled.user_id == user_id, WaScheduled.batch == batch).group_by(WaScheduled.status)).all()
    if not rows:
        raise HTTPException(404, "Offer not found.")
    counts = {st: n for st, n, _, _ in rows}
    return {"id": batch, "text": rows[0][3], "send_at": min(r[2] for r in rows).isoformat() + "Z", "people": sum(counts.values()),
            "counts": counts}


@router.get("")
def list_offers(user: User = Depends(current_user), db: Session = Depends(get_db)):
    batches = db.execute(select(WaScheduled.batch, func.max(WaScheduled.created_at)).where(
        WaScheduled.user_id == user.id, WaScheduled.batch != "").group_by(WaScheduled.batch)
        .order_by(func.max(WaScheduled.created_at).desc()).limit(10)).all()
    return [_batch_out(db, user.id, b) for b, _ in batches]


@router.delete("/{batch}")
def cancel_offer(batch: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Stops the messages of this offer that haven't gone out yet."""
    db.execute(update(WaScheduled).where(WaScheduled.user_id == user.id, WaScheduled.batch == batch,
                                         WaScheduled.status == "scheduled").values(status="cancelled"))
    db.commit()
    return _batch_out(db, user.id, batch)
