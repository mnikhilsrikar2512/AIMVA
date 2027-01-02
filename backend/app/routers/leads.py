import csv
import io
import logging
import re
from datetime import date, datetime, time, timedelta
from typing import Literal, Optional

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from .. import call_hours, customer_list, lead_quality, lead_reply, live, malware, opt_out, owner_answers, wa_media
from ..db import SessionLocal, get_db
from ..provider_errors import refused
from ..models import Lead, LeadEvent, User, WaMessage, utcnow
from ..security import current_user
from ..services import get_integration, one_phone
from .integrations import oauth_access_token

router = APIRouter(prefix="/api/leads", tags=["leads"])
COLUMNS = ["id", "created_at", "name", "email", "phone", "source", "stage", "readiness", "value", "message"]


def lead_out(l: Lead) -> dict:
    return {"id": l.id, "name": l.name, "email": l.email, "phone": l.phone, "message": l.message,
            "source": l.source, "source_ref": l.source_ref, "stage": l.stage,
            "value": l.value, "synced": l.synced or {}, "language": l.language or "",
            "language_name": lead_reply.LANGUAGES.get(l.language or "", ""), "created_at": l.created_at.isoformat(),
            "opted_out": l.opted_out_at is not None, "is_test": bool(l.is_test),
            "asked_again": (l.synced or {}).get("asked_again"), "lost_reason": (l.synced or {}).get("lost_reason") or "", "sales": (l.synced or {}).get("sales") or [],
            "opted_out_at": l.opted_out_at.isoformat() if l.opted_out_at else None}


def _cell(v) -> str:
    """Stop spreadsheet apps from executing lead-supplied text as a formula."""
    s = str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s


def _rows(db: Session, user_id: int) -> list:
    """Every lead as a spreadsheet row, with the same word for its colour as the Leads page."""
    leads = list(db.scalars(select(Lead).where(Lead.user_id == user_id).order_by(Lead.id)))
    g = lead_quality.grades(db, user_id, leads)
    out = []
    for l in leads:
        d = {**lead_out(l), **({"created_at": ""} if l.source == customer_list.SOURCE else {}), "readiness": lead_quality.WORD_OF.get(g[l.id]["colour"], "")}
        out.append([_cell(d[c]) for c in COLUMNS])
    return out


_SLACK = timedelta(minutes=1)  # the welcome row is written just after its message
SOURCE_LABEL = {"website": "landing page", "meta": "Meta ads", "google": "Google ads", "linkedin": "LinkedIn ads",
                "whatsapp": "WhatsApp", "voice": "voice call", "manual": "manual entry", "import": "your customer list", "booking": "booking page"}
AD_SOURCES = ("meta", "google", "linkedin")


def add_event(db: Session, lead: Lead, kind: str, title: str, body: str = "", **meta) -> LeadEvent:
    ev = LeadEvent(user_id=lead.user_id, lead_id=lead.id, kind=kind, title=title[:200], body=body or "", meta=meta)
    db.add(ev)
    return ev


def create_lead(db: Session, user_id: int, bg: Optional[BackgroundTasks] = None, event: Optional[dict] = None,
                consent: Optional[dict] = None, is_test: bool = False, **fields) -> Lead:
    """Create (or merge into an existing duplicate by email/phone) a lead.

    `event` optionally overrides the timeline entry, e.g. {"title": "Lead form · Diwali campaign"}.
    `consent` says what the person saw and agreed to (app/consent.py); every new lead gets a consent row.
    """
    email = (fields.get("email") or "").strip().lower()
    phone = one_phone((fields.get("phone") or "").strip())
    if phone:
        fields["phone"] = phone
    conds = [c for c in [Lead.email == email if email else None, Lead.phone == phone if phone else None] if c is not None]
    lead = db.scalar(select(Lead).where(Lead.user_id == user_id, or_(*conds))) if conds else None
    if not lead and phone:  # "98480 22338" on the form, "+919848022338" on WhatsApp or the booking page: one person
        same = lead_reply._contacts(phone)
        found = next((i for i, p in db.execute(select(Lead.id, Lead.phone).where(Lead.user_id == user_id, Lead.phone != "").order_by(Lead.id))
                      if lead_reply._contacts(p) & same), None)
        lead = db.get(Lead, found) if found else None
    if lead:  # dedupe: enrich the existing record instead of inserting a copy
        for k in ("name", "email", "phone", "product_id", "campaign_id"):
            if not getattr(lead, k) and fields.get(k):
                setattr(lead, k, fields[k])
        if fields.get("message"):
            lead.message = (lead.message + "\n" + fields["message"]).strip()
    else:
        from ..test_leads import looks_like_test
        lead = Lead(user_id=user_id, **{k: v for k, v in fields.items() if v is not None})
        lead.email = email
        lead.is_test = bool(is_test or looks_like_test(**fields))
        db.add(lead)
    lead_reply.remember_language(lead, " ".join(filter(None, [fields.get("message"), fields.get("name")])))
    opt_out.mark_new_lead(db, lead)
    is_new = lead.id is None
    db.flush()
    source = fields.get("source", "manual")
    from .. import consent as C
    if is_new:
        C.on_new_lead(db, lead, source, consent)
    elif consent and consent.get("notice") and consent.get("contact", True):  # they filled a form again: this submission is a fresh agreement
        C.on_new_lead(db, lead, source, consent)
    if is_new:
        add_event(db, lead, "created", f"Lead created from {SOURCE_LABEL.get(source, source)}", source=source)
    # Form fills and ad lead forms only live here; WhatsApp messages and calls come from their own tables.
    if source == "website" or source in AD_SOURCES:
        kind = "form" if source == "website" else "ad"
        title = (event or {}).get("title") or ("Submitted a landing page form" if kind == "form" else f"Lead form on {SOURCE_LABEL[source]}")
        add_event(db, lead, kind, title, fields.get("message") or "", source=source, ref=fields.get("source_ref", ""))
    elif source == "manual" and fields.get("message") and not is_new:
        add_event(db, lead, "note", "Note added", fields["message"])
    back = not is_new and lead_reply.came_back(db, lead, source, fields.get("message") or "")
    if back:
        _welcome_back(db, lead, fields.get("message") or "")
    if source == "whatsapp":
        from ..agents import concierge
        concierge.watch_quiet(db, lead, fields.get("message") or "")
    db.commit()
    live.publish(user_id, "lead", {"type": "created" if is_new else "again" if back else "activity", "source": source,
                                   "lead": lead_out(lead), "unseen": unseen_count(db, user_id)})
    if bg:
        bg.add_task(auto_sync, user_id, lead.id)
        if is_new:
            # Saved as jobs first, so a restart between saving the lead and welcoming them can't lose the welcome.
            from .. import jobs
            jobs.start(bg, db, "lead_welcome", {"lead_id": lead.id}, user_id=user_id, key=f"lead_welcome:{lead.id}")
            jobs.start(bg, db, "lead_alert", {"lead_id": lead.id}, user_id=user_id, key=f"lead_alert:{lead.id}",
                       max_attempts=2)
        elif back:
            from .. import jobs
            at = lead.synced["asked_again"]["at"]
            if source != "whatsapp":  # a WhatsApp message is answered in the chat itself (app/auto_reply.py)
                jobs.start(bg, db, "lead_welcome", {"lead_id": lead.id, "again": at}, user_id=user_id, key=f"lead_welcome:{lead.id}:{at}")
            jobs.start(bg, db, "lead_alert", {"lead_id": lead.id, "again": source}, user_id=user_id, key=f"lead_alert:{lead.id}:{at}",
                       max_attempts=2)
    return lead


