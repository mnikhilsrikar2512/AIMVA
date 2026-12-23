"""Ad campaigns across Meta, Google and LinkedIn.

Campaigns are drafted in AIMVA. Publishing to Meta uses the Marketing API (Graph v21) with the
connected account; Google Ads and LinkedIn go through app/ad_platforms.py, which needs approved
developer access on those platforms. Every platform gets the campaign paused: AIMVA never starts spending.
"""
import logging
from typing import Literal, Optional

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..provider_errors import refused
from ..db import get_db
from ..models import Campaign, User
from ..security import current_user
from ..services import get_integration
from .integrations import oauth_access_token
from .leads import create_lead

router = APIRouter(prefix="/api/campaigns", tags=["campaigns"])
log = logging.getLogger("aimva.campaigns")
GRAPH = settings.meta_graph
PLATFORMS = ("meta", "google", "linkedin", "other")  # other: offline, influencer, YouTube… (results entered by hand)


def record_stat(db: Session, c: Campaign, source: str = "manual", day: Optional[str] = None) -> None:
    """Snapshot the campaign's cumulative totals for a day, so periods and trends can be worked out later.
    The day is the business's local day, the same one spend_today reads."""
    from ..lead_quality import local_today
    from ..models import CampaignStat
    day = day or local_today()
    st = db.scalar(select(CampaignStat).where(CampaignStat.campaign_id == c.id, CampaignStat.day == day))
    if not st:
        st = CampaignStat(campaign_id=c.id, day=day)
        db.add(st)
    st.spend, st.impressions, st.clicks, st.source = c.spend, c.impressions, c.clicks, source


NOT_YET = "This ad platform isn't available yet. Meta ads (Facebook and Instagram) are ready to use."


def _platform_on(platform: str) -> None:
    """Google Ads and LinkedIn stay switched off until they are tested live (settings.feature_*)."""
    if platform not in settings.ad_platforms():
        raise HTTPException(409, NOT_YET)


def campaign_out(c: Campaign) -> dict:
    ctr = round(c.clicks / c.impressions * 100, 2) if c.impressions else 0
    return {"id": c.id, "platform": c.platform, "name": c.name, "objective": c.objective,
            "daily_budget": c.daily_budget, "status": c.status, "creative": c.creative, "targeting": c.targeting,
            "lead_form": c.lead_form, "external_id": c.external_id, "spend": c.spend, "product_id": c.product_id, "started_on": c.started_on,
            "impressions": c.impressions, "clicks": c.clicks, "ctr": ctr, "created_at": c.created_at.isoformat(),
            "meta_health": ((c.lead_form or {}).get("meta") or {}).get("health"),
            "meta_notes": ((c.lead_form or {}).get("meta") or {}).get("notes") or [],
            "shown": shown_on_meta(c) if c.platform == "meta" else None}


BUTTON = {"GET_QUOTE": "Get quote", "APPLY_NOW": "Apply now", "SUBSCRIBE": "Subscribe", "DOWNLOAD": "Download",
          "GET_OFFER": "Get offer", "BOOK_NOW": "Book now", "SIGN_UP": "Sign up", "CONTACT_US": "Contact us",
          "SHOP_NOW": "Shop now", "LEARN_MORE": "Learn more", "WHATSAPP_MESSAGE": "Send WhatsApp message"}


def shown_on_meta(c: Campaign) -> dict:
    """The headline, text and button exactly as the Meta ad carries them (hashtags added, the button Meta allows for
    this kind of ad), so the preview matches what people will see."""
    from .. import meta_ads
    from ..hashtags import with_tags
    cr = c.creative or {}
    return {"headline": str(cr.get("headline") or c.name)[:255],
            "text": with_tags(str(cr.get("text") or ""), cr.get("hashtags"))[:2000],
            "button": BUTTON.get(meta_ads.cta_type(cr.get("cta", ""), meta_ads.destination(c)), "Learn more")}


