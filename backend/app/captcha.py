"""Bot check (Cloudflare Turnstile) on sign-up, password reset and the public booking page.

Dormant until TURNSTILE_SITE_KEY and TURNSTILE_SECRET_KEY are set in backend/.env: then the app shows the check
(usually invisible: most people never see a puzzle) and the server refuses a form without a valid answer.
Turnstile is free, asks no personal data and sets no tracking cookies.

Landing-page lead forms are not covered: they run in a sandboxed page that Turnstile can't load in. They have a
hidden honeypot field, an instant-submit trap (app/routers/sites.py), per-visitor and per-number limits, and the
junk-lead shield (app/lead_quality.py).
"""
import logging
import os

import httpx
from fastapi import HTTPException

log = logging.getLogger("aimva.captcha")
VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
FAILED = "Please tick the “I'm not a robot” check and try again."


def site_key() -> str:
    return os.getenv("TURNSTILE_SITE_KEY", "").strip()


def enabled() -> bool:
    return bool(site_key() and os.getenv("TURNSTILE_SECRET_KEY", "").strip())


def verify(token: str, ip: str = "") -> None:
    """Raise 400 unless Turnstile accepts the token. Does nothing while the check is switched off."""
    if not enabled():
        return
    if not token:
        raise HTTPException(400, FAILED)
    try:
        r = httpx.post(VERIFY_URL, timeout=10, data={"secret": os.getenv("TURNSTILE_SECRET_KEY", "").strip(),
                                                     "response": token[:2048], **({"remoteip": ip} if ip else {})})
        ok = r.status_code == 200 and bool(r.json().get("success"))
    except (httpx.HTTPError, ValueError):
        # Cloudflare unreachable: let the person through rather than lock everyone out; rate limits still apply.
        log.warning("captcha check unreachable; allowing this request", exc_info=True)
        return
    if not ok:
        raise HTTPException(400, FAILED)
