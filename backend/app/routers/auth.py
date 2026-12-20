import hmac
import logging
import secrets
import time
from datetime import timedelta
from typing import Optional
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .. import owner_lang
from ..config import settings
from ..db import get_db
from ..mailer import send_code_email
from ..models import EmailCode, User, utcnow
from ..security import (
    clear_session, client_ip, code_matches, current_person, current_user, hash_code, hash_password, new_code,
    GOOGLE_ONLY, WORKSPACE_COOKIE, password_problem, rate_limit, session_token, set_session, verify_password, wants_token,
)
from ..workspaces import landing_workspace, role_in

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])
CODE_TTL = timedelta(minutes=10)
RESEND_COOLDOWN = timedelta(seconds=60)
MAX_CODE_ATTEMPTS = 5
MAX_FAILED_LOGINS = 8


# Version of the Terms and Privacy Policy shown at sign-up. Bump it when either
# changes materially; each user keeps the version they accepted (users.terms_version).
TERMS_VERSION = "2026-12-07"


class SignupIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str
    company: str = ""
    captcha: str = Field("", max_length=2048)  # Turnstile answer (app/captcha.py); ignored while it's off
    accept_terms: bool = False  # the unticked "I agree to the Terms and Privacy Policy" box


class EmailIn(BaseModel):
    email: EmailStr
    captcha: str = Field("", max_length=2048)  # checked on password reset only (app/captcha.py)


class VerifyIn(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6)


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ResetIn(BaseModel):
    email: EmailStr
    code: str = Field(min_length=6, max_length=6)
    password: str


class ProfileIn(BaseModel):
    name: Optional[str] = Field(default=None, max_length=120)
    company: Optional[str] = Field(default=None, max_length=160)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str


def user_out(u: User) -> dict:
    from ..staff import staff_role
    return {"staff_role": staff_role(None, u), "id": u.id, "name": u.name, "email": u.email, "company": u.company, "industry": u.industry,
            "goal": u.goal, "created_at": u.created_at.isoformat(), "is_admin": u.email.lower() in settings.admin_emails,
            "can_simulate": not settings.is_production or u.email.lower() in settings.admin_emails,
            "features": settings.features(), "reading_language": owner_lang.reading_language(u)}


def _issue_code(db: Session, user: User, purpose: str, bg: BackgroundTasks) -> dict:
    last = db.scalar(select(EmailCode).where(EmailCode.user_id == user.id, EmailCode.purpose == purpose)
                     .order_by(EmailCode.created_at.desc()))
    if last and utcnow() - last.created_at < RESEND_COOLDOWN:
        wait = int((RESEND_COOLDOWN - (utcnow() - last.created_at)).total_seconds()) + 1
        raise HTTPException(429, f"Please wait {wait}s before requesting another code.")
    db.execute(update(EmailCode).where(EmailCode.user_id == user.id, EmailCode.purpose == purpose,
                                       EmailCode.used.is_(False)).values(used=True))
    code = new_code()
    db.add(EmailCode(user_id=user.id, purpose=purpose, code_hash=hash_code(code), expires_at=utcnow() + CODE_TTL))
    db.commit()
    bg.add_task(send_code_email, user.email, user.name, code, purpose)
    out = {"ok": True, "email": user.email}
    if not settings.smtp_configured and not settings.is_production:
        out["dev_code"] = code  # dev mode only: no SMTP configured, so surface the code
    return out


def _consume_code(db: Session, user: User, purpose: str, code: str) -> None:
    rec = db.scalar(select(EmailCode).where(EmailCode.user_id == user.id, EmailCode.purpose == purpose,
                                            EmailCode.used.is_(False)).order_by(EmailCode.created_at.desc()))
    if not rec or rec.expires_at < utcnow():
        raise HTTPException(400, "Code expired. Request a new one.")
    if rec.attempts >= MAX_CODE_ATTEMPTS:
        raise HTTPException(400, "Too many wrong attempts. Request a new code.")
    if not code_matches(code, rec.code_hash):
        rec.attempts += 1
        db.commit()
        raise HTTPException(400, f"Incorrect code. {MAX_CODE_ATTEMPTS - rec.attempts} attempts left.")
    rec.used = True


