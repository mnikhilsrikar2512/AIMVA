"""Call notes: what a call was about, in the owner's language, whatever language the caller spoke.

The assistant talks to each lead in their own language, but the owner needs to know what was said, not which
language it was said in. Every call record leads with short notes: what they wanted, the key details (time,
service, budget...), how the call ended and what to do next. The word-for-word conversation stays available
underneath, in the language it happened in.

Notes are written by the AI after the call (kept on the call, in transcript[0]["notes"]). Until then, or when no
AI is available, they are built from the call itself: its status, the agreed time and the caller's answers.
"""
import json
import logging
import re
from datetime import datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

from . import owner_lang as _owner_lang
from .models import Call, utcnow

log = logging.getLogger("aimva.call_notes")

OWNER_LANGUAGE = "English"  # the owner's language: English until owners can pick another

# Scripts other than Latin: a summary in one of these is not in the owner's language yet.
_OTHER_SCRIPT = re.compile(r"[֐-ࣿऀ-෿฀-࿿぀-鿿가-힯]")

OUTCOME = {
    "completed": "Answered all the questions.",
    "handoff": "Asked to talk to a person.",
    "ended": "Hung up part-way through.",
    "missed": "Didn't pick up.",
    "no_answer": "Picked up but no one spoke.",
    "voicemail": "Went to voicemail.",
    "busy": "Busy, asked to be called later.",
    "declined": "Not interested.",
    "opted_out": "Asked not to be called again.",
    "failed": "The call didn't connect.",
    "active": "Still on the call.",
    "scheduled": "Waiting for calling hours.",
    "cancelled": "Cancelled before it went out.",
}
NEXT = {
    "handoff": "Call them back yourself.",
    "ended": "Follow up with them on WhatsApp.",
}


def in_owner_language(text: str) -> bool:
    return bool(text) and not _OTHER_SCRIPT.search(text)


def _when(at_iso: str) -> str:
    """'Sat 5 Dec, 11:00 am', in business time. Absolute, so it still reads right next week."""
    from . import booking as B
    try:
        at = datetime.fromisoformat(at_iso)
    except (TypeError, ValueError):
        return ""
    return B.label(at, ref=at - timedelta(days=30))


def _label(question: str) -> str:
    """'When would you like to visit?' -> 'When would you like to visit'. Short questions read fine as labels."""
    q = re.sub(r"^(may i (have|know)|can i (have|get)|could you (tell me|share)|what'?s|what is|please share)\s+",
               "", (question or "").strip(), flags=re.I).rstrip("?. ")
    q = re.sub(r"^your\s+", "", q, flags=re.I)
    return (q[:1].upper() + q[1:])[:60] if q else "Answer"


def _talked(call: Call) -> bool:
    return any(t.get("role") == "user" for t in (call.transcript or []))


# What the AI may say about where the call left the person. Anything else is ignored.
SAYS = ("ready", "interested", "unsure", "no")


def verdict(status: str, says: str = "") -> Optional[str]:
    """Where a call left the lead, as a reason in lead_quality.WHY. How the call ended decides first; the AI's reading of
    the conversation only settles the calls that ended normally or were cut short. None when the call says nothing."""
    if status == "handoff":
        return "person"
    if status == "declined":
        return "call_no"
    if status == "completed":
        return {"ready": "call_ready", "unsure": "call_unsure", "no": "call_no"}.get(says, "talked")
    if status == "ended":
        return {"ready": "call_ready", "interested": "talked", "no": "call_no"}.get(says, "call_cut")
    return {"busy": "call_busy", "missed": "call_missed", "no_answer": "call_missed", "voicemail": "call_missed"}.get(status)


def from_call(call: Call) -> dict:
    """Notes built from the call itself, with no AI. Answers in another language are shown as they were said."""
    t0 = (call.transcript[0] if call.transcript else {}) or {}
    agreed = t0.get("agreed") or {}
    details = [{"label": _label(q), "value": str(a)[:200]} for q, a in (call.answers or {}).items() if str(a).strip()]
    outcome = OUTCOME.get(call.status, "")
    nxt = NEXT.get(call.status, "")
    when = _when(agreed.get("at")) if agreed.get("at") else ""
    if when:
        kind = "call back" if agreed.get("kind") == "callback" else "visit"
        outcome = f"Agreed a {kind} for {when}."
        nxt = f"Be ready for the {kind} on {when}."
    elif call.status == "completed" and call.answers:
        nxt = "Get in touch to confirm the next step."
    if call.status == "completed" and not call.answers and not _talked(call):
        outcome = "Ended before they said anything."
    return {"wanted": "", "details": details, "outcome": outcome, "next": nxt, "by": "call"}


def _after_miss(call: Call, t0: dict, act: dict) -> dict:
    """What really happened after a call nobody answered (written by routers/voice.missed), never what might happen.
    `act`: the lead's entry from lead_reply.activity()."""
    m = t0.get("missed")
    if not isinstance(m, dict):
        return {}
    at = call.created_at.isoformat()
    if (act.get("last_in_at") or "") > at:
        return {"next": ""}  # they wrote back: no more calls (routers/voice.retry_call), and the chat says the rest
    wrote = (act.get("last_out_at") or "") > at
    ready = m.get("wa") == "ready" and not wrote
    return {"whatsapp": "We sent them a WhatsApp message." if m.get("wa") == "sent" else "A WhatsApp message is ready for you to send." if ready else "",
            "whatsapp_ready": ready,
            "next": ("" if wrote else "No more automatic calls. Call them yourself if they're worth it.") if not m.get("again")
            else "The assistant will call again." if utcnow() - call.created_at < timedelta(days=1) else ""}