def _no_reason(lead: Lead) -> dict:
    return {k: v for k, v in (lead.synced or {}).items() if k != "lost_reason"}


def _welcome_back(db: Session, lead: Lead, said: str) -> None:
    """A past customer or a lost lead asked again. A lost lead is open again; a won one stays won, so the sale still counts."""
    lead.synced = {**_no_reason(lead), "asked_again": {"at": utcnow().isoformat(), "text": said[:400]}}
    add_event(db, lead, "note", "Asked again")
    if lead.stage == "lost":
        add_event(db, lead, "stage", "Stage: lost → new", previous="lost", stage="new")
        lead.stage = "new"


def _alert(lead_id: int, again: str = "") -> None:
    """New lead, or one who came back (`again` = where from) → email the owner at once (app/alerts.py)."""
    from ..alerts import on_new_lead
    db = SessionLocal()
    try:
        on_new_lead(db, lead_id, again)
    except Exception:
        logging.getLogger("aimva.alerts").exception("Lead alert failed for lead %s", lead_id)
    finally:
        db.close()


def _concierge(lead_id: int, again: str = "") -> None:
    """New lead → the Lead Concierge agent welcomes them and schedules follow-ups (see app/agents/concierge.py)."""
    from ..agents.concierge import on_new_lead
    db = SessionLocal()
    try:
        on_new_lead(db, lead_id, again)  # an error is raised, so the job is retried (app/jobs.py)
    finally:
        db.close()


def unseen_count(db: Session, user_id: int) -> int:
    user = db.get(User, user_id)
    q = select(func.count()).select_from(Lead).where(Lead.user_id == user_id)
    if user and user.leads_seen_at:
        q = q.where(Lead.created_at > user.leads_seen_at)
    return db.scalar(q) or 0


def _sync_onedrive(db: Session, user_id: int) -> str:
    token = oauth_access_token(db, user_id, "microsoft")
    if not token:
        raise HTTPException(400, "Connect Microsoft (OneDrive) first.")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(COLUMNS)
    w.writerows(_rows(db, user_id))
    r = httpx.put("https://graph.microsoft.com/v1.0/me/drive/root:/AIMVA/leads.csv:/content",
                  headers={"Authorization": f"Bearer {token}", "Content-Type": "text/csv"},
                  content=buf.getvalue().encode(), timeout=30)
    if r.status_code >= 400:
        raise refused("OneDrive", r)
    return "onedrive"


def auto_sync(user_id: int, lead_id: int) -> None:
    db = SessionLocal()
    try:
        lead = db.get(Lead, lead_id)
        # Google Sheets keeps itself up to date (app/google_sheets.py); OneDrive gets the file again.
        for provider, fn in (("microsoft", lambda: _sync_onedrive(db, user_id)),):
            integ = get_integration(db, user_id, provider)
            if integ and (integ.meta or {}).get("auto_sync"):
                try:
                    target = fn()
                    lead.synced = {**(lead.synced or {}), target: True}
                    db.commit()
                except Exception:
                    pass
    finally:
        db.close()


class LeadIn(BaseModel):
    name: str = ""
    email: str = ""
    phone: str = ""
    message: str = Field("", max_length=20_000)
    source: str = "manual"
    value: float = 0


