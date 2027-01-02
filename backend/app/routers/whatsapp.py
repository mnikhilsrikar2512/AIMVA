"""WhatsApp Business (Cloud API).

Without a connected number, messages are stored as "simulated" so the inbox can be tried end to end.
Webhook: GET/POST /api/public/whatsapp/webhook (set it in the Meta app dashboard).
"""
import json
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from ..brand import UPLOADS
from ..config import settings
from ..provider_errors import refused
from ..db import SessionLocal, get_db
from .. import auto_reply, lead_quality, opt_out, owner_lang, wa_media, wa_templates
from ..lead_reply import wa_number, window_open
from ..models import Integration, OptOut, User, WaMessage, WaScheduled, utcnow
from ..security import current_user, decrypt_json, rate_limit
from ..services import get_integration
from ..webhooks import check_meta_signature
from .leads import create_lead

router = APIRouter(tags=["whatsapp"])
GRAPH = settings.meta_graph


def msg_out(m: WaMessage) -> dict:
    return {"id": m.id, "contact": m.contact, "contact_name": m.contact_name, "direction": m.direction,
            "body": m.body, "status": m.status, "created_at": m.created_at.isoformat()}


@router.get("/api/whatsapp/conversations")
def conversations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    last = (select(WaMessage.contact, func.max(WaMessage.id).label("mid"))
            .where(WaMessage.user_id == user.id).group_by(WaMessage.contact).subquery())
    rows = list(db.scalars(select(WaMessage).join(last, WaMessage.id == last.c.mid).order_by(WaMessage.id.desc())))
    out_set = set(db.scalars(select(OptOut.contact).where(OptOut.user_id == user.id)))
    # The newest message may be ours (no name), so use the contact's most recent known name.
    names = dict(db.execute(select(WaMessage.contact, WaMessage.contact_name)
                            .where(WaMessage.user_id == user.id, WaMessage.contact_name != "").order_by(WaMessage.id)).all())
    return [{**msg_out(m), "contact_name": m.contact_name or names.get(m.contact, ""),
             "opted_out": wa_number(m.contact) in out_set} for m in rows]


@router.get("/api/whatsapp/messages/{contact}")
def messages(contact: str, request: Request, bg: BackgroundTasks, user: User = Depends(current_user),
             db: Session = Depends(get_db)):
    q = select(WaMessage).where(WaMessage.user_id == user.id, WaMessage.contact == contact).order_by(WaMessage.id)
    rows = list(db.scalars(q))
    # What the customer wrote (and what AIMVA answered in their language), in the language this person reads.
    lang = owner_lang.reading_language(getattr(request.state, "person", None) or user)
    texts = [wa_media.words(m.body) for m in rows[-60:]]
    tr = owner_lang.shown(db, bg, user.id, lang, texts)
    wait = owner_lang.pending(texts, tr, lang)
    return [{**msg_out(m), "translation": tr.get(wa_media.words(m.body)), "translating": wa_media.words(m.body) in wait} for m in rows]


