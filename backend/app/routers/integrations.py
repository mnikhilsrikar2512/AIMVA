"""Connect third-party accounts.

Two connection styles:
- OAuth (meta, google, linkedin, microsoft): needs the app client id/secret in .env.
- API key (fal, netlify, vercel, cloudflare, whatsapp, twilio, github): the user pastes a token in the UI;
  it is stored Fernet-encrypted and never returned to the browser.
"""
import hmac
import logging
import secrets
import time
from typing import Optional
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import APIRouter, BackgroundTasks, Request, Depends, HTTPException
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..models import Integration, User, utcnow
from ..security import current_user, encrypt_json
from ..services import get_integration
from .. import wa_connect

log = logging.getLogger("aimva.integrations")
router = APIRouter(prefix="/api/integrations", tags=["integrations"])

OAUTH_COOKIE = "aimva_oauth"  # one-time nonce tying an OAuth connect to the browser that started it
OAUTH_TTL_S = 600

OAUTH = {
    "meta": {
        "label": "Meta (Facebook & Instagram Ads)",
        "auth_url": f"https://www.facebook.com/{settings.meta_graph_version}/dialog/oauth",
        "token_url": f"{settings.meta_graph}/oauth/access_token",
        "scope": "ads_management,ads_read,leads_retrieval,pages_show_list,pages_manage_ads,pages_read_engagement,"
                 "pages_manage_metadata,business_management,pages_manage_posts,instagram_basic,instagram_content_publish",
        "client_id": lambda: settings.meta_app_id, "client_secret": lambda: settings.meta_app_secret,
        "docs": "https://developers.facebook.com/docs/marketing-apis/get-started",
    },
    "google": {
        "label": "Google (Ads, Sheets, Business)",
        "auth_url": "https://accounts.google.com/o/oauth2/v2/auth",
        "token_url": "https://oauth2.googleapis.com/token",
        "scope": "openid email profile https://www.googleapis.com/auth/adwords https://www.googleapis.com/auth/spreadsheets",
        "extra": {"access_type": "offline", "prompt": "consent"},
        "client_id": lambda: settings.google_client_id, "client_secret": lambda: settings.google_client_secret,
        "docs": "https://developers.google.com/google-ads/api/docs/oauth/overview",
    },
    "linkedin": {
        "label": "LinkedIn (Campaign Manager)",
        "auth_url": "https://www.linkedin.com/oauth/v2/authorization",
        "token_url": "https://www.linkedin.com/oauth/v2/accessToken",
        "scope": "r_ads rw_ads r_ads_reporting r_organization_social",
        "client_id": lambda: settings.linkedin_client_id, "client_secret": lambda: settings.linkedin_client_secret,
        "docs": "https://learn.microsoft.com/en-us/linkedin/marketing/getting-started",
    },
    "microsoft": {
        "label": "Microsoft (OneDrive / Excel)",
        "auth_url": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "token_url": "https://login.microsoftonline.com/common/oauth2/v2.0/token",
        "scope": "offline_access Files.ReadWrite User.Read",
        "client_id": lambda: settings.microsoft_client_id, "client_secret": lambda: settings.microsoft_client_secret,
        "docs": "https://learn.microsoft.com/en-us/graph/auth-v2-user",
    },
}

API_KEY = {
    "fal": {"label": "fal.ai (image & video models)", "fields": ["api_key"], "docs": "https://fal.ai/dashboard/keys",
            "hints": {"api_key": "Paste the whole key, including the part after the colon (key-id:key-secret)."}},
    "gemini": {"label": "Google Gemini (AI writing)", "fields": ["api_key"], "docs": "https://aistudio.google.com/apikey",
               "hints": {"api_key": "Create a free key at aistudio.google.com/apikey. Powers AI landing pages, ad copy, voice replies and insights."}},
    # Owners see what it does, never the supplier's name or developer docs (standing rule, 2026-12-07).
    "whatsapp": {"label": "WhatsApp business number", "fields": ["access_token", "phone_number_id"], "docs": ""},
    "twilio": {"label": "Phone line for calls", "fields": ["account_sid", "auth_token", "from_number"], "docs": ""},
    "netlify": {"label": "Netlify hosting", "fields": ["api_token"], "docs": "https://app.netlify.com/user/applications#personal-access-tokens"},
    "vercel": {"label": "Vercel hosting", "fields": ["api_token"], "docs": "https://vercel.com/account/tokens"},
    "cloudflare": {"label": "Cloudflare Pages", "fields": ["api_token", "account_id"], "docs": "https://dash.cloudflare.com/profile/api-tokens"},
    "github": {"label": "GitHub Pages", "fields": ["api_token"], "docs": "https://github.com/settings/tokens"},
}
NON_SECRET = {"phone_number_id", "account_id", "from_number"}
# AIMVA's own suppliers: configured by the platform owner (or the server's .env), never shown to customers.
PLATFORM = {"fal", "gemini"}