def notes(call: Call, act: Optional[dict] = None) -> dict:
    """The notes to show for a call: the AI's when written, else built from the call. The outcome follows the
    call's current status, so a call that ends after its notes were written still reads right."""
    t0 = (call.transcript[0] if call.transcript else {}) or {}
    base = {**from_call(call), **_after_miss(call, t0, act or {})}
    written = t0.get("notes")
    if not isinstance(written, dict):
        return base
    return {**base, **{k: v for k, v in written.items() if v}, "by": "ai"}


def headline(call: Call) -> str:
    """One line for lists: what they wanted, else how the call went."""
    n = notes(call)
    return n.get("wanted") or n.get("outcome") or ""


def as_text(n: dict) -> str:
    """Plain text notes, for a lead's message or a timeline entry."""
    lines = [n.get("wanted") or ""]
    lines += [f"{d['label']}: {d['value']}" for d in n.get("details") or []]
    lines += [n.get("outcome") or "", n.get("whatsapp") or "", ("Next: " + n["next"]) if n.get("next") else ""]
    return "\n".join(x for x in lines if x).strip()


# ---- written by the AI after the call -------------------------------------------------------------------------
def system_for(language: str = OWNER_LANGUAGE) -> str:
    """Notes in the owner's reading language (app/owner_lang.py), English by default. JSON keys stay English."""
    script = f", in {language} script" if language != "English" else ""
    return (f"You write short call notes for a small business owner who reads {language}. The call may have been in "
            f"any language. Write everything in plain {language}{script}, translating what the caller said; never say "
            "which language the call was in. Keep names, phone numbers, emails, prices and times exactly as said. Do "
            "not invent anything that was not said. Reply with JSON only.")


SYSTEM = system_for()


def _prompt(call: Call, facts: dict) -> str:
    convo = "\n".join(f"{'Assistant' if t.get('role') == 'agent' else 'Caller'}: {t.get('text', '')}"
                      for t in (call.transcript or [])[-40:])
    answers = "\n".join(f"- {q} {a}" for q, a in (call.answers or {}).items()) or "- (none)"
    return (f"The call:\n{convo}\n\nThe caller's answers to the assistant's questions:\n{answers}\n\n"
            f"How it ended: {facts['outcome'] or call.status}\n\n"
            'Reply with this JSON: {"wanted": "one sentence: what the caller wants", '
            '"details": [{"label": "Time", "value": "..."}], "next": "one sentence: what the owner should do next", '
            '"lead": "ready|interested|unsure|no"}. '
            "details lists only what was said: name, service, time, budget, place, anything they asked about; "
            "at most 6, labels of one or two words. lead is where the call left the caller, judged only from what they "
            "said: ready = asked to book, visit or buy; interested = asked questions or wants to know more; unsure = "
            "polite but gave no sign either way; no = said they don't want it. When in doubt, pick the lower one.")


def _parse(raw: Optional[str], reads: str = "en") -> Optional[dict]:
    if not raw:
        return None
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        data = json.loads(m.group(0) if m else raw)
    except (ValueError, TypeError):
        return None
    if not isinstance(data, dict):
        return None
    wanted, nxt = str(data.get("wanted") or "").strip()[:300], str(data.get("next") or "").strip()[:300]
    details = []
    for d in data["details"] if isinstance(data.get("details"), list) else []:
        if isinstance(d, dict) and str(d.get("label") or "").strip() and str(d.get("value") or "").strip():
            details.append({"label": str(d["label"]).strip()[:40], "value": str(d["value"]).strip()[:200]})
    out = {"wanted": wanted, "details": details[:6], "next": nxt}
    if (says := str(data.get("lead")).strip().lower()) in SAYS:
        out["lead"] = says
    shown = " ".join([wanted, nxt] + [d["label"] + " " + d["value"] for d in details])
    readable = in_owner_language(shown) if reads == "en" else not _owner_lang.needs_translation(shown, reads)
    if not wanted or not readable:
        return None  # not usable, or not in the owner's language: the notes from the call stay
    return out


def write(db: Session, call: Call) -> Optional[dict]:
    """Ask the AI for the call's notes and keep them on the call. None when no AI could write them."""
    from .ai_engine import agent_writer
    if not call.transcript or not _talked(call):
        return None
    w = agent_writer(db, call.user_id, "call_notes")
    if not w:
        return None
    from .models import User
    reads = _owner_lang.project_language(db, db.get(User, call.user_id))
    try:
        written = _parse(w(_prompt(call, from_call(call)), system_for(_owner_lang.READING[reads]), 500), reads)
    except Exception:
        log.exception("Call notes failed for call %s", call.id)
        return None
    if not written:
        return None
    before = lead_message(call)
    call.transcript = [{**call.transcript[0], "notes": written}] + call.transcript[1:]
    _update_lead(db, call, before)
    db.commit()
    return written


def lead_message(call: Call) -> str:
    """What a lead made from this call says, before the AI's notes are in."""
    return as_text(from_call(call))[:2000]


def _update_lead(db: Session, call: Call, before: str) -> None:
    """A lead the call created carries the call's notes as its message, once they are written. Only the part the
    call wrote is replaced, and only if nobody changed it since."""
    from .models import Lead
    lead = db.get(Lead, call.lead_id) if call.lead_id else None
    msg = (lead.message or "") if lead else ""
    if lead and lead.source == "voice" and lead.source_ref == str(call.id) and before and msg.endswith(before):
        lead.message = (msg[: len(msg) - len(before)] + as_text(notes(call)))[:4000]


def write_later(call_id: int) -> None:
    """Background task: write the notes once the call is over."""
    from .db import SessionLocal
    db = SessionLocal()
    try:
        call = db.get(Call, call_id)
        if call:
            write(db, call)
    except Exception:
        log.exception("Call notes failed for call %s", call_id)
    finally:
        db.close()
