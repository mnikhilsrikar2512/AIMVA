"""Shared helpers: LLM text generation, lead scoring, sentiment, integration lookup."""
import re
import time
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from .config import settings
from .models import Integration, Lead
from .security import decrypt_json

_sentiment = SentimentIntensityAnalyzer()


def sentiment(text: str) -> float:
    """Compound sentiment in [-1, 1] using VADER (github.com/cjhutto/vaderSentiment)."""
    return round(_sentiment.polarity_scores(text or "")["compound"], 3)


GEMINI_API = "https://generativelanguage.googleapis.com/v1beta"
# Tried in order after GEMINI_MODEL when it is retired, overloaded, rate-limited or slow. New keys can't use 2.5 Flash
# (404 since late 2026) and the "latest" alias was seen hanging for minutes, so a pinned Flash comes first.
GEMINI_FALLBACK_MODELS = ("gemini-3.5-flash", "gemini-flash-lite-latest")
GEMINI_TIMEOUT = 15  # seconds per model before the next one is tried; owners sit waiting on these answers
# A model that just timed out or was overloaded is skipped for a while, so every following request goes straight to the
# next model instead of waiting it out again (seen 2026-12-18: the default Flash took 28-35 s to say "hi", which made
# setup take up to 107 s across three writes).
# 30 minutes, not 5 (2026-12-19): with few owners a day, 5 minutes ran out between them, so almost every owner paid the
# full 15 s wait again (gemini-3.5-flash still hung past 40 s on "Say hi" that day while the backups answered in ~1 s).
SLOW_MODEL_COOLDOWN = 1800  # seconds
_cooling: dict = {}  # model -> monotonic time it may be tried again


def _cool(model: str) -> None:
    _cooling[model] = time.monotonic() + SLOW_MODEL_COOLDOWN


def _is_cooling(model: str) -> bool:
    return _cooling.get(model, 0) > time.monotonic()


def gemini_key(db: Session, user_id: Optional[int]) -> str:
    """The platform's writing key (app/ai_registry.py). A user's own key only when ALLOW_USER_AI_KEYS is on."""
    from . import ai_registry
    if user_id is not None and ai_registry.user_keys_allowed():
        own = integration_secret(db, user_id, "gemini").get("api_key")
        if own:
            return own
    return ai_registry.key_for("text", "gemini")


def llm(prompt: str, system: str = "", max_tokens: int = 2048, key: Optional[str] = None,
        model: Optional[str] = None) -> Optional[str]:
    """Generate text with Gemini, or return None so callers fall back to templates.

    Pass `key=gemini_key(db, user.id)` to use the signed-in user's key; without it the server key is used.
    `model` is tried first (pages use settings.page_model, a slower thinking model with a longer wait), then the
    usual GEMINI_MODEL chain.
    """
    if key is None:
        from . import ai_registry
        key = ai_registry.key_for("text", "gemini")
    if not key:
        return None
    if model and model not in (settings.gemini_model, *GEMINI_FALLBACK_MODELS) and not _is_cooling(model):
        out = _gemini_once(model, prompt, system, max_tokens, key, timeout=settings.page_model_timeout)
        if out:
            return out
    chain = list(dict.fromkeys([settings.gemini_model, *GEMINI_FALLBACK_MODELS]))
    ready = [m for m in chain if not _is_cooling(m)] or chain[-1:]  # all cooling: still try the last one
    for m in ready:
        out = _gemini_once(m, prompt, system, max_tokens, key)
        if out is not None:
            return out or None
    return None


def _gemini_once(model: str, prompt: str, system: str, max_tokens: int, key: str,
                 timeout: int = GEMINI_TIMEOUT) -> Optional[str]:
    """One model's answer; "" means it answered nothing, None means try the next model.

    Newer Flash models think before answering and the thinking counts against maxOutputTokens, so a short answer
    (a 12-token label) came back empty. Thinking is turned down to "minimal"; models that refuse that level are
    asked again with their default thinking and room for it on top of the answer."""
    gen = {"maxOutputTokens": max_tokens, "temperature": 0.7, "thinkingConfig": {"thinkingLevel": "minimal"}}
    for attempt in (0, 1):
        body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "generationConfig": gen}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        try:
            # Key in a header, never ?key=: URLs are written to logs (httpx logs every request URL at INFO).
            r = httpx.post(f"{GEMINI_API}/models/{model}:generateContent", headers={"x-goog-api-key": key}, json=body,
                           timeout=timeout)
        except httpx.TimeoutException:
            _cool(model)
            return None
        except Exception:
            return None
        if r.status_code == 400 and attempt == 0 and "thinking" in r.text.lower():
            gen = {"maxOutputTokens": max_tokens + 2048, "temperature": 0.7}
            continue
        if r.status_code != 200:
            if r.status_code in (404, 429) or r.status_code >= 500:  # retired, rate-limited or overloaded
                _cool(model)
            return None
        try:
            parts = r.json()["candidates"][0]["content"].get("parts", [])
        except Exception:
            return None
        return "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
    return None


# Someone selling to the owner, not buying. A customer rarely says "we offer" or sends a link to click. It only lowers
# the colour and score: the lead stays, and is never called fake for it.
SELLING = re.compile(r"\b(?:we (?:can |also |are )?|i (?:also |am )?)(?:offer|provide|speciali[sz]e|guarantee)(?:ing)?\b"
                     r"|\b(?:click|apply|visit)\b[^.\n]{0,40}https?://", re.I)


def one_phone(text: str) -> str:
    """People type two numbers in one box ("98480 22338 / 98480 22339"): keep the first, so the lead isn't lost."""
    if len(re.sub(r"\D", "", text or "")) <= 15:
        return text
    parts = re.split(r"[/,;|&\n]|\bor\b|\band\b", text)
    return next((p.strip() for p in parts if 8 <= len(re.sub(r"\D", "", p)) <= 15), text)


def score_lead(lead: Lead) -> int:
    """Rule-based predictive score 0-100 from completeness, intent words and source quality."""
    s = 10
    if lead.email and re.match(r"[^@]+@[^@]+\.[^@]+", lead.email):
        s += 15
        if not re.search(r"@(gmail|yahoo|hotmail|outlook)\.", lead.email):
            s += 10  # business domain
    if lead.phone and len(re.sub(r"\D", "", lead.phone)) >= 10:
        s += 20
    msg = (lead.message or "").lower()
    if SELLING.search(msg):
        return s  # words like "best price" in a sales pitch don't make a customer
    if len(msg) > 30:
        s += 10
    if re.search(r"\b(price|pricing|quote|buy|book|demo|visit|budget|asap|urgent|today|interested)\b", msg):
        s += 20
    s += {"voice": 10, "whatsapp": 8, "website": 6, "google": 6, "meta": 4, "linkedin": 8}.get(lead.source, 0)
    s += int(sentiment(msg) * 5)
    return max(0, min(100, s))


def get_integration(db: Session, user_id: int, provider: str) -> Optional[Integration]:
    return db.scalar(select(Integration).where(Integration.user_id == user_id, Integration.provider == provider))


def integration_secret(db: Session, user_id: int, provider: str) -> dict:
    integ = get_integration(db, user_id, provider)
    return decrypt_json(integ.secret) if integ else {}