def _is_owner(request: Request) -> bool:
    person = getattr(request.state, "person", None)
    return bool(person and (person.email or "").lower() in settings.admin_emails)


def _redirect_uri(provider: str) -> str:
    return f"{settings.public_url}/api/integrations/{provider}/callback"


@router.get("")
def list_integrations(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = {i.provider: i for i in db.scalars(select(Integration).where(Integration.user_id == user.id))}
    out = []
    owner = _is_owner(request)
    for key, p in {**OAUTH, **API_KEY}.items():
        if key in PLATFORM and not owner:
            continue
        if key == "linkedin" and not settings.feature_linkedin_ads:  # untested: hidden until switched on
            continue
        i = rows.get(key)
        out.append({
            "provider": key, "label": p["label"], "type": "oauth" if key in OAUTH else "api_key", "platform": key in PLATFORM,
            "fields": p.get("fields", []), "hints": p.get("hints", {}), "docs": p["docs"],
            "app_configured": bool(p["client_id"]()) if key in OAUTH else True,
            "connected": bool(i), "account_name": i.account_name if i else "", "meta": i.meta if i else {},
            "connected_at": i.connected_at.isoformat() if i else None,
            **({"one_tap": wa_connect.available()} if key == "whatsapp" else {}),
        })
    return out


class KeyIn(BaseModel):
    values: dict
    account_name: Optional[str] = ""


def _verify_fal(values: dict) -> None:
    """Ask fal.ai whether the key authenticates. A status lookup for a made-up request id is free:
    fal answers 401 for a bad key and 404 (not found) once the key is accepted."""
    r = httpx.get("https://queue.fal.run/fal-ai/ltx-video/requests/00000000-0000-0000-0000-000000000000/status",
                  headers={"Authorization": f"Key {values['api_key']}"}, timeout=20)
    if r.status_code in (401, 403):
        hint = "" if ":" in values["api_key"] else " It looks incomplete: fal.ai keys contain a colon (key-id:key-secret)."
        raise HTTPException(400, f"fal.ai didn't accept this key.{hint}")


def _verify_gemini(values: dict) -> None:
    """Listing models is free and needs a valid key: 200 when accepted, 400/403 for a bad key."""
    from ..services import GEMINI_API
    r = httpx.get(f"{GEMINI_API}/models", params={"pageSize": 1}, headers={"x-goog-api-key": values["api_key"]},
                  timeout=20)
    if r.status_code in (400, 401, 403):
        raise HTTPException(400, "Google didn't accept this Gemini key. Copy it again from aistudio.google.com/apikey.")


# Providers whose keys can be checked cheaply before saving.
VERIFY = {"fal": _verify_fal, "gemini": _verify_gemini}


def verify_key(provider: str, values: dict) -> None:
    fn = VERIFY.get(provider)
    if not fn:
        return
    try:
        fn(values)
    except httpx.HTTPError:
        pass  # provider unreachable: save anyway rather than block the user


def _one_project_per_number(db: Session, user: User, provider: str, values: dict) -> None:
    """A WhatsApp number belongs to one project. Messages arrive by number, so a number connected to two projects
    would put one business's chats and leads into the other one."""
    pnid = str(values.get("phone_number_id") or "").strip()
    if provider != "whatsapp" or not pnid:
        return
    for other in db.scalars(select(Integration).where(Integration.provider == "whatsapp", Integration.user_id != user.id)):
        if str((other.meta or {}).get("phone_number_id") or "") == pnid:
            raise HTTPException(409, "This WhatsApp number is already connected to another project. Each project needs "
                                     "its own number, so its chats and leads stay in that project. Disconnect it there first.")


@router.post("/{provider}/key")
def save_key(provider: str, body: KeyIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    spec = API_KEY.get(provider)
    if not spec or (provider in PLATFORM and not _is_owner(request)):
        raise HTTPException(404, "Unknown provider.")
    values = {k: str(body.values.get(k, "")).strip() for k in spec["fields"]}
    if missing := [k for k, v in values.items() if not v]:
        raise HTTPException(400, f"Missing: {', '.join(missing)}")
    verify_key(provider, values)
    _one_project_per_number(db, user, provider, values)
    integ = get_integration(db, user.id, provider) or Integration(user_id=user.id, provider=provider)
    integ.secret = encrypt_json({k: v for k, v in values.items() if k not in NON_SECRET})
    integ.meta = {k: v for k, v in values.items() if k in NON_SECRET}
    integ.account_name = body.account_name or spec["label"]
    integ.connected_at = utcnow()
    db.add(integ)
    db.commit()
    return {"ok": True}


@router.get("/ai/status")
def ai_status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Which Gemini key AI features will use for this user: their own, the server's, or none (templates)."""
    from .. import ai_registry
    own = ai_registry.user_keys_allowed() and bool(get_integration(db, user.id, "gemini"))
    on = own or ai_registry.resolve("text").live
    return {"ai": on or settings.free_ai, "full": on, "free": settings.free_ai}  # neutral: no supplier, model or key source


@router.get("/whatsapp/one-tap")
def whatsapp_one_tap(user: User = Depends(current_user)):
    """Settings asks this before showing Connect: Meta's popup settings, or available: false (manual way)."""
    return wa_connect.client_config()


class OneTapIn(BaseModel):
    code: str = Field(min_length=4, max_length=2048)
    phone_number_id: str = Field(pattern=r"^[0-9]{5,25}$")
    waba_id: str = Field(pattern=r"^[0-9]{5,25}$")
    event: str = Field("FINISH", max_length=60)


@router.post("/whatsapp/one-tap")
def whatsapp_one_tap_finish(body: OneTapIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    integ = wa_connect.finish(db, user.id, body.code, body.phone_number_id, body.waba_id, body.event)
    return {"ok": True, "number": integ.meta.get("display_phone_number", ""), "name": integ.meta.get("verified_name", "")}


@router.get("/{provider}/connect")
def oauth_start(provider: str, user: User = Depends(current_user)):
    p = OAUTH.get(provider)
    if not p or (provider == "linkedin" and not settings.feature_linkedin_ads):
        raise HTTPException(404, "Unknown provider.")
    if not p["client_id"]():
        log.warning("OAuth app for %s has no client id/secret in backend/.env", provider)
        raise HTTPException(400, f"Connecting {p['label']} isn't switched on yet. Please check back soon.")
    nonce = secrets.token_urlsafe(24)
    state = jwt.encode({"uid": user.id, "p": provider, "n": nonce,
                        "exp": int(time.time()) + OAUTH_TTL_S}, settings.secret_key, "HS256")
    params = {"client_id": p["client_id"](), "redirect_uri": _redirect_uri(provider), "response_type": "code",
              "scope": p["scope"], "state": state, **p.get("extra", {})}
    # The same nonce goes into a cookie on this browser. The callback only accepts a state whose nonce matches,
    # so a connect link someone else started can't link their ad account into your login (or yours into theirs).
    resp = JSONResponse({"url": f"{p['auth_url']}?{urlencode(params)}"})
    resp.set_cookie(OAUTH_COOKIE, nonce, max_age=OAUTH_TTL_S, httponly=True, secure=settings.cookie_secure,
                    samesite="lax", path="/api/integrations")
    return resp


@router.get("/{provider}/callback")
def oauth_callback(request: Request, provider: str, code: str = "", state: str = "", error: str = "",
                   db: Session = Depends(get_db)):
    back = f"{settings.frontend_url}/app/settings?tab=integrations"
    p = OAUTH.get(provider)
    if error or not p:
        return _oauth_done(f"{back}&error={error or 'unknown'}")
    try:
        st = jwt.decode(state, settings.secret_key, algorithms=["HS256"])
        assert st["p"] == provider
        assert hmac.compare_digest(str(st["n"]), request.cookies.get(OAUTH_COOKIE) or "")  # started in this browser
    except Exception:
        return _oauth_done(f"{back}&error=invalid_state")
    r = httpx.post(p["token_url"], data={
        "grant_type": "authorization_code", "code": code, "redirect_uri": _redirect_uri(provider),
        "client_id": p["client_id"](), "client_secret": p["client_secret"](),
    }, timeout=30)
    if r.status_code >= 400:
        return _oauth_done(f"{back}&error=token_exchange_failed")
    tokens = r.json()
    if provider == "meta":
        tokens = _meta_long_lived(tokens)
    integ = get_integration(db, st["uid"], provider) or Integration(user_id=st["uid"], provider=provider)
    integ.secret = encrypt_json(tokens)
    integ.account_name = p["label"]
    integ.connected_at = utcnow()
    db.add(integ)
    db.commit()
    if provider == "meta" and not (integ.meta or {}).get("page_id"):
        # With one Facebook Page, it is picked in the background (no question later) and its About and pictures
        # are finished; with several, the owner picks one and that fills it instead.
        from ..page_setup import queue
        queue(db, integ.user_id, "auto")
    return _oauth_done(f"{back}&connected={provider}")


def _meta_long_lived(tokens: dict) -> dict:
    """Meta's login gives a token that lasts about an hour; swap it for the 60-day one, so the lead webhook, the
    5-minute lead poll and Launch keep working after the owner closes the tab. Page tokens made from it don't expire."""
    try:
        r = httpx.get(f"{settings.meta_graph}/oauth/access_token", params={
            "grant_type": "fb_exchange_token", "client_id": settings.meta_app_id, "client_secret": settings.meta_app_secret,
            "fb_exchange_token": tokens.get("access_token", "")}, timeout=30)
    except httpx.HTTPError:
        return tokens
    if r.status_code >= 400 or not r.json().get("access_token"):
        return tokens
    return {**tokens, **r.json(), "long_lived": True}


def _oauth_done(url: str) -> RedirectResponse:
    """Back to Settings; the one-time nonce cookie is spent either way."""
    resp = RedirectResponse(url)
    resp.delete_cookie(OAUTH_COOKIE, path="/api/integrations")
    return resp


def oauth_access_token(db: Session, user_id: int, provider: str) -> Optional[str]:
    """Return a valid access token for an OAuth integration, refreshing it when expired."""
    from ..security import decrypt_json
    integ = get_integration(db, user_id, provider)
    if not integ:
        return None
    tok = decrypt_json(integ.secret)
    age = (utcnow() - integ.connected_at).total_seconds()
    if tok.get("refresh_token") and age > int(tok.get("expires_in", 3600)) - 120:
        p = OAUTH[provider]
        r = httpx.post(p["token_url"], data={
            "grant_type": "refresh_token", "refresh_token": tok["refresh_token"],
            "client_id": p["client_id"](), "client_secret": p["client_secret"](),
        }, timeout=30)
        if r.status_code < 400:
            tok = {**tok, **r.json()}
            integ.secret, integ.connected_at = encrypt_json(tok), utcnow()
            db.commit()
    return tok.get("access_token")


LOCKED_WA_META = {"phone_number_id", "waba_id", "via", "display_phone_number", "verified_name", "shared_with_app"}


class MetaIn(BaseModel):
    meta: dict


@router.patch("/{provider}/meta")
def update_meta(provider: str, body: MetaIn, bg: BackgroundTasks, user: User = Depends(current_user),
                db: Session = Depends(get_db)):
    """Non-secret per-integration settings, e.g. google {sheet_id, auto_sync}, meta {ad_account_id}."""
    integ = get_integration(db, user.id, provider)
    if not integ:
        raise HTTPException(400, "Connect this account first.")
    if provider == "whatsapp" and LOCKED_WA_META & set(body.meta):
        # The number decides whose webhook messages land where: it changes only by connecting again.
        raise HTTPException(400, "To use a different number, disconnect WhatsApp and connect again.")
    _one_project_per_number(db, user, provider, body.meta)
    integ.meta = {**(integ.meta or {}), **body.meta}
    db.commit()
    if provider == "meta" and body.meta.get("page_id"):  # finish the chosen Page's About and pictures, quietly
        from ..page_setup import queue
        queue(db, user.id, str(body.meta["page_id"]), bg)
    return {"ok": True, "meta": integ.meta}


@router.delete("/{provider}")
def disconnect(provider: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Forget the stored token, and tell Meta / Google / LinkedIn to drop AIMVA's access too (best effort)."""
    from ..account import revoke_integration
    integ = get_integration(db, user.id, provider)
    revoked = False
    if integ:
        revoked = revoke_integration(integ)
        db.delete(integ)
        db.commit()
    return {"ok": True, "revoked": revoked}
