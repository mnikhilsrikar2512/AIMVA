"""Meta lead-form leads, the moment they're submitted.

Meta calls POST /api/public/meta/webhook (object "page", field "leadgen") with only the lead's id; AIMVA then
fetches the answers with the owner's Meta token and creates the lead, which starts the Concierge welcome and the
owner's alert like any other lead. Each fetch is a job (app/jobs.py), so a Meta hiccup is retried, and the same lead
is never imported twice (the Meta lead id is kept as the lead's source_ref).

Backup: webhooks can be missed or not subscribed yet, so the scheduler also reads every live campaign's lead form
every POLL_EVERY (poll_forms). The Sync button uses the same import.

Set the webhook in the Meta app dashboard: Webhooks -> Page -> leadgen, same callback verify token as WhatsApp.
Nothing arrives until a campaign is published with a Meta lead form (its id is saved as campaign.lead_form.form_id).
"""
import logging
from datetime import datetime, timedelta
from typing import Optional

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import SessionLocal
from .models import Campaign, Integration, Lead, utcnow
from .webhooks import check_meta_signature

log = logging.getLogger("aimva.meta_leads")
router = APIRouter(tags=["meta"])
GRAPH = "https://graph.facebook.com/v21.0"
POLL_EVERY = timedelta(minutes=5)
MAX_PAGES = 5  # 25 leads a page: a busy form's backlog comes in over a few polls instead of one long one
_last_poll: Optional[datetime] = None


def _fields(item: dict) -> dict:
    return {d.get("name"): (d.get("values") or [""])[0] for d in item.get("field_data", []) if isinstance(d, dict)}


def import_lead(db: Session, user_id: int, item: dict, campaign: Optional[Campaign], bg=None) -> Optional[Lead]:
    """Create the lead for one Meta lead-form answer. None when it was imported before."""
    from .routers.leads import create_lead
    lid = str(item.get("id") or "")
    if not lid or db.scalar(select(Lead.id).where(Lead.user_id == user_id, Lead.source == "meta", Lead.source_ref == lid)):
        return None
    f = _fields(item)
    extras = [f"{k.replace('_', ' ').capitalize()}: {v}" for k, v in f.items()
              if k not in ("full_name", "email", "phone_number") and v]
    return create_lead(db, user_id, bg, name=f.get("full_name", ""), email=f.get("email", ""),
                       phone=f.get("phone_number", ""), message="\n".join(extras)[:2400] or None, source="meta",
                       source_ref=lid[:120], event={"title": f"Lead form · {campaign.name}" if campaign else "Meta lead form"},
                       campaign_id=campaign.id if campaign else None, product_id=campaign.product_id if campaign else None)


def import_form(db: Session, campaign: Campaign, token: str, bg=None) -> int:
    """Read a campaign's lead form (newest first) and import what's new. Returns how many leads were new."""
    form_id = (campaign.lead_form or {}).get("form_id")
    if not form_id:
        return 0
    url, params, new = f"{GRAPH}/{form_id}/leads", {"access_token": token, "limit": 25}, 0
    for _ in range(MAX_PAGES):
        r = httpx.get(url, params=params, timeout=30)
        if r.status_code >= 400:
            log.warning("Meta lead form %s for campaign %s: %s", form_id, campaign.id, r.text[:200])
            break
        body = r.json()
        page = body.get("data", [])
        fresh = [item for item in page if import_lead(db, campaign.user_id, item, campaign, bg)]
        new += len(fresh)
        nxt = (body.get("paging") or {}).get("next")
        if not nxt or len(fresh) < len(page):  # reached leads we already have
            break
        url, params = nxt, None
    return new