class CampaignIn(BaseModel):
    platform: str
    name: str = Field(min_length=2, max_length=200)
    objective: str = "leads"
    daily_budget: float = Field(0, ge=0)
    creative: dict = {}   # {headline, text, image_url, cta}
    targeting: dict = {}  # {locations, age_min, age_max, interests}
    lead_form: dict = {}  # {fields: [...], privacy_url, thank_you}
    product_id: Optional[int] = None


def _check_product(db: Session, user: User, product_id: Optional[int]) -> None:
    from ..models import Product
    if product_id is not None:
        p = db.get(Product, product_id)
        if not p or p.user_id != user.id:
            raise HTTPException(404, "Product not found.")


def _own(db: Session, user: User, cid: int) -> Campaign:
    c = db.get(Campaign, cid)
    if not c or c.user_id != user.id:
        raise HTTPException(404, "Campaign not found.")
    return c


@router.get("")
def list_campaigns(platform: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Campaign).where(Campaign.user_id == user.id).order_by(Campaign.created_at.desc())
    if platform:
        q = q.where(Campaign.platform == platform)
    return [campaign_out(c) for c in db.scalars(q)]


@router.post("")
def create_campaign(body: CampaignIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.platform in PLATFORMS:
        _platform_on(body.platform)
    if body.platform not in PLATFORMS:
        raise HTTPException(400, "Platform must be meta, google, linkedin or other.")
    _check_product(db, user, body.product_id)
    c = Campaign(user_id=user.id, **body.model_dump())
    _tags(c, user)  # filled now so the owner sees them on the Ads page and can change them if they like
    db.add(c)
    db.commit()
    return campaign_out(c)


def _tags(c: Campaign, user: User) -> None:
    from .. import hashtags
    from ..made import _profile
    hashtags.fill(c, f"{user.industry or ''} {_profile(user).get('industry', '')}".strip())


class CampaignPatch(BaseModel):
    name: Optional[str] = None
    daily_budget: Optional[float] = None
    status: Optional[Literal["draft", "active", "paused"]] = None
    creative: Optional[dict] = None
    targeting: Optional[dict] = None
    lead_form: Optional[dict] = None
    product_id: Optional[int] = Field(None, ge=0)  # 0 = unassign


LIVE_FIXED = ("This ad is already on Meta, and Meta doesn't take changes to a running ad's words, picture, audience "
              "or form from here, so they wouldn't reach it. The budget can still change. For other changes, pause "
              "this one and make a new campaign.")
_FORM_KEYS = ("fields", "privacy_url", "thank_you", "higher_intent", "call_back", "locale")


def live_on_meta(c: Campaign) -> bool:
    return bool(c.external_id) and c.platform == "meta"


def fixed_part(c: Campaign) -> dict:
    """What a launched Meta ad was made from and AIMVA can't send again: words, picture, audience, form, goal."""
    lf = c.lead_form or {}
    return {"creative": c.creative or {}, "targeting": c.targeting or {}, "objective": c.objective,
            "form": {k: lf.get(k) for k in _FORM_KEYS}}


def put_back(c: Campaign, before: dict) -> None:
    c.creative, c.targeting, c.objective = before["creative"], before["targeting"], before["objective"]
    c.lead_form = {**(c.lead_form or {}), **before["form"]}


def send_budget(db: Session, user: User, c: Campaign, before_budget: float) -> None:
    """A launched Meta campaign's new budget goes to its ad set, or the change is refused (AIMVA mustn't show a budget
    Meta isn't spending). Callers roll back on the HTTPException."""
    if not live_on_meta(c) or c.daily_budget == before_budget:
        return
    from .. import meta_ads
    if c.daily_budget <= 0:
        raise HTTPException(400, "A running ad needs a daily budget. To stop spending, pause it instead.")
    try:
        meta_ads.set_budget(c, oauth_access_token(db, user.id, "meta"))
    except meta_ads.MetaError as e:
        raise HTTPException(502, f"{e} Your budget stays as it was.")


def _meta_status(token: str, c: Campaign, status: str) -> bool:
    try:
        r = httpx.post(f"{GRAPH}/{c.external_id}", data={"status": status.upper(), "access_token": token}, timeout=30)
    except httpx.HTTPError:
        return False
    return r.status_code < 400


@router.patch("/{cid}")
def update_campaign(cid: int, body: CampaignPatch, user: User = Depends(current_user), db: Session = Depends(get_db),
                    req: Request = None, bg: BackgroundTasks = None):  # positional callers (command, actions) pass 4
    from .. import made
    c = _own(db, user, cid)
    was_live = c.status == "active"
    before = made.snapshot("campaign", c)
    before_budget, before_fixed = c.daily_budget, fixed_part(c)
    changes = body.model_dump(exclude_none=True)
    if "product_id" in changes:
        changes["product_id"] = changes["product_id"] or None
        _check_product(db, user, changes["product_id"])
    if changes.get("daily_budget") is not None and changes["daily_budget"] < 0:
        raise HTTPException(400, "Budget can't be negative.")
    if "lead_form" in changes:
        from ..meta_ads import keep_ids
        changes["lead_form"] = keep_ids(c.lead_form, changes["lead_form"])
    for k, v in changes.items():
        setattr(c, k, v)
    if live_on_meta(c) and fixed_part(c) != before_fixed:
        db.rollback()
        raise HTTPException(409, LIVE_FIXED)
    try:
        send_budget(db, user, c, before_budget)
    except HTTPException:
        db.rollback()
        raise
    if live_on_meta(c) and body.status in ("active", "paused"):
        if not _meta_status(oauth_access_token(db, user.id, "meta"), c, body.status):
            db.rollback()  # before: ignored, so AIMVA said "paused" while Meta kept spending
            raise HTTPException(502, "Meta didn't accept the change. Try again, or change it in Meta Ads Manager.")
        from ..meta_health import after_switch
        after_switch(c, body.status)
        if body.status == "paused":
            from ..meta_leads import mark_paused
            mark_paused(c)
    elif c.external_id and c.platform in ("google", "linkedin") and body.status in ("active", "paused"):
        _platform_on(c.platform)
        from .. import ad_platforms
        set_status = ad_platforms.google_set_status if c.platform == "google" else ad_platforms.linkedin_set_status
        set_status(db, c, oauth_access_token(db, user.id, c.platform), body.status)
    if made.snapshot("campaign", c) != before:  # a hand edit is a version in the changes panel too
        made.record(db, "campaign", c, getattr(getattr(getattr(req, "state", None), "person", None), "id", None), note="Edited by hand")
    db.commit()
    if body.status == "active" and not was_live and live_on_meta(c):
        # Launch confirmation with what Meta really charges (owner pilot rule 2026-12-22, design.md 12.1a).
        from .. import jobs
        from ..models import utcnow
        jobs.start(bg, db, "meta_launched", {"campaign_id": c.id}, user_id=user.id,
                   key=f"meta_launched:{c.id}:{utcnow():%Y%m%d%H%M}", max_attempts=2)
    return campaign_out(c)


@router.delete("/{cid}")
def delete_campaign(cid: int, force: bool = False, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Pause it on the ad platform first: a deleted row can't pause a campaign that keeps spending.
    force=true deletes it anyway (the owner has stopped it on the platform themselves)."""
    from ..teardown import pause_campaign
    c = _own(db, user, cid)
    if not pause_campaign(db, c) and not force:
        db.rollback()
        raise HTTPException(409, "Couldn't pause this campaign on the ad platform, so it may still be spending. "
                                 "Pause it there, then delete it here.")
    db.delete(c)
    db.commit()
    return {"ok": True}


@router.get("/meta/ad-accounts")
def meta_ad_accounts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    token = oauth_access_token(db, user.id, "meta")
    if not token:
        raise HTTPException(400, "Connect your Meta account first.")
    r = httpx.get(f"{GRAPH}/me/adaccounts", params={"fields": "id,name,currency,account_status", "access_token": token}, timeout=30)
    if r.status_code >= 400:
        raise refused("Meta", r)
    return r.json().get("data", [])


@router.get("/meta/ready")
def meta_ready(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """What Launch still needs on Meta, so the owner finishes it inside the Launch step: the login, an ad account,
    a Facebook page and a payment method (design.md 12.1). payment is None when Meta doesn't say."""
    from .. import meta_ads
    integ = get_integration(db, user.id, "meta")
    token = oauth_access_token(db, user.id, "meta") if integ and integ.secret else None
    meta = (integ.meta or {}) if integ else {}
    from .. import meta_setup
    out = {"connected": bool(token), "ad_account": meta.get("ad_account_id"), "page": meta.get("page_name") or meta.get("page_id"),
           "payment": None, "billing_url": None, "lead_terms": None, "lead_terms_url": None,
           # one pop-up login: AIMVA is still making the ad account / pixel in the background
           "setting_up": bool(token and meta.get("token_kind") == "system_user" and not meta.get("setup_done_at")),
           "problem": meta.get("setup_problem") or None}
    if token and out["ad_account"]:
        out["payment"] = meta_ads.has_payment(token, out["ad_account"])
        out["billing_url"] = meta_ads.billing_url(out["ad_account"], meta.get("business_id") or "")
    if token and meta.get("page_id"):
        out["lead_terms"] = meta_setup.leadgen_terms(token, str(meta["page_id"]))
        out["lead_terms_url"] = meta_setup.leadgen_terms_url(str(meta["page_id"]))
    return out


@router.post("/{cid}/publish")
def publish(cid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from ..workspaces import require_approved
    c = _own(db, user, cid)
    require_approved(db, user, "campaign", c.id)
    if c.platform == "other":
        raise HTTPException(400, "This campaign runs outside AIMVA. Mark it active and enter its results by hand.")
    if not c.external_id:  # hashtags and search words come from the business itself; the owner isn't asked
        _tags(c, user)
    if c.platform != "meta":
        _platform_on(c.platform)
        from .. import ad_platforms
        label = "Google Ads" if c.platform == "google" else "LinkedIn Campaign Manager"
        if not get_integration(db, user.id, c.platform):
            raise HTTPException(400, f"Connect your {label} account in Settings → Integrations first.")
        if c.external_id:
            raise HTTPException(400, "This campaign is already published.")
        publish_to = ad_platforms.google_publish if c.platform == "google" else ad_platforms.linkedin_publish
        publish_to(db, c, oauth_access_token(db, user.id, c.platform))
        db.commit()
        return campaign_out(c)
    from .. import meta_ads
    if c.external_id:
        raise HTTPException(400, "This campaign is already published.")
    token = oauth_access_token(db, user.id, "meta")
    integ = get_integration(db, user.id, "meta")
    account = (integ.meta or {}).get("ad_account_id") if integ else None
    if not token or not integ:
        raise HTTPException(400, "Connect your Meta account first, in Settings → Integrations.")
    if not account:  # one usable ad account: use it, with no question; several: the owner picks
        only = meta_ads.only_ad_account(token)
        if not only:
            raise HTTPException(400, "Choose which Meta ad account the ad runs from first, from ⋯ → Choose the ad account.")
        account = str(only["id"])
        integ.meta = {**(integ.meta or {}), "ad_account_id": account, "currency": str(only.get("currency") or "INR").upper()}
        db.commit()
    acct = meta_ads.Account(token=token, ad_account=account, page_id=_meta_page(db, integ, token),
                            currency=(integ.meta or {}).get("currency") or "INR", privacy_url=_privacy(db, user))
    from ..made import _profile
    acct.special = meta_ads.special_category(c, f"{user.industry or ''} {_profile(user).get('industry', '')}")
    try:
        ids = meta_ads.publish(c, acct)
    except meta_ads.MetaError as e:
        db.commit()  # keep what Meta already made, so pressing Launch again carries on from there
        raise HTTPException(e.status, str(e))
    c.external_id, c.status = ids["campaign_id"], "paused"
    db.commit()
    return {**campaign_out(c), "notes": acct.notes}


def _privacy(db: Session, user: User) -> str:
    """The privacy notice AIMVA serves for the owner's newest published page (Meta lead forms must link one)."""
    from ..models import Site
    s = db.scalar(select(Site).where(Site.user_id == user.id, Site.published.is_(True)).order_by(Site.id.desc()))
    return f"{settings.public_url}/s/{s.slug}/privacy" if s else ""


def _meta_page(db: Session, integ, token: str) -> str:
    """The Facebook page the ads run from: the one the owner chose, else their only page (remembered)."""
    from .. import meta_ads
    chosen = str((integ.meta or {}).get("page_id") or "")
    if chosen:
        return chosen
    try:
        found = meta_ads.pages(token)
    except meta_ads.MetaError as e:
        raise HTTPException(e.status, str(e))
    if not found:
        raise HTTPException(400, "Meta ads run from a Facebook page, and this Meta login has none. Create a page for "
                                 "your business on Facebook, then press Launch again.")
    if len(found) > 1:
        raise HTTPException(400, "Choose which Facebook page the ad runs from first, from ⋯ → Choose the Facebook page.")
    integ.meta = {**(integ.meta or {}), "page_id": found[0]["id"], "page_name": found[0]["name"]}
    from ..page_setup import queue
    queue(db, integ.user_id, found[0]["id"])  # commits; the job fills the Page's empty About and pictures
    return found[0]["id"]


@router.get("/meta/pages")
def meta_pages(user: User = Depends(current_user), db: Session = Depends(get_db)):
    from .. import meta_ads
    token = oauth_access_token(db, user.id, "meta")
    if not token:
        raise HTTPException(400, "Connect your Meta account first.")
    try:
        return meta_ads.pages(token)
    except meta_ads.MetaError as e:
        raise HTTPException(e.status, str(e))


def pull_insights(db: Session, c: Campaign, token: str) -> bool:
    """Running totals (spend, impressions, clicks) from Meta, saved as today's snapshot. False if Meta didn't answer.
    Used by the Sync button and every few hours by the Autopilot's watch (agents/watch.py)."""
    r = httpx.get(f"{GRAPH}/{c.external_id}/insights",
                  params={"fields": "spend,impressions,clicks", "date_preset": "maximum", "access_token": token}, timeout=30)
    rows = r.json().get("data", []) if r.status_code < 400 else []
    if not rows:
        return r.status_code < 400  # no rows yet = the ad hasn't delivered; that's an answer too
    c.spend, c.impressions, c.clicks = float(rows[0].get("spend", 0)), int(rows[0].get("impressions", 0)), int(rows[0].get("clicks", 0))
    record_stat(db, c, "meta")
    if ((c.lead_form or {}).get("meta") or {}).get("variants"):
        variant_results(c, token)
    return True


LEAD_ACTIONS = ("lead", "onsite_conversion.lead_grouped", "onsite_conversion.messaging_conversation_started_7d")


def variant_results(c: Campaign, token: str) -> None:
    """For an ad with several headlines/pictures (meta_ads._variants): results per headline and per picture, so the
    owner sees which one brings leads. Saved in lead_form["variant_results"]; a failed call keeps the last ones."""
    out = {}
    for kind, breakdown, key in (("headlines", "title_asset", "text"), ("images", "image_asset", "url")):
        r = httpx.get(f"{GRAPH}/{c.external_id}/insights", timeout=30, params={
            "fields": "spend,impressions,clicks,actions", "breakdowns": breakdown, "date_preset": "maximum", "access_token": token})
        if r.status_code >= 400:
            return
        rows = []
        for row in r.json().get("data", []):
            asset = row.get(breakdown) or {}
            leads = sum(int(float(a.get("value", 0))) for a in row.get("actions") or [] if a.get("action_type") in LEAD_ACTIONS)
            rows.append({key: str(asset.get(key) or asset.get("name") or asset.get("hash") or "")[:300],
                         "spend": float(row.get("spend", 0)), "impressions": int(row.get("impressions", 0)),
                         "clicks": int(row.get("clicks", 0)), "leads": leads})
        out[kind] = sorted(rows, key=lambda x: (-x["leads"], -x["clicks"]))
    c.lead_form = {**(c.lead_form or {}), "variant_results": out}


@router.post("/{cid}/sync")
def sync_insights(cid: int, bg: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Pull spend/impressions/clicks and (if a lead form id is set) new leads from Meta."""
    c = _own(db, user, cid)
    if c.platform in ("google", "linkedin") and c.external_id:
        _platform_on(c.platform)
        from .. import ad_platforms
        sync = ad_platforms.google_sync if c.platform == "google" else ad_platforms.linkedin_sync
        sync(db, c, oauth_access_token(db, user.id, c.platform))
        record_stat(db, c, c.platform)
        db.commit()
        return {**campaign_out(c), "new_leads": 0}
    if c.platform != "meta" or not c.external_id:
        raise HTTPException(400, "Publish this campaign first; campaigns run outside AIMVA take their results by hand.")
    token = oauth_access_token(db, user.id, "meta")
    if pull_insights(db, c, token):
        from ..agents.watch import _mark_pulled
        from ..models import utcnow
        _mark_pulled(c, utcnow())
    from .. import meta_ads, meta_health
    try:  # rejected, out of funds, paused in Ads Manager: shown on the campaign instead of a quiet "active"
        meta_health.sync_status(db, c, token)
    except meta_ads.MetaError as e:
        log.warning("Meta status check for campaign %s failed: %s", c.id, e)
    from ..meta_leads import import_form
    new = import_form(db, c, token, bg)  # only leads not imported before (by webhook, poll or an earlier sync)
    db.commit()
    return {**campaign_out(c), "new_leads": new}


class TranslateIn(BaseModel):
    language: str = Field(min_length=2, max_length=8)


@router.post("/{cid}/translate")
def translate_campaign(cid: int, body: TranslateIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A draft copy of the ad in another language (owner, 2026-12-03): same audience, budget and picture, the words in
    Telugu, Hindi, Tamil... Nothing is spent until it is launched; the original is untouched."""
    from .. import translate as T
    from ..security import rate_limit
    from .providers import writer
    rate_limit(f"camp-translate:{user.id}", 10, 600)
    if body.language not in T.LANGUAGES:
        raise HTTPException(400, "Pick one of the listed languages.")
    src = db.get(Campaign, cid)
    if not src or src.user_id != user.id:
        raise HTTPException(404, "Campaign not found.")
    cr = dict(src.creative or {})
    keys = [k for k in ("headline", "text", "description") if isinstance(cr.get(k), str) and cr[k].strip()]
    if not keys:
        raise HTTPException(400, "This ad has no words to translate yet. Write the headline or text first.")
    done = T.translate_texts(writer(db, user.id, "auto", agent="copywriter"), [cr[k] for k in keys], body.language)
    if not done:
        raise HTTPException(502, "The translation didn't come out right. Please try again.")
    cr.update(dict(zip(keys, done)))
    lang = T.LANGUAGES[body.language]
    c = Campaign(user_id=user.id, platform=src.platform, name=f"{src.name} ({lang})"[:200], objective=src.objective,
                 daily_budget=src.daily_budget, creative=cr, targeting=dict(src.targeting or {}), lead_form=_fresh_form(src.lead_form),
                 product_id=src.product_id)
    db.add(c)
    db.commit()
    return campaign_out(c)


def _fresh_form(lf: Optional[dict]) -> dict:
    """A copy's lead form: the questions, never the original's Meta ids. A copy that kept them would "launch" by
    reusing the original's live campaign, and take its leads."""
    return {k: v for k, v in (lf or {}).items() if k not in ("meta", "form_id", "variant_results")}