def _session_reply(request: Request, user: User) -> dict:
    """The signed-in reply. The web app's session lives only in the httpOnly cookie; the mobile app (which can't use
    cookies) asks for the token with the X-AIMVA-Client: app header and sends it back as a Bearer token."""
    out = {"user": user_out(user)}
    if wants_token(request):
        out["token"] = session_token(user)
    return out


def _find(db: Session, email: str) -> Optional[User]:
    return db.scalar(select(User).where(User.email == email.lower().strip()))


@router.post("/signup")
def signup(body: SignupIn, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db)):
    rate_limit(f"signup:{client_ip(request)}", 10, 3600)
    from .. import captcha
    captcha.verify(body.captcha, client_ip(request))
    if not body.accept_terms:
        raise HTTPException(400, "Please tick the box to agree to the Terms and Privacy Policy.")
    if problem := password_problem(body.password):
        raise HTTPException(400, problem)
    email = body.email.lower().strip()
    user = _find(db, email)
    if user and user.is_verified:
        raise HTTPException(409, "An account with this email already exists. Sign in instead.")
    if user:  # unverified re-signup: refresh details and resend code
        user.name, user.company, user.password_hash = body.name.strip(), body.company.strip(), hash_password(body.password)
    else:
        user = User(name=body.name.strip(), email=email, company=body.company.strip(),
                    password_hash=hash_password(body.password))
        db.add(user)
    user.terms_version, user.terms_accepted_at = TERMS_VERSION, utcnow()
    db.commit()
    return _issue_code(db, user, "verify", bg)


@router.post("/resend-code")
def resend_code(body: EmailIn, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db)):
    rate_limit(f"resend:{client_ip(request)}", 10, 3600)
    user = _find(db, body.email)
    if not user or user.is_verified:
        return {"ok": True, "email": body.email}  # don't reveal whether the account exists
    return _issue_code(db, user, "verify", bg)


@router.post("/verify-email")
def verify_email(body: VerifyIn, request: Request, response: Response, db: Session = Depends(get_db)):
    rate_limit(f"verify:{client_ip(request)}", 30, 600)
    user = _find(db, body.email)
    if not user:
        raise HTTPException(400, "Code expired. Request a new one.")
    if user.is_verified:
        # Never sign in from this endpoint without a fresh code: it used to skip the check for verified accounts,
        # which let anyone who knew an email address take over that account.
        raise HTTPException(400, "This email is already verified. Sign in instead.")
    _consume_code(db, user, "verify", body.code)
    user.is_verified = True
    db.commit()
    set_session(response, user)
    return _session_reply(request, user)


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, bg: BackgroundTasks, db: Session = Depends(get_db)):
    rate_limit(f"login:{client_ip(request)}", 20, 300)
    user = _find(db, body.email)
    if user and user.locked_until and user.locked_until > utcnow():
        raise HTTPException(423, "Account temporarily locked after too many attempts. Try again in 15 minutes.")
    if not user or not verify_password(user.password_hash, body.password):
        if user:
            user.failed_logins += 1
            if user.failed_logins >= MAX_FAILED_LOGINS:
                user.locked_until, user.failed_logins = utcnow() + timedelta(minutes=15), 0
            db.commit()
        raise HTTPException(401, "Incorrect email or password.")
    user.failed_logins, user.locked_until = 0, None
    db.commit()
    if not user.is_verified:
        try:
            info = _issue_code(db, user, "verify", bg)
        except HTTPException:
            info = {}
        response.status_code = 403
        return {"needs_verification": True, "email": user.email, **{k: v for k, v in info.items() if k == "dev_code"}}
    set_session(response, user)
    out = _session_reply(request, user)
    out.update(_land(request, response, db, user))
    return out


