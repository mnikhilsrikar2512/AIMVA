"""AI voice agent: lead qualification calls with sentiment analysis and human handoff.

- Browser calls: the frontend does speech-to-text / text-to-speech with the Web Speech API and
  sends each utterance to /turn; the agent replies (Gemini when configured, scripted otherwise).
- Phone calls: Twilio places the call and drives the same dialogue through TwiML <Gather> webhooks.
"""
import re
from datetime import timedelta
from typing import List, Optional
from xml.sax.saxutils import escape

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import ai_registry, call_hours, call_memory, call_notes, consent, speech
from ..config import settings
from ..provider_errors import refused
from ..db import get_db
from ..models import Call, Lead, LeadEvent, User, VoiceAgent, utcnow
from ..security import current_user
from ..services import integration_secret, sentiment
from ..webhooks import TwilioRequest, twilio_request
from .providers import writer
from .leads import create_lead

router = APIRouter(tags=["voice"])
HANDOFF_WORDS = re.compile(r"\b(human|real person|agent|representative|manager|talk to someone)\b", re.I)
LANGS = {"en-US": "English", "en-IN": "English (India)", "hi-IN": "Hindi", "te-IN": "Telugu", "ta-IN": "Tamil",
         "es-ES": "Spanish", "fr-FR": "French", "de-DE": "German", "ar-SA": "Arabic"}
DEFAULT_QUESTIONS = ["May I have your full name?", "What's the best phone number or email to reach you?",
                     "What are you looking for, and what's your budget?", "When would be a good time for a visit or demo?"]

# ---- call types (owner, 2026-12-03): one assistant, four kinds of call, picked by itself for each call ----------------
# Defaults live here; what the owner saves only overrides them. A new lead callback's first words and questions are the
# assistant's greeting and questions, so an assistant made before call types talks exactly as it did.
# {business}, {name} (the lead's first name) and {assistant} in first words are filled in on the call.
CALL_TYPES = {
    "new_lead": {"label": "New lead callback", "when": "Someone just left their number or asked about you.",
                 "goal": "Say a quick hello, ask the questions, and book a time.", "opener": "", "questions": []},
    "inbound": {"label": "Someone calls you", "when": "A lead or customer rings your business number.",
                "goal": ("Be a helpful receptionist: answer their question first from the business facts, then get their "
                         "name, best number and what they need, and offer to book a time."),
                "opener": "Hi, thank you for calling {business}!",
                "questions": ["How can I help you today?", "May I have your name?", "What's the best number to reach you on?",
                              "Would you like to book a time to visit or talk?"]},
    "reminder": {"label": "Appointment reminder", "when": "They have a visit booked in the next two days.",
                 "goal": ("Keep it short: check they can still make the booked time. If yes, confirm and say bye. If not, "
                          "find another time that suits them."),
                 "opener": "Hi {name}, this is {assistant} from {business}.",
                 "questions": ["Can you still make it?", "What day and time would suit you better?"]},
    "winback": {"label": "Old lead check-in", "when": "They asked about you a month or more ago, or were marked lost.",
                "goal": ("Light and friendly, no pressure: are they still looking, has anything changed, and offer a time "
                         "if they're interested. If they say no, thank them warmly and end the call."),
                "opener": "Hi {name}, this is {assistant} from {business}.",
                "questions": ["Are you still looking, or have your plans changed?",
                              "If you're interested, when would be a good time to visit or talk?"]},
}
REMINDER_WITHIN = timedelta(hours=48)  # a visit booked this soon gets a reminder call instead of the usual call
WINBACK_AFTER = timedelta(days=30)     # nothing heard from them for this long: a light check-in


def call_type(agent: VoiceAgent, kind: Optional[str]) -> dict:
    """One call type of this assistant: the defaults above with the owner's saved changes on top."""
    kind = kind if kind in CALL_TYPES else "new_lead"
    base = CALL_TYPES[kind]
    saved = ((getattr(agent, "call_types", None) or {}).get(kind) or {})
    out = {"key": kind, "label": base["label"], "when": base["when"], "goal": (saved.get("goal") or "").strip() or base["goal"],
           "on": kind == "new_lead" or saved.get("on") is not False, "custom_goal": bool((saved.get("goal") or "").strip())}
    if kind == "new_lead":
        out["opener"], out["questions"] = agent.greeting or "", list(agent.questions or [])
    else:
        out["opener"] = (saved.get("opener") or "").strip() or base["opener"]
        qs = [q.strip() for q in (saved.get("questions") or []) if isinstance(q, str) and q.strip()]
        out["questions"] = qs or list(base["questions"])
    return out


def call_kind(call: Call) -> str:
    return getattr(call, "kind", None) if getattr(call, "kind", None) in CALL_TYPES else "new_lead"


def _questions(agent: VoiceAgent, call: Call) -> list:
    """The questions this call asks: its type's (a new lead callback's are the assistant's own questions)."""
    return call_type(agent, call_kind(call))["questions"]


def _clean_types(raw) -> Optional[dict]:
    """What the owner sent for the call types, kept only where it is one of the four keys and a known field."""
    if not isinstance(raw, dict):
        return None
    out = {}
    for k, v in raw.items():
        if k not in CALL_TYPES or not isinstance(v, dict):
            continue
        keep = {f: v[f] for f in ("opener", "goal") if isinstance(v.get(f), str)}
        if isinstance(v.get("questions"), list):
            keep["questions"] = [q.strip()[:300] for q in v["questions"] if isinstance(q, str) and q.strip()][:12]
        if isinstance(v.get("on"), bool):
            keep["on"] = v["on"]
        out[k] = keep
    return out


def _upcoming_visit(db: Session, user_id: int, lead):
    """Their next booked visit, if it is within the reminder window (a booked call back is the call itself)."""
    from .. import booking as B
    b = B.upcoming_for(db, user_id, lead)
    now = B.now()
    return b if b and b.kind != "callback" and now < b.starts_at <= now + REMINDER_WITHIN else None


def _last_contact(db: Session, lead):
    """When we last heard from or spoke to them: their enquiry, a call, a booking or a WhatsApp message."""
    from ..models import Booking, WaMessage
    times = [lead.created_at, db.scalar(select(Call.created_at).where(Call.lead_id == lead.id).order_by(Call.created_at.desc())),
             db.scalar(select(Booking.created_at).where(Booking.lead_id == lead.id).order_by(Booking.created_at.desc()))]
    digits = re.sub(r"\D", "", lead.phone or "")[-10:]
    if len(digits) >= 8:
        times.append(db.scalar(select(WaMessage.created_at).where(WaMessage.user_id == lead.user_id, WaMessage.contact.like(f"%{digits}"))
                               .order_by(WaMessage.created_at.desc())))
    return max(t for t in times if t)


def pick_kind(db: Session, agent: VoiceAgent, lead=None, inbound: bool = False) -> str:
    """Which call this is: they rang us; a visit is coming up; they went quiet a month ago or were lost; else a new lead.
    A type the owner switched off falls back to the new lead callback."""
    from .. import booking as B
    if inbound:
        kind = "inbound"
    elif lead is None:
        kind = "new_lead"
    elif _upcoming_visit(db, agent.user_id, lead):
        kind = "reminder"
    elif lead.stage == "lost" or (lead.created_at and _last_contact(db, lead) <= B.now() - WINBACK_AFTER):
        kind = "winback"
    else:
        kind = "new_lead"
    return kind if call_type(agent, kind)["on"] else "new_lead"


class AgentIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    language: str = "en-US"
    greeting: str = "Hi! Thanks for your interest. I'm here to ask a few quick questions so we can help you better."
    instructions: str = "You are a friendly, concise sales assistant. Keep replies under 2 sentences."
    questions: List[str] = DEFAULT_QUESTIONS
    handoff_number: str = ""
    call_types: Optional[dict] = None  # {kind: {opener, goal, questions, on}}; left out = unchanged


def agent_out(a: VoiceAgent) -> dict:
    types = {k: {f: v for f, v in call_type(a, k).items() if f != "custom_goal"} for k in CALL_TYPES}
    return {"id": a.id, "name": a.name, "language": a.language, "greeting": a.greeting,
            "instructions": a.instructions, "questions": a.questions, "handoff_number": a.handoff_number,
            "enabled": a.enabled is not False, "voice": speech.voice_or_default(a.voice or ""), "created_at": a.created_at.isoformat(),
            "call_types": types}


def _apply(a: VoiceAgent, body: AgentIn) -> None:
    """Save the script. A new lead callback's first words and questions are the assistant's greeting and questions."""
    data = body.model_dump()
    types = _clean_types(data.pop("call_types", None))
    for k, v in data.items():
        setattr(a, k, v)
    if types is None:
        return
    # a new lead callback is always on, and its first words and questions are edited as greeting and questions
    nl = types.get("new_lead") or {}
    for f in ("opener", "questions", "on"):
        nl.pop(f, None)
    for k, v in types.items():  # what equals the default isn't stored, so a better default later still reaches it
        for f in [f for f in v if f in ("opener", "goal", "questions") and (v[f] == CALL_TYPES[k][f] or not v[f])]:
            del v[f]
        if v.get("on") is True:
            del v["on"]
    merged = {k: v for k, v in {**(a.call_types or {}), **types}.items() if v}
    a.call_types = merged or None


def call_out(c: Call, act: Optional[dict] = None) -> dict:
    return {"id": c.id, "agent_id": c.agent_id, "kind": call_kind(c), "lead_id": c.lead_id, "channel": c.channel, "to_number": c.to_number,
            "transcript": c.transcript, "sentiment": c.sentiment, "answers": c.answers, "status": c.status,
            "created_at": c.created_at.isoformat(), "incoming": bool(c.transcript and c.transcript[0].get("incoming")),
            "notes": call_notes.notes(c, act),  # what was said, in the owner's language; the transcript stays as it was said
            "scheduled_for": (lambda t: t.isoformat() if t else None)(scheduled_for(c))}


def _agent(db: Session, user: User, aid: int) -> VoiceAgent:
    a = db.get(VoiceAgent, aid)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Agent not found.")
    return a


@router.get("/api/voice/languages")
def languages():
    """Codes and names only. The list grows on its own when the multilingual voice engine is switched on."""
    return ai_registry.voice_languages()


