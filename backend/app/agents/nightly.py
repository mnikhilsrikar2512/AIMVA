"""Nightly summary: at 9 pm (business time) the owner hears how the day went, in their customers' language.

"Today ₹400 spent, 9 new leads: 6 real, 2 junk." Junk and real come from app/lead_quality.py. The same run tells Meta
which of its lead-form leads were real. Delivered as a phone notification (if alerts are on) and kept on Leads, where
the owner can play it aloud when an Indian-language voice is set up.
"""
import json
import logging
from datetime import timedelta
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import Job, setting
from .. import lead_quality
from ..config import settings
from ..models import AgentJob, User, utcnow

log = logging.getLogger("aimva.agents")
HOUR = 21


def due(s, now) -> bool:
    local = now + timedelta(minutes=settings.tz_offset_minutes)
    last = s.last_run_at + timedelta(minutes=settings.tz_offset_minutes) if s.last_run_at else None
    return local.hour >= HOUR and (not last or last.date() < local.date())


def build(db: Session, user: User, now=None) -> dict:
    n = lead_quality.day_numbers(db, user, now)
    english = lead_quality.summary_text(n)
    from ..ad_insights import trend_line
    trend = trend_line(db, user, now)
    if trend:
        english = f"{english} {trend}"
    lang = lead_quality.owner_language(user)
    text = english
    if lang != "en":
        from ..lead_reply import translate
        text = translate(db, user, english, lang) or english
        if text == english:
            lang = "en"
    return {**n, "text": text, "english": english, "language": lang}


def _push(db: Session, user_id: int, text: str) -> int:
    from .. import push
    subs = list((setting(db, user_id, "lead_alerts").config or {}).get("push") or [])
    body = json.dumps({"title": "Your day", "body": text[:140], "url": "/app/leads?summary=1", "tag": "nightly"}).encode()
    sent = 0
    for sub in subs:
        try:
            sent += push.send(sub, body) < 300
        except Exception:  # noqa: BLE001  (one bad device mustn't stop the others)
            log.exception("Nightly push to a device failed")
    return sent


def run(db: Session, user: User, now=None, force: bool = False) -> dict:
    from ..ad_history import refresh_if_stale
    refresh_if_stale(db, user)  # a monthly re-read of their Meta ads, so AIMVA's own campaigns teach too
    s = setting(db, user.id, "nightly_summary")
    if not (s.enabled or force):
        return {"skipped": "The nightly summary is off."}
    job = Job(db, user.id, "nightly_summary", "Summing up your day")
    told = lead_quality.send_quality(db, user, now=now)
    if told:
        job.step(f"Told Meta which {told} lead{'s were' if told != 1 else ' was'} real, so it finds more like them")
    r = build(db, user, now)
    if _push(db, user.id, r["text"]):
        job.step("Sent to your phone")
    s.last_run_at = now or utcnow()
    job.finish(r, title=r["english"])
    return r


def latest(db: Session, user_id: int) -> Optional[dict]:
    """The last summary, with a fresh link to hear it (links expire, so it's made on request)."""
    j = db.scalar(select(AgentJob).where(AgentJob.user_id == user_id, AgentJob.kind == "nightly_summary",
                                         AgentJob.status == "done").order_by(AgentJob.id.desc()).limit(1))
    if not j or not (j.result or {}).get("text"):
        return None
    r = dict(j.result)
    from .. import speech
    audio = None
    if speech.multilingual() and r.get("language") and speech.speaks(r["language"]):
        try:
            audio = speech.audio_url(r["text"], r["language"])
        except Exception:  # noqa: BLE001  (the words still show without the voice)
            log.exception("Couldn't voice the nightly summary")
    return {**r, "audio_url": audio, "at": (j.finished_at or j.created_at).isoformat()}