@router.get("/api/whatsapp/templates")
def list_templates(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """AIMVA's ready-made templates and where each stands with WhatsApp."""
    rows = wa_templates.refresh(db, user.id)
    return {"templates": rows, "problem": (get_integration(db, user.id, "whatsapp").meta or {}).get("template_problem", "")}


@router.post("/api/whatsapp/templates")
def create_templates(bg: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The owner pressed Create: send the missing ones to WhatsApp for approval."""
    rate_limit(f"wa-templates:{user.id}", 5, 3600)
    wa_templates.start(db, user.id, bg)
    return {"ok": True}


class SendIn(BaseModel):
    to: str = Field(min_length=6, max_length=20)
    body: str = Field("", max_length=4096)
    name: str = ""
    file_id: Optional[int] = None  # a file from /api/share


def _param(p) -> str:
    """A template variable as WhatsApp takes it: no new lines, tabs or long runs of spaces (Meta refuses those), and
    short enough to fit a template body (1024 characters in all). An offer's sentence must not be cut at 200."""
    return " ".join(str(p).split())[:700] or "-"


def send_whatsapp(db: Session, user_id: int, to: str, text: str, name: str = "", template: str = "",
                  template_lang: str = "en", params: Optional[list] = None, sent_by: str = "", file=None) -> WaMessage:
    """Send (or, without a connected number, simulate) a WhatsApp text, or an approved template when `template` is set.
    `params` fill the template's body variables ({{1}}, {{2}}...). Raises HTTPException(502) if WhatsApp refuses it,
    and HTTPException(409) without sending anything if the person replied STOP (every send in AIMVA comes through here)."""
    opt_out.guard(db, user_id, to)
    to = wa_number(to)
    integ = get_integration(db, user_id, "whatsapp")
    if file is not None:  # a file from routers/share.py: itself when WhatsApp takes that kind, else its link in the text
        from . import share
        kind = share.native(file)
        if integ and kind and text and (kind == "audio" or len(text) > share.CAPTION):
            send_whatsapp(db, user_id, to, text, name, sent_by=sent_by)  # no room under the file: the words go first
            text = ""
        words, text = text, f"{text}\n{share.note(file)}".strip()
    m = WaMessage(user_id=user_id, contact=to, contact_name=name, direction="out", sent_by=sent_by,
                  body=f"[template: {template}]" if template else text)
    if integ:
        token = decrypt_json(integ.secret).get("access_token")
        tpl = {"name": template, "language": {"code": template_lang}}
        if params:
            tpl["components"] = [{"type": "body", "parameters": [{"type": "text", "text": _param(p)} for p in params]}]
        payload = {"type": "template", "template": tpl} if template else {"type": "text", "text": {"body": text}}
        if file is not None and kind:
            payload = {"type": kind, kind: {"id": _upload(integ, token, file), **({"caption": words} if words else {}),
                                            **({"filename": file.filename} if kind == "document" else {})}}
        r = httpx.post(f"{GRAPH}/{integ.meta.get('phone_number_id')}/messages",
                       headers={"Authorization": f"Bearer {token}"}, timeout=30,
                       json={"messaging_product": "whatsapp", "to": to, **payload})
        if r.status_code >= 400:
            m.status = "failed"
            db.add(m)
            db.commit()
            raise refused("WhatsApp", r, "the message")
        m.wa_id = (r.json().get("messages") or [{}])[0].get("id", "")
    else:
        m.status = "simulated"
    db.add(m)
    db.commit()
    return m


def _upload(integ: Integration, token: str, file) -> str:
    """Give WhatsApp the file and get the id a message carries."""
    with open(UPLOADS / file.path, "rb") as f:
        r = httpx.post(f"{GRAPH}/{integ.meta.get('phone_number_id')}/media", headers={"Authorization": f"Bearer {token}"}, timeout=90,
                       data={"messaging_product": "whatsapp", "type": file.content_type}, files={"file": (file.filename, f, file.content_type)})
    if r.status_code >= 400 or not r.json().get("id"):
        raise refused("WhatsApp", r, "the file")
    return str(r.json()["id"])


CLOSED_WINDOW = ("This customer hasn't messaged you in the last 24 hours, so WhatsApp only delivers an approved template. "
                 "Send your approved template from the lead, or call them.")


@router.post("/api/whatsapp/send")
def send(body: SendIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from .share import own_file
    file = own_file(db, user.id, body.file_id) if body.file_id else None
    if not file and not body.body.strip():
        raise HTTPException(422, "Write a message or add a file first.")
    # Free text outside the 24-hour window is refused by WhatsApp anyway; say why before trying.
    if get_integration(db, user.id, "whatsapp") and not window_open(db, user.id, body.to):
        raise HTTPException(409, CLOSED_WINDOW)
    return msg_out(send_whatsapp(db, user.id, body.to, body.body, body.name, file=file))


# ---- Scheduled messages -------------------------------------------------------------------------------
WINDOW = timedelta(hours=24)  # WhatsApp only allows free-form messages within 24 h of the customer's last message
MAX_AHEAD = timedelta(days=90)
STUCK = timedelta(minutes=10)


class ScheduleIn(BaseModel):
    to: str = Field(min_length=6, max_length=20)
    body: str = Field("", max_length=4096)
    name: str = Field("", max_length=160)
    send_at: datetime  # with a time zone, or without one = the business time zone (TZ_OFFSET_MINUTES)
    template: str = Field("", max_length=120, pattern=r"^[a-z0-9_]*$")
    template_lang: str = Field("en", max_length=12)


def _to_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt - timedelta(minutes=settings.tz_offset_minutes)
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def _last_inbound(db: Session, user_id: int, contact: str) -> Optional[datetime]:
    return db.scalar(select(func.max(WaMessage.created_at)).where(
        WaMessage.user_id == user_id, WaMessage.contact == contact, WaMessage.direction == "in"))


def scheduled_out(s: WaScheduled, db: Optional[Session] = None) -> dict:
    out = {"id": s.id, "to": s.contact, "name": s.contact_name, "body": s.body, "template": s.template,
           "template_lang": s.template_lang, "send_at": s.send_at.isoformat() + "Z", "status": s.status, "error": s.error,
           "sent_at": s.sent_at.isoformat() + "Z" if s.sent_at else None, "created_at": s.created_at.isoformat() + "Z"}
    if db is not None and s.status == "scheduled" and not s.template:
        last = _last_inbound(db, s.user_id, s.contact)
        if not last or last + WINDOW < s.send_at:
            out["warning"] = ("This customer won't have messaged you in the last 24 hours when it sends, so WhatsApp "
                              "will only deliver an approved template. Pick a template, or it will fail.")
    return out


@router.post("/api/whatsapp/scheduled")
def schedule(body: ScheduleIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not body.body.strip() and not body.template:
        raise HTTPException(400, "Write a message or pick an approved template.")
    send_at = _to_utc(body.send_at)
    now = utcnow()
    if send_at < now + timedelta(minutes=1):
        raise HTTPException(400, "Pick a time at least a minute from now.")
    if send_at > now + MAX_AHEAD:
        raise HTTPException(400, "You can schedule up to 90 days ahead.")
    contact = wa_number(body.to)
    opt_out.guard(db, user.id, contact)
    if db.scalar(select(func.count()).select_from(WaScheduled).where(WaScheduled.user_id == user.id,
                                                                      WaScheduled.status == "scheduled")) >= 500:
        raise HTTPException(400, "You have 500 messages waiting already. Cancel some first.")
    s = WaScheduled(user_id=user.id, contact=contact, contact_name=body.name, body=body.body.strip(), template=body.template,
                    template_lang=body.template_lang, send_at=send_at)
    db.add(s)
    db.commit()
    return scheduled_out(s, db)


@router.get("/api/whatsapp/scheduled")
def list_scheduled(status: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(WaScheduled).where(WaScheduled.user_id == user.id)
    if status:
        q = q.where(WaScheduled.status == status)
    return [scheduled_out(s, db) for s in db.scalars(q.order_by(WaScheduled.send_at.desc()).limit(500))]


@router.delete("/api/whatsapp/scheduled/{sid}")
def cancel_scheduled(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = db.execute(update(WaScheduled).where(WaScheduled.id == sid, WaScheduled.user_id == user.id,
                                             WaScheduled.status == "scheduled").values(status="cancelled"))
    db.commit()
    s = db.get(WaScheduled, sid)
    if not s or s.user_id != user.id:
        raise HTTPException(404, "Scheduled message not found.")
    if not r.rowcount:
        raise HTTPException(409, f"This message is already {s.status}.")
    return scheduled_out(s)


def send_due(db: Session, now: Optional[datetime] = None) -> int:
    """Send scheduled messages that are due. Each row is claimed with a conditional update first, so it goes out once."""
    now = now or utcnow()
    db.execute(update(WaScheduled).where(WaScheduled.status == "sending", WaScheduled.send_at < now - STUCK)
               .values(status="failed", error="Sending was interrupted; check the chat before sending it again."))
    db.commit()
    sent = 0
    for s in list(db.scalars(select(WaScheduled).where(WaScheduled.status == "scheduled", WaScheduled.send_at <= now)
                             .order_by(WaScheduled.send_at).limit(100))):
        claimed = db.execute(update(WaScheduled).where(WaScheduled.id == s.id, WaScheduled.status == "scheduled")
                             .values(status="sending")).rowcount
        db.commit()
        if not claimed:
            continue
        db.refresh(s)
        connected = get_integration(db, s.user_id, "whatsapp") is not None
        if not connected and (s.batch or settings.is_production):
            # Without a number nothing can go out; never mark a pretend send as "sent" for a real customer.
            s.status, s.error = "failed", "Not sent: your WhatsApp number isn't connected. Connect it and send again."
            db.commit()
            continue
        last = _last_inbound(db, s.user_id, s.contact)
        if connected and not s.template and (not last or last + WINDOW < now):
            s.status, s.error = "failed", ("Not sent: the customer hasn't messaged you in the last 24 hours, so WhatsApp "
                                           "only allows an approved template.")
            db.commit()
            continue
        try:
            m = send_whatsapp(db, s.user_id, s.contact, s.body, s.contact_name, s.template, s.template_lang, s.params or None)
            s.status, s.sent_at, s.message_id = "sent", utcnow(), m.id
            sent += 1
        except HTTPException as e:
            s.status, s.error = "failed", str(e.detail)
        except Exception as e:  # network trouble: don't retry blindly, the message may have gone out
            s.status, s.error = "failed", f"Couldn't reach WhatsApp: {type(e).__name__}"
        db.commit()
    return sent


class SimIn(BaseModel):
    from_: str = Field(alias="from", min_length=6)
    body: str
    name: str = ""


def can_simulate(user: User) -> bool:
    """The fake-inbound tool is for development and the platform owner only. It creates a real lead row, so customers
    on a live server must never see it (their Results, reports and Google Sheet would fill with test data)."""
    return not settings.is_production or (user.email or "").lower() in settings.admin_emails


@router.post("/api/whatsapp/simulate-inbound")
def simulate_inbound(body: SimIn, bg: BackgroundTasks, request: Request, user: User = Depends(current_user),
                     db: Session = Depends(get_db)):
    """Test the inbox without a real number: pretend a customer messaged you."""
    if not can_simulate(getattr(request.state, "person", None) or user):
        raise HTTPException(404, "Not found")
    contact = "".join(ch for ch in body.from_ if ch.isdigit())
    m = WaMessage(user_id=user.id, contact=contact, contact_name=body.name, direction="in", body=body.body, status="received")
    db.add(m)
    db.commit()
    opt_out.on_inbound(db, user.id, contact, body.body)
    # On a live server (platform owner testing) skip the background jobs: no Sheets sync, and no Concierge welcome
    # sent from a real business number to whatever phone number was typed in.
    bg_or_none = None if settings.is_production else bg
    lead = create_lead(db, user.id, bg_or_none, name=body.name, phone="+" + contact, message=body.body, source="whatsapp")
    # Shows the auto-reply in the inbox. Only without a connected number, so nothing is really sent to a typed-in phone.
    if bg_or_none is not None and not get_integration(db, user.id, "whatsapp"):
        queue_reply(bg_or_none, db, user.id, m.id, lead.id)
        auto_reply.watch(db, user.id, contact, lead.id)
    return msg_out(m)


@router.get("/api/public/whatsapp/webhook")
def verify_webhook(request: Request):
    p = request.query_params
    if p.get("hub.mode") == "subscribe" and p.get("hub.verify_token") == settings.whatsapp_verify_token:
        return PlainTextResponse(p.get("hub.challenge", ""))
    raise HTTPException(403, "Verification failed.")


@router.post("/api/public/whatsapp/webhook")
async def receive_webhook(request: Request, bg: BackgroundTasks):
    raw = await request.body()
    check_meta_signature(raw, request.headers.get("x-hub-signature-256", ""))
    try:
        data = json.loads(raw)
    except ValueError:
        raise HTTPException(400, "Invalid JSON.")
    if not isinstance(data, dict):
        raise HTTPException(400, "Invalid JSON.")
    # The database work runs in a worker thread: done here, it would hold up every other request on this process.
    await run_in_threadpool(_handle_webhook, data, bg)
    return {"ok": True}


def _handle_webhook(data: dict, bg: BackgroundTasks) -> None:
    db = SessionLocal()
    try:
        for entry in data.get("entry", []):
            for change in entry.get("changes", []):
                v = change.get("value", {})
                pnid = (v.get("metadata") or {}).get("phone_number_id")
                integ = next((i for i in db.scalars(select(Integration).where(Integration.provider == "whatsapp"))
                              if (i.meta or {}).get("phone_number_id") == pnid), None)
                if not integ:
                    continue
                names = {c.get("wa_id"): (c.get("profile") or {}).get("name", "") for c in v.get("contacts", [])}
                for msg in v.get("messages", []):
                    wid = msg.get("id", "")
                    # Meta resends a webhook it thinks we missed: the same message must not be saved or answered twice.
                    if wid and db.scalar(select(WaMessage.id).where(WaMessage.user_id == integ.user_id,
                                                                    WaMessage.wa_id == wid, WaMessage.direction == "in")):
                        continue
                    text = (msg.get("text") or {}).get("body") or f"[{msg.get('type')}]"
                    saved = WaMessage(user_id=integ.user_id, contact=msg["from"], contact_name=names.get(msg["from"], ""),
                                      direction="in", body=text, status="received", wa_id=wid)
                    db.add(saved)
                    db.commit()
                    # A tapped quick-reply button (e.g. a template's "Stop promotions") arrives as type button/interactive.
                    inter = msg.get("interactive") or {}
                    said = ((msg.get("text") or {}).get("body") or (msg.get("button") or {}).get("text")
                            or (inter.get("button_reply") or inter.get("list_reply") or {}).get("title") or "")
                    file = msg.get(msg.get("type")) if msg.get("type") in wa_media.NAMES else None
                    file = file if isinstance(file, dict) and file.get("id") else None
                    if file:
                        said = str(file.get("caption") or "")[:4000]
                    opt_out.on_inbound(db, integ.user_id, msg["from"], said)
                    lead = create_lead(db, integ.user_id, bg, name=names.get(msg["from"], ""), phone="+" + msg["from"],
                                       message=said if file else text, source="whatsapp")
                    auto_reply.watch(db, integ.user_id, msg["from"], lead.id)
                    if file:  # fetched, and a voice note listened to, before it is answered (app/wa_media.py)
                        from .. import jobs
                        jobs.start(bg, db, "wa_media", {"user_id": integ.user_id, "message_id": saved.id, "lead_id": lead.id, "media_id": file["id"],
                                                        "kind": msg["type"], "filename": str(file.get("filename") or "")[:200], "caption": said},
                                   user_id=integ.user_id, key=f"wa_media:{saved.id}", max_attempts=3)
                    elif said:  # text or a tapped button
                        queue_reply(bg, db, integ.user_id, saved.id, lead.id)
                for st in v.get("statuses", []):
                    m = db.scalar(select(WaMessage).where(WaMessage.wa_id == st.get("id")))
                    if m:
                        lead_quality.on_status(m, st)
                        db.commit()
    finally:
        db.close()


def queue_reply(bg, db: Session, user_id: int, message_id: int, lead_id: int) -> None:
    """Answer an incoming message a few seconds from now (app/auto_reply.py), as a job that survives a restart."""
    from .. import jobs
    jobs.start(bg, db, "wa_reply", {"user_id": user_id, "message_id": message_id, "lead_id": lead_id},
               user_id=user_id, key=f"wa_reply:{message_id}", delay_s=settings.wa_reply_wait_s, max_attempts=3)
