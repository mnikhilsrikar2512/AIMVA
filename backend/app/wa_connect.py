"""One-tap WhatsApp connect (Meta Embedded Signup).

The owner taps Connect, signs in to Facebook in Meta's own popup, picks or adds a number, and is done: no tokens to copy.
The browser gets a one-time `code` plus the chosen phone number id and WhatsApp Business account id from Meta's popup;
the server swaps the code for a business token, checks that token really reaches that number, subscribes AIMVA's app to
the account's messages, registers the number for the Cloud API and saves it as the owner's "whatsapp" integration.
Sending and the webhook then work exactly as for a pasted token (routers/whatsapp.py).

Dormant until the server has META_APP_ID, META_APP_SECRET and META_WA_CONFIG_ID (docs/WHATSAPP_CONNECT.md): until then
the connect route says it isn't available and Settings keeps the manual way.
"""
import logging
import secrets

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import Integration, utcnow
from .provider_errors import refused
from .security import decrypt_json, encrypt_json
from .services import get_integration

log = logging.getLogger("aimva.wa_connect")
TIMEOUT = 30
LABEL = "WhatsApp"
# What Meta's popup reports when it closes (window "message" event, type WA_EMBEDDED_SIGNUP).
FINISHED = {"FINISH", "FINISH_WHATSAPP_BUSINESS_APP_ONBOARDING"}
# The number stays in the WhatsApp Business app on the owner's phone (coexistence): Meta registers it itself and
# a /register call would fail or log the phone out, so it is skipped.
SHARED_WITH_APP = "FINISH_WHATSAPP_BUSINESS_APP_ONBOARDING"


def available() -> bool:
    return bool(settings.meta_app_id and settings.meta_app_secret and settings.meta_wa_config_id)


def client_config() -> dict:
    """What the browser needs to open Meta's popup. Nothing secret: the app id and config id are public by design."""
    if not available():
        return {"available": False}
    return {"available": True, "app_id": settings.meta_app_id, "config_id": settings.meta_wa_config_id,
            "graph_version": settings.meta_graph_version, "feature_type": settings.meta_wa_feature_type}


def _graph(method: str, path: str, token: str, **kw) -> httpx.Response:
    return httpx.request(method, f"{settings.meta_graph}/{path}", headers={"Authorization": f"Bearer {token}"},
                         timeout=TIMEOUT, **kw)


def _exchange(code: str) -> str:
    # The JS SDK popup has no redirect_uri, so none is sent: Meta then accepts the code as issued to the SDK.
    r = httpx.get(f"{settings.meta_graph}/oauth/access_token", timeout=TIMEOUT, params={
        "client_id": settings.meta_app_id, "client_secret": settings.meta_app_secret, "code": code})
    token = r.json().get("access_token") if r.status_code < 400 else ""
    if not token:
        log.warning("embedded signup code exchange failed (%s): %s", r.status_code, r.text[:300])
        raise HTTPException(502, "Facebook didn't finish the sign-in. Please tap Connect and try again.")
    return token


TAKEN = ("This WhatsApp number is already connected to another project. Each project needs "
         "its own number, so its chats and leads stay in that project. Disconnect it there first.")


def number_taken(db: Session, user_id: int, phone_number_id: str) -> bool:
    """Another AIMVA account already receives this number's messages: the webhook would hand them to the first one."""
    return any((i.meta or {}).get("phone_number_id") == phone_number_id
               for i in db.scalars(select(Integration).where(Integration.provider == "whatsapp",
                                                             Integration.user_id != user_id)))


def _old_pin(db: Session, user_id: int, phone_number_id: str) -> str:
    """Reconnecting the same number keeps its two-step PIN, so Meta accepts the re-register."""
    old = get_integration(db, user_id, "whatsapp")
    if not old or (old.meta or {}).get("phone_number_id") != phone_number_id:
        return ""
    try:
        return decrypt_json(old.secret).get("pin", "")
    except Exception:
        return ""


def finish(db: Session, user_id: int, code: str, phone_number_id: str, waba_id: str, event: str = "FINISH") -> Integration:
    """Turn a finished popup into a working WhatsApp connection. Raises HTTPException with a plain reason."""
    if not available():
        raise HTTPException(400, "Connecting WhatsApp in one tap isn't switched on yet. Please check back soon.")
    if event not in FINISHED:
        raise HTTPException(400, "WhatsApp setup wasn't finished. Tap Connect again and pick a number at the end.")
    if number_taken(db, user_id, phone_number_id):
        raise HTTPException(409, TAKEN)

    token = _exchange(code)
    # The ids come from the browser: only trust them once Meta confirms this token can reach that number.
    r = _graph("GET", phone_number_id, token, params={"fields": "display_phone_number,verified_name"})
    if r.status_code >= 400:
        raise refused(LABEL, r, "that number")
    info = r.json()

    r = _graph("POST", f"{waba_id}/subscribed_apps", token)  # incoming messages reach AIMVA's webhook
    if r.status_code >= 400:
        raise refused(LABEL, r, "the connection")

    pin = ""
    if event != SHARED_WITH_APP:
        pin = _old_pin(db, user_id, phone_number_id) or f"{secrets.randbelow(10**6):06d}"
        r = _graph("POST", f"{phone_number_id}/register", token, json={"messaging_product": "whatsapp", "pin": pin})
        if r.status_code >= 400:
            # Already registered (e.g. connected before) is fine; anything else means messages can't be sent yet.
            log.warning("register %s for account %s returned %s: %s", phone_number_id, user_id, r.status_code, r.text[:300])
            if r.status_code in (401, 403):
                raise refused(LABEL, r, "the number")

    integ = get_integration(db, user_id, "whatsapp") or Integration(user_id=user_id, provider="whatsapp")
    integ.secret = encrypt_json({"access_token": token, **({"pin": pin} if pin else {})})
    integ.meta = {"phone_number_id": phone_number_id, "waba_id": waba_id, "via": "embedded_signup",
                  "display_phone_number": info.get("display_phone_number", ""),
                  "verified_name": info.get("verified_name", ""), "shared_with_app": event == SHARED_WITH_APP}
    integ.account_name = info.get("verified_name") or LABEL
    integ.connected_at = utcnow()
    db.add(integ)
    db.commit()
    return integ


def revoke(integ: Integration) -> bool:
    """On disconnect: stop this account's messages coming to AIMVA. Best effort, like other revokes."""
    waba = (integ.meta or {}).get("waba_id")
    if not waba:
        return False
    try:
        r = _graph("DELETE", f"{waba}/subscribed_apps", decrypt_json(integ.secret).get("access_token", ""))
        return r.status_code < 400
    except Exception as e:  # unreachable Meta or an unreadable old secret: the row is deleted anyway
        log.warning("unsubscribing WhatsApp for account %s failed: %s", integ.user_id, e)
        return False