def fetch_lead(user_id: int, leadgen_id: str, campaign_id: Optional[int] = None) -> None:
    """Job: fetch one lead Meta told us about and create it. Raises on a Meta error so the job is retried."""
    from . import jobs
    from .routers.integrations import oauth_access_token
    db = SessionLocal()
    try:
        if db.scalar(select(Lead.id).where(Lead.user_id == user_id, Lead.source == "meta", Lead.source_ref == leadgen_id)):
            return
        token = oauth_access_token(db, user_id, "meta")
        r = httpx.get(f"{GRAPH}/{leadgen_id}", params={"access_token": token, "fields": "id,field_data,created_time,form_id,ad_id"},
                      timeout=30)
        if r.status_code >= 400:
            raise RuntimeError(f"Meta answered {r.status_code} for lead {leadgen_id}")
        campaign = db.get(Campaign, campaign_id) if campaign_id else None
        later = jobs.Later()
        import_lead(db, user_id, r.json(), campaign if campaign and campaign.user_id == user_id else None, later)
        later.run()
    finally:
        db.close()


def _owner_of(db: Session, form_id: str, page_id: str) -> tuple:
    """(user_id, campaign_id) for a leadgen event: the campaign whose lead form it is, else the account whose Meta
    connection is for that Facebook page."""
    if form_id:
        for c in db.scalars(select(Campaign).where(Campaign.platform == "meta", Campaign.external_id != "")):
            if str((c.lead_form or {}).get("form_id") or "") == form_id:
                return c.user_id, c.id
    if page_id:
        for i in db.scalars(select(Integration).where(Integration.provider == "meta")):
            if str((i.meta or {}).get("page_id") or "") == page_id:
                return i.user_id, None
    return None, None


def handle(data: dict, bg) -> int:
    from . import jobs
    queued = 0
    db = SessionLocal()
    try:
        for entry in data.get("entry", []) if data.get("object") == "page" else []:
            for change in entry.get("changes", []):
                if change.get("field") != "leadgen":
                    continue
                v = change.get("value") or {}
                lid = str(v.get("leadgen_id") or "")
                user_id, campaign_id = _owner_of(db, str(v.get("form_id") or ""), str(v.get("page_id") or entry.get("id") or ""))
                if not lid or not user_id:
                    log.info("Meta lead %s for form %s matched no account", lid, v.get("form_id"))
                    continue
                if jobs.start(bg, db, "meta_lead", {"user_id": user_id, "leadgen_id": lid, "campaign_id": campaign_id},
                              user_id=user_id, key=f"meta_lead:{lid}", max_attempts=5):
                    queued += 1
    finally:
        db.close()
    return queued


@router.get("/api/public/meta/webhook")
def verify(request: Request):
    p = request.query_params
    if p.get("hub.mode") == "subscribe" and p.get("hub.verify_token") == settings.whatsapp_verify_token:
        return PlainTextResponse(p.get("hub.challenge", ""))
    raise HTTPException(403, "Verification failed.")


@router.post("/api/public/meta/webhook")
async def receive(request: Request, bg: BackgroundTasks):
    import json
    raw = await request.body()
    check_meta_signature(raw, request.headers.get("x-hub-signature-256", ""))
    try:
        data = json.loads(raw)
    except ValueError:
        raise HTTPException(400, "Invalid JSON.")
    if not isinstance(data, dict):
        raise HTTPException(400, "Invalid JSON.")
    await run_in_threadpool(handle, data, bg)
    return {"ok": True}


def poll_forms(now: Optional[datetime] = None) -> int:
    """Backup for missed webhooks: every POLL_EVERY, read the lead forms of live Meta campaigns. Returns new leads."""
    global _last_poll
    from . import jobs
    from .routers.integrations import oauth_access_token
    now = now or utcnow()
    if _last_poll and now - _last_poll < POLL_EVERY:
        return 0
    _last_poll = now
    db = SessionLocal()
    new = 0
    try:
        for c in list(db.scalars(select(Campaign).where(Campaign.platform == "meta", Campaign.status == "active",
                                                        Campaign.external_id != ""))):
            if not (c.lead_form or {}).get("form_id"):
                continue
            try:
                later = jobs.Later()
                new += import_form(db, c, oauth_access_token(db, c.user_id, "meta"), later)
                later.run()
            except Exception:
                db.rollback()
                log.warning("Couldn't read the lead form of campaign %s", c.id, exc_info=True)
    finally:
        db.close()
    return new
