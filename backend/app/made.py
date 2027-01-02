"""One prompt, then changes, for Calls and Campaigns (design.md v3 7.3, release 2).

Pictures and videos already keep every version as an asset. A call script and a campaign draft are one row each,
so their versions live here, with the owner's (or a teammate's) own words and who asked.

  POST  /api/calls/script                the call assistant's script, written from one sentence
  POST  /api/calls/script/change         a change to the script, in the owner's words
  PATCH /api/voice/agents/{id}/enabled   call-backs on or off
  POST  /api/campaigns/draft             a draft campaign (nothing is spent) from one sentence
  POST  /api/campaigns/{id}/change       a change to the draft, in the owner's words
  GET   /api/versions/{kind}/{ref_id}    the changes panel: newest first, the words, who asked, which is showing
  GET   /api/versions/{id}               one version's content (for Compare)
  POST  /api/versions/{id}/restore       put an older version back; saved as a new version, nothing is lost

No response explains how a prompt was read, and none names an AI provider (project rules).
"""
import json
import re
from typing import Callable, List, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import ai_registry
from .db import get_db
from .models import Asset, BrandAsset, Campaign, MadeVersion, Site, User, VoiceAgent
from .security import current_user, rate_limit

router = APIRouter(tags=["made"])
Kind = Literal["call_script", "campaign"]
SCRIPT_KEYS = ("name", "language", "greeting", "instructions", "questions", "handoff_number", "call_types")
CAMPAIGN_KEYS = ("name", "objective", "daily_budget", "creative", "targeting", "lead_form")

# Language names an owner may write, in English or romanised, to the voice codes the call assistant speaks.
LANG_WORDS = {
    "te-IN": r"telugu", "hi-IN": r"hindi|hinglish", "ta-IN": r"tamil", "kn-IN": r"kannada", "ml-IN": r"malayalam",
    "mr-IN": r"marathi", "bn-IN": r"bengali|bangla", "gu-IN": r"gujarati", "pa-IN": r"punjabi", "od-IN": r"odia|oriya",
    "en-IN": r"english",
}
LANG_NAMES = {"te-IN": "Telugu", "hi-IN": "Hindi", "ta-IN": "Tamil", "kn-IN": "Kannada", "ml-IN": "Malayalam",
              "mr-IN": "Marathi", "bn-IN": "Bengali", "gu-IN": "Gujarati", "pa-IN": "Punjabi", "od-IN": "Odia", "en-IN": "English"}
PROFILE_LANG = {"te-Latn": "te-IN", "ta-Latn": "ta-IN", "hi-Latn": "hi-IN", "en": "en-IN"}
GOALS = [  # first match wins: what the call should end with
    ("site visit", r"site visit"), ("visit", r"\bvisit\b"), ("appointment", r"appointment|consultation|check-?up"),
    ("demo", r"\bdemo\b"), ("table booking", r"\btable\b"), ("trial class", r"trial|demo class"),
    ("call with our team", r"call with|talk to (?:the|our) team"),
]


# ---- versions ---------------------------------------------------------------------------------------------
def _person(req: Request) -> Optional[int]:
    p = getattr(req.state, "person", None)
    return p.id if p else None


def snapshot(kind: str, obj) -> dict:
    keys = SCRIPT_KEYS if kind == "call_script" else CAMPAIGN_KEYS
    return {k: getattr(obj, k) for k in keys}


def record(db: Session, kind: str, obj, by_id: Optional[int], request: str = "", note: str = "") -> MadeVersion:
    """Save what obj looks like now as its next version. Nothing is ever overwritten."""
    n = db.scalar(select(func.max(MadeVersion.number)).where(MadeVersion.kind == kind, MadeVersion.ref_id == obj.id)) or 0
    v = MadeVersion(user_id=obj.user_id, kind=kind, ref_id=obj.id, number=n + 1, request=request.strip()[:300],
                    note=note[:120], data=json.loads(json.dumps(snapshot(kind, obj), default=str)), by_id=by_id)
    db.add(v)
    db.flush()  # so the next version in the same request counts this one
    return v


def _target(db: Session, user: User, kind: str, ref_id: int):
    M = VoiceAgent if kind == "call_script" else Campaign
    obj = db.get(M, ref_id)
    if not obj or obj.user_id != user.id:
        raise HTTPException(404, "Not found.")
    return obj


