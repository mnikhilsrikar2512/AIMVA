"""Meta lead-form leads, the moment they're submitted.

Meta calls POST /api/public/meta/webhook (object "page", field "leadgen") with only the lead's id; AIMVA then
fetches the answers with the owner's Meta token and creates the lead, which starts the Concierge welcome and the
owner's alert like any other lead. Each fetch is a job (app/jobs.py), so a Meta hiccup is retried, and the same lead
is never imported twice (the Meta lead id is kept as the lead's source_ref).

Backup: webhooks can be missed or not subscribed yet, so the scheduler also reads every live campaign's lead form
every POLL_EVERY (poll_forms), and a paused one's for 48 hours after it stopped. The Sync button uses the same import.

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
from .lead_quality import fake_number
from .webhooks import check_meta_signature

log = logging.getLogger("aimva.meta_leads")
router = APIRouter(tags=["meta"])
GRAPH = settings.meta_graph
POLL_EVERY = timedelta(minutes=5)
PAUSED_GRACE = timedelta(hours=48)  # a paused campaign's form is still read this long (late submissions)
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
    from .lead_reply import detect
    f = _fields(item)
    answers = {k: v for k, v in f.items() if k not in ("full_name", "email", "phone_number") and v}
    # The language comes from what the person typed, before English labels ("City: ...") are added: the labels would
    # outnumber a short Hinglish or Telugu answer and hide it from the detector.
    lang = detect(" ".join([*answers.values(), f.get("full_name", "")]).strip())
    extras = [f"{k.replace('_', ' ').capitalize()}: {v}" for k, v in answers.items()]
    from . import consent as C
    agreed = {"notice": C.META_NOTICE, "ref": (f"form {(campaign.lead_form or {}).get('form_id', '')} · {campaign.name}"
                                              if campaign else f"lead {lid}")[:160],
              "call": call_back_on(campaign) and said_call_me(f), "call_notice": C.META_CALL}
    lead = create_lead(db, user_id, bg, consent=agreed, name=f.get("full_name", ""), email=f.get("email", ""),
                       phone=f.get("phone_number", ""), message="\n".join(extras)[:2400] or None, source="meta",
                       source_ref=lid[:120], event={"title": f"Lead form · {campaign.name}" if campaign else "Meta lead form"},
                       campaign_id=campaign.id if campaign else None, product_id=campaign.product_id if campaign else None)
    if lang:
        lead.language = lang
    if call_back_on(campaign):
        if not said_call_me(f):
            from .routers.leads import add_event
            add_event(db, lead, "call", "Not called", "They didn't ask for a call on the form. WhatsApp only.")
        elif not fake_number(lead.phone or ""):
            _call_back(db, user_id, lead, bg)
    return lead


# A robot call needs the person's yes (TRAI): ad leads are only called when the owner turned call backs on for the
# campaign (lead_form.call_back) AND the person picked "Yes, call me" on the form's extra question (meta_ads._form).
CALL_ME = "call_me"


def call_back_on(campaign: Optional[Campaign]) -> bool:
    return bool(campaign and (campaign.lead_form or {}).get("call_back"))


def said_call_me(fields: dict) -> bool:
    return str(fields.get(CALL_ME) or "").strip().lower().startswith("yes")


def _call_back(db: Session, user_id: int, lead: Lead, bg=None) -> None:
    """Ad leads get the same call back as page leads: the call assistant rings them (inside calling hours) when
    call-backs are on, or the lead shows why not (owner, 2026-11-29: lead -> WhatsApp -> call -> calendar)."""
    from .routers.sites import _dial_back, _e164
    from .security import rate_limit
    number = _e164(lead.phone or "", "+91") if lead.phone else ""
    if not number:
        return
    try:
        rate_limit(f"callback-num:{number}", 1, 900)
    except HTTPException:
        return
    db.commit()  # the call back reads the lead in its own session
    if bg is not None:
        bg.add_task(_dial_back, user_id, lead.id, number, None)
    else:
        _dial_back(user_id, lead.id, number, None)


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
        # Stop at a page that is all known. A page with some known leads isn't enough: the webhook may have brought
        # in the newest one while older ones further back were missed.
        if not nxt or not fresh:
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
    # Matched inside the database (JSON lookups work on Postgres and SQLite), not by loading every row per webhook.
    if form_id:
        row = db.execute(select(Campaign.user_id, Campaign.id).where(
            Campaign.platform == "meta", Campaign.lead_form["form_id"].as_string() == form_id).limit(1)).first()
        if row:
            return row[0], row[1]
    if page_id:
        uid = db.scalar(select(Integration.user_id).where(
            Integration.provider == "meta", Integration.meta["page_id"].as_string() == page_id).limit(1))
        if uid:
            return uid, None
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


def mark_paused(c: Campaign, now: Optional[datetime] = None) -> None:
    """Remember when a Meta campaign stopped: people who opened its form just before can still send it."""
    meta = dict((c.lead_form or {}).get("meta") or {})
    meta["paused_at"] = (now or utcnow()).isoformat()
    c.lead_form = {**(c.lead_form or {}), "meta": meta}


def recently_paused(c: Campaign, now: Optional[datetime] = None) -> bool:
    at = ((c.lead_form or {}).get("meta") or {}).get("paused_at")
    try:
        return bool(at) and (now or utcnow()) - datetime.fromisoformat(at) <= PAUSED_GRACE
    except ValueError:
        return False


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
        for c in list(db.scalars(select(Campaign).where(Campaign.platform == "meta", Campaign.status.in_(("active", "paused")),
                                                        Campaign.external_id != ""))):
            if not (c.lead_form or {}).get("form_id"):
                continue
            if c.status == "paused" and not recently_paused(c, now):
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
