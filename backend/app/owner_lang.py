"""The language a person reads AIMVA in: their own language or English, their choice (owner rule 2026-12-20).

AIMVA talks to every lead in the lead's language, but whatever a customer wrote or said is shown to the owner with a
translation into the owner's reading language next to the original. AIMVA's own words (labels, notes it writes) are
in English or the reading language.

Translations are made by the AI in the background and kept in the translations table, so a chat opens at once: the
first time, a message shows only the original, and its translation appears on the next look (seconds later).
"""
import hashlib
import logging
import re
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import Translation, User

log = logging.getLogger("aimva.owner_lang")

READING = {"en": "English", "hi-IN": "Hindi", "te-IN": "Telugu", "ta-IN": "Tamil"}  # same choice as the setup screen
UI_TO_READING = {"en": "en", "hi": "hi-IN", "te": "te-IN", "ta": "ta-IN"}
MAX_PER_FILL = 20
_NON_LATIN = re.compile(r"[^\x00-\u024f\u2000-\u2bff\U0001f000-\U0001faff\s]")


def reading_language(person: Optional[User]) -> str:
    v = ((person.onboarding_answers or {}) if person else {}).get("reading_language")
    return v if v in READING else "en"


def set_reading_language(person: User, code: str) -> None:
    if code not in READING:
        raise ValueError("unknown language")
    ans = dict(person.onboarding_answers or {})
    ans["reading_language"] = code
    person.onboarding_answers = ans


def _base(code: str) -> str:
    return (code or "").split("-")[0]


def needs_translation(text: str, lang: str) -> bool:
    """True when `text` isn't already readable for someone who reads `lang` (English always counts as readable)."""
    from .lead_reply import detect
    text = (text or "").strip()
    if len(text) < 2:
        return False
    code = detect(text)
    if code is None:
        return bool(_NON_LATIN.search(text)) and lang == "en"
    return code != "en" and _base(code) != _base(lang)


def _key(text: str) -> str:
    return hashlib.sha256(text.strip().encode()).hexdigest()


def cached(db: Session, user_id: int, texts: Iterable[str], lang: str) -> dict:
    """{original: translation} for the texts that need one and already have one."""
    want = {_key(t): t for t in texts if t and needs_translation(t, lang)}
    if not want:
        return {}
    rows = db.execute(select(Translation.key, Translation.text).where(
        Translation.user_id == user_id, Translation.lang == lang, Translation.key.in_(list(want)))).all()
    return {want[k]: v for k, v in rows if v}


def missing(db: Session, user_id: int, texts: Iterable[str], lang: str) -> list:
    have = cached(db, user_id, texts, lang)
    return list(dict.fromkeys(t for t in texts if t and t not in have and needs_translation(t, lang)))[:MAX_PER_FILL]


def translate_one(db: Session, user: User, text: str, lang: str) -> Optional[str]:
    from .lead_reply import _clean, _write
    name = READING.get(lang, "English")
    out = _write(db, user, f"Translate this customer message into plain, simple {name}"
                           f"{' in ' + name + ' script' if lang != 'en' else ''}. Keep names, numbers and links as they "
                           f"are.\n\n{text}",
                 "You translate short messages that customers send to a small business, for the owner to read. "
                 "Reply with the translation only.")
    out = _clean(out) if out else None
    return out if out and out.strip() != text.strip() else None


def translate_many(db: Session, user: User, texts: list, lang: str, release: bool = False) -> dict:
    """Several short texts in one AI call (a call transcript, a page of leads): {original: translation}. Falls back
    to one at a time when the answer can't be read. release: give the database connection back while the AI answers."""
    import json
    from .ai_engine import agent_writer
    if len(texts) == 1:
        out = translate_one(db, user, texts[0], lang)
        return {texts[0]: out} if out else {}
    name = READING.get(lang, "English")
    write = agent_writer(db, user.id, "lead_replier")
    if not write:
        return {}
    if release:
        db.commit()
    try:
        raw = write(f"Translate each of these customer messages into plain, simple {name}"
                           f"{' in ' + name + ' script' if lang != 'en' else ''}. Keep names, numbers and links as they "
                           f"are. Reply with a JSON list of strings, one per message, in the same order.\n\n"
                           + json.dumps(texts, ensure_ascii=False),
                    "You translate short messages that customers send to a small business, for the owner to read. "
                    "Reply with JSON only.", 3000)
    except Exception:
        raw = None
    try:
        m = re.search(r"\[.*\]", raw or "", re.S)
        got = json.loads(m.group(0)) if m else None
    except ValueError:
        got = None
    if isinstance(got, list) and len(got) == len(texts):
        return {t: str(o).strip() for t, o in zip(texts, got) if str(o or "").strip() and str(o).strip() != t.strip()}
    out = {}
    for t in texts:
        one = translate_one(db, user, t, lang)
        if not one:
            break  # AI unavailable: try again on a later look
        out[t] = one
    return out


_filling: set = set()  # (user, language) being translated now


def fill(user_id: int, texts: list, lang: str) -> int:
    """Background: translate and keep what's missing, in one AI call. Quietly stops when no AI is available."""
    from .db import SessionLocal
    if (user_id, lang) in _filling:  # Home loads the leads several times at once: one paid translation is enough
        return 0
    _filling.add((user_id, lang))
    db = SessionLocal()
    done = 0
    try:
        user = db.get(User, user_id)
        todo = missing(db, user_id, texts, lang) if user else []
        if not todo:
            return 0
        for t, out in translate_many(db, user, todo, lang, release=True).items():
            db.add(Translation(user_id=user_id, key=_key(t), lang=lang, text=out[:4000]))
            try:
                db.commit()
                done += 1
            except IntegrityError:  # another look translated it a moment ago
                db.rollback()
        return done
    finally:
        _filling.discard((user_id, lang))
        db.close()


def shown(db: Session, bg, user_id: int, lang: str, texts: list) -> dict:
    """What a screen shows next to the originals: {original: translation}. Anything still missing is translated in
    the background (after the response), so the next look has it."""
    have = cached(db, user_id, texts, lang)
    if bg is not None and missing(db, user_id, texts, lang):
        bg.add_task(fill, user_id, list(texts), lang)
    return have


def pending(texts: list, have: dict, lang: str) -> set:
    """Texts whose translation is still being made (the screen looks again shortly)."""
    return {t for t in texts if t and t not in have and needs_translation(t, lang)}


def for_person(db: Session, user_id: int, lang: str, text: str) -> Optional[str]:
    """One translation now (alerts, summaries): cached, else made and kept. None when not needed or no AI."""
    if not needs_translation(text, lang):
        return None
    have = cached(db, user_id, [text], lang)
    if text in have:
        return have[text]
    user = db.get(User, user_id)
    out = translate_one(db, user, text, lang) if user else None
    if out:
        db.add(Translation(user_id=user_id, key=_key(text), lang=lang, text=out[:4000]))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
    return out


def project_language(db: Session, project: Optional[User]) -> str:
    """For things made without anyone looking (alerts, call notes, nightly summary): the project owner's choice."""
    if not project:
        return "en"
    if project.kind != "workspace":
        return reading_language(project)
    from .models import Membership
    owner = db.scalar(select(User).join(Membership, Membership.member_id == User.id).where(
        Membership.workspace_id == project.id, Membership.role == "owner").limit(1))
    return reading_language(owner)