@router.get("/api/versions/{kind}/{ref_id}")
def list_versions(kind: Kind, ref_id: int, req: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """`by` is the teammate who asked, or null when it was the viewer; `request` is their own words."""
    obj = _target(db, user, kind, ref_id)
    rows = list(db.scalars(select(MadeVersion).where(MadeVersion.kind == kind, MadeVersion.ref_id == obj.id)
                           .order_by(MadeVersion.number.desc())))
    me = _person(req)
    ids = {v.by_id for v in rows if v.by_id and v.by_id != me}
    names = dict(db.execute(select(User.id, User.name).where(User.id.in_(ids))).all()) if ids else {}
    now = json.loads(json.dumps(snapshot(kind, obj), default=str))
    current = next((v.id for v in rows if v.data == now), None)
    return [{"id": v.id, "number": v.number, "request": v.request, "note": v.note, "by": names.get(v.by_id) or None,
             "created_at": v.created_at.isoformat(), "current": v.id == current} for v in rows]


def _version(db: Session, user: User, vid: int) -> MadeVersion:
    v = db.get(MadeVersion, vid)
    if not v or v.user_id != user.id:
        raise HTTPException(404, "Version not found.")
    return v


@router.get("/api/versions/{vid}")
def get_version(vid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    v = _version(db, user, vid)
    return {"id": v.id, "number": v.number, "kind": v.kind, "data": v.data}


@router.post("/api/versions/{vid}/restore")
def restore(vid: int, req: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    v = _version(db, user, vid)
    obj = _target(db, user, v.kind, v.ref_id)
    live = v.kind == "campaign" and _live_before(obj)
    for k, val in v.data.items():
        if k in (SCRIPT_KEYS if v.kind == "call_script" else CAMPAIGN_KEYS):
            if k == "lead_form":
                from .meta_ads import keep_ids
                val = keep_ids(obj.lead_form, val)
            setattr(obj, k, val)
    if live:
        _live_after(db, user, obj, live, refuse=True)
    record(db, v.kind, obj, _person(req), note=f"Back to v{v.number}")
    db.commit()
    return _out(v.kind, obj)


LIVE_FIXED_WHY = ("The ad is already on Meta, which doesn't take changes to a running ad's words, picture or audience "
                  "from here. Only the budget changed. Pause it and make a new campaign for the rest.")


def _live_before(c) -> Optional[dict]:
    """For a campaign running on Meta: its budget and what Meta can't take again, before a change. Else None."""
    from .routers.campaigns import fixed_part, live_on_meta
    return {"budget": c.daily_budget, "fixed": fixed_part(c)} if live_on_meta(c) else None


def _live_after(db: Session, user: User, c, before: dict, refuse: bool = False) -> bool:
    """After a chat change or a restored version of a launched Meta campaign: send a new budget to Meta, and put back
    what Meta can't take (or refuse the whole change when refuse). True when something was put back."""
    from fastapi import HTTPException
    from .routers.campaigns import LIVE_FIXED, fixed_part, put_back, send_budget
    kept = fixed_part(c) != before["fixed"]
    if kept and refuse:
        db.rollback()
        raise HTTPException(409, LIVE_FIXED)
    if kept:
        put_back(c, before["fixed"])
    try:
        send_budget(db, user, c, before["budget"])
    except HTTPException:
        db.rollback()
        raise
    return kept


def _out(kind: str, obj) -> dict:
    if kind == "call_script":
        from .routers.voice import agent_out
        return agent_out(obj)
    from .routers.campaigns import campaign_out
    return campaign_out(obj)


# ---- shared helpers ---------------------------------------------------------------------------------------
def _writer(db: Session, user: User) -> Optional[Callable]:
    from .ai_engine import agent_writer
    return agent_writer(db, user.id, "copywriter")


def _json(out: Optional[str]) -> dict:
    m = re.search(r"\{.*\}", out or "", re.S)
    try:
        d = json.loads(m.group(0)) if m else {}
    except ValueError:
        return {}
    return d if isinstance(d, dict) else {}


def _profile(user: User) -> dict:
    return dict((user.onboarding_answers or {}).get("profile") or {})


def _business(user: User) -> str:
    return (user.company or _profile(user).get("name") or "").strip() or "our business"


def langs_in(text: str) -> List[str]:
    """Voice codes for the languages a sentence names, in the order it names them."""
    found = [(m.start(), code) for code, pat in LANG_WORDS.items() for m in [re.search(rf"\b(?:{pat})\b", text or "", re.I)] if m]
    return [code for _, code in sorted(found)]


def _speakable(codes: List[str]) -> str:
    """The first named language the call assistant can speak, else Indian English."""
    can = ai_registry.voice_languages()
    return next((c for c in codes if c in can), "en-IN")


def _sentence(text: str) -> str:
    text = " ".join((text or "").split()).strip(" .")
    return (text[:1].upper() + text[1:]) if text else ""


def _question(text: str) -> str:
    q = _sentence(text).rstrip("?")
    return f"{q}?" if q else ""


# ---- Calls ------------------------------------------------------------------------------------------------
class ScriptIn(BaseModel):
    prompt: str = Field(min_length=3, max_length=1000)
    agent_id: Optional[int] = None
    references: List[int] = Field(default_factory=list, max_length=10)  # files attached in the prompt box


class ChangeIn(BaseModel):
    request: str = Field(min_length=2, max_length=300)


def _agent_for(db: Session, user: User, agent_id: Optional[int]) -> VoiceAgent:
    if agent_id is not None:
        return _target(db, user, "call_script", agent_id)
    a = db.scalar(select(VoiceAgent).where(VoiceAgent.user_id == user.id).order_by(VoiceAgent.id))
    if not a:
        a = VoiceAgent(user_id=user.id, name=f"{_business(user)} assistant"[:120], language="en-IN", greeting="",
                       instructions="", questions=[])
        db.add(a)
        db.flush()
    return a


def _template_questions(db: Session, user: User) -> tuple:
    from .quality import match_playbook
    from .template_agent import fill, user_ctx
    from .templates_catalog import CATALOG
    playbook = match_playbook(_profile(user).get("industry", ""), user.industry)
    voice = [t for t in CATALOG if t["module"] == "voice"]
    t = next((t for t in voice if playbook in t["industries"]), None) or next((t for t in voice if not t["industries"]), voice[0])
    p = fill(t["payload"], user_ctx(db, user))
    return p["greeting"], list(p["questions"])


def _goal(text: str) -> Optional[str]:
    return next((g for g, pat in GOALS if re.search(pat, text or "", re.I)), None)


def _instructions(business: str, codes: List[str], goal: Optional[str], brief: str) -> str:
    names = [LANG_NAMES[c] for c in codes if c in LANG_NAMES] or ["English"]
    spoken = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " or " + names[-1]
    parts = [f"You call back people who asked {business} to call them.",
             f"Speak {spoken}. If the caller answers in another language, switch to theirs.",
             "Be warm and brief: at most two sentences a turn.",
             f"Aim to book a {goal}." if goal else "Aim to agree a next step and a time.",
             "Never promise prices, offers or times you weren't given.",
             f"The owner's brief: {_sentence(brief)}."]
    return " ".join(parts)


def write_script(db: Session, user: User, prompt: str, background: str = "") -> dict:
    """{language, greeting, instructions, questions} for this business from one sentence."""
    profile = _profile(user)
    codes = langs_in(prompt) or [PROFILE_LANG.get(c, c) for c in (profile.get("customer_languages") or [])]
    codes = [c for c in codes if c in LANG_NAMES]
    business = _business(user)
    greeting, questions = _template_questions(db, user)
    goal = _goal(prompt)
    if goal and not any(re.search(goal.split()[0], q, re.I) for q in questions):
        questions = questions[:-1] + [f"When would suit you for a {goal}?"] if len(questions) > 2 else questions + [f"When would suit you for a {goal}?"]
    script = {"language": _speakable(codes), "greeting": greeting, "questions": questions[:8],
              "instructions": _instructions(business, codes, goal, prompt)}
    write = _writer(db, user)
    if write:
        ai = _json(write(
            "Write the script for a phone assistant that calls back new leads, as JSON {\"greeting\": one or two "
            "sentences it says first, \"questions\": 3 to 6 short questions asked in order (always the caller's name and "
            "a good time), \"instructions\": how it should speak and behave, under 600 characters}. Write the greeting "
            "and questions in English; the assistant translates as it speaks. No invented prices, offers or claims.\n"
            f"Business: {business}. What it sells: {profile.get('offer') or ''}. The owner asked for: {prompt}"
            + (f"\nFacts from the owner's attached files (use them; invent nothing beyond them): {background}" if background else ""),
            max_tokens=700))
        qs = [_question(q) for q in ai.get("questions", []) if isinstance(q, str) and q.strip()] if isinstance(ai.get("questions"), list) else []
        if isinstance(ai.get("greeting"), str) and ai["greeting"].strip() and 2 <= len(qs) <= 8:
            script.update(greeting=_sentence(ai["greeting"])[:400] + ".", questions=qs)
            if isinstance(ai.get("instructions"), str) and ai["instructions"].strip():
                script["instructions"] = (ai["instructions"].strip()[:700] + " Never promise prices, offers or times you weren't given.")
    return script


def change_script(db: Session, user: User, a: VoiceAgent, request: str) -> None:
    """Apply one change in the owner's words to the script."""
    req = request.strip()
    write = _writer(db, user)
    if write:
        now = {k: getattr(a, k) for k in ("greeting", "instructions", "questions")}
        ai = _json(write("Here is a phone assistant's script as JSON. Apply the owner's change and return the whole "
                         "script as the same JSON, changing nothing else. Keep greeting and questions in English. "
                         f"No invented prices, offers or claims.\nScript: {json.dumps(now, ensure_ascii=False)}\n"
                         f"Change: {req}", max_tokens=900))
        qs = ai.get("questions") if isinstance(ai.get("questions"), list) else None
        if qs and all(isinstance(q, str) for q in qs) and isinstance(ai.get("greeting"), str) and ai["greeting"].strip():
            a.greeting = ai["greeting"].strip()[:400]
            a.questions = [_question(q) for q in qs if q.strip()][:8]
            if isinstance(ai.get("instructions"), str) and ai["instructions"].strip():
                a.instructions = ai["instructions"].strip()[:1500]
            codes = langs_in(req)
            if codes:
                a.language = _speakable(codes)
            return
    done = False
    codes = langs_in(req)
    if codes:
        a.language = _speakable(codes)
        names = [LANG_NAMES[c] for c in codes]
        line = f"Speak {names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' or ' + names[-1]}. If the caller answers in another language, switch to theirs."
        a.instructions, n = re.subn(r"Speak [^.]+\. If the caller answers in another language, switch to theirs\.", line, a.instructions or "")
        if not n:
            a.instructions = f"{line} {a.instructions or ''}".strip()
        done = True
    m = re.search(r"(?:add (?:a |one more )?question|also ask(?: them)?|ask (?:them )?(?:also|too))\s*[:\-]?\s*(.+)", req, re.I)
    if m:
        a.questions = (a.questions or []) + [_question(m.group(1))]
        done = True
    m = re.search(r"(?:don'?t ask|stop asking|remove|drop)(?: the)?(?: question)?(?: about)?\s+(.+?)(?: question)?$", req, re.I)
    if m:
        words = [w for w in re.findall(r"[a-z]{3,}", m.group(1).lower()) if w not in ("the", "question", "about", "their")]
        keep = [q for q in (a.questions or []) if not any(w in q.lower() for w in words)]
        if words and len(keep) < len(a.questions or []):
            a.questions, done = keep, True
    m = re.search(r"(?:greet (?:them )?with|start with|first say|greeting)\s*[:\-]?\s*[\"“']?(.+?)[\"”']?$", req, re.I)
    if m and len(m.group(1)) > 3:
        a.greeting, done = _sentence(m.group(1))[:400] + ".", True
    if re.search(r"\b(shorter|brief|quick|less talk)\b", req, re.I) and not done:
        a.instructions = f"{a.instructions or ''} Keep every turn very short: one sentence where you can.".strip()
        done = True
    goal = _goal(req)
    if goal and not done:
        a.instructions = re.sub(r"Aim to (?:book a [^.]+|agree a next step and a time)\.", f"Aim to book a {goal}.", a.instructions or "")
        done = True
    if not done:  # the assistant reads these on every call, so the words still change what it does
        a.instructions = f"{a.instructions or ''} Also: {_sentence(req)}.".strip()[:1500]


def _script_changed(a: VoiceAgent, script: dict) -> None:
    for k, v in script.items():
        setattr(a, k, v)


@router.post("/api/calls/script")
def make_script(body: ScriptIn, req: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    rate_limit(f"script:{user.id}", 20, 600)
    a = _agent_for(db, user, body.agent_id)
    _script_changed(a, write_script(db, user, body.prompt.strip(), _attached_text(db, user, body.references)))
    record(db, "call_script", a, _person(req), request=body.prompt)
    db.commit()
    from .routers.voice import agent_out
    return agent_out(a)


@router.post("/api/calls/script/change")
def change_script_route(body: ChangeIn, req: Request, agent_id: Optional[int] = None, user: User = Depends(current_user),
                        db: Session = Depends(get_db)):
    rate_limit(f"script:{user.id}", 20, 600)
    a = _agent_for(db, user, agent_id)
    if not db.scalar(select(MadeVersion.id).where(MadeVersion.kind == "call_script", MadeVersion.ref_id == a.id)):
        record(db, "call_script", a, None, note="Before your changes")  # the script as it was, so it can come back
    change_script(db, user, a, body.request)
    record(db, "call_script", a, _person(req), request=body.request)
    db.commit()
    from .routers.voice import agent_out
    return agent_out(a)


class EnabledIn(BaseModel):
    enabled: bool


@router.patch("/api/voice/agents/{aid}/enabled")
def set_enabled(aid: int, body: EnabledIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _target(db, user, "call_script", aid)
    a.enabled = body.enabled
    db.commit()
    from .routers.voice import agent_out
    return agent_out(a)


# ---- Campaigns --------------------------------------------------------------------------------------------
class DraftIn(BaseModel):
    prompt: str = Field(min_length=3, max_length=1000)
    platform: Literal["meta", "google", "linkedin"] = "meta"
    asset_id: Optional[int] = None  # a picture or video from "Use in a campaign"
    references: List[int] = Field(default_factory=list, max_length=10)  # files attached in the prompt box


def _attached_text(db: Session, user: User, ids: List[int]) -> str:
    """The readable text of documents attached in a prompt box (pictures carry none), capped for the AI writer."""
    if not ids:
        return ""
    from .routers.references import reference_text
    return reference_text(db, user.id, ids, 6000)


def _attached_image(db: Session, user: User, ids: List[int]) -> Optional[str]:
    """The first picture attached in a prompt box, as a link the ad can show."""
    from .models import ReferenceFile
    for i in ids or []:
        r = db.get(ReferenceFile, i)
        if r and r.user_id == user.id and r.kind == "image":
            return f"/api/files/{r.path}"
    return None


_NUM = r"(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|lakhs?|l)?"
_MONEY = [rf"(?:₹|\brs\.?|\binr|\brupees)\s*{_NUM}", rf"{_NUM}\s*(?:₹|rs\b|rupees|/-)", r"(\d[\d,]*(?:\.\d+)?)\s*(k|thousand|lakhs?)\b",
          # a bare "500 a day" / "15000 per month": only with the period said, so "18 to 65" or "5 km" never read as money
          r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)()(?=\s*(?:a|per|/|every)\s*(?:day|week|month)\b)"]
_PER = r"\s*(?:a|per|/|every)?\s*(day|daily|week|weekly|month|monthly|mo)?\b"


def budget_in(text: str) -> Optional[float]:
    """A daily budget in rupees from "₹500 a day", "Rs 15,000 a month", "5k per week"."""
    m = next((m for pat in _MONEY for m in [re.search(pat + _PER, text or "", re.I)] if m), None)
    if not m:
        return None
    num = float(m.group(1).replace(",", ""))
    unit = (m.group(2) or "").lower()
    num *= 100000 if unit.startswith("l") else 1000 if unit in ("k", "thousand") else 1
    per = (m.group(3) or "").lower()
    if per.startswith("week"):
        num /= 7
    elif per.startswith("mo"):
        num /= 30
    elif not per and num >= 5000:  # a bare total that big is a month's budget, not a day's
        num /= 30
    return round(num, 2)


def place_in(text: str) -> dict:
    out = {}
    km = re.search(r"(\d{1,3})\s*(?:km|kms|kilometres|kilometers)\b", text or "", re.I)
    if km:
        out["radius_km"] = int(km.group(1))
    m = re.search(r"(?:\d\s*(?:km|kms|kilometres|kilometers)\s+(?:of|from|around)|\baround|\bnear|\bin and around|\bwithin\s+(?!\d)|\bin)\s+"
                  r"((?-i:[A-Z])[\w'.-]*(?:\s+(?-i:[A-Z])[\w'.-]*){0,3})", text or "", re.I)
    if m and m.group(1).lower() not in ("meta", "google", "linkedin", "instagram", "facebook", "whatsapp", "telugu", "hindi", "english"):
        out["locations"] = m.group(1).strip(" .,")
    ages = re.search(r"\b(\d{2})\s*(?:-|–|to)\s*(\d{2})\b", text or "")
    if ages and 13 <= int(ages.group(1)) < int(ages.group(2)) <= 65:
        out["age_min"], out["age_max"] = int(ages.group(1)), int(ages.group(2))
    who = re.search(r"\bfor\s+((?:young |working |new |local )?(?:families|parents|students|couples|women|men|mothers|professionals|"
                    r"business owners|homebuyers|home buyers|investors|kids|seniors|doctors|founders|retailers)[\w ]{0,30}?)"
                    r"(?=\s+(?:within|in|around|near|aged|age|on|at|,|\.)|$)", text or "", re.I)
    if who:
        out["interests"] = who.group(1).strip()
    # "women near Madhapur", "for men only": Meta's genders (1 men, 2 women). Both named, or neither: everyone.
    women = re.search(r"\b(?:women|woman|ladies|lady|female|females|girls|mothers|moms|brides)\b", text or "", re.I)
    men = re.search(r"\b(?:men|man|gents|male|males|boys|fathers|dads|grooms)\b", text or "", re.I)
    if bool(women) != bool(men):
        out["genders"] = [2] if women else [1]
        if re.fullmatch(r"(?:women|men|ladies|gents)(?: only)?", out.get("interests", ""), re.I):
            out.pop("interests")  # said as who, not as an interest Meta should look up
    elif re.search(r"\b(?:everyone|anyone|all genders|men and women|women and men)\b", text or "", re.I):
        out["genders"] = []
    return out


_IG = re.compile(r"\b(?:instagram|insta|ig|reels?)\b", re.I)
_FB = re.compile(r"\b(?:facebook|fb)\b", re.I)


def placements_in(text: str) -> list:
    """Where the owner wants the ad: "an Instagram ad" -> ["instagram"], "only on Facebook" -> ["facebook"], both named
    (or "both") -> both. [] when the sentence doesn't say (the ad keeps what it has; new ads show on both)."""
    ig, fb = bool(_IG.search(text or "")), bool(_FB.search(text or ""))
    if (ig and fb) or re.search(r"\bboth\b|facebook and instagram|instagram and facebook", text or "", re.I):
        return ["facebook", "instagram"]
    return ["instagram"] if ig else ["facebook"] if fb else []


def _page_link(db: Session, user: User) -> str:
    q = select(Site).where(Site.user_id == user.id)
    s = db.scalar(q.where(Site.published.is_(True)).order_by(Site.id.desc())) or db.scalar(q.order_by(Site.id.desc()))
    from .config import settings
    return (s.deploy_url or f"{settings.public_url}/s/{s.slug}") if s else ""


def _pictures(db: Session, user: User) -> list:
    """(words that describe it, address) for every picture an ad can use: AIMVA's newest first, then the owner's own
    photos, then the page cover and first posts AIMVA drew (app/page_kit.py), which carry other words."""
    made_ = list(db.scalars(select(Asset).where(Asset.user_id == user.id, Asset.kind == "image", Asset.status == "done")
                            .order_by(Asset.id.desc()).limit(60)))
    own = db.scalars(select(BrandAsset).where(BrandAsset.user_id == user.id, BrandAsset.kind == "image").order_by(BrandAsset.id.desc()))
    return [(a.prompt or "", a.url) for a in made_ if a.model != "aimva"] + \
        [(re.sub(r"[_\-.]", " ", b.filename or ""), f"/api/files/{b.path}") for b in own] + \
        [(a.prompt or "", a.url) for a in made_ if a.model == "aimva"]


def _latest_image(db: Session, user: User) -> str:
    return next((url for _, url in _pictures(db, user) if url), "")


# Words nearly every ad or picture shares: on their own they don't show that a picture fits an offer.
_STOP = {"my", "our", "the", "a", "an", "new", "latest", "for", "of", "with", "and", "off", "till", "to", "in", "on", "at", "from", "your",
         "you", "get", "free", "offer", "ad", "advert", "poster", "picture", "image", "photo", "pic", "banner", "creative", "img", "jpg",
         "jpeg", "png", "webp", "best", "special", "only", "now", "this", "that", "week", "month", "day", "today", "price", "discount",
         "about", "trial", "class", "classe", "session", "course", "package", "pack", "service", "treatment", "membership", "sale", "plan",
         "booking", "appointment", "season", "festive", "customer", "people", "show", "showing", "near"}


def _subjects(text: str) -> set:
    """The words that say what something is about, singular: "Wedding offers, 20% off" -> {"wedding"}."""
    words = (re.sub(r"(?<=[a-z]{2}[^s])s$", "", w) for w in re.findall(r"[^\W\d_]{3,}", (text or "").lower()))
    return {w for w in words if w not in _STOP}


def _ordered_subjects(text: str) -> list:
    """The subject words in the order they were said, for a tag like #TeethWhitening."""
    keep = _subjects(text)
    words = re.findall(r"[^\W\d_]{3,}", text or "")
    return [w for w in words if _subjects(w) & keep][:2]


def _picture_named(db: Session, user: User, words: str, area: str = "", exact: bool = False) -> Optional[str]:
    """The owner's picture best matching "wedding offer", newest first on a tie; None when none of them match.
    `exact`: it must share more than half of what the offer is about ("teeth whitening" is not "teeth cleaning")."""
    want = _subjects(words) - _subjects(f"{_business(user)} {area}")  # the shop's own name and place are on everything
    best, score = None, 0
    for text, url in _pictures(db, user) if want else []:
        n = len(want & _subjects(text))
        if url and n > score:
            best, score = url, n
    return best if not exact or score * 2 > len(want) else None


def _ad_picture(db: Session, user: User, asked: str, saved: str, area: str) -> dict:
    """The picture for a new ad. The owner named an offer: only a picture about it, or none at all, with the offer kept in
    `picture_for` so the ad can offer to make one (owner, 2027-01-02: a rowing picture on a kickboxing ad is wrong).
    A general ad ("run ads", "20% off membership") takes the picture about the saved offer, else the newest."""
    if _subjects(asked) - _subjects(f"{_business(user)} {area}"):
        url = _picture_named(db, user, asked, area, exact=True)
        return {"image_url": url} if url else {"image_url": "", "picture_for": asked}
    return {"image_url": _picture_named(db, user, saved, area) or _latest_image(db, user)}


def _with_campaign(link: str, cid: int) -> str:
    if not link:
        return ""
    link = re.sub(r"([?&])aimva_c=\d+&?", r"\1", link).rstrip("?&")
    return f"{link}{'&' if '?' in link else '?'}aimva_c={cid}"


_ASK = re.compile(r"^\s*(?:please\s+)?(?:run|make|create|draft|start|launch|set up|give me|i want|i need)?\s*(?:me\s+)?(?:an?\s+|some\s+)?"
                  r"(?:(?:₹|rs\.?\s*)?[\d,]+k?\s+)?(?:(?:meta|facebook|instagram|google|linkedin|whats ?app)\s+)?(?:ads?|campaigns?|promotion)\b\s*(?:for|about|on|of|to promote)?\s*", re.I)
_NOISE = re.compile(r"\b(?:₹|rs\.?|inr)?\s*[\d,]+\s*(?:k)?\s*(?:a|per)?\s*(?:day|daily|budget|rupees)\b|\bthis week\b|\btoday\b|"
                    r"\b(?:within|in|around|near)\s+\d+\s*km\b.*$", re.I)


# A goal ("get more patients this month") or talk ("tell me a joke"): not something a customer can buy, so never the headline.
_NOT_OFFER = re.compile(r"\s*(?:(?:(?:i|we) (?:want|need)(?: to)?|help me|please|to)\s+)*(?:"
                        r"(?:get|bring|find|increase|grow|boost|more|need)\b.{0,40}\b(?:leads?|customers?|patients?|clients?|members?|students?|people|sales|"
                        r"enquir\w+|bookings?|business)\b|(?:tell|who|what|why|when|hi|hello|hey|i am|i'm|(?:can|could) you|how(?! to))\b)", re.I)


def offer_in(prompt: str) -> str:
    """What the owner wants advertised, from their own sentence: "Run an ad for our Sankranti offer: 20% off membership"
    -> "Sankranti offer: 20% off membership". Empty when the sentence only asks for an ad ("run ads", "₹500 ad this week")."""
    t = _ASK.sub("", prompt or "", count=1)
    t = _NOISE.sub("", t)
    if re.match(r"\s*(?:that|which|to)\s+(?:brings?|sends?|takes?|gets?)\b", t, re.I):
        return ""  # "an ad that brings people to my page": about where it goes, not what is offered
    if re.match(r"\s*(?:in|at|near|around|within|across)\b", t, re.I):
        return ""  # "ads in Kukatpally": a place, read separately by place_in
    if _NOT_OFFER.match(t):
        return ""
    if len(t) > 120:  # a long message: its first sentence, never cut inside a word
        t = re.split(r"(?<=[.!?])\s|\n", t.strip())[0]
        t = t if len(t) <= 120 else t[:120].rsplit(" ", 1)[0]
    t = re.sub(r"^\s*(?:our|my|the)\s+", "", t, flags=re.I).strip(" .,:;-")
    t = re.sub(r"\s+(?:ads?|campaigns?)\s*$", "", t, flags=re.I)
    words = [w for w in re.findall(r"[^\W\d_]{2,}", t) if w.lower() not in {"run", "make", "an", "ad", "ads", "rupees", "rs", "inr", "please"}]
    return t if len(words) >= 2 else ""


def draft_campaign(db: Session, user: User, prompt: str, platform: str, asset_id: Optional[int] = None,
                   background: str = "", image_url: Optional[str] = None) -> Campaign:
    from .agents.launch import _ad_copy
    from .quality import match_playbook
    profile = _profile(user)
    business = _business(user)
    where = place_in(prompt)
    area = where.get("locations") or profile.get("area") or profile.get("city") or ""
    playbook = match_playbook(profile.get("industry", ""), user.industry)
    # The ad speaks about the business, never repeats the owner's instructions back ("A Meta campaign for...").
    site = db.scalar(select(Site).where(Site.user_id == user.id).order_by(Site.id.desc()))
    # The owner's own words win: "an ad for our Sankranti offer" is about Sankranti, not the offer saved at setup.
    offer = (offer_in(prompt) or profile.get("offer") or ((site.brief or {}).get("offer") if site else "") or "").strip()
    facts = {"business": business, "offer": offer or (f"{business} in {area}" if area else business), "location_line": area,
             "audience": where.get("interests", "")}
    if background:  # an attached brochure or price list: its facts brief the ad (the owner's own words still win)
        from .routers import sites
        write = _writer(db, user)
        got = sites._ai_extract(write, background) if write else {}
        for k in ("features", "price_from", "audience"):
            if got.get(k) and not facts.get(k):
                facts[k] = got[k]
        if got.get("offer") and not offer_in(prompt):
            facts["offer"] = got["offer"]
    from . import ad_fill, hashtags
    industry = profile.get("industry") or user.industry or ""
    about = offer_in(prompt) or offer
    kind = ad_fill.trade(about, business, industry)
    copy = _ad_copy(db, user, facts, playbook, ask=prompt)
    if copy["cta"] == "Learn more":
        copy["cta"] = ad_fill.button(kind, about) or copy["cta"]
    place = area.split(",")[0].strip()
    copy["hashtags"] = hashtags.build(business, hashtags.trade_words(kind, industry), area, about=" ".join(_ordered_subjects(about)))
    copy["keywords"] = hashtags.keywords(business, hashtags.trade_words(kind, industry), area)
    if platform == "meta":
        copy["headlines"] = ad_fill.headlines(copy["headline"], copy.get("headlines") or [], about, business, place)
    whatsapp = bool(re.search(r"whats\s?app", prompt, re.I))
    if whatsapp:
        copy["cta"] = "Send message"
    # What the owner said wins; what their own past ads proved fills the rest (app/ad_history.py).
    from .ad_history import audience
    learned = audience(user) if platform == "meta" else {}
    if platform == "meta":  # then a start for this trade (app/ad_fill.py), only for what nothing better is known about
        start = ad_fill.audience(kind, about)
        if "age_min" in learned or "age_max" in learned:
            start.pop("age_min", None), start.pop("age_max", None)
        learned = {**start, **learned}
    if "age_min" in where:
        learned.pop("age_min", None), learned.pop("age_max", None)
    targeting = {"locations": area, "radius_km": where.get("radius_km", 10 if area else 0),
                 "age_min": where.get("age_min", learned.get("age_min", 18)), "age_max": where.get("age_max", learned.get("age_max", 65)),
                 "interests": where.get("interests") or learned.get("interests", ""),
                 "genders": where["genders"] if "genders" in where else learned.get("genders", []),
                 "placements": placements_in(prompt) or ["facebook", "instagram"]}
    budget = budget_in(prompt)
    media = {"image_url": image_url} if image_url else _ad_picture(db, user, offer_in(prompt), offer, area)
    if asset_id is not None:
        a = db.get(Asset, asset_id)
        if not a or a.user_id != user.id or a.kind not in ("image", "video") or a.status != "done":
            raise HTTPException(404, "That picture or video isn't in this project.")
        media = {"image_url": a.url} if a.kind == "image" else {"image_url": media["image_url"], "video_url": a.url}
    c = Campaign(user_id=user.id, platform=platform, objective="leads",
                 name=(f"{business} · {area}" if area else business)[:200],
                 daily_budget=budget if budget is not None else 500.0,
                 creative={**copy, **media, "destination": "whatsapp" if whatsapp else "page"},
                 targeting=targeting, lead_form={"fields": ["full_name", "phone_number"]})
    db.add(c)
    db.flush()
    c.creative = {**c.creative, "link": _with_campaign(_page_link(db, user), c.id)}
    return c


_GENDER = re.compile(r"\b(?:only\s+)?(women|ladies|females?|girls|men|gents|males?|boys)(?:\s+only)?\b", re.I)
_BUTTON = re.compile(r"\bbutton\b(?:\s+(?:should|to|must|can))?(?:\s+(?:say|says|read|reads|be))?\s*:?\s*[\"“']?"
                     r"([A-Za-z][A-Za-z ]{1,24}?)[\"”']?\s*(?=$|[,.;]|\band\b)", re.I)
_PICK_PICTURE = re.compile(r"\b(?:use|with|put|add|show)\s+(?:my|our|the|that)\s+((?:[\w%₹-]+\s+){0,6}?)"
                           r"(?:poster|picture|image|photo|pic|banner|creative)s?\b", re.I)
_CLAUSE = re.compile(r"\s*(?:,|;|\.\s|\band\b|\balso\b)\s*", re.I)


def change_campaign(db: Session, user: User, c: Campaign, request: str) -> list:
    """Apply a typed change. Returns what couldn't be done, each with why, so nothing is skipped silently
    (layman walkthrough 2026-11-29: "women 18 to 45, use my wedding poster, button Book now" quietly did half)."""
    from .agents.launch import clip
    req = request.strip()
    creative, targeting = dict(c.creative or {}), dict(c.targeting or {})
    done = False
    handled, not_done = [], []
    budget = budget_in(req)
    if budget is None:
        m = re.search(r"budget\s+(?:to|of|at)?\s*([\d,]+)", req, re.I)
        budget = float(m.group(1).replace(",", "")) if m else None
    if budget is not None:
        c.daily_budget, done = budget, True
    where = place_in(req)
    if where:
        targeting.update(where)
        done = True
    shown_on = [] if re.search(r"headline|title|\btext\b|copy|caption|mention", req, re.I) else placements_in(req)
    if shown_on:  # "only Instagram", "show it on Facebook too" (not "mention our Instagram in the text")
        if re.search(r"\b(?:too|also|as well|add|plus)\b", req, re.I):  # added to where it already shows
            had = targeting.get("placements") or ["facebook", "instagram"]
            shown_on = [p for p in ("facebook", "instagram") if p in had or p in shown_on]
        targeting["placements"], done = shown_on, True
    if re.search(r"whats\s?app", req, re.I):
        creative.update(cta="Send message", destination="whatsapp")
        done = True
    elif re.search(r"(?:to|send (?:them|people) to) (?:my|the) (?:page|website|site)", req, re.I):
        creative.update(destination="page", link=_with_campaign(_page_link(db, user), c.id))
        done = True
    if re.search(r"(?:latest|newest|new|last) (?:picture|image|photo)", req, re.I):
        img = _latest_image(db, user)
        if img:
            creative["image_url"], done = img, True
            creative.pop("picture_for", None)
    else:
        pick = _PICK_PICTURE.search(req)
        if pick:
            img = _picture_named(db, user, pick.group(1)) or (_latest_image(db, user) if not pick.group(1).strip() else None)
            if img:
                creative["image_url"], done = img, True
                creative.pop("picture_for", None)
                handled.append(pick.group(0))
            else:
                not_done.append({"ask": pick.group(0).strip(), "why": "I couldn't find that picture. Make it in Pictures, "
                                 "or press Change picture on the ad."})
    button = _BUTTON.search(req)
    if button and button.group(1).strip():
        creative["cta"] = button.group(1).strip()[:20].capitalize()
        done = True
        handled.append(button.group(0))
    gender = _GENDER.search(req)
    if gender and "genders" in where:
        handled.append(gender.group(0))  # applied above by place_in
    quoted = re.search(r"[\"“']([^\"”']{3,120})[\"”']", req)
    if quoted and re.search(r"headline|title", req, re.I):
        creative["headline"], done = clip(quoted.group(1), 40), True
    elif quoted and re.search(r"\btext\b|copy|body|description", req, re.I):
        creative["text"], done = quoted.group(1)[:500], True
    if not done and not not_done:
        from . import think
        from .brand_book import build, copy_rules
        write = _writer(db, user)
        now = json.dumps({"headline": creative.get("headline", ""), "text": creative.get("text", "")}, ensure_ascii=False)
        profile = _profile(user)
        facts = json.dumps({k: profile[k] for k in ("name", "offer", "area", "city", "services", "audience") if profile.get(k)}, ensure_ascii=False)
        ai = _json(write("Here is an ad as JSON {\"headline\": max 40 chars, \"text\": max 300 chars}. Work out what the owner means "
                         "(they type fast, with typos), make that change so a customer would notice it, keep the rest, and return "
                         f"the same JSON. No invented numbers, awards or claims; no exclamation marks. {copy_rules(build(db, user))}\n"
                         f"Facts you may use: {facts}\nAd: {now}\nChange: {req}", max_tokens=400)) if write else {}
        if isinstance(ai.get("headline"), str) and ai["headline"].strip() and isinstance(ai.get("text"), str) \
                and not think.serious({"headline": ai["headline"], "text": ai["text"]}, f"{now} {facts} {req}"):
            creative.update(headline=clip(ai["headline"].strip(), 40), text=ai["text"].strip()[:500])
            done = True
        elif re.search(r"\bshort(?:er)?\b", req, re.I):
            if re.search(r"headline|title", req, re.I) or not re.search(r"\btext\b|copy|body", req, re.I):
                creative["headline"] = clip(creative.get("headline", ""), 28)
            if not re.search(r"headline|title", req, re.I):
                creative["text"] = clip(creative.get("text", "").split("\n")[0], 120)
            done = True
    if not done:
        if not_done:
            raise HTTPException(422, " ".join(n["why"] for n in not_done))
        raise HTTPException(422, "That change needs a hand: click the headline, text or budget on the ad to edit it.")
    c.creative, c.targeting = creative, targeting
    return not_done + _unread_parts(req, handled)


_UNDERSTOOD = [r"[₹\d]", r"\bkm\b", r"\b(?:around|near|within|in)\s+[A-Z]", r"whats\s?app", r"\b(?:page|website|site)\b",
               r"headline|title", r"\btext\b|copy|body|description", r"\bshort(?:er)?\b", r"picture|image|photo|poster",
               r"\b(?:instagram|insta|ig|reels?|facebook|fb|both)\b"]


def _unread_parts(req: str, handled: list) -> list:
    """Parts of a request no rule touched: "a festive look" next to "₹300 a day". Said back, never guessed."""
    rest = req
    for h in handled:
        rest = rest.replace(h, " ")
    out = []
    for part in _CLAUSE.split(rest):
        part = part.strip(" .,")
        if len(part) < 3 or any(re.search(p, part, re.I) for p in _UNDERSTOOD):
            continue
        out.append({"ask": part, "why": "I didn't change this. Click that part of the ad to change it by hand."})
    return out


@router.post("/api/campaigns/draft")
def make_draft(body: DraftIn, req: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    rate_limit(f"draft:{user.id}", 20, 600)
    c = draft_campaign(db, user, body.prompt.strip(), body.platform, body.asset_id,
                       _attached_text(db, user, body.references), _attached_image(db, user, body.references))
    record(db, "campaign", c, _person(req), request=body.prompt)
    db.commit()
    from .routers.campaigns import campaign_out
    return campaign_out(c)


@router.post("/api/campaigns/{cid}/change")
def change_campaign_route(cid: int, body: ChangeIn, req: Request, user: User = Depends(current_user),
                          db: Session = Depends(get_db)):
    rate_limit(f"draft:{user.id}", 30, 600)
    c = _target(db, user, "campaign", cid)
    if not db.scalar(select(MadeVersion.id).where(MadeVersion.kind == "campaign", MadeVersion.ref_id == c.id)):
        record(db, "campaign", c, None, note="Before your changes")
    live = _live_before(c)
    not_done = change_campaign(db, user, c, body.request)
    if live and _live_after(db, user, c, live):
        not_done = [*not_done, {"ask": body.request, "why": LIVE_FIXED_WHY}]
    record(db, "campaign", c, _person(req), request=body.request)
    db.commit()
    from .routers.campaigns import campaign_out
    return {**campaign_out(c), "not_done": not_done}