def _land(request: Request, response: Response, db: Session, user: User) -> dict:
    """Where a fresh sign-in lands: "projects" with two or more open projects, else "home" (PRD P-5), opening the
    workspace the person last worked in when it isn't their own."""
    from ..projects import landing
    out = {"landing": landing(db, user)}
    if out["landing"] == "home" and not request.cookies.get(WORKSPACE_COOKIE) and (ws := landing_workspace(db, user)):
        response.set_cookie(WORKSPACE_COOKIE, str(ws.id), httponly=True, secure=settings.cookie_secure, samesite="lax",
                            max_age=settings.session_days * 86400, path="/")
        out["workspace"] = {"id": ws.id, "name": ws.company or ws.name, "role": role_in(db, user, ws.id)}
    return out


@router.post("/logout")
def logout(response: Response):
    clear_session(response)
    return {"ok": True}


@router.get("/me")
def me(request: Request, user: User = Depends(current_user)):
    """The signed-in person, plus the workspace they're working in when it's a client's."""
    person = request.state.person
    out = {"user": user_out(person)}
    if user.id != person.id:
        from ..projects import project_name  # the same name the Projects window and the switcher show
        out["workspace"] = {"id": user.id, "name": project_name(user), "role": request.state.role}
    return out


@router.post("/forgot-password")
def forgot_password(body: EmailIn, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db)):
    rate_limit(f"forgot:{client_ip(request)}", 5, 900)
    from .. import captcha
    captcha.verify(body.captcha, client_ip(request))
    user = _find(db, body.email)
    if not user:
        return {"ok": True, "email": body.email}
    return _issue_code(db, user, "reset", bg)


@router.post("/reset-password")
def reset_password(body: ResetIn, request: Request, response: Response, db: Session = Depends(get_db)):
    rate_limit(f"reset:{client_ip(request)}", 20, 900)
    if problem := password_problem(body.password):
        raise HTTPException(400, problem)
    user = _find(db, body.email)
    if not user:
        raise HTTPException(400, "Code expired. Request a new one.")
    _consume_code(db, user, "reset", body.code)
    user.password_hash = hash_password(body.password)
    user.is_verified = True  # proving inbox ownership also verifies the email
    user.token_version += 1  # sign out other sessions
    user.failed_logins, user.locked_until = 0, None
    db.commit()
    set_session(response, user)
    return _session_reply(request, user)