class LeadPatch(BaseModel):
    stage: Optional[Literal["new", "contacted", "qualified", "won", "lost"]] = None
    value: Optional[float] = None
    name: Optional[str] = Field(None, max_length=160)
    phone: Optional[str] = Field(None, max_length=40)
    email: Optional[str] = Field(None, max_length=255)
    lost_reason: Optional[Literal["price", "elsewhere", "later", "no_answer", "other"]] = None  # only with stage "lost"
    coupon: Optional[str] = Field(None, max_length=20)  # only with a sale: the code they used
    language: Optional[str] = Field(None, max_length=12)
    fake: Optional[bool] = None  # the owner's word over AIMVA's: "Mark as fake" / "Not fake" (app/lead_quality.py)
    is_test: Optional[bool] = None  # "This was a test": kept and shown, never counted (app/test_leads.py)


def welcomes(db: Session, user_id: int, leads: list) -> dict:
    """Did each lead's automatic WhatsApp welcome really go out? {lead_id: {"status", "note"}}.

    "sent" only means WhatsApp accepted it; when WhatsApp later reports the message failed, the lead says so."""
    from ..models import FollowUp
    if not leads:
        return {}
    by_id = {l.id: l for l in leads}
    rows = {f.lead_id: f for f in db.scalars(select(FollowUp).where(
        FollowUp.user_id == user_id, FollowUp.step == "welcome", FollowUp.lead_id.in_(list(by_id))))}
    out = {lid: {"status": f.status, "note": f.note or ""} for lid, f in rows.items()}
    sent = {lid: lead_reply._contacts(by_id[lid].phone) for lid, f in rows.items() if f.status == "sent"}
    contacts = set().union(*sent.values()) if sent else set()
    if contacts:
        first = {}  # the first message sent to each number after its welcome
        for m in db.scalars(select(WaMessage).where(WaMessage.user_id == user_id, WaMessage.direction == "out",
                                                    WaMessage.contact.in_(contacts)).order_by(WaMessage.created_at)):
            for lid, cs in sent.items():
                if m.contact in cs and lid not in first and m.created_at >= rows[lid].due_at.replace(microsecond=0) - _SLACK:
                    first[lid] = m
        for lid, m in first.items():
            if m.status == "failed":
                out[lid] = {"status": "failed", "note": "WhatsApp couldn't deliver it"}
            elif m.status == "undeliverable":
                out[lid] = {"status": "failed", "note": "this number isn't on WhatsApp"}
            elif m.status in ("delivered", "read"):
                out[lid]["status"] = m.status
    return out


def with_activity(db: Session, user_id: int, leads: list, needs_first: bool = False) -> list:
    act = lead_reply.activity(db, user_id, leads)
    wel = welcomes(db, user_id, leads)
    quality = lead_quality.grades(db, user_id, leads)
    if needs_first:
        leads = lead_reply.needs_first(leads, act, quality)
    out = []
    for l in leads:
        row = {**lead_out(l), **act[l.id], "welcome": wel.get(l.id), "quality": quality[l.id]}
        if not row["language"]:  # leads saved before languages were remembered: read it from their message
            guess = lead_reply.detect(l.message)
            if guess:
                row["language"], row["language_name"] = guess, lead_reply.LANGUAGES[guess]
        out.append(row)
    return out


