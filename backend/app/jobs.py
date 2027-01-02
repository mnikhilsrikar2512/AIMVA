"""Durable background jobs: work that must happen even if the server restarts halfway.

A job is saved first, then run straight away in the background of the request that made it. If that attempt fails
(or the process dies mid-way), the scheduler retries it with backoff on its next tick (agents/scheduler.py), so a new
lead's welcome or a WhatsApp auto-reply is never silently lost.

Each run first claims the job with a conditional UPDATE, so the request's own attempt and the scheduler can't both
run it. Handlers are looked up by name at run time ("module:function"), get a fresh session plus the job's payload,
and must be safe to run twice: a crash after the work but before the job is marked done means it runs again.
"""
import importlib
import logging
import time
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import SessionLocal
from .models import Job, utcnow

log = logging.getLogger("aimva.jobs")

HANDLERS = {
    "lead_welcome": "app.routers.leads:_concierge",
    "lead_alert": "app.routers.leads:_alert",
    "wa_reply": "app.auto_reply:run",
    "wa_waiting": "app.auto_reply:still_waiting",
    "wa_media": "app.wa_media:run",
    "meta_lead": "app.meta_leads:fetch_lead",
    "meta_won": "app.lead_quality:send_won",
    "meta_launched": "app.alerts:on_launch",
    "meta_web_lead": "app.lead_quality:send_web_lead",
    "booking_remind": "app.booking:remind",
    "booking_call": "app.booking:ai_call",
    "call_retry": "app.routers.voice:retry_call",
    "call_handoff": "app.alerts:on_call_handoff",
    "review_ask": "app.reviews:ask",
    "wa_templates": "app.wa_templates:run",
    "social_post": "app.social:run",
    "page_setup": "app.page_setup:run",
    "meta_setup": "app.meta_setup:run",
    "sheets_sync": "app.google_sheets:run",
    "gcal_sync": "app.google_calendar:run",
    "meta_history": "app.ad_history:run",
}
LOCK = timedelta(minutes=5)  # a running job whose process died is taken over after this
BACKOFF = (30, 120, 600, 1800)  # seconds before the 2nd, 3rd, 4th... attempt
KEEP_DONE = timedelta(days=7)


def enqueue(db: Session, kind: str, payload: dict, user_id: Optional[int] = None, key: Optional[str] = None,
            delay_s: float = 0, max_attempts: int = 4) -> Optional[Job]:
    """Save a job (commits). With `key`, a job with the same key is only ever queued once: returns None then."""
    if kind not in HANDLERS:
        raise ValueError(f"Unknown job kind {kind}")
    if key and db.scalar(select(Job.id).where(Job.key == key)):
        return None
    j = Job(kind=kind, payload=payload, user_id=user_id, key=key[:160] if key else None, max_attempts=max_attempts,
            run_at=utcnow() + timedelta(seconds=delay_s))
    db.add(j)
    try:
        db.commit()
    except IntegrityError:  # queued by another request a moment ago
        db.rollback()
        return None
    return j


def start(bg, db: Session, kind: str, payload: dict, **kw) -> Optional[Job]:
    """Queue a job and, when the request has background tasks, try it right after the response is sent."""
    j = enqueue(db, kind, payload, **kw)
    if j and bg is not None:
        bg.add_task(run_soon, j.id, max(0.0, (j.run_at - utcnow()).total_seconds()))
    return j


def run_soon(job_id: int, wait_s: float = 0) -> None:
    if wait_s > 0:
        time.sleep(min(wait_s, 30))
    run(job_id)


def _claim(job_id: int, now: datetime) -> bool:
    db = SessionLocal()
    try:
        r = db.execute(update(Job).where(
            Job.id == job_id, Job.run_at <= now,
            or_(Job.status == "pending", and_(Job.status == "running", Job.locked_until < now)))
            .values(status="running", locked_until=now + LOCK, attempts=Job.attempts + 1))
        db.commit()
        return bool(r.rowcount)
    finally:
        db.close()


def _resolve(kind: str):
    mod, fn = HANDLERS[kind].split(":")
    return getattr(importlib.import_module(mod), fn)


def run(job_id: int, now: Optional[datetime] = None) -> bool:
    """Run one job if it is due and nobody else holds it. True if it ran (successfully or not)."""
    now = now or utcnow()
    if not _claim(job_id, now):
        return False
    db = SessionLocal()
    try:
        j = db.get(Job, job_id)
        kind, payload = j.kind, dict(j.payload or {})
        db.commit()
        error = ""
        try:
            _resolve(kind)(**payload)
        except Exception as e:
            log.exception("Job %s (%s) failed on attempt %s", job_id, kind, j.attempts)
            error = f"{type(e).__name__}: {e}"[:2000]
        j = db.get(Job, job_id)
        if j is None:  # the account was deleted meanwhile (jobs go with it)
            return True
        db.refresh(j)
        if not error:
            j.status, j.finished_at, j.last_error = "done", utcnow(), ""
        elif j.attempts >= j.max_attempts:
            j.status, j.finished_at, j.last_error = "failed", utcnow(), error
        else:
            j.status, j.last_error = "pending", error
            j.run_at = utcnow() + timedelta(seconds=BACKOFF[min(j.attempts - 1, len(BACKOFF) - 1)])
        j.locked_until = None
        db.commit()
        return True
    finally:
        db.close()


def run_due(now: Optional[datetime] = None, limit: int = 100) -> int:
    """Run jobs that are due (new, retrying, or left half-done by a stopped process). Called every scheduler tick."""
    now = now or utcnow()
    db = SessionLocal()
    try:
        ids = list(db.scalars(select(Job.id).where(
            Job.run_at <= now, or_(Job.status == "pending", and_(Job.status == "running", Job.locked_until < now)))
            .order_by(Job.run_at).limit(limit)))
        # Old finished jobs are only kept for a week, to look into failures.
        from sqlalchemy import delete
        db.execute(delete(Job).where(Job.status.in_(("done", "failed")), Job.finished_at < now - KEEP_DONE))
        db.commit()
    finally:
        db.close()
    return sum(1 for i in ids if run(i, now))


class Later:
    """Stands in for a request's BackgroundTasks inside a job: collects tasks, then runs them in order."""
    def __init__(self):
        self.tasks = []

    def add_task(self, fn, *args, **kwargs):
        self.tasks.append((fn, args, kwargs))

    def run(self) -> None:
        for fn, args, kwargs in self.tasks:
            try:
                fn(*args, **kwargs)
            except Exception:
                log.exception("Follow-on task %s failed", getattr(fn, "__name__", fn))
        self.tasks = []