@router.patch("/profile")
def update_profile(body: ProfileIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Your name always belongs to you. The company is the business you're working in: your own, or the client
    workspace you switched to (only its owner or an admin may rename that)."""
    person = db.get(User, request.state.person.id)
    if body.name is not None and body.name.strip():
        person.name = body.name.strip()
    if body.company is not None:
        company = body.company.strip()
        if user.id == person.id:
            person.company = company
        elif company != (user.company or user.name):
            if request.state.role not in ("owner", "admin"):
                raise HTTPException(403, "Only the workspace's owner or an admin can rename it.")
            if len(company) < 2:
                raise HTTPException(400, "Give the business a name.")
            ws = db.get(User, user.id)
            ws.company = ws.name = company
    db.commit()
    out = {"user": user_out(person)}
    if user.id != person.id:
        ws = db.get(User, user.id)
        out["workspace"] = {"id": ws.id, "name": ws.company or ws.name, "role": request.state.role}
    return out


class ReadingIn(BaseModel):
    language: str


@router.put("/reading-language")
def reading_language(body: ReadingIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The language this person reads customers' words in: their own language or English (owner rule 2026-12-20)."""
    person = db.get(User, request.state.person.id)
    try:
        owner_lang.set_reading_language(person, body.language)
    except ValueError:
        raise HTTPException(400, "Pick English, Hindi, Telugu or Tamil.")
    db.commit()
    return {"user": user_out(person)}


class TranslateIn(BaseModel):
    texts: list[str] = Field(max_length=60)


@router.post("/translations")
def translations(body: TranslateIn, request: Request, bg: BackgroundTasks, user: User = Depends(current_user),
                 db: Session = Depends(get_db)):
    """Customers' words opened on screen (a call's word-for-word conversation) in this person's reading language:
    what's ready now, and whether more is on its way (look again in a few seconds)."""
    rate_limit(f"translations:{user.id}", 120, 3600)
    texts = [t[:2000] for t in body.texts if t and t.strip()]
    lang = owner_lang.reading_language(request.state.person)
    have = owner_lang.shown(db, bg, user.id, lang, texts)
    return {"translations": have, "pending": bool(owner_lang.pending(texts, have, lang))}


@router.post("/change-password")
def change_password(body: ChangePasswordIn, request: Request, response: Response, user: User = Depends(current_person),
                    db: Session = Depends(get_db)):
    if not verify_password(user.password_hash, body.current_password):
        raise HTTPException(400, "Current password is incorrect.")
    if problem := password_problem(body.new_password):
        raise HTTPException(400, problem)
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1
    db.merge(user)
    db.commit()
    set_session(response, user)
    return {"ok": True, **({"token": session_token(user)} if wants_token(request) else {})}  # old tokens stop working


# ---- Continue with Google -------------------------------------------------
# Server-side OAuth (authorization code flow). The browser only ever sees Google's sign-in page and our own
# redirects: the client id and secret stay in backend/.env, and the button is a plain link to /google/start.
GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_ISSUERS = {"https://accounts.google.com", "accounts.google.com"}
GOOGLE_COOKIE = "aimva_google"
GOOGLE_TTL_S = 600
# Google owns these addresses outright, so its "verified" means the person holds the inbox today. For any other
# address Google only checked it once, when the Google account was made, so it may not open an existing account.
GOOGLE_OWNED_DOMAINS = {"gmail.com", "googlemail.com"}


def google_enabled() -> bool:
    return bool(settings.google_signin_client_id and settings.google_signin_client_secret)


def _google_redirect_uri() -> str:
    return f"{settings.public_url.rstrip('/')}/api/auth/google/callback"


def _google_back(path: str, error: str = "") -> RedirectResponse:
    url = f"{settings.frontend_url.rstrip('/')}{path}"
    if error:
        url += f"?google_error={error}"
    resp = RedirectResponse(url, status_code=303)
    resp.delete_cookie(GOOGLE_COOKIE, path="/api/auth/google")  # the one-time nonce is spent either way
    return resp


@router.get("/captcha")
def captcha_status():
    """The bot check's public site key, or "" while it's switched off."""
    from .. import captcha
    return {"site_key": captcha.site_key() if captcha.enabled() else ""}


@router.get("/google")
def google_status():
    """Whether to show the button. Says nothing else about the setup."""
    return {"enabled": google_enabled()}


@router.get("/google/start")
def google_start(request: Request):
    if not google_enabled():
        log.warning("Google sign-in clicked but GOOGLE_SIGNIN_CLIENT_ID/SECRET (or GOOGLE_CLIENT_ID/SECRET) are empty")
        return _google_back("/login", "off")
    rate_limit(f"google:{client_ip(request)}", 30, 600)
    nonce = secrets.token_urlsafe(24)
    state = jwt.encode({"p": "google-signin", "n": nonce, "exp": int(time.time()) + GOOGLE_TTL_S},
                       settings.secret_key, "HS256")
    params = {"client_id": settings.google_signin_client_id, "redirect_uri": _google_redirect_uri(),
              "response_type": "code", "scope": "openid email profile", "state": state, "nonce": nonce,
              "prompt": "select_account"}
    resp = RedirectResponse(f"{GOOGLE_AUTH_URL}?{urlencode(params)}", status_code=303)
    # Same nonce in a cookie on this browser: a callback link someone else started can't sign you into their
    # account (login CSRF), and the nonce inside Google's ID token ties that token to this very request.
    resp.set_cookie(GOOGLE_COOKIE, nonce, max_age=GOOGLE_TTL_S, httponly=True, secure=settings.cookie_secure,
                    samesite="lax", path="/api/auth/google")
    return resp


def _google_identity(code: str, nonce: str) -> dict:
    """Swap the code for Google's ID token and check it. The token comes straight from Google's token endpoint over
    TLS, which OpenID Connect (Core 3.1.3.7) accepts in place of checking its signature; issuer, audience, expiry
    and nonce are still checked."""
    r = httpx.post(GOOGLE_TOKEN_URL, data={
        "grant_type": "authorization_code", "code": code, "redirect_uri": _google_redirect_uri(),
        "client_id": settings.google_signin_client_id, "client_secret": settings.google_signin_client_secret,
    }, timeout=20)
    if r.status_code >= 400:
        log.warning("Google sign-in token exchange failed: %s %s", r.status_code, r.text[:300])
        raise ValueError("exchange")
    claims = jwt.decode(r.json()["id_token"], options={"verify_signature": False, "verify_aud": False})
    if claims.get("iss") not in GOOGLE_ISSUERS or claims.get("aud") != settings.google_signin_client_id:
        raise ValueError("claims")
    if int(claims.get("exp", 0)) < time.time() or not hmac.compare_digest(str(claims.get("nonce", "")), nonce):
        raise ValueError("claims")
    return claims


@router.get("/google/callback")
def google_callback(request: Request, code: str = "", state: str = "", error: str = "", db: Session = Depends(get_db)):
    if error:  # the person closed Google's page or said no
        return _google_back("/login", "cancelled" if error == "access_denied" else "failed")
    try:
        st = jwt.decode(state, settings.secret_key, algorithms=["HS256"])
        cookie = request.cookies.get(GOOGLE_COOKIE) or ""
        if st.get("p") != "google-signin" or not cookie or not hmac.compare_digest(str(st.get("n")), cookie):
            raise ValueError
    except Exception:
        return _google_back("/login", "expired")
    try:
        claims = _google_identity(code, st["n"])
    except Exception:
        return _google_back("/login", "failed")
    email = str(claims.get("email") or "").lower().strip()
    if not email or claims.get("email_verified") not in (True, "true"):
        return _google_back("/login", "unverified")
    google_owned = email.rsplit("@", 1)[-1] in GOOGLE_OWNED_DOMAINS or bool(claims.get("hd"))
    user = _find(db, email)
    is_new = user is None
    if user and user.kind != "person":
        return _google_back("/login", "failed")
    if user and not google_owned:
        # Someone could have made a Google account on this address years ago and lost the inbox since.
        return _google_back("/login", "use_password")
    if user and user.locked_until and user.locked_until > utcnow():
        return _google_back("/login", "locked")
    name = (str(claims.get("name") or "").strip() or email.split("@")[0])[:120]
    if is_new:
        # No password yet; "Forgot password" sets a real one later if they want it.
        # Google's button sits under the same "you agree to the Terms" notice, so that click is the acceptance.
        user = User(name=name, email=email, company="", password_hash=GOOGLE_ONLY,
                    is_verified=True, terms_version=TERMS_VERSION, terms_accepted_at=utcnow())
        db.add(user)
    elif not user.is_verified:
        # An unverified sign-up for this address was never proven, so whoever made it doesn't get to keep it: the
        # inbox owner takes it over and the password set by that sign-up stops working.
        user.name = name
        user.password_hash = GOOGLE_ONLY
        user.is_verified = True
        user.token_version += 1
        is_new = not user.industry
    user.failed_logins, user.locked_until = 0, None
    db.commit()
    db.refresh(user)
    # A new account starts with its idea (/start), exactly like the email sign-up; everyone else lands as on login.
    resp = _google_back("/start")
    if not is_new:
        land = _land(request, resp, db, user)
        resp.headers["location"] = f"{settings.frontend_url.rstrip('/')}" + ("/app/projects" if land["landing"] == "projects" else "/app")
    set_session(resp, user)
    return resp