@router.get("")
def list_leads(request: Request, bg: BackgroundTasks, q: str = "", source: str = "", stage: str = "",
               sort: Literal["needs", "newest"] = "needs", limit: int = Query(500, ge=1, le=5000), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Everyone who asked. sort=needs (default) puts leads waiting on you first; each row says who is waiting and since when."""
    stmt = select(Lead).where(Lead.user_id == user.id).order_by(Lead.created_at.desc(), Lead.id.desc()).limit(limit)
    if source:
        stmt = stmt.where(Lead.source == source)
    if stage:
        stmt = stmt.where(Lead.stage == stage)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(Lead.name.ilike(like), Lead.email.ilike(like), Lead.phone.ilike(like)))
    leads = list(db.scalars(stmt))
    if not (q or source or stage):  # someone who came back, or is due a follow-up, can be older than the newest ones
        have = {l.id for l in leads}
        leads += [l for l in lead_reply.resurfaced(db, user.id) if l.id not in have]
    rows = with_activity(db, user.id, leads, needs_first=sort == "needs")
    # Each lead's message in the language this person reads (the first screenful; the rest as they come back).
    from .. import owner_lang
    lang = owner_lang.reading_language(getattr(request.state, "person", None) or user)
    tr = owner_lang.shown(db, bg, user.id, lang, [r["message"] for r in rows[:40]])
    for r in rows:
        r["message_translation"] = tr.get(r["message"])
    return rows


@router.get("/summary")
def day_summary(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Last night's summary (spend, real and fake leads) in the owner's language, with a fresh link to hear it."""
    from ..agents import nightly
    return {"summary": nightly.latest(db, user.id)}


LIVE_FOR = timedelta(minutes=15)  # a call still marked active after this lost its line, it isn't being spoken on


@router.get("/calls")
def lead_calls(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The last 7 days of calls to and from leads, newest first, one row per lead: who is on the line now, and how
    each call went."""
    from .. import call_notes
    from ..models import Call
    from .voice import scheduled_for
    now, rows, seen = utcnow(), [], set()
    found = db.execute(select(Call, Lead).join(Lead, Lead.id == Call.lead_id).where(
            Call.user_id == user.id, Lead.user_id == user.id, Lead.is_test.is_(False), Lead.opted_out_at.is_(None),
            Call.created_at >= now - timedelta(days=7), Call.status != "cancelled").order_by(Call.id.desc()).limit(200)).all()
    act = lead_reply.activity(db, user.id, list({l.id: l for _, l in found}.values()))
    for c, l in found:
        if l.id in seen or c.status == "active" and c.created_at < now - LIVE_FOR:
            continue
        seen.add(l.id)
        n, when = call_notes.notes(c, act[l.id]), scheduled_for(c)
        rows.append({"id": c.id, "lead_id": l.id, "name": l.name or l.phone, "at": c.created_at.isoformat(),
                     "live": c.status == "active", "scheduled": call_hours.label(c.to_number, when) if when else None,
                     "mark": lead_quality.call_mark(c), "wanted": n["wanted"], "outcome": n["outcome"], "next": n["next"],
                     "whatsapp": n.get("whatsapp", ""), "whatsapp_ready": n.get("whatsapp_ready", False)})
    return rows


@router.post("")
def add_lead(body: LeadIn, bg: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not (body.email or body.phone):
        raise HTTPException(400, "A lead needs an email or phone number.")
    body.phone = one_phone(body.phone)
    if body.phone.strip() and not 8 <= len(_digits(body.phone)) <= 15:
        raise HTTPException(400, "Check the phone number: it looks too short or too long.")
    return lead_out(create_lead(db, user.id, bg, **body.model_dump()))


def _say_fake(db: Session, lead: Lead, fake: bool) -> None:
    """The owner's word on a lead. A fake one gets no more automatic follow-ups or calls; undoing it brings back the
    follow-ups that aren't due yet."""
    from ..models import Call, FollowUp
    says = "fake" if fake else "real"
    if lead_quality.owner_says(lead) == says:
        return
    lead.synced = {**(lead.synced or {}), "owner_says": says}
    add_event(db, lead, "note", "Marked as fake" if fake else "Marked as not fake")
    note = "Marked as fake"
    mine = update(FollowUp).where(FollowUp.lead_id == lead.id)
    if fake:
        db.execute(mine.where(FollowUp.status == "pending").values(status="skipped", note=note))
        db.execute(update(Call).where(Call.lead_id == lead.id, Call.status == "scheduled").values(status="cancelled"))
    else:
        db.execute(mine.where(FollowUp.status == "skipped", FollowUp.note == note, FollowUp.due_at > utcnow())
                   .values(status="pending", note=""))


LOST = {"price": "Too expensive", "elsewhere": "Bought elsewhere", "later": "Not now", "no_answer": "Never answered", "other": "Another reason"}


def _contact(db: Session, lead: Lead, changes: dict) -> None:
    """The owner corrects a phone number or email. Nothing already planned may still go to the old number."""
    from ..models import Booking, Call, WaScheduled
    if "email" in changes:
        changes["email"] = changes["email"].strip().lower()
        if changes["email"] and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", changes["email"]):
            raise HTTPException(400, "Check the email address.")
    if "phone" in changes:
        changes["phone"] = one_phone(changes["phone"].strip())
        if changes["phone"] and not 8 <= len(_digits(changes["phone"])) <= 15:
            raise HTTPException(400, "Check the phone number: it looks too short or too long.")
    phone, email = changes.get("phone", lead.phone), changes.get("email", lead.email)
    if not (phone or email):
        raise HTTPException(400, "A lead needs an email or phone number.")
    old, new = lead_reply._contacts(lead.phone) if lead.phone else set(), lead_reply._contacts(phone) if phone else set()
    others = db.execute(select(Lead.name, Lead.phone, Lead.email).where(Lead.user_id == lead.user_id, Lead.id != lead.id)).all()
    for name, p, e in others:
        if (new != old and p and lead_reply._contacts(p) & new) or (email != lead.email and email and e == email):
            raise HTTPException(409, f"{name or p or e} already has this {'number' if p and lead_reply._contacts(p) & new else 'email'}. Open that lead instead.")
    what = [w for w, a, b in (("phone", lead.phone, phone), ("email", lead.email, email)) if a != b]
    if what:
        add_event(db, lead, "note", "Corrected the " + " and ".join(what),
                  "\n".join(f"{a or 'none'} → {b or 'none'}" for a, b in ((lead.phone, phone), (lead.email, email)) if a != b))
    if new == old:
        return
    lead.phone = phone
    opt_out.mark_new_lead(db, lead)  # a STOP from the new number counts; one from the old number stays too
    db.execute(update(Call).where(Call.lead_id == lead.id, Call.status == "scheduled").values(status="cancelled"))
    if old and not any(lead_reply._contacts(p) & old for _, p, _ in others if p):
        db.execute(update(WaScheduled).where(WaScheduled.user_id == lead.user_id, WaScheduled.contact.in_(old),
                                             WaScheduled.status == "scheduled").values(status="cancelled"))
    for b in db.scalars(select(Booking).where(Booking.lead_id == lead.id, Booking.status == "booked")):
        if b.phone and lead_reply._contacts(b.phone) & old:
            b.phone = phone


NOT_THEIR_COUPON = "That coupon wasn't sent to this customer."


def _last_sale(lead: Lead, total: float) -> None:
    """The deal value is everything they bought. Changing it corrects the newest sale; the earlier ones stay as they are."""
    sold = (lead.synced or {}).get("sales")
    if not sold:
        return
    before = sum(s["amount"] for s in sold[:-1])
    if total < before:
        raise HTTPException(400, f"Their earlier sales already come to ₹{before:,.0f}.")
    lead.synced = {**lead.synced, "sales": [*sold[:-1], {**sold[-1], "amount": round(total - before, 2)}]}


class SaleIn(BaseModel):
    amount: float = Field(gt=0, le=1e9)
    coupon: Optional[str] = Field(None, max_length=20)


@router.post("/{lead_id}/sales")
def add_sale(lead_id: int, body: SaleIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A customer bought again. Each sale counts on its own day; the deal value becomes all of them together."""
    lead = _own(db, user, lead_id)
    if lead.stage != "won":
        raise HTTPException(409, "Mark them as won first.")
    if body.coupon and body.coupon not in lead_reply.coupons_sent(db, lead):
        raise HTTPException(400, NOT_THEIR_COUPON)
    synced, now = dict(lead.synced or {}), utcnow().isoformat()
    first = [{"at": at.isoformat(), "amount": amount} for at, amount in lead_quality.sales(db, [lead])[lead.id]]
    synced["sales"] = [*first, {"at": now, "amount": body.amount}]
    if body.coupon:
        synced["coupons"] = [*(synced.get("coupons") or []), {"code": body.coupon, "at": now}]
    synced.pop("asked_again", None)  # what they came back for is sold
    lead.synced, lead.value = synced, (lead.value or 0) + body.amount
    add_event(db, lead, "value", f"Bought again: ₹{body.amount:,.0f}", f"Used coupon {body.coupon}" if body.coupon else "", value=body.amount)
    db.commit()
    return lead_view(db, lead)


@router.delete("/{lead_id}/sales/last")
def drop_last_sale(lead_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Takes back a sale added by mistake. The first one goes by moving the lead to another stage."""
    lead = _own(db, user, lead_id)
    sold = (lead.synced or {}).get("sales") or []
    if len(sold) < 2:
        raise HTTPException(409, "There is no second sale to remove.")
    *rest, gone = sold
    lead.synced = {**lead.synced, "sales": rest, "coupons": [c for c in lead.synced.get("coupons") or [] if c["at"] != gone["at"]]}
    lead.value = round(sum(s["amount"] for s in rest), 2)
    add_event(db, lead, "value", f"Removed the sale of ₹{gone['amount']:,.0f}", value=lead.value)
    db.commit()
    return lead_view(db, lead)


@router.post("/import")
def import_list(file: UploadFile = File(...), bought: bool = Form(True), save: bool = Form(False),
                user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The owner's own customer list. Without `save` it only says what is in the file. Nobody is messaged."""
    data = file.file.read(customer_list.MAX_BYTES + 1)
    if len(data) > customer_list.MAX_BYTES:
        raise HTTPException(413, "That file is over 5 MB. Split it into smaller files.")
    malware.scan(data, user.id)
    return customer_list.bring_in(db, user, data, bought, save)


@router.delete("/import/{batch}")
def undo_import(batch: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"removed": customer_list.take_back(db, user, batch)}


@router.patch("/{lead_id}")
def patch_lead(lead_id: int, body: LeadPatch, bg: BackgroundTasks, user: User = Depends(current_user),
               db: Session = Depends(get_db)):
    lead = db.get(Lead, lead_id)
    if not lead or lead.user_id != user.id:
        raise HTTPException(404, "Not found.")
    changes = body.model_dump(exclude_none=True)
    if "language" in changes and changes["language"] not in lead_reply.LANGUAGES and changes["language"] != "":
        raise HTTPException(400, "Pick one of the listed languages.")
    if "phone" in changes or "email" in changes:
        _contact(db, lead, changes)
    coupon = changes.pop("coupon", None)
    if coupon and coupon not in lead_reply.coupons_sent(db, lead):
        raise HTTPException(400, NOT_THEIR_COUPON)
    reason = changes.pop("lost_reason", None)
    if changes.get("stage", lead.stage) != "lost":
        lead.synced = _no_reason(lead)
    elif reason:
        lead.synced = {**(lead.synced or {}), "lost_reason": reason}
    won_now = changes.get("stage") == "won" and lead.stage != "won"
    if "stage" in changes and changes["stage"] != lead.stage:
        add_event(db, lead, "stage", f"Stage: {lead.stage} → {changes['stage']}",
                  LOST.get(reason or "", "") if changes["stage"] == "lost" else "", previous=lead.stage, stage=changes["stage"])
    if "is_test" in changes and changes["is_test"] != bool(lead.is_test):
        add_event(db, lead, "note", "Marked as a test lead" if changes["is_test"] else "Marked as a real lead")
    if "value" in changes and changes["value"] != lead.value:
        _last_sale(lead, changes["value"])
        add_event(db, lead, "value", f"Deal value set to {changes['value']:,.0f}", value=changes["value"])
    if won_now and not (lead.synced or {}).get("sales"):
        lead.synced = {**(lead.synced or {}), "coupons": [{"code": coupon, "at": utcnow().isoformat()}] if coupon else []}
    if "fake" in changes:
        _say_fake(db, lead, changes.pop("fake"))
    for k, v in changes.items():
        setattr(lead, k, v)
    db.commit()
    if changes.get("stage") == "won" and won_now:
        from .. import reviews  # a couple of hours later, the happy customer is asked for a Google review
        reviews.queue(bg, db, user.id, lead)
    if changes.get("stage") == "won" and not lead.is_test and lead_quality.wants_signals(db, lead):
        from .. import jobs  # Meta hears about the win now, so its targeting learns from it the same day
        jobs.start(bg, db, "meta_won", {"user_id": user.id, "lead_id": lead.id}, user_id=user.id,
                   key=f"meta_won:{lead.id}", max_attempts=5)
    return with_activity(db, user.id, [lead])[0]


@router.delete("/{lead_id}")
def delete_lead(lead_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Deletes the lead with its history: timeline, follow-ups, and the WhatsApp messages and calls with that
    number, so a person who asks to be erased is erased (DPDP). Conversations stay when another lead in this
    account has the same number."""
    from ..models import Call, WaScheduled
    lead = db.get(Lead, lead_id)
    if lead and lead.user_id == user.id:
        contacts = lead_reply._contacts(lead.phone) if lead.phone else set()
        shared = contacts and any(lead_reply._contacts(p) & contacts for p in db.scalars(
            select(Lead.phone).where(Lead.user_id == user.id, Lead.id != lead.id, Lead.phone != "")))
        db.execute(delete(Call).where(Call.user_id == user.id, Call.lead_id == lead.id))
        if contacts and not shared:
            theirs = (WaMessage.user_id == user.id, WaMessage.contact.in_(contacts))
            wa_media.forget(user.id, db.scalars(select(WaMessage.body).where(*theirs, WaMessage.body.contains("/received/"))).all())
            db.execute(delete(WaMessage).where(*theirs))
            db.execute(delete(WaScheduled).where(WaScheduled.user_id == user.id, WaScheduled.contact.in_(contacts)))
            digits = "".join(ch for ch in lead.phone if ch.isdigit())
            if len(digits) >= 10:
                db.execute(delete(Call).where(Call.user_id == user.id, Call.to_number.contains(digits[-10:])))
        db.delete(lead)
        db.commit()
    return {"ok": True}


@router.get("/unseen")
def get_unseen(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"unseen": unseen_count(db, user.id)}


@router.post("/seen")
def mark_seen(user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.leads_seen_at = utcnow()
    db.commit()
    live.publish(user.id, "seen", {"unseen": 0})  # clear the badge in the user's other tabs
    return {"unseen": 0}


@router.get("/export.csv")
def export_csv(user: User = Depends(current_user), db: Session = Depends(get_db)):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(COLUMNS)
    w.writerows(_rows(db, user.id))
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=aimva-leads.csv"})


@router.post("/sync/{target}")
def sync_now(target: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if target == "onedrive":
        _sync_onedrive(db, user.id)
        key, leads = "onedrive", list(db.scalars(select(Lead).where(Lead.user_id == user.id)))
    else:
        raise HTTPException(404, "Unknown sync target.")
    for l in leads:
        l.synced = {**(l.synced or {}), key: True}
    db.commit()
    return {"ok": True, "count": len(leads)}


# ---- single lead view ---------------------------------------------------------
def _digits(s: str) -> str:
    return "".join(ch for ch in (s or "") if ch.isdigit())


def _own(db: Session, user: User, lead_id: int) -> Lead:
    lead = db.get(Lead, lead_id)
    if not lead or lead.user_id != user.id:
        raise HTTPException(404, "Lead not found.")
    return lead


def timeline(db: Session, lead: Lead) -> list:
    from .. import call_notes
    from ..models import Call, WaMessage
    items = [{"id": f"e{e.id}", "kind": e.kind, "at": e.created_at.isoformat(), "title": e.title, "body": e.body,
              "meta": e.meta or {}} for e in db.scalars(select(LeadEvent).where(LeadEvent.lead_id == lead.id))]
    phone = _digits(lead.phone)
    if phone:
        for m in db.scalars(select(WaMessage).where(WaMessage.user_id == lead.user_id,
                                                    WaMessage.contact.in_(lead_reply._contacts(lead.phone)))):
            items.append({"id": f"w{m.id}", "kind": "whatsapp", "at": m.created_at.isoformat(),
                          "title": "WhatsApp received" if m.direction == "in" else
                          "Sent from your WhatsApp" if m.status == "own_app" else "WhatsApp sent", "body": m.body,
                          "meta": {"direction": m.direction, "status": m.status}})
    act = lead_reply.activity(db, lead.user_id, [lead])[lead.id]
    conds = [Call.lead_id == lead.id] + ([Call.to_number.contains(phone[-10:])] if len(phone) >= 10 else [])
    for c in db.scalars(select(Call).where(Call.user_id == lead.user_id, or_(*conds))):
        notes = call_notes.notes(c, act)  # what was said, in the owner's language; the transcript stays as it was said
        items.append({"id": f"c{c.id}", "kind": "call", "at": c.created_at.isoformat(),
                      "title": f"{'Phone' if c.channel == 'phone' else 'Voice agent'} call · "
                               + (f"set for {call_hours.label(c.to_number, call_hours.next_open(c.to_number, c.created_at))}" if c.status == "scheduled" else c.status),
                      "body": call_notes.as_text(notes), "meta": {"call_id": c.id, "status": c.status, "mark": lead_quality.call_mark(c), "sentiment": c.sentiment,
                                                "notes": notes,
                                                "turns": len(c.transcript or []), "transcript": c.transcript or []}})
    return sorted(items, key=lambda i: i["at"], reverse=True)


def lead_view(db: Session, lead: Lead) -> dict:
    from .. import booking
    nxt = booking.upcoming_for(db, lead.user_id, lead)
    from .. import consent
    return {**with_activity(db, lead.user_id, [lead])[0], "timeline": timeline(db, lead),
            "booking": booking.booking_out(db, nxt) if nxt else None, "consents": consent.history(db, lead),
            "coupons": lead_reply.coupons_sent(db, lead), "questions": _questions(db, lead)}


def _questions(db: Session, lead: Lead) -> dict:
    """What AIMVA couldn't answer, and whether the answer can go from the business number or only from the owner's own."""
    items = owner_answers.questions_out(db, lead)
    from_aimva = bool(items and get_integration(db, lead.user_id, "whatsapp") and lead_reply.window_open(db, lead.user_id, lead.phone))
    return {"items": items, "from_aimva": from_aimva, "wa_number": lead_reply.wa_number(lead.phone) if items else ""}


def with_translations(db: Session, bg, user: User, request: Request, view: dict) -> dict:
    """Adds, next to every customer's words in the lead panel, those words in the language this person reads."""
    from .. import owner_lang
    lang = owner_lang.reading_language(getattr(request.state, "person", None) or user)
    items = view.get("timeline") or []
    texts = [view.get("message") or ""] + [wa_media.words(i.get("body")) for i in items if i.get("kind") in ("whatsapp", "form", "ad", "created")]
    tr = owner_lang.shown(db, bg, user.id, lang, texts)
    wait = owner_lang.pending(texts, tr, lang)
    for i in items:
        said = wa_media.words(i.get("body"))
        if said in tr and i.get("kind") in ("whatsapp", "form", "ad", "created"):
            i["translation"] = tr[said]
    view["translating"] = bool(wait)
    view["message_translation"] = tr.get(view.get("message") or "")
    return view


@router.get("/{lead_id}")
def get_lead(lead_id: int, request: Request, bg: BackgroundTasks, user: User = Depends(current_user),
             db: Session = Depends(get_db)):
    return with_translations(db, bg, user, request, lead_view(db, _own(db, user, lead_id)))


@router.get("/meta/languages")
def languages(user: User = Depends(current_user)):
    return [{"code": k, "name": v} for k, v in lead_reply.LANGUAGES.items()]


class DraftIn(BaseModel):
    intent: Literal["auto", "welcome", "reply", "follow_up", "visit", "pricing"] = "auto"


@router.post("/{lead_id}/reply-draft")
def reply_draft(lead_id: int, body: DraftIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A WhatsApp reply in the lead's language, and whether WhatsApp will take free text or only a template now."""
    lead = _own(db, user, lead_id)
    if not lead.phone:
        raise HTTPException(400, "Add a phone number to message this lead.")
    opt_out.guard(db, user.id, lead.phone)
    return lead_reply.draft(db, user, lead, body.intent)


class ReplyIn(BaseModel):
    text: str = Field("", max_length=4096)
    template: bool = False  # send the approved template (outside WhatsApp's 24-hour window)
    file_id: Optional[int] = None  # a file from /api/share, sent with `text`
    own_app: bool = False  # the business sent `text` from their own WhatsApp (wa.me link): just record it
    intent: Literal["auto", "welcome", "reply", "follow_up", "visit", "pricing"] = "auto"


@router.post("/{lead_id}/reply")
def reply(lead_id: int, body: ReplyIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Send a WhatsApp reply to a lead. A new lead moves to "contacted" so it leaves the waiting list."""
    from .whatsapp import CLOSED_WINDOW, send_whatsapp
    lead = _own(db, user, lead_id)
    if not lead.phone:
        raise HTTPException(400, "Add a phone number to message this lead.")
    opt_out.guard(db, user.id, lead.phone)  # also for "sent from my WhatsApp": the business shouldn't message them either
    language = lead_reply.language_of(db, lead)
    state = lead_reply.send_state(db, user, lead, language, body.intent)
    if body.own_app:
        # Sent by a person from their own WhatsApp, so the API's 24-hour rule doesn't apply. We can't see the
        # message leave their phone, so it's recorded as "sent from your WhatsApp", not as delivered.
        if not body.text.strip():
            raise HTTPException(400, "Write a message first.")
        db.add(WaMessage(user_id=user.id, contact=lead_reply.wa_number(lead.phone), contact_name=lead.name,
                         direction="out", body=body.text.strip(), status="own_app"))
    elif body.template:
        if not state["needs_template"]:
            raise HTTPException(400, "You can write to this lead freely right now; send a message instead.")
        integ = get_integration(db, user.id, "whatsapp")
        tpl = lead_reply.template_for(integ, "follow_up" if body.intent == "follow_up" else "first", language)
        if not tpl:
            raise HTTPException(400, "Add your approved WhatsApp template in WhatsApp settings first.")
        send_whatsapp(db, user.id, lead.phone, "", lead.name, tpl["name"], tpl["lang"],
                      [lead_reply.first_name(lead)] if tpl["with_name"] else None)
    else:
        from .share import own_file
        file = own_file(db, user.id, body.file_id) if body.file_id else None
        if not file and not body.text.strip():
            raise HTTPException(400, "Write a message first.")
        if state["needs_template"]:
            raise HTTPException(409, CLOSED_WINDOW)
        send_whatsapp(db, user.id, lead.phone, body.text.strip(), lead.name, file=file)
    if lead.stage == "new":
        add_event(db, lead, "stage", "Stage: new → contacted", previous="new", stage="contacted")
        lead.stage = "contacted"
    db.commit()
    live.publish(user.id, "lead", {"type": "activity", "source": "whatsapp", "lead": lead_out(lead),
                                   "unseen": unseen_count(db, user.id)})
    return lead_view(db, lead)


class AnswerIn(BaseModel):
    answer: str = Field(min_length=1, max_length=owner_answers.A_MAX)
    remember: bool = False  # use it for everyone who asks this later
    own_app: bool = False  # sent from the owner's own WhatsApp (wa.me link): just record it


def _question(db: Session, lead: Lead, event_id: int) -> LeadEvent:
    e = next((e for e in owner_answers.open_for(db, lead.user_id, [lead]).get(lead.id, []) if e.id == event_id), None)
    if not e:
        raise HTTPException(404, "This question is already answered.")
    return e


@router.post("/{lead_id}/questions/{event_id}")
def answer_question(lead_id: int, event_id: int, body: AnswerIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The owner's answer to something AIMVA didn't know: sent in the customer's language, and remembered if they say so."""
    from .whatsapp import CLOSED_WINDOW, send_whatsapp
    lead = _own(db, user, lead_id)
    opt_out.guard(db, user.id, lead.phone)
    e, answer = _question(db, lead, event_id), body.answer.strip()
    if not answer:
        raise HTTPException(400, "Write the answer first.")
    if body.own_app:
        # Marked as AIMVA's, so it goes on answering this chat: the owner only filled in a fact.
        db.add(WaMessage(user_id=user.id, contact=lead_reply.wa_number(lead.phone), contact_name=lead.name, direction="out",
                         body=answer, status="own_app", sent_by="agent"))
    else:
        if get_integration(db, user.id, "whatsapp") and not lead_reply.window_open(db, user.id, lead.phone):
            raise HTTPException(409, CLOSED_WINDOW)
        send_whatsapp(db, user.id, lead.phone, owner_answers.in_their_language(db, user, lead, answer), lead.name, sent_by="agent")
    owner_answers.close(db, e, "answered", answer)
    if body.remember:
        owner_answers.remember(db, user.id, e.body, answer)
    db.commit()
    live.publish(user.id, "lead", {"type": "activity", "source": "whatsapp", "lead": lead_out(lead), "unseen": unseen_count(db, user.id)})
    return lead_view(db, lead)


@router.delete("/{lead_id}/questions/{event_id}")
def drop_question(lead_id: int, event_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """No answer needed (or it was given another way): the lead leaves the waiting list."""
    lead = _own(db, user, lead_id)
    owner_answers.close(db, _question(db, lead, event_id), "dropped")
    db.commit()
    return lead_view(db, lead)


class RemindIn(BaseModel):
    day: date


@router.put("/{lead_id}/reminder")
def remind(lead_id: int, body: RemindIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The owner picks a day to follow up. At 9 that morning they are told, and the lead waits at the top until contacted."""
    from ..config import settings
    from ..models import FollowUp
    lead = _own(db, user, lead_id)
    today = date.fromisoformat(lead_quality.local_today())
    if not today < body.day <= today + timedelta(days=366):
        raise HTTPException(400, "Pick a day from tomorrow, up to a year from now.")
    if lead.opted_out_at:
        raise HTTPException(409, opt_out.BLOCKED)
    f = db.scalar(select(FollowUp).where(FollowUp.lead_id == lead.id, FollowUp.step == lead_reply.OWNER_STEP))
    if not f:
        f = FollowUp(user_id=user.id, lead_id=lead.id, step=lead_reply.OWNER_STEP)
        db.add(f)
    f.due_at = datetime.combine(body.day, time(9)) - timedelta(minutes=settings.tz_offset_minutes)
    f.status, f.note = "pending", ""
    db.commit()
    return lead_view(db, lead)


@router.delete("/{lead_id}/reminder")
def forget_reminder(lead_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from ..models import FollowUp
    lead = _own(db, user, lead_id)
    db.execute(delete(FollowUp).where(FollowUp.lead_id == lead.id, FollowUp.step == lead_reply.OWNER_STEP))
    db.commit()
    return lead_view(db, lead)


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=4000)


@router.post("/{lead_id}/notes")
def add_note(lead_id: int, body: NoteIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    lead = _own(db, user, lead_id)
    add_event(db, lead, "note", "Note added", body.body.strip())
    db.commit()
    return lead_view(db, lead)


class CallLeadIn(BaseModel):
    agent_id: Optional[int] = None


@router.post("/{lead_id}/call")
def call_lead(lead_id: int, body: CallLeadIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Have the AI voice agent phone this lead (needs Twilio)."""
    from ..models import VoiceAgent
    from .voice import place_phone_call
    lead = _own(db, user, lead_id)
    if not lead.phone:
        raise HTTPException(400, "This lead has no phone number.")
    agent = db.get(VoiceAgent, body.agent_id) if body.agent_id else \
        db.scalar(select(VoiceAgent).where(VoiceAgent.user_id == user.id).order_by(VoiceAgent.id))
    if not agent or agent.user_id != user.id:
        raise HTTPException(400, "Create a voice agent first.")
    from .voice import scheduled_for
    c = place_phone_call(db, user, agent, lead.phone, lead_id=lead.id)
    when = scheduled_for(c)
    return {**lead_view(db, lead), "call_scheduled_for": when.isoformat() if when else None,
            "call_note": f"Outside calling hours ({call_hours.window_text()}). AI call set for "
                         f"{call_hours.label(c.to_number, when)}." if when else ""}


class OptOutIn(BaseModel):
    note: str = Field("", max_length=300)


@router.post("/{lead_id}/opt-out")
def mark_opted_out(lead_id: int, body: OptOutIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The customer asked the business not to contact them (on a call, in person...): stop all messages and calls."""
    lead = _own(db, user, lead_id)
    if not lead.phone:
        raise HTTPException(400, "This lead has no phone number.")
    opt_out.opt_out(db, user.id, lead.phone, "manual", body.note.strip())
    db.refresh(lead)
    return lead_view(db, lead)


@router.delete("/{lead_id}/opt-out")
def resume(lead_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Allow messages and calls again. Only when the customer asked for it (they can also reply START themselves)."""
    lead = _own(db, user, lead_id)
    if not opt_out.opt_in(db, user.id, lead.phone, "manual"):
        lead.opted_out_at = None  # nothing recorded for the number (e.g. its phone was edited): just clear the flag
        db.commit()
    db.refresh(lead)
    return lead_view(db, lead)
