"""Do Not Disturb (TRAI NCPR) check before an automated call. DORMANT until a lookup service is chosen.

The owner hasn't picked a paid DND lookup service yet (2026-11-29), so DND_PROVIDER defaults to "none" and nothing
is checked. Once one is chosen:

1. Add its adapter below (a class with `name` and `lookup(number) -> Optional[bool]`, ~20 lines) and register it in
   PROVIDERS, or use the generic "http" adapter if the service answers a simple JSON GET.
2. Set DND_PROVIDER (and DND_API_KEY / DND_API_URL) in backend/.env. Keys stay on the server; customers never see
   which service is used.

Rule when it's on: a call to a number on the DND list is placed only when that lead said yes to a call
(app/consent.py: ticked "Call me now", or "Yes" on the Meta form's call question). Without that yes, the call is
refused and the business is told to WhatsApp or call the person themselves. A lead with a call consent is never
looked up (it would only cost money). If the lookup fails, a call without consent is refused too (fail closed).
Answers are cached per number for DND_CACHE_HOURS (default 24).
"""
import logging
import os
import re
from datetime import timedelta
from typing import Optional

import httpx
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import DndCheck, Lead, utcnow

log = logging.getLogger("aimva.dnd")
BLOCKED = ("This number is on India's Do Not Disturb list and they haven't asked for a call, so the call assistant "
           "can't ring them. Send them a WhatsApp message, or call them yourself.")
UNAVAILABLE = ("We couldn't check this number against the Do Not Disturb list just now, and they haven't asked for a "
               "call. Try again in a few minutes, or send them a WhatsApp message.")


class LookupFailed(Exception):
    pass


class NoProvider:
    """Default: nothing is checked."""
    name = "none"

    def lookup(self, number: str) -> Optional[bool]:
        return None


class HttpJson:
    """Generic adapter: GET {DND_API_URL}?number=<10 digits> with "Authorization: Bearer <DND_API_KEY>", answering
    JSON with a true/false field named DND_RESPONSE_FIELD (default "dnd")."""
    name = "http"

    def lookup(self, number: str) -> Optional[bool]:
        url = os.getenv("DND_API_URL", "").strip()
        if not url:
            raise LookupFailed("DND_API_URL is not set")
        try:
            r = httpx.get(url, params={"number": number[-10:]}, timeout=8,
                          headers={"Authorization": f"Bearer {os.getenv('DND_API_KEY', '').strip()}"})
            r.raise_for_status()
            value = r.json().get(os.getenv("DND_RESPONSE_FIELD", "dnd"))
        except (httpx.HTTPError, ValueError, AttributeError) as e:
            raise LookupFailed(str(e)) from e
        if not isinstance(value, bool):
            raise LookupFailed("unexpected answer")
        return value


PROVIDERS = {"none": NoProvider, "http": HttpJson}


def provider():
    return PROVIDERS.get(os.getenv("DND_PROVIDER", "none").strip().lower() or "none", NoProvider)()


def active() -> bool:
    return provider().name != "none"


def _indian(number: str) -> str:
    """10-digit Indian mobile number, or "" for anything else (NCPR covers Indian numbers only)."""
    d = re.sub(r"\D", "", number or "")
    if len(d) == 12 and d.startswith("91"):
        d = d[2:]
    elif len(d) == 11 and d.startswith("0"):
        d = d[1:]
    return d if len(d) == 10 and d[0] in "6789" else ""


def on_list(db: Session, number: str) -> Optional[bool]:
    """True/False from the lookup service (cached), None when switched off or not an Indian mobile number.
    Raises LookupFailed when the service can't answer."""
    p = provider()
    n = _indian(number)
    if p.name == "none" or not n:
        return None
    hours = int(os.getenv("DND_CACHE_HOURS", "24") or 24)
    row = db.scalar(select(DndCheck).where(DndCheck.number == n))
    if row and utcnow() - row.checked_at < timedelta(hours=hours):
        return row.on_list
    value = p.lookup(n)
    if value is None:
        return None
    row = row or DndCheck(number=n)
    row.on_list, row.provider, row.checked_at = bool(value), p.name, utcnow()
    db.add(row)
    db.commit()
    return bool(value)


def guard_call(db: Session, user_id: int, number: str, lead: Optional[Lead] = None) -> None:
    """Refuse (409) an automated call to a DND-listed number unless that lead said yes to a call."""
    if not active():
        return
    from . import consent
    if lead is not None and lead.user_id == user_id and consent.can_call(db, lead):
        return
    try:
        listed = on_list(db, number)
    except LookupFailed as e:
        log.warning("DND lookup failed (%s); refusing a call without consent", e)
        raise HTTPException(409, UNAVAILABLE)
    if listed:
        raise HTTPException(409, BLOCKED)