def call_lang(agent: VoiceAgent, call: Call) -> str:
    """The language this call speaks: chosen when it started (from the lead), or switched on their first reply."""
    return (call.transcript[0].get("lang") if call.transcript else None) or agent.language


@router.get("/api/voice/agents")
def list_agents(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [agent_out(a) for a in db.scalars(select(VoiceAgent).where(VoiceAgent.user_id == user.id).order_by(VoiceAgent.id))]


@router.post("/api/voice/agents")
def create_agent(body: AgentIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = VoiceAgent(user_id=user.id)
    _apply(a, body)
    db.add(a)
    db.commit()
    return agent_out(a)


@router.put("/api/voice/agents/{aid}")
def update_agent(aid: int, body: AgentIn, user: User = Depends(current_user), db: Session = Depends(get_db), req: Request = None):
    from .. import made
    a = _agent(db, user, aid)
    before = made.snapshot("call_script", a)
    _apply(a, body)
    if made.snapshot("call_script", a) != before:  # a hand edit is a version in the changes panel too
        made.record(db, "call_script", a, getattr(getattr(getattr(req, "state", None), "person", None), "id", None), note="Edited by hand")
    db.commit()
    return agent_out(a)


SAMPLE = {"en": "Hi, thanks for calling. I can help you with that right away. What's your name?",
          "hi": "नमस्ते, कॉल करने के लिए धन्यवाद। मैं अभी आपकी मदद कर सकती हूँ। आपका नाम क्या है?",
          "te": "నమస్తే, కాల్ చేసినందుకు థాంక్స్. నేను ఇప్పుడే మీకు సహాయం చేస్తాను. మీ పేరు ఏంటి?",
          "ta": "வணக்கம், கால் பண்ணதுக்கு நன்றி. இப்போவே உதவி பண்றேன். உங்க பேர் என்ன?"}


@router.get("/api/voice/voices")
def voices(lang: str = "en-IN", user: User = Depends(current_user)):
    """The six voices to pick from, each with a short sample in the assistant's language (empty when the
    multilingual voice isn't switched on: calls then use the phone network's own voice)."""
    code = lang if lang in ai_registry.voice_languages() else "en-IN"
    text = SAMPLE.get(code[:2], SAMPLE["en"])
    if not speech.speaks(code):
        code, text = "en-IN", SAMPLE["en"]
    return [{"key": k, "label": v, "sample_url": speech.stream_url(text, code, k)} for k, v in speech.VOICES.items()]


class VoiceIn(BaseModel):
    voice: str


@router.put("/api/voice/agents/{aid}/voice")
def set_voice(aid: int, body: VoiceIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.voice not in speech.VOICES:
        raise HTTPException(400, "Pick one of the six voices.")
    a = _agent(db, user, aid)
    a.voice = body.voice
    db.commit()
    return agent_out(a)


@router.delete("/api/voice/agents/{aid}")
def delete_agent(aid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    db.delete(_agent(db, user, aid))
    db.commit()
    return {"ok": True}


# ---- dialogue engine --------------------------------------------------------
# A switch of language must not change who is talking: same warmth, same short spoken sentences.
SAME_TONE = ("Keep exactly the same warm, friendly, relaxed tone and short sentences as the rest of the call. Speak "
             "everyday spoken {lang}, the way people really talk on the phone (mixing in common English words is fine), "
             "not formal or written language. Use the caller's first name only, without honorifics, as in English. "
             + "{spoken}")
# Sound like a person on the phone, not a form being read out (owner, 2026-11-29: "should sound more natural").
SPOKEN = ("This is spoken aloud on a phone call, so: one or two short sentences, at most about 30 words; contractions "
          "(I'll, you're, that's); react to what they actually said in a few words and vary it (never the same 'Got it' "
          "every time); use their name only now and then, not in every reply; no lists, no line breaks, no emojis, no "
          "brackets; ask one thing at a time, casually, the way a friendly receptionist would. Sound like a real person: now and "
          "then (about one reply in three, never two in a row) open with a small natural sound that fits what they said, "
          "like 'Hmm,' 'Oh, nice!' 'Ah, okay,' 'Right,' or 'Ooh,' (or the everyday equivalent in the call's language, "
          "e.g. 'Achha,' in Hindi); use commas for natural little pauses.")


# Callers ask things the script doesn't cover ("where are you?", "do you do weekends?"). Answer, then carry on.
OFF_SCRIPT = ("If the caller asked a question or said something off the script, first answer it in one short sentence from "
              "the facts above; if the facts don't cover it, say the team will confirm it, never guess a price, time or "
              "promise. Then carry on with the task. If their message also answers the current question, count it.")


def spoken(text: str) -> str:
    """Text the voice reads well: no emojis, markdown, line breaks or bracketed asides."""
    t = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]", "", text or "")
    t = re.sub(r"[*_#`>]+", "", t)
    t = re.sub(r"\s*\([^)]{0,80}\)", "", t)
    return re.sub(r"\s+", " ", t).strip()


def _asks(text: str) -> bool:
    return text.rstrip().rstrip('"\'”).').endswith(("?", "？"))


def _wrapping(call: Call) -> bool:
    """The agent already tried to close the call but asked something, so it waited for one more answer."""
    agent_turns = [t for t in call.transcript if t["role"] == "agent"]
    return bool(agent_turns and agent_turns[-1].get("wrap"))


def business_facts(db: Session, user_id: int, lead=None) -> str:
    """What the assistant may say about the business when a lead asks something off the script: the profile from
    setup, the product and campaign the lead came from, and that product's page brief (else the newest page's).
    Nothing else, so it never invents prices or promises."""
    from ..made import _business, _profile
    from ..models import Campaign, Product, Site
    user = db.get(User, user_id)
    if not user:
        return ""
    p = _profile(user)
    camp = db.get(Campaign, lead.campaign_id) if lead is not None and lead.campaign_id else None
    camp = camp if camp and camp.user_id == user_id else None
    pid = (lead.product_id if lead is not None else None) or (camp.product_id if camp else None)
    prod = db.get(Product, pid) if pid else None
    prod = prod if prod and prod.user_id == user_id else None
    site = (db.scalar(select(Site).where(Site.user_id == user_id, Site.product_id == prod.id).order_by(Site.id.desc()))
            if prod else None) or db.scalar(select(Site).where(Site.user_id == user_id).order_by(Site.id.desc()))
    brief = (site.brief or {}) if site else {}
    bits = {"Business": _business(user), "Industry": user.industry or p.get("industry"), "What it offers": brief.get("offer") or p.get("offer"),
            "About": brief.get("about"), "Benefits": ", ".join(brief.get("features") or [])[:400],
            "Area": p.get("area") or p.get("city") or brief.get("address"), "Phone": brief.get("phone"),
            "Prices": brief.get("price_from") or p.get("price_from")}
    faqs = "; ".join(f"Q: {f.get('q')} A: {f.get('a')}" for f in (brief.get("faqs") or [])[:5] if isinstance(f, dict))
    # The brand book: owner edits and Brand Kit first, then pages, then what their existing website says (brand DNA).
    from ..brand_book import build
    book = build(db, user)
    for k, v in {"Tagline": book.get("tagline"), "About": book.get("what"), "What it offers": book.get("offer"),
                 "Who it's for": book.get("audience"), "Area": book.get("area"), "Phone": book.get("phone")}.items():
        if v and not bits.get(k):
            bits[k] = str(v)[:400]
    cr = (camp.creative or {}) if camp else {}
    if prod:  # what this lead is interested in comes first, so answers are about it
        bits = {"Product/service they enquired about": f"{prod.name} ({prod.kind})",
                "Details from the owner": (prod.notes or "")[:600], **bits}
    if camp:
        bits["Ad they responded to"] = " - ".join(str(x) for x in (cr.get("headline"), cr.get("text"), cr.get("cta")) if x)[:500] or camp.name
    out = ". ".join(f"{k}: {v}" for k, v in bits.items() if v)
    from ..owner_answers import facts as owner_answers
    told = owner_answers(db, user_id)  # what the owner answered when AIMVA didn't know
    return (out + (f". FAQs: {faqs}" if faqs else ""))[:2600] + (f". Answers from the owner: {told}" if told else "")


# ---- the basic rules every call follows (owner, 2026-11-29: "follow all the basic rules a call assistant must follow") --
# 1. Say who is calling, from which business, that it is an AI assistant and why, then ask if now is a good time.
# 2. Never claim to be a person. 3. "Don't call me" ends the call and the number is never called again.
# 4. "Not interested" or "busy" ends the call politely. 5. Silence or voicemail: no talking to an empty line.
# 6. Read back what was agreed before goodbye. 7. Calls only 9 am to 9 pm in their time (call_hours.py), never to
# a number that opted out (opt_out.py), and a person on request (HANDOFF_WORDS).
HONEST = ("You are an AI assistant for the business. If they ask whether you're a real person or a robot, say honestly "
          "that you're the business's AI assistant and offer a person from the team; never claim to be human. Be polite, "
          "never pushy: no pressure, no arguing, no repeated selling after a no.")
DONT_CALL = re.compile(r"\b(don'?t|do not|never|stop) (call|calling|ring)|stop calling|remove (me|my number)|"
                       r"\bcall mat\b|\bmat call\b|phone mat|call na karo|call band", re.I)
NOT_NOW = re.compile(r"\b(busy|driving|in a meeting|not (a good|the right) time|bad time|call (me )?later|later please|"
                     r"not now|baad mein|abhi nahi|abhi nahin|tarvata|apparam|aamele)\b", re.I)
NOT_INTERESTED = re.compile(r"\b(not interested|no interest|no thanks|no thank you|don'?t want|do not want|nahi chahiye|"
                            r"interest nahi|vaddu|venda|beda)\b", re.I)
MAX_TURNS = 20      # a long call goes to the team instead of going round in circles
MAX_SILENCE = 2     # unanswered prompts in a row before the call is closed
# What a person says when the line goes quiet: check they're there, wait once more, then let them go kindly.
# (owner, 2026-12-03: "if the reply doesn't come, ask if they are still there")
QUIET = {"en": ["Sorry, I didn't catch that. Are you still there?",
                "No rush, I'm still here. Just say something whenever you're ready.",
                "Hmm, I can't hear you, so I'll let you go for now. We'll send you a message instead. Take care. Goodbye!"],
         "hi": ["माफ़ कीजिए, मैं सुन नहीं पाई। क्या आप लाइन पर हैं?",
                "कोई जल्दी नहीं, मैं यहीं हूँ। जब तैयार हों, बोलिए।",
                "लगता है आवाज़ नहीं आ रही, तो अभी फ़ोन रखती हूँ। हम आपको मैसेज भेज देंगे। धन्यवाद, बाय!"],
         "te": ["సారీ, నాకు వినిపించలేదు. మీరు లైన్‌లో ఉన్నారా?",
                "తొందర లేదు, నేను ఇక్కడే ఉన్నాను. మీరు రెడీ అయినప్పుడు చెప్పండి.",
                "మీ మాట వినిపించట్లేదు, అందుకే ఇప్పుడు కాల్ పెట్టేస్తాను. మేము మీకు మెసేజ్ పంపిస్తాం. థాంక్స్, బై!"],
         "ta": ["மன்னிக்கணும், சரியா கேட்கல. லைன்ல இருக்கீங்களா?",
                "அவசரம் இல்ல, நான் இங்கயே இருக்கேன். ரெடியானதும் சொல்லுங்க.",
                "உங்க குரல் கேட்கல, அதனால இப்போ கால் வைக்கிறேன். உங்களுக்கு மெசேஜ் அனுப்புறோம். நன்றி, பை!"]}


def quiet_line(code: str, quiet: int) -> str:
    lines = QUIET.get((code or "en")[:2], QUIET["en"])
    return lines[min(quiet, len(lines)) - 1] if quiet <= MAX_SILENCE else lines[-1]


def _fill(text: str, **vals) -> str:
    """First words with {business}, {name} and {assistant} filled in; an unknown name is simply left out."""
    for k, v in vals.items():
        text = text.replace("{" + k + "}", v) if v else re.sub(r"\s*\{" + k + r"\}", "", text)
    return text.strip()


def outbound_opening(db: Session, agent: VoiceAgent, lead=None, kind: str = "new_lead", booking=None) -> str:
    """Who is calling, from where, that it's an AI assistant and why, then permission to carry on (a reminder asks
    straight away whether they can still make it)."""
    from ..made import _business
    user = db.get(User, agent.user_id)
    business = (_business(user) if user else "") or "the business"
    name = ((getattr(lead, "name", "") or "").split() or [""])[0]
    t = call_type(agent, kind)
    who = agent.name or "the assistant"
    hello = _fill(t["opener"], business=business, name=name, assistant=who) or \
        f"Hi{' ' + name if name else ''}, this is {who} from {business}."
    if t["key"] == "reminder":
        from .. import booking as B
        when = ""
        if booking is not None:
            lab = B.label(booking.starts_at)
            when = f" booked for {lab[0].lower() + lab[1:] if lab.startswith(('Today', 'Tomorrow')) else lab}"
        first = t["questions"][0] if t["questions"] else "Can you still make it?"
        return f"{hello} I'm {business}'s AI assistant, calling about your visit{when}. {first}"
    if t["key"] == "winback":
        return (f"{hello} I'm {business}'s AI assistant, just checking in since you asked about us a while back. "
                "Is now a good time for a quick chat?")
    return (f"{hello} I'm {business}'s AI assistant, calling about your enquiry. "
            "Is now a good time for a quick two-minute chat?")


def _first_turn(db: Session, agent: VoiceAgent, kind: str, lead=None, inbound: bool = False, lang: Optional[str] = None,
                known: Optional[dict] = None) -> dict:
    """The call's opening line and what it waits for: permission to talk, an answer to the reminder, or (when they
    rang us) what they need."""
    if inbound:
        t = {"role": "agent", "text": incoming_greeting(db, agent, kind, lead, known), "incoming": True}
    elif kind == "reminder":
        b = _upcoming_visit(db, agent.user_id, lead) if lead is not None else None
        t = {"role": "agent", "text": outbound_opening(db, agent, lead, kind, b),
             **({"booking": {"id": b.id, "at": b.starts_at.isoformat()}} if b else {})}
    else:
        t = {"role": "agent", "text": outbound_opening(db, agent, lead, kind), "permission": "asked"}
    return {**t, **({"lang": lang} if lang else {})}


def _end(call: Call, status: str, reply: str) -> str:
    call.status = status
    return reply


def _rule_reply(db: Session, agent: VoiceAgent, call: Call, text: str) -> Optional[str]:
    """A reply the rules require instead of the script, or None. Sets the call's end status when it ends the call."""
    from .. import opt_out
    user_turns = [t for t in call.transcript if t["role"] == "user"]
    if DONT_CALL.search(text) or opt_out.wants_out(text):
        number = call.to_number or ""
        if call.channel == "phone" and number:
            opt_out.opt_out(db, agent.user_id, number, source="call", note=text[:200])
        return _end(call, "opted_out", "I'm sorry for the trouble. I've taken your number off our list, and we won't call "
                                       "you again. Have a good day. Goodbye.")
    t0 = call.transcript[0] if call.transcript else {}
    if t0.get("permission") == "asked" and len(user_turns) == 1:  # their answer to "is now a good time?"
        _remember(call, permission="given")
        if NOT_INTERESTED.search(text):
            return _end(call, "declined", "No problem at all, thanks for your time. Have a good day. Goodbye.")
        if NOT_NOW.search(text) or _said_no(text):
            return _end(call, "busy", "No problem, I'll let you go. The team will get back to you at a better time. Goodbye.")
        return None  # yes, or they just started talking: carry on with the first question
    if NOT_INTERESTED.search(text) and not call.answers:
        return _end(call, "declined", "No problem at all, thanks for your time. Have a good day. Goodbye.")
    if len(user_turns) > MAX_TURNS:
        return _end(call, "handoff", "Thanks for your patience. Someone from our team will call you back to sort out the "
                                     "rest. Goodbye.")
    return None


# A reminder's "yes" must not be "no problem, but I can't come"; a check-in's "no" must not be "not decided yet".
CANT_COME = re.compile(r"^\s*(no|nope|nah)\b|can'?t|cannot|won'?t|not able|unable|reschedul|another (day|time)|change|"
                       r"nahi|nahin|kudaradu|mudiyadu|aagalla", re.I)
NOT_LOOKING = re.compile(r"^\s*(no|nope|nah)\b|not (looking|anymore|any more|now)|no longer|already (bought|found|got|booked|took)|"
                         r"found (one|something|another|a)|bought|went with", re.I)


def _type_reply(agent: VoiceAgent, call: Call, q: Optional[str], text: str) -> Optional[str]:
    """What a reminder or a check-in says straight after the answer to its first question, or None to carry on."""
    kind, qs = call_kind(call), _questions(agent, call)
    if not q or not qs or q != qs[0]:
        return None
    if kind == "reminder" and YES.search(text or "") and not CANT_COME.search(text or ""):
        return _end(call, "completed", "Great, we'll see you then. Thanks, and have a good day. Goodbye!")
    if kind == "winback" and (NOT_LOOKING.search(text or "") or NOT_INTERESTED.search(text or "")):
        return _end(call, "declined", "No problem at all, thanks for letting me know. If anything changes, we're just a call "
                                      "away. Have a good day. Goodbye!")
    return None


def _unanswered(agent: VoiceAgent, call: Call) -> list:
    """The call's questions still to ask, in order. Some may be answered before the call starts (a returning lead's
    name and number, call_memory.known_answers), so this is not simply the questions after len(answers)."""
    have = call.answers or {}
    return [q for q in _questions(agent, call) if q not in have]


def _record(agent: VoiceAgent, call: Call, user_text: str) -> Optional[str]:
    """Save their words as the answer to the current question; the question, or None (a question back isn't one)."""
    asked = [t for t in call.transcript if t["role"] == "agent"]
    left = _unanswered(agent, call)
    # Their first words answer "is now a good time?", not the first question: counting them as that answer shifted every
    # later answer onto the wrong question (found 2026-12-21; the notes were right, the saved answers were not).
    if asked and asked[0].get("permission") and sum(1 for t in call.transcript if t["role"] == "user") == 1:
        return None
    if left and asked and not _asks(user_text):
        q = left[0]
        call.answers = {**call.answers, q: user_text}
        return q
    return None


def _next_reply(agent: VoiceAgent, call: Call, user_text: str, write=None, facts: str = "", record: bool = True,
                memory: str = "") -> str:
    if record:
        _record(agent, call, user_text)
    asked = [t for t in call.transcript if t["role"] == "agent"]
    t = call_type(agent, call_kind(call))
    remaining = _unanswered(agent, call)
    history = "\n".join(f"{t['role']}: {t['text']}" for t in call.transcript[-12:])
    lang = ai_registry.voice_languages().get(call_lang(agent, call), LANGS.get(agent.language, "English"))
    if remaining:
        task = (f"Questions still to ask, in order: {remaining}.\nReact briefly, then ask the next question in your own casual "
                "words, short, the way you'd say it out loud (don't read it word for word).")
    elif _wrapping(call):
        task = "You already wrapped up. Answer them in one short sentence if needed, then say goodbye. Do not ask anything."
    else:
        agreed = (call.transcript[0].get("agreed") or {}) if call.transcript else {}
        when = ""
        if agreed.get("at"):
            from datetime import datetime
            from .. import booking as B
            when = f" Read back the time they agreed, exactly: {B.label(datetime.fromisoformat(agreed['at']))}."
        task = ("All questions are answered. Thank them, briefly read back what was agreed (their name and the next step)"
                f" in one sentence, and say goodbye.{when} Do not ask any question: the call ends after this.")
    # Only a time the calendar found free is agreed. Otherwise the assistant must not tell the caller a visit is booked or confirmed
    # (found 2026-12-21: with the booking calendar off it said "your booking is confirmed" and nothing was booked).
    if not ((call.transcript[0].get("agreed") or {}).get("at") if call.transcript else None):
        task += (" Never say a visit or time is booked or confirmed: say you've noted what they want and the team will confirm "
                 "the time with them.")
    said = [t["text"] for t in call.transcript if t["role"] == "agent"][-1:]
    name = next((a.split()[0] for q, a in (call.answers or {}).items() if re.search(r"\bname\b", q, re.I) and a.strip()), "")
    if name and said and re.search(rf"\b{re.escape(name)}\b", said[0], re.I):
        task += f" Don't say {name}'s name in this reply."
    if t["key"] != "new_lead" or t["custom_goal"]:  # an assistant from before call types gets the same prompt as before
        task = f"This call is a {t['label'].lower()}. Its goal: {t['goal']}\n{task}"
    ai = write and write(f"Conversation so far:\n{history}\nuser: {user_text}\n\n"
             + (f"Facts about the business (the only things you may state): {facts}\n" if facts else "")
             + (f"{REMEMBER}\n{memory}\n" if memory else "")
             + f"{task}\n{OFF_SCRIPT}\nReply in {lang} as the agent. {SAME_TONE.format(lang=lang, spoken=SPOKEN)}",
             system=f"{agent.instructions}\n{HONEST}".strip(), max_tokens=220)
    if ai:
        return spoken(ai)
    if remaining:
        return ("Thanks! " if asked else "") + remaining[0]
    return "Thank you, that's everything I need. Our team will confirm your visit shortly. Have a great day!"


# What the assistant knows about a returning lead (app/call_memory.py) goes into every reply's prompt under this line.
REMEMBER = ("What you already know about this person from before (their enquiry, WhatsApp chat, earlier calls, bookings). "
            "Use it naturally, like a receptionist who remembers them: don't ask again for anything in it, refer to it "
            "when it helps (\"about the visit you booked for Saturday\"), never read it out as a list, and never mention "
            "where it came from. Their bookings here are real; anything else in it is what was said, not a promise:")


def _extract_contact(answers: dict) -> dict:
    blob = " ".join(answers.values())
    email = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", blob)
    phone = re.search(r"\+?\d[\d\s-]{8,}\d", blob)
    name = next((a for q, a in answers.items() if re.search(r"\bname\b", q, re.I)), None)
    if name is None:  # older custom scripts: the first answer was always the name
        name = next(iter(answers.values()), "") if answers else ""
    name = re.sub(r"^(my name is|i am|i'm|this is)\s+", "", name, flags=re.I).strip()[:80]
    return {"name": name, "email": email.group(0) if email else "", "phone": phone.group(0) if phone else ""}


def _follow_language(agent: VoiceAgent, call: Call, text: str, written: bool = False, heard: Optional[str] = None) -> None:
    """Carry on in the caller's language whenever they switch to one the call can speak (or ask for one).
    `heard` is the language speech-to-text recognised; `written` is a typed answer (browser test call)."""
    cur = call_lang(agent, call)
    m = speech._ASK.search(text or "")  # "please talk in Tamil" wins over the language it was said in
    asked = speech.NAMES[m.group(1).lower()] if m else None
    if heard and heard in ai_registry.voice_languages() and not (asked and asked != heard):
        # what speech-to-text recognised is the surest signal (e.g. Marathi and Hindi share a script)
        new = cur if heard[:2] == cur[:2] else heard
    else:
        new = speech.call_language(cur, text, written=written)
    if new != cur and call.transcript:
        call.transcript = [{**call.transcript[0], "lang": new}] + call.transcript[1:]


def _process_turn(db: Session, agent: VoiceAgent, call: Call, text: str, written: bool = False,
                  heard: Optional[str] = None) -> dict:
    _follow_language(agent, call, text, written, heard)
    s = sentiment(text)
    call.transcript = call.transcript + [{"role": "user", "text": text, "sentiment": s}]
    user_turns = [t["sentiment"] for t in call.transcript if t["role"] == "user"]
    call.sentiment = round(sum(user_turns) / len(user_turns), 3)
    wrap, offer = False, None
    permission_turn = bool(call.transcript and call.transcript[0].get("permission") == "asked")
    ruled = _rule_reply(db, agent, call, text)
    if ruled:
        reply = ruled
    elif HANDOFF_WORDS.search(text) or s <= -0.6:
        reply = ("I understand. Let me connect you with a member of our team right away."
                 if agent.handoff_number else "I understand. A member of our team will call you back shortly.")
        call.status = "handoff"
    else:
        wrapping = _wrapping(call)
        offered = _pending_offer(call)
        if offered and _said_yes(text):  # "yes" to the nearest free time: that is their answer
            call.answers = {**call.answers, offered["q"]: offered["label"]}
            _remember(call, agreed={"at": offered["at"], "kind": offered["kind"]})
            q = None
        elif offered and _said_no(text):
            q = None  # the time question stays open: the assistant asks for another time
        elif permission_turn:
            q = None  # "yes, go ahead" is not the answer to the first question
        elif offered and _when(db, agent.user_id, text) is None:
            q, offer = None, offered  # neither yes, no nor another time: ask once more
        else:
            q = _record(agent, call, text)
        typed = _type_reply(agent, call, q, text)
        if typed:
            reply = typed
        else:
            if q and TIME_QUESTION.search(q):
                offer = _check_time(db, agent, call, q, text)
            if offer:
                reply = offer["say"]
            else:
                lead = db.get(Lead, call.lead_id) if call.lead_id else None
                reply = _next_reply(agent, call, text, writer(db, agent.user_id, agent="call_assistant"),
                                    business_facts(db, agent.user_id, lead), record=False,
                                    memory=call_memory.remember(db, agent.user_id, lead, call.id))
            if len(call.answers) >= len(_questions(agent, call)):
                if _asks(reply) and not wrapping:
                    wrap = True  # it asked them something: hear the answer before hanging up
                else:
                    call.status = "completed"
    extra = {**({"wrap": True} if wrap else {}), **({"offer": offer} if offer and not wrap else {})}
    call.transcript = call.transcript + [{"role": "agent", "text": reply, **extra}]
    db.commit()
    return {"reply": reply, "sentiment": s, "status": call.status, "call": call_out(call)}


# "When would you like to visit?", not "Is this a good time to talk?"
TIME_QUESTION = re.compile(r"\b(when|what time|which time|date|which day|what day|visit|demo|call ?back|appointment|slot|schedule)\b", re.I)
AGREED_SLACK = timedelta(minutes=15)  # "4:10 pm" taking the 4:00 slot counts as the time they said
NEAREST_WITHIN_H = 2                   # look this far before the asked time (and up to the next day after it)


YES = re.compile(r"\b(yes|yeah|yep|ok|okay|sure|fine|perfect|works|great|haan?|han|ji|theek|thik|achha|acha|avunu|sare|seri|"
                 r"sari|howdu|houdu)\b|हाँ|हां|ठीक|అవును|సరే|ஆமா|சரி|ಹೌದು|ಸರಿ|হ্যাঁ|ঠিক", re.I)
NO = re.compile(r"\b(no|nope|nah|not|nahi|nahin|nai|vaddu|kaadu|venda|illa|beda|another|other|different|later)\b"
                r"|नहीं|నహీ|వద్దు|కాదు|வேண்டாம்|இல்லை|ಬೇಡ|না", re.I)


def _said_yes(text: str) -> bool:
    return bool(YES.search(text or "")) and not NO.search(text or "")


def _said_no(text: str) -> bool:
    return bool(NO.search(text or "")) and not YES.search(text or "")


def _pending_offer(call: Call) -> Optional[dict]:
    """The free time the assistant just offered and is waiting on a yes for, if any."""
    agent_turns = [t for t in call.transcript if t["role"] == "agent"]
    return (agent_turns[-1].get("offer") if agent_turns else None) or None


def _remember(call: Call, **kv) -> None:
    call.transcript = [{**call.transcript[0], **kv}] + call.transcript[1:]


def _kind(question: str) -> str:
    return "callback" if re.search(r"\bcall", question, re.I) and not re.search(r"visit|demo|appointment", question, re.I) else "visit"


def _when(db: Session, user_id: int, text: str):
    """The moment (naive UTC) they named, or None. Read in English first if they said it in another language."""
    from datetime import datetime
    from .. import booking as B
    day, minutes = B.parse_when(text)
    if day is None or minutes is None:
        write = writer(db, user_id, agent="call_assistant")
        english = write and write(f"Rewrite this day and time in plain English words, like 'tomorrow at 5 pm' or 'Saturday at "
                                  f"11 am'. Reply with only that, or 'none'.\n{text}", max_tokens=30)
        if english and "none" not in english.lower():
            day, minutes = B.parse_when(english)
    if day is None or minutes is None:
        return None
    return B.to_utc(datetime.combine(day, datetime.min.time()) + timedelta(minutes=minutes))


def _check_time(db: Session, agent: VoiceAgent, call: Call, question: str, text: str) -> Optional[dict]:
    """They just named a time. Free: it is agreed. Taken: their answer is put back and the assistant offers the nearest
    free time, booking it only once they say yes (owner, 2026-11-29). None means carry on as usual."""
    from .. import booking as B
    from ..models import Lead
    uid = agent.user_id
    if not B.is_on(db, uid):
        return None
    want = _when(db, uid, text)
    if want is None:
        return None  # the team confirms it after the call
    kind = _kind(question)
    lead = db.get(Lead, call.lead_id) if call.lead_id else None
    phone = (lead.phone if lead else "") or call.to_number or ""
    slots = B.free_slots(db, uid, kind, start=want - timedelta(hours=NEAREST_WITHIN_H), days=2, phone=phone)
    if not slots:
        return None
    at = B.nearest(slots, want, 1)[0]
    if abs(at - want) <= AGREED_SLACK:
        _remember(call, agreed={"at": at.isoformat(), "kind": kind})
        return None
    call.answers = {k: v for k, v in call.answers.items() if k != question}
    asked_for, free = B.label(want), B.label(at)
    english = f"Sorry, {asked_for} is already booked. The nearest free time is {free}. Does that work for you?"
    lang = ai_registry.voice_languages().get(call_lang(agent, call), "English")
    say = english
    if not lang.lower().startswith("english"):
        write = writer(db, uid, agent="call_assistant")
        said = write and write(f"Say this in {lang}, as one or two short spoken sentences on a phone call, keeping the day and "
                               f"time exact. Reply with only what to say.\n{english}", max_tokens=120)
        say = spoken(said) if said else english
    return {"say": say, "q": question, "at": at.isoformat(), "label": free, "kind": kind}


def _book_from_call(db: Session, user_id: int, call: Call) -> None:
    """The time agreed on the call goes on the calendar (owner, 2026-11-29: call -> calendar). Only a time the caller
    said yes to is booked: either the time they named, which was free, or the nearest free one they accepted."""
    from datetime import datetime
    from .. import booking as B
    from ..models import Lead
    from .leads import add_event
    asked = [(q, a) for q, a in (call.answers or {}).items() if TIME_QUESTION.search(q)]
    if not asked or not B.is_on(db, user_id):
        return
    question, text = asked[-1]
    user, lead = db.get(User, user_id), (db.get(Lead, call.lead_id) if call.lead_id else None)
    agreed = (call.transcript[0].get("agreed") if call.transcript else None) or {}
    if not user or not agreed.get("at"):
        if lead:
            add_event(db, lead, "call", "Asked for a time on the call", f"They said: {text[:200]}. Confirm a time with them.")
            db.commit()
        return
    at, kind = datetime.fromisoformat(agreed["at"]), agreed.get("kind") or _kind(question)
    phone = (lead.phone if lead else "") or call.to_number or ""
    from ..models import Booking
    reminded = (call.transcript[0].get("booking") or {}) if call.transcript else {}
    old = db.get(Booking, reminded["id"]) if reminded.get("id") else None
    try:
        if old and old.user_id == user_id and old.status in B.ACTIVE:  # a reminder call: their visit moves, no second booking
            b = B.move(db, user, old, at, by="call")
        else:
            b = B.book(db, user, at, kind=kind, lead=lead, source="call", name=(lead.name if lead else ""), phone=phone,
                       note=f"Agreed on a call: {text[:200]}")
    except B.SlotTaken:  # someone took it in the minutes since
        if lead:
            add_event(db, lead, "call", "Agreed time was taken meanwhile", f"They agreed to {B.label(at)}. Offer them another time.")
            db.commit()
        return
    if lead:
        add_event(db, lead, "call", "Booked on the call", B.booking_out(db, b).get("label", ""))
        db.commit()
        from .bookings import _tell
        _tell(db, user, b, "booked")  # they also get it in writing, and can reply CHANGE


def _finish(db: Session, user_id: int, call: Call, bg: Optional[BackgroundTasks]) -> None:
    from .. import usage
    usage.record_call(db, call)  # once per call; Twilio's status callback may count it first, with the exact length
    if bg is not None:
        bg.add_task(call_notes.write_later, call.id)  # after the lead and booking below, so the lead gets the notes
    if call.channel == "browser":  # a practice call only shows how the assistant talks: never a lead or a booking
        return
    wants_person = call.status == "handoff"
    if (call.answers or wants_person) and call.lead_id is None and call_notes._talked(call):  # pre-filled answers alone aren't a lead
        _make_lead(db, user_id, call, bg)
    if wants_person and call.lead_id:  # a job, so the caller doesn't wait on the line while the email goes out
        from .. import jobs
        jobs.start(bg, db, "call_handoff", {"call_id": call.id}, user_id=user_id, key=f"call_handoff:{call.id}", max_attempts=2)
    if call.answers and call.status == "completed":
        try:
            _book_from_call(db, user_id, call)
        except Exception:  # booking is a bonus: a failure here must never lose the call or the lead
            import logging
            logging.getLogger("aimva.voice").exception("Booking from call %s failed", call.id)


def _caller_id(call: Call) -> str:
    """The number someone rang us from, when it is a real one (not hidden, not a short code)."""
    incoming = call.kind == "inbound" or bool(call.transcript and call.transcript[0].get("incoming"))
    return (call.to_number or "") if incoming and len(re.sub(r"\D", "", call.to_number or "")) >= 10 else ""


def _make_lead(db: Session, user_id: int, call: Call, bg: Optional[BackgroundTasks]) -> None:
    """Someone new on the phone becomes a lead: by the number or email they said, or, when they rang us, by the
    number they rang from (a caller shouldn't have to read out the number we can already see)."""
    c = _extract_contact(call.answers)
    c["phone"] = c["phone"] or _caller_id(call)
    if c["email"] or c["phone"]:
        lead = create_lead(db, user_id, bg, name=c["name"], email=c["email"], phone=c["phone"] or call.to_number,
                           message=call_notes.lead_message(call), source="voice", source_ref=str(call.id))
        from .. import lead_reply
        spoke = call.transcript[0].get("lang") if call.transcript else None
        if spoke in lead_reply.LANGUAGES and spoke != "en" and lead.language in ("", "en"):
            lead.language = spoke  # replies to them follow the language they spoke on the call
        call.lead_id = lead.id
        db.commit()


# ---- browser calls ------------------------------------------------------------
def _browser_audio(agent: VoiceAgent, call: Call, text: str) -> Optional[str]:
    """The natural multilingual voice for a browser test call (same audio a phone call plays), or None so the
    browser speaks it itself. Relative, so it loads from the app's own origin."""
    code = call_lang(agent, call)
    return speech.stream_url(text, code, getattr(agent, "voice", "") or "") if speech.speaks(code) else None


def incoming_greeting(db: Session, agent: VoiceAgent, kind: str = "inbound", lead=None, known: Optional[dict] = None) -> str:
    """Someone rang the business: the assistant answers as the business, not as a caller ("...calling from...").
    A lead we already know is greeted by name, like a receptionist who recognises the number."""
    from ..made import _business
    user = db.get(User, agent.user_id)
    t = call_type(agent, kind)
    left = [q for q in t["questions"] if q not in (known or {})]  # never open with a question we know the answer to
    first = left[0] if left else "How can I help you today?"
    business = _business(user) if user else "us"
    name = ((getattr(lead, "name", "") or "").split() or [""])[0]
    if t["key"] == "inbound":
        hello = _fill(t["opener"], business=business, name=name, assistant=agent.name or "")
        if name and "{name}" not in t["opener"]:
            hello = f"{hello} Good to hear from you again, {name}."
        return f"{hello} I'm {business}'s AI assistant. {first}".strip()
    return f"Hello, thank you for calling {business}. I'm {business}'s AI assistant, and I can help you right away. {first}".strip()


class StartIn(BaseModel):
    incoming: bool = False  # practise a call where the lead rings you
    kind: Optional[str] = None  # try one call type: new_lead | inbound | reminder | winback


@router.post("/api/voice/agents/{aid}/calls")
def start_call(aid: int, body: Optional[StartIn] = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _agent(db, user, aid)
    from .. import usage
    from . import voice_live
    usage.check_call(db, user)  # practice calls use the same voice and AI as real ones
    kind = body.kind if body and body.kind in CALL_TYPES else ("inbound" if body and body.incoming else "new_lead")
    first = _first_turn(db, a, kind, inbound=kind == "inbound")  # a practice call tries the type even when it's switched off
    greeting = first["text"]
    c = Call(user_id=user.id, agent_id=a.id, channel="browser", kind=kind, transcript=[first])
    db.add(c)
    db.commit()
    return {"reply": greeting, "audio_url": _browser_audio(a, c, greeting), "listens": speech.listens(), "live": voice_live.live_available(), "call": call_out(c)}


class TurnIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


def _active_call(db: Session, user: User, cid: int) -> Call:
    c = db.get(Call, cid)
    if not c or c.user_id != user.id:
        raise HTTPException(404, "Call not found.")
    if c.status != "active":
        raise HTTPException(400, "This call has ended.")
    return c


def _browser_turn(db: Session, user: User, c: Call, text: str, bg: BackgroundTasks, written: bool,
                  heard: Optional[str] = None) -> dict:
    agent = db.get(VoiceAgent, c.agent_id)
    out = _process_turn(db, agent, c, text, written=written, heard=heard)
    out["audio_url"] = _browser_audio(agent, c, out["reply"])
    if c.status != "active":
        _finish(db, user.id, c, bg)
        out["call"] = call_out(c)
    return out


@router.post("/api/voice/calls/{cid}/turn")
def turn(cid: int, body: TurnIn, bg: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _browser_turn(db, user, _active_call(db, user, cid), body.text, bg, written=True)


MAX_RECORDING = 5 * 1024 * 1024  # a spoken answer under 30 seconds is well below this


@router.post("/api/voice/calls/{cid}/listen")
def listen(cid: int, bg: BackgroundTasks, audio: UploadFile = File(...), user: User = Depends(current_user),
           db: Session = Depends(get_db)):
    """A spoken answer recorded in any browser: speech-to-text on the server (any supported language), then a turn."""
    c = _active_call(db, user, cid)
    data = audio.file.read(MAX_RECORDING + 1)
    if len(data) > MAX_RECORDING:
        raise HTTPException(413, "That recording is too long. Please answer in under 30 seconds.")
    if not speech.listens():
        raise HTTPException(503, "Listening isn't switched on. Please type your answer.")
    heard = speech.transcribe(data, audio.filename or "answer.webm")
    if heard is None:
        raise HTTPException(502, "Couldn't hear that. Please try again or type your answer.")
    text = (heard.get("text") or "").strip()
    if not text:
        raise HTTPException(422, "I didn't catch anything. Please try again a little closer to the microphone.")
    return {**_browser_turn(db, user, c, text, bg, written=False, heard=heard.get("language")), "heard": text}


@router.post("/api/voice/calls/{cid}/end")
def end_call(cid: int, bg: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.get(Call, cid)
    if not c or c.user_id != user.id:
        raise HTTPException(404, "Call not found.")
    if c.status == "scheduled":  # a call waiting for calling hours: ending it cancels it
        c.status = "cancelled"
        db.commit()
        return call_out(c)
    if c.status == "active":
        c.status = "completed"
    db.commit()
    _finish(db, user.id, c, bg)
    return call_out(c)


@router.get("/api/voice/calls")
def list_calls(user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Call).where(Call.user_id == user.id).order_by(Call.id.desc()).limit(100)
    calls = list(db.scalars(q))
    from .. import lead_reply
    from ..models import Lead
    act = lead_reply.activity(db, user.id, list(db.scalars(select(Lead).where(Lead.user_id == user.id, Lead.id.in_({c.lead_id for c in calls})))))
    return [call_out(c, act.get(c.lead_id)) for c in calls]


# ---- phone calls via Twilio ----------------------------------------------------
class DialIn(BaseModel):
    to: str = Field(min_length=8, max_length=20)


def _twilio(db: Session, user_id: int):
    from ..services import get_integration
    tw = integration_secret(db, user_id, "twilio")
    integ = get_integration(db, user_id, "twilio")
    sid = tw.get("account_sid") or settings.twilio_account_sid
    tok = tw.get("auth_token") or settings.twilio_auth_token
    frm = (integ.meta or {}).get("from_number") if integ else settings.twilio_from_number
    if not (sid and tok and frm):
        raise HTTPException(400, "Calls can't go out yet: your phone line isn't connected. Until it is, call them yourself or send a WhatsApp message.")
    return sid, tok, frm


def _dial(db: Session, c: Call) -> None:
    from .. import dnd, usage
    from ..models import Lead as _Lead
    usage.check_call(db, c.user_id)  # fair-use cap on call minutes (app/usage.py), checked again for a deferred call
    dnd.guard_call(db, c.user_id, c.to_number, db.get(_Lead, c.lead_id) if c.lead_id else None)
    sid, tok, frm = _twilio(db, c.user_id)
    c.status = "active"  # before dialling: Twilio's /start webhook only answers active calls
    db.commit()
    r = httpx.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Calls.json", auth=(sid, tok), timeout=30,
                   data={"To": c.to_number, "From": frm, "Url": f"{settings.public_url}/api/public/voice/twilio/{c.id}/start",
                         "MachineDetection": "Enable",  # an answering machine is not talked to (twilio_start)
                         "StatusCallback": f"{settings.public_url}/api/public/voice/twilio/{c.id}/status"})  # unanswered: missed()
    if r.status_code >= 400:
        c.status = "failed"
        db.commit()
        raise refused("Your phone line (Twilio)", r, "the call")


def place_phone_call(db: Session, user: User, agent: VoiceAgent, to: str, lead_id: Optional[int] = None,
                     kind: Optional[str] = None) -> Call:
    """Phone `to` with this agent now, or, outside 9 am to 9 pm in the lead's time, save it as "scheduled"
    so the scheduler places it when their calling hours open (call_hours.py). Never dropped."""
    from .. import opt_out
    opt_out.guard(db, user.id, to)  # they replied STOP: no calls either
    _twilio(db, user.id)  # say "connect Twilio" now, not hours later
    from .. import dnd, usage
    usage.check_call(db, user)
    from ..models import Lead as _Lead
    dnd.guard_call(db, user.id, to, db.get(_Lead, lead_id) if lead_id else None)  # dormant until DND_PROVIDER is set
    if not call_hours.is_open(to):
        waiting = db.scalar(select(Call).where(Call.user_id == user.id, Call.status == "scheduled", Call.to_number == to))
        if waiting:  # pressing "AI call" twice at night still makes one call in the morning
            return waiting
    from ..models import Lead
    lead = db.get(Lead, lead_id) if lead_id else None
    if lead and lead.user_id != user.id:  # never tie a call to (or greet with the name of) another project's lead
        lead, lead_id = None, None
    if lead is None:  # a number typed in by hand may still be a lead: the same consent rule applies to them
        digits = re.sub(r"\D", "", to)[-10:]
        lead = db.scalar(select(Lead).where(Lead.user_id == user.id, Lead.phone.like(f"%{digits}"))
                         .order_by(Lead.id.desc())) if len(digits) >= 8 else None
        lead_id = lead.id if lead else None
    if lead is not None and not consent.may_ring(db, lead):  # owner rule: a lead is rung only with their yes
        raise HTTPException(409, consent.NO_CALL_CONSENT)
    lang = speech.call_language(agent.language, (lead.message if lead else "") or "", written=True)
    kind = kind if kind in CALL_TYPES and kind != "inbound" else pick_kind(db, agent, lead)
    c = Call(user_id=user.id, agent_id=agent.id, channel="phone", to_number=to, lead_id=lead_id, kind=kind,
             status="active" if call_hours.is_open(to) else "scheduled", created_at=call_hours.now(),
             answers=call_memory.known_answers(call_type(agent, kind)["questions"], lead, to) if lead else {},
             transcript=[_first_turn(db, agent, kind, lead, lang=lang)])
    db.add(c)
    db.commit()
    if c.status == "active":
        _dial(db, c)
    return c


def scheduled_for(c: Call):
    """When a deferred call will be placed (naive UTC), or None if it isn't waiting."""
    return call_hours.next_open(c.to_number, c.created_at) if c.status == "scheduled" else None


def place_due_calls(db: Session, at=None) -> int:
    """Scheduler tick: place deferred calls whose lead's calling hours have opened. Stale ones are cancelled, and so
    are calls to anyone who replied STOP while the call was waiting."""
    from .. import opt_out
    from ..models import Lead
    from .leads import add_event
    at = at or call_hours.now()
    placed = 0
    for c in list(db.scalars(select(Call).where(Call.status == "scheduled", Call.channel == "phone").order_by(Call.id))):
        if at - c.created_at > call_hours.STALE_AFTER:
            c.status = "cancelled"
            db.commit()
            continue
        if opt_out.is_out(db, c.user_id, c.to_number):
            c.status = "cancelled"
            db.commit()
            continue
        if not call_hours.is_open(c.to_number, at):
            continue
        lead = db.get(Lead, c.lead_id) if c.lead_id else None
        try:
            _dial(db, c)
            placed += 1
            if lead and lead.stage == "new":
                lead.stage = "contacted"
                db.commit()
        except HTTPException as e:
            c.status = "failed"
            if lead:
                add_event(db, lead, "call", "Scheduled call failed", str(e.detail))
            db.commit()
    return placed


@router.post("/api/voice/agents/{aid}/dial")
def dial(aid: int, body: DialIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return call_out(place_phone_call(db, user, _agent(db, user, aid), body.to))


def _twiml(agent: VoiceAgent, call: Call, say: str, gather: bool) -> Response:
    code = call_lang(agent, call)
    lang = escape(code)
    url = speech.audio_url(say, code, getattr(agent, "voice", "") or "") if speech.speaks(code) else None  # natural multilingual voice when switched on
    body = f"<Play>{escape(url)}</Play>" if url else f'<Say language="{lang}">{escape(say)}</Say>'
    if call.status == "handoff" and agent.handoff_number:
        body += f"<Dial>{escape(agent.handoff_number)}</Dial>"
    elif gather:
        body = (f'<Gather input="speech" language="{lang}" speechTimeout="auto" timeout="6" '
                f'action="{settings.public_url}/api/public/voice/twilio/{call.id}/turn">{body}</Gather>'
                f'<Redirect>{settings.public_url}/api/public/voice/twilio/{call.id}/turn</Redirect>')
    return Response(f'<?xml version="1.0" encoding="UTF-8"?><Response>{body}</Response>', media_type="application/xml")


def _twilio_token(db: Session, user_id: int) -> str:
    return integration_secret(db, user_id, "twilio").get("auth_token") or settings.twilio_auth_token


@router.get("/api/public/voice/stream/{token}")
def voice_stream(token: str):
    """A browser call's spoken reply, streamed as it is generated. Signed and short-lived like the phone audio."""
    chunks = speech.stream_audio(token)
    if chunks is None:
        raise HTTPException(404)
    return StreamingResponse(chunks, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


# ---- incoming calls: a lead rings the business number and the assistant picks up -----------------------------------
INCOMING_PURPOSE = "voice-incoming"


def _incoming_url(user_id: int) -> str:
    import jwt
    token = jwt.encode({"u": user_id, "p": INCOMING_PURPOSE}, settings.secret_key, "HS256")
    return f"{settings.public_url}/api/public/voice/twilio/incoming/{token}"


def _answering_agent(db: Session, user_id: int) -> Optional[VoiceAgent]:
    agents = list(db.scalars(select(VoiceAgent).where(VoiceAgent.user_id == user_id).order_by(VoiceAgent.id)))
    return next((a for a in agents if a.enabled is not False), None)


@router.get("/api/voice/incoming")
def incoming_status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Where Twilio should send calls to the business number, and whether it already does."""
    from ..services import get_integration
    integ = get_integration(db, user.id, "twilio")
    number = (integ.meta or {}).get("from_number") if integ else settings.twilio_from_number
    return {"url": _incoming_url(user.id), "number": number or "", "on": bool(integ and (integ.meta or {}).get("answers_incoming")),
            "agent": (_answering_agent(db, user.id) or VoiceAgent(name="")).name or None}


@router.post("/api/voice/incoming/connect")
def incoming_connect(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Point the business's Twilio number at AIMVA so the assistant answers it (Twilio's 'A call comes in')."""
    from ..services import get_integration
    sid, tok, frm = _twilio(db, user.id)
    if not _answering_agent(db, user.id):
        raise HTTPException(400, "Write the call script first, so the assistant knows what to say.")
    r = httpx.get(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/IncomingPhoneNumbers.json", auth=(sid, tok),
                  params={"PhoneNumber": frm}, timeout=20)
    nums = r.json().get("incoming_phone_numbers", []) if r.status_code < 400 else []
    if not nums:
        raise HTTPException(400, f"{frm} isn't a number in this Twilio account, so it can't take calls. Use the link by hand instead.")
    u = httpx.post(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/IncomingPhoneNumbers/{nums[0]['sid']}.json", auth=(sid, tok),
                   data={"VoiceUrl": _incoming_url(user.id), "VoiceMethod": "POST",
                         # told when a caller hangs up, so a half-finished call still becomes a lead (incoming_hung_up)
                         "StatusCallback": _incoming_url(user.id) + "/status", "StatusCallbackMethod": "POST"}, timeout=20)
    if u.status_code >= 400:
        raise refused("Your phone line (Twilio)", u, "the change")
    integ = get_integration(db, user.id, "twilio")
    if integ:
        integ.meta = {**(integ.meta or {}), "answers_incoming": True}
        db.commit()
    return incoming_status(user, db)


def _incoming_owner(db: Session, token: str) -> int:
    """The owner whose business number this incoming-call link belongs to, or 404."""
    import jwt
    try:
        d = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(404)
    uid = d.get("u")
    if d.get("p") != INCOMING_PURPOSE or not db.get(User, uid):
        raise HTTPException(404)
    return uid


@router.post("/api/public/voice/twilio/incoming/{token}")
def twilio_incoming(token: str, bg: BackgroundTasks, From: str = Form(""), CallSid: str = Form(""),
                    tw: TwilioRequest = Depends(twilio_request), db: Session = Depends(get_db)):
    """Twilio's 'A call comes in' webhook for the business number: the assistant answers in the caller's language
    (from their lead, if they are one), greets a returning lead by name, asks its questions and books a time.
    With missed-call text on, the assistant still answers; only a caller it couldn't help (they hung up or said
    nothing) gets the WhatsApp text back afterwards (incoming_hung_up). With no assistant, text back right away."""
    from ..models import Lead
    uid = _incoming_owner(db, token)
    tw.verify(_twilio_token(db, uid))
    from ..agents import is_on
    agent = _answering_agent(db, uid)
    if not agent and is_on(db, uid, "missed_call_text"):  # nobody to pick up: say sorry, text them back
        bg.add_task(text_back, uid, From)
        return Response('<?xml version="1.0" encoding="UTF-8"?><Response><Say>Sorry we missed your call. We have sent you '
                        'a WhatsApp message and will get back to you soon.</Say><Hangup/></Response>', media_type="application/xml")
    if not agent:
        return Response('<?xml version="1.0" encoding="UTF-8"?><Response><Say>Sorry, no one can take your call right now. '
                        'Please try again later.</Say></Response>', media_type="application/xml")
    digits = re.sub(r"\D", "", From)[-10:]
    lead = db.scalar(select(Lead).where(Lead.user_id == uid, Lead.phone.like(f"%{digits}")).order_by(Lead.id.desc())) if len(digits) >= 8 else None
    lang = speech.call_language(agent.language, (lead.message if lead else "") or "", written=True)
    kind = pick_kind(db, agent, lead, inbound=True)
    # A returning caller isn't asked their name again, and nobody is asked for the number they are calling from.
    known = call_memory.known_answers(call_type(agent, kind)["questions"], lead, From)
    c = Call(user_id=uid, agent_id=agent.id, channel="phone", to_number=From[:40], lead_id=lead.id if lead else None, status="active",
             kind=kind, answers=known, transcript=[{**_first_turn(db, agent, kind, lead, inbound=True, lang=lang, known=known),
                                                    **({"sid": CallSid[:64]} if CallSid else {})}])
    db.add(c)
    db.commit()
    return _twiml(agent, c, c.transcript[0]["text"], True)


INCOMING_FINISHED_BY_TURN = ("completed", "handoff", "declined", "opted_out", "busy")  # twilio_turn already wrapped these up


@router.post("/api/public/voice/twilio/incoming/{token}/status")
def incoming_hung_up(token: str, bg: BackgroundTasks, From: str = Form(""), CallSid: str = Form(""),
                     CallStatus: str = Form(""), CallDuration: str = Form(""), tw: TwilioRequest = Depends(twilio_request),
                     db: Session = Depends(get_db)):
    """Twilio's last word on a call to the business number. A caller who hung up part-way still becomes a lead with
    what they said; one who said nothing gets the missed-call text back when that is on. Once per call."""
    uid = _incoming_owner(db, token)
    tw.verify(_twilio_token(db, uid))
    if CallStatus != "completed" and CallStatus not in MISSED:
        return Response(status_code=204)
    recent = list(db.scalars(select(Call).where(Call.user_id == uid, Call.channel == "phone", Call.to_number == From[:40],
                                                Call.created_at >= utcnow() - timedelta(hours=3))
                             .order_by(Call.id.desc()).limit(5)))
    recent = [c for c in recent if c.transcript and c.transcript[0].get("incoming")]
    c = next((c for c in recent if CallSid and c.transcript[0].get("sid") == CallSid), None) or (recent[0] if recent else None)
    if c is None or c.transcript[0].get("hung_up"):
        return Response(status_code=204)  # not ours, or Twilio retried the callback
    from .. import usage
    from ..agents import is_on
    usage.record_call(db, c, int(CallDuration) if CallDuration.isdigit() else None)
    _remember(c, hung_up=True)
    talked = any(t.get("role") == "user" for t in c.transcript)
    if c.status == "active":
        c.status = "ended" if talked else "no_answer"
    db.commit()
    if c.status not in INCOMING_FINISHED_BY_TURN:
        _finish(db, uid, c, bg)
    if not talked and is_on(db, uid, "missed_call_text"):
        bg.add_task(text_back, uid, From)
    return Response(status_code=204)


MISSED_NOTICE = "They called the business's number and nobody answered."
MISSED_TITLE = consent.MISSED_CALL_TITLE  # "Called you and nobody answered"
MISSED_QUIET = timedelta(hours=12)  # one text back per caller in this time
TEXT_BACK_TITLES = ("Texted them back on WhatsApp", "Missed-call message ready to send", "Missed-call message not sent")
FORWARD_CODE = "**004*{number}#"  # India: forward calls you don't answer, are busy on, or can't take (all conditional)


# {business}; {link_part} is MISSED_LINK[lang] with the booking link, or "." Hindi/Telugu/Tamil are Claude translations:
# native-speaker check before launch (same list as the review ask).
MISSED_TEXT = {
    "en": "Hi, this is {business}. Sorry we missed your call! Reply here and we'll get back to you soon{link_part}",
    "hi-IN": "नमस्ते, यह {business} है। माफ़ कीजिए, हम आपका कॉल नहीं उठा पाए! यहाँ जवाब दीजिए, हम जल्द ही आपसे संपर्क करेंगे{link_part}",
    "hi-Latn": "Namaste, yeh {business} hai. Maaf kijiye, hum aapka call nahi utha paaye! Yahan reply kijiye, hum jaldi "
               "aapse baat karenge{link_part}",
    "te-Latn": "Namaskaram, idi {business}. Mee call ethalekapoyinanduku kshaminchandi! Ikkada reply cheyyandi, memu "
               "tondaraga mimmalni contact chestamu{link_part}",
    "ta-Latn": "Vanakkam, idhu {business}. Ungal call edukka mudiyalai, mannikkavum! Inga reply pannunga, seekiram "
               "ungalai thodarbu kolvom{link_part}",
}
MISSED_LINK = {
    "en": ", or pick a time that suits you: {link}", "hi-IN": ", या अपने लिए सही समय चुनिए: {link}",
    "hi-Latn": ", ya apne liye sahi time chuniye: {link}", "te-Latn": ", leda meeku anukoolamaina time enchukondi: {link}",
    "ta-Latn": ", illai ungalukku vasathiyana neram therndhedunga: {link}",
}


def missed_text(db, user, lead, business: str, link: str) -> str:
    """The text back, in the caller's language when AIMVA knows it (an existing lead); new callers get English."""
    from .. import lead_reply

    def fill(lang):
        part = MISSED_LINK[lang].format(link=link) if link else ("।" if lang == "hi-IN" else ".")
        return MISSED_TEXT[lang].format(business=business, link_part=part)
    language = lead_reply.language_of(db, lead)
    if language in MISSED_TEXT:
        return fill(language)
    out = lead_reply.translate(db, user, fill("en"), language)
    return out if out and (not link or link in out) else fill("en")


def text_back(user_id: int, caller: str) -> None:
    """A call the owner missed: the caller becomes a lead (or is found), the owner is alerted, and the caller gets one
    WhatsApp message. Sent as free text inside WhatsApp's 24-hour window, otherwise as the business's approved first
    message template, otherwise drafted on the lead for the owner to send from their own phone."""
    from .. import booking as B, jobs, lead_reply, opt_out
    from ..db import SessionLocal
    from ..made import _business
    from ..services import get_integration
    from .leads import add_event
    from .whatsapp import send_whatsapp
    digits = re.sub(r"\D", "", caller)
    if caller.strip().startswith("0") or (len(digits) == 11 and digits.startswith("0")):
        digits = digits.lstrip("0")  # 0-prefixed Indian number (trunk prefix), not a country code
    if len(digits) < 10:  # a hidden or short number can't be texted
        return
    phone = "+" + (digits if len(digits) > 10 else "91" + digits)
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        if not user or opt_out.is_out(db, user_id, phone):
            return
        found = db.scalar(select(Lead).where(Lead.user_id == user_id, Lead.phone.like(f"%{digits[-10:]}")).order_by(Lead.id.desc()))
        texted_lately = found is not None and db.scalar(select(LeadEvent.id).where(
            LeadEvent.lead_id == found.id, LeadEvent.title.in_(TEXT_BACK_TITLES),
            LeadEvent.created_at >= utcnow() - MISSED_QUIET)) is not None
        lead = found or create_lead(db, user_id, None, consent={"notice": MISSED_NOTICE}, phone=phone, source="voice",
                                    message="Called and nobody answered.")
        add_event(db, lead, "call", MISSED_TITLE,
                  "They called again. They already have your WhatsApp message." if texted_lately else "")
        db.commit()
        if texted_lately:  # someone who rings five times gets one message, not five
            return
        if not found:
            jobs.enqueue(db, "lead_alert", {"lead_id": lead.id}, user_id=user_id, key=f"lead_alert:{lead.id}", max_attempts=2)
        link = B.page_url(B.get_settings(db, user_id)) if B.is_on(db, user_id) else ""
        text = missed_text(db, user, lead, _business(user), link)
        integ = get_integration(db, user_id, "whatsapp")
        try:
            sent = False
            if integ and lead_reply.window_open(db, user_id, lead.phone):
                send_whatsapp(db, user_id, lead.phone, text, lead.name, sent_by="agent")
                sent = True
            elif integ and (tpl := lead_reply.template_for(integ, "first", lead_reply.language_of(db, lead))):
                send_whatsapp(db, user_id, lead.phone, "", lead.name, tpl["name"], tpl["lang"],
                              [lead_reply.first_name(lead)] if tpl["with_name"] else None, sent_by="agent")
                sent = True
            if sent:
                add_event(db, lead, "note", "Texted them back on WhatsApp", text[:500], agent="missed_call")
                db.commit()
                return
        except Exception as e:  # WhatsApp refused it or couldn't be reached: the owner sends it themselves
            why = e.detail if isinstance(e, HTTPException) else "Couldn't reach WhatsApp just now."
            add_event(db, lead, "note", "Missed-call message not sent", f"{why}\n\n{text}", draft=True)
            db.commit()
            return
        add_event(db, lead, "note", "Missed-call message ready to send",
                  text + "\n\nWhatsApp only lets a business start a chat with an approved template. Press WhatsApp on "
                         "this lead to send it from your own phone.", draft=True)
        db.commit()
    finally:
        db.close()


@router.get("/api/voice/missed-call")
def missed_call_status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """What the owner dials on their own phone so calls they miss reach AIMVA, and whether text back is on."""
    from ..agents import is_on
    from ..services import get_integration
    integ = get_integration(db, user.id, "twilio")
    number = ((integ.meta or {}).get("from_number") if integ else "") or ""
    return {"number": number, "forward_code": FORWARD_CODE.format(number=number) if number else "", "cancel_code": "##004#",
            "on": is_on(db, user.id, "missed_call_text"), "points_here": bool(integ and (integ.meta or {}).get("answers_incoming"))}


@router.get("/api/public/voice/audio/{token}")
def voice_audio(token: str):
    """Short-lived, signed audio for the phone network to <Play>. Nothing else is reachable here."""
    path = speech.audio_file(token)
    if not path:
        raise HTTPException(404)
    return FileResponse(path, media_type="audio/mpeg", headers={"Cache-Control": "private, max-age=900"})


@router.post("/api/public/voice/twilio/{cid}/start")
def twilio_start(cid: int, AnsweredBy: str = Form(""), tw: TwilioRequest = Depends(twilio_request), db: Session = Depends(get_db)):
    c = db.get(Call, cid)
    if not c:
        raise HTTPException(404)
    tw.verify(_twilio_token(db, c.user_id))
    if AnsweredBy.startswith("machine") or AnsweredBy == "fax":  # voicemail: hang up, no robot message left
        c.status = "voicemail"
        if c.lead_id:
            from ..models import Lead
            from .leads import add_event
            lead = db.get(Lead, c.lead_id)
            if lead:
                add_event(db, lead, "call", "Went to voicemail", "No message was left. Try again later or send a WhatsApp message.")
        db.commit()
        return Response('<?xml version="1.0" encoding="UTF-8"?><Response><Hangup/></Response>', media_type="application/xml")
    return _twiml(db.get(VoiceAgent, c.agent_id), c, c.transcript[0]["text"], True)


# ---- a lead who couldn't pick up (owner, 2026-11-29: "what if the customer is interested but couldn't lift the call?")
# Right away a WhatsApp ("sorry we missed you: reply with a good time, or book here"), then up to two more tries:
# about 2 hours later and the next day, inside calling hours. Any reply, booking, opt-out or answered call stops them.
MISSED = {"no-answer", "busy", "failed", "canceled"}
RETRY_AFTER = (2 * 3600, 22 * 3600)  # seconds after the 1st and 2nd missed try
MAX_TRIES = 1 + len(RETRY_AFTER)


@router.post("/api/public/voice/twilio/{cid}/status")
def twilio_status(cid: int, bg: BackgroundTasks, CallStatus: str = Form(""), CallDuration: str = Form(""),
                  tw: TwilioRequest = Depends(twilio_request),
                  db: Session = Depends(get_db)):
    """Twilio's last word on a call. A call nobody really answered is followed up instead of left 'on the call'."""
    c = db.get(Call, cid)
    if not c:
        raise HTTPException(404)
    tw.verify(_twilio_token(db, c.user_id))
    if CallStatus == "completed" or CallStatus in MISSED:
        from .. import usage
        usage.record_call(db, c, int(CallDuration) if CallDuration.isdigit() else (None if CallStatus == "completed" else 0))
    if (c.transcript[0] if c.transcript else {}).get("followed_up"):
        return Response(status_code=204)  # Twilio retries a callback it thinks failed: follow up only once
    if CallStatus in MISSED or c.status in ("voicemail", "no_answer", "busy") or (CallStatus == "completed" and c.status == "active"
                                                          and not [t for t in c.transcript if t["role"] == "user"]):
        missed(db, c)
    elif CallStatus == "completed" and c.status == "active":
        c.status = "ended"  # they hung up part-way: what they said is kept, the team can follow up
        db.commit()
        bg.add_task(call_notes.write_later, c.id)
    return Response(status_code=204)


def missed(db: Session, c: Call) -> None:
    from .. import jobs, opt_out
    from ..models import Lead
    from .leads import add_event
    said_busy = c.status == "busy"  # they picked up and said "not now": try later, no "missed you" message
    if c.status not in ("voicemail", "no_answer", "busy"):
        c.status = "missed"
    tries = int((c.transcript[0] if c.transcript else {}).get("try", 1))
    if c.transcript:
        _remember(c, followed_up=True)
    lead = db.get(Lead, c.lead_id) if c.lead_id else None
    db.commit()
    if not lead or opt_out.is_out(db, c.user_id, c.to_number or lead.phone or ""):
        return
    if lead.stage == "contacted" and not said_busy and not db.scalar(select(LeadEvent.id).where(
            LeadEvent.lead_id == lead.id, LeadEvent.kind == "stage", LeadEvent.title.like("%→ contacted")).limit(1)):
        lead.stage = "new"  # only our own dialling had moved them on, and nobody spoke to them
    more = tries < MAX_TRIES
    add_event(db, lead, "call", f"Busy, asked us to call later (try {tries} of {MAX_TRIES})" if said_busy else
              f"Didn't pick up (try {tries} of {MAX_TRIES})",
              "We'll try again later." if more else "No more automatic tries. Call them yourself if they're worth it.")
    db.commit()
    from .. import lead_reply
    # A later try sends nothing new, but the first message may still be waiting for the owner.
    wa, text = ("", "") if said_busy else _missed_message(db, c.user_id, lead) if tries == 1 else ("", lead_reply.missed_draft(db, lead))
    if c.transcript:
        _remember(c, missed={"wa": wa or ("ready" if text else ""), "text": text, "again": more})  # call_notes says this to the owner
        db.commit()
    if more:
        jobs.enqueue(db, "call_retry", {"lead_id": lead.id, "agent_id": c.agent_id, "number": c.to_number, "tries": tries,
                                        "since": c.created_at.isoformat()},
                     user_id=c.user_id, key=f"call_retry:{lead.id}:{c.created_at:%Y%m%d}:{tries}",
                     delay_s=RETRY_AFTER[tries - 1], max_attempts=2)


def _missed_message(db: Session, user_id: int, lead) -> tuple:
    """One WhatsApp straight after the first missed try: sent when the chat is open, otherwise drafted on the lead.
    Gives back ("sent" | "ready" | "", the message)."""
    from .. import booking as B, lead_reply
    from ..made import _business
    from ..services import get_integration
    from .leads import add_event
    from .whatsapp import send_whatsapp
    user = db.get(User, user_id)
    if not user or not lead.phone:
        return "", ""
    first = (lead.name or "").split()[0] if (lead.name or "").strip() else ""
    link = B.page_url(B.get_settings(db, user_id)) if B.is_on(db, user_id) else ""
    text = (f"Hi{' ' + first if first else ''}, this is {_business(user)}. We just tried calling you about your enquiry "
            "and missed you. Reply here with a good time to talk"
            + (f", or pick a time that suits you: {link}" if link else ".") )
    lang = lead_reply.language_of(db, lead)
    if lang and lang != "en":
        out = lead_reply.translate(db, user, text, lang)
        text = out if out and (not link or link in out) else text  # never send a translation that lost the booking link
    if get_integration(db, user_id, "whatsapp") and lead_reply.window_open(db, user_id, lead.phone):
        try:
            send_whatsapp(db, user_id, lead.phone, text, lead.name, sent_by="agent")
            add_event(db, lead, "call", "Sent a 'sorry we missed you' message", text[:300])
            db.commit()
            return "sent", text
        except HTTPException:
            pass
    add_event(db, lead, "call", "Message ready to send", text, draft=True)
    db.commit()
    return "ready", text


def retry_call(lead_id: int, agent_id: Optional[int], number: str, tries: int, since: str) -> None:
    """Job entry point (kind call_retry): ring a lead who missed the last call, unless they've since got in touch."""
    from datetime import datetime
    from .. import lead_reply, opt_out
    from ..db import SessionLocal
    from ..models import Booking, Lead, WaMessage
    from .leads import add_event
    db = SessionLocal()
    try:
        lead = db.get(Lead, lead_id)
        if not lead or opt_out.is_out(db, lead.user_id, number) or lead.stage in ("won", "lost"):
            return
        if not lead_reply._contacts(lead.phone) & lead_reply._contacts(number):
            return  # the owner corrected the number since
        after, digits = datetime.fromisoformat(since), re.sub(r"\D", "", number)[-10:]
        replied = db.scalar(select(WaMessage.id).where(WaMessage.user_id == lead.user_id, WaMessage.direction == "in",
                                                       WaMessage.contact.like(f"%{digits}"),
                                                       WaMessage.created_at > after))
        booked = db.scalar(select(Booking.id).where(Booking.lead_id == lead.id, Booking.created_at > after))
        talked = db.scalar(select(Call.id).where(Call.lead_id == lead.id, Call.created_at > after,
                                                 Call.status.in_(("active", "completed", "handoff", "ended", "scheduled"))))
        if replied or booked or talked:
            return  # they got in touch another way: no more calls
        user = db.get(User, lead.user_id)
        agent = (db.get(VoiceAgent, agent_id) if agent_id else None)
        if not user or not agent or agent.user_id != user.id or agent.enabled is False:
            return
        try:
            c = place_phone_call(db, user, agent, number, lead_id=lead.id)
            c.transcript = [{**c.transcript[0], "try": tries + 1}] + c.transcript[1:]
            db.commit()
        except HTTPException as e:
            add_event(db, lead, "call", "Couldn't try the call again", str(e.detail))
            db.commit()
    finally:
        db.close()


@router.post("/api/public/voice/twilio/{cid}/turn")
def twilio_turn(cid: int, bg: BackgroundTasks, SpeechResult: str = Form(""), tw: TwilioRequest = Depends(twilio_request),
                db: Session = Depends(get_db)):
    c = db.get(Call, cid)
    if not c or c.status != "active":
        raise HTTPException(404)
    tw.verify(_twilio_token(db, c.user_id))
    agent = db.get(VoiceAgent, c.agent_id)
    if not SpeechResult:
        quiet = int(c.transcript[0].get("silence", 0)) + 1 if c.transcript else 1
        _remember(c, silence=quiet)
        if quiet > MAX_SILENCE:  # nobody there: don't keep talking to an empty line
            c.status = "no_answer"
            db.commit()
            return _twiml(agent, c, quiet_line(call_lang(agent, c), quiet), False)
        db.commit()
        return _twiml(agent, c, quiet_line(call_lang(agent, c), quiet), True)
    if c.transcript and c.transcript[0].get("silence"):
        _remember(c, silence=0)
    out = _process_turn(db, agent, c, SpeechResult)  # switches to the caller's language when they do
    if c.status != "active":
        _finish(db, c.user_id, c, bg)
    return _twiml(agent, c, out["reply"], c.status == "active")
