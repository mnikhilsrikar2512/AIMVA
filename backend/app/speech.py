"""Multilingual voice, server-side only. Customers just pick a language; which engine speaks it stays here.

When the multilingual engine is configured (app/ai_registry.py: TTS_PROVIDER=sarvam + TTS_API_KEY, or
SARVAM_API_KEY, or the shared AI_PROVIDER), phone calls in Indian languages are spoken with natural voices:
the audio is generated here, cached on disk and handed to the phone network through a short-lived signed URL
(<Play>). Without it, calls fall back to the phone network's built-in voice (<Say>), as before.

The REST shapes follow the supplier's published docs (POST /text-to-speech, POST /speech-to-text). They are
covered by tests with the HTTP calls mocked and have not yet been exercised against the live service.
"""
import base64
import hashlib
import logging
import re
import time
from pathlib import Path
from typing import Optional

import httpx
import jwt

from . import ai_registry
from .config import BASE_DIR, settings

log = logging.getLogger("aimva.speech")
API = "https://api.sarvam.ai"
CACHE_DIR = BASE_DIR / "data" / "voice_cache"
URL_TTL_S = 15 * 60          # the phone network fetches the audio within seconds; links die after 15 minutes
MAX_CHARS = 2500             # per request, per the supplier's limit
DEFAULT_VOICE = "priya"      # a warm voice on the default model; TTS_VOICE overrides it
# The six voices an owner can pick for their call assistant (owner, 2026-11-29: "keep all six and let the user pick").
VOICES = {"priya": "Priya", "kavya": "Kavya", "shreya": "Shreya", "ishita": "Ishita", "rohan": "Rohan", "aditya": "Aditya"}


def voice_or_default(voice: str = "") -> str:
    return voice if voice in VOICES else (ai_registry._env("TTS_VOICE") or DEFAULT_VOICE)
STEADY = 0.5                 # some life in the voice, still the same speaker line to line (default 0.6; 0.3 sounded flat)


def _engine(cap: str):
    e = ai_registry.resolve(cap)
    return e if e.live and e.provider == "sarvam" else None


def multilingual() -> bool:
    return _engine("tts") is not None


def listens() -> bool:
    """Can the server turn a recorded answer into text (any browser, Indian languages)?"""
    return _engine("stt") is not None


def speaks(lang: str) -> bool:
    """Can the multilingual engine voice this language on a phone call?"""
    return multilingual() and (lang in ai_registry.INDIAN_VOICE_LANGUAGES or lang == "en-IN")


def synthesize(text: str, lang: str, voice: str = "") -> Optional[bytes]:
    """Speech audio (mp3) for the text, or None (caller falls back to the built-in phone voice)."""
    e = _engine("tts")
    if not e or not text.strip():
        return None
    body = {"text": text.strip()[:MAX_CHARS], "language_code": lang, "model": e.model or "bulbul:v3",
            "speaker": voice_or_default(voice), "output_audio_codec": "mp3", "temperature": STEADY}
    try:
        r = httpx.post(f"{API}/text-to-speech", json=body, headers={"api-subscription-key": e.key}, timeout=20)
        if r.status_code >= 400:
            log.warning("Speech synthesis failed (%s): %s", r.status_code, r.text[:300])
            return None
        audios = r.json().get("audios") or []
        return base64.b64decode(audios[0]) if audios else None
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        log.warning("Speech synthesis error: %r", exc)
        return None


# The supplier checks the declared type; Python's own guess for .m4a ("audio/mp4a-latm") is refused.
AUDIO_TYPES = {"webm": "audio/webm", "m4a": "audio/mp4", "mp4": "audio/mp4", "ogg": "audio/ogg", "opus": "audio/opus",
               "wav": "audio/wav", "mp3": "audio/mpeg", "aac": "audio/aac", "flac": "audio/flac"}


def _audio_type(filename: str) -> str:
    return AUDIO_TYPES.get(filename.rsplit(".", 1)[-1].lower(), "application/octet-stream")


def transcribe(audio: bytes, filename: str = "audio.wav", lang: Optional[str] = None) -> Optional[dict]:
    """{'text', 'language'} for a short recording (under 30 s), or None."""
    e = _engine("stt")
    if not e or not audio:
        return None
    try:
        r = httpx.post(f"{API}/speech-to-text", headers={"api-subscription-key": e.key}, timeout=30,
                       files={"file": (filename, audio, _audio_type(filename))},
                       data={"model": e.model or "saaras:v4", "mode": "transcribe", "language_code": lang or "unknown"})
        if r.status_code >= 400:
            log.warning("Transcription failed (%s): %s", r.status_code, r.text[:300])
            return None
        d = r.json()
        return {"text": d.get("transcript", ""), "language": d.get("language_code") or lang}
    except (httpx.HTTPError, ValueError) as exc:
        log.warning("Transcription error: %r", exc)
        return None


# ---- signed, short-lived audio links for the phone network ------------------------------------------
def audio_url(text: str, lang: str, voice: str = "") -> Optional[str]:
    """A public URL the phone network can <Play>, or None to fall back to <Say>."""
    speaker = voice_or_default(voice)
    digest = hashlib.sha256((f"{lang}|{text}" if speaker == DEFAULT_VOICE else f"{lang}|{speaker}|{text}").encode()).hexdigest()[:32]
    path = CACHE_DIR / f"{digest}.mp3"
    if not path.exists():
        audio = synthesize(text, lang, voice)
        if not audio:
            return None
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        path.write_bytes(audio)
    token = jwt.encode({"a": digest, "exp": int(time.time()) + URL_TTL_S, "p": "voice-audio"}, settings.secret_key, "HS256")
    return f"{settings.public_url}/api/public/voice/audio/{token}"


def stream_url(text: str, lang: str, voice: str = "") -> Optional[str]:
    """A short-lived link that streams the spoken reply as it is generated (browser calls: sound in ~0.4 s
    instead of waiting ~2 s for the whole file). Relative, so it loads from the app's own origin."""
    if not _engine("tts") or not text.strip():
        return None
    token = jwt.encode({"t": text.strip()[:MAX_CHARS], "l": lang, "s": voice_or_default(voice), "exp": int(time.time()) + URL_TTL_S, "p": "voice-stream"},
                       settings.secret_key, "HS256")
    return f"/api/public/voice/stream/{token}"


def stream_audio(token: str):
    """(mp3 chunk iterator) for a stream_url token, or None if the link is bad, expired or the engine is off."""
    try:
        d = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    e = _engine("tts")
    if d.get("p") != "voice-stream" or not e or not d.get("t"):
        return None
    body = {"text": d["t"], "target_language_code": d.get("l") or "en-IN", "model": e.model or "bulbul:v3",
            "speaker": voice_or_default(d.get("s", "")), "output_audio_codec": "mp3", "temperature": STEADY}
    # Browsers often fetch the same audio twice (range requests): replay the first take instead of generating a new one.
    key = f"{body['target_language_code']}|{body['speaker']}|{d['t']}"
    cached = CACHE_DIR / f"s-{hashlib.sha256(key.encode()).hexdigest()[:32]}.mp3"
    if cached.exists():
        return iter([cached.read_bytes()])

    def chunks():
        got = []
        try:
            with httpx.stream("POST", f"{API}/text-to-speech/stream", json=body, headers={"api-subscription-key": e.key},
                              timeout=20) as r:
                if r.status_code >= 400:
                    log.warning("Speech stream failed (%s)", r.status_code)
                    return
                for ch in r.iter_bytes():
                    got.append(ch)
                    yield ch
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            cached.write_bytes(b"".join(got))
        except httpx.HTTPError as exc:
            log.warning("Speech stream error: %r", exc)
    return chunks()


def audio_file(token: str) -> Optional[Path]:
    try:
        claims = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    if claims.get("p") != "voice-audio" or not re.fullmatch(r"[0-9a-f]{32}", str(claims.get("a", ""))):
        return None
    path = CACHE_DIR / f"{claims['a']}.mp3"
    return path if path.exists() else None


# ---- which language to speak -------------------------------------------------------------------------
SCRIPTS = [  # Unicode blocks -> language
    (r"[ऀ-ॿ]", "hi-IN"), (r"[ঀ-৿]", "bn-IN"), (r"[਀-੿]", "pa-IN"), (r"[઀-૿]", "gu-IN"),
    (r"[଀-୿]", "od-IN"), (r"[஀-௿]", "ta-IN"), (r"[ఀ-౿]", "te-IN"), (r"[ಀ-೿]", "kn-IN"),
    (r"[ഀ-ൿ]", "ml-IN"), (r"[؀-ۿ]", "ar-SA"),
]
NAMES = {"hindi": "hi-IN", "bengali": "bn-IN", "bangla": "bn-IN", "tamil": "ta-IN", "telugu": "te-IN", "gujarati": "gu-IN",
         "kannada": "kn-IN", "malayalam": "ml-IN", "marathi": "mr-IN", "punjabi": "pa-IN", "odia": "od-IN", "oriya": "od-IN", "urdu": "ur-IN"}
_ASK = re.compile(r"\b(?:in|speak|talk|call(?:back)?(?: me)? in|prefer)\s+(" + "|".join(NAMES) + r")\b", re.I)


def detect_language(text: str) -> Optional[str]:
    """The language a lead writes or asks for: its script, or "call me in Hindi" style requests."""
    if not text:
        return None
    m = _ASK.search(text)
    if m:
        return NAMES[m.group(1).lower()]
    for pattern, code in SCRIPTS:
        if len(re.findall(pattern, text)) >= 3:
            # Urdu shares Arabic's script; an Urdu speaker must not get an Arabic call (no Urdu voice yet: caller falls back)
            return "ur-IN" if code == "ar-SA" and re.search(r"[ٹڈڑںےۓھپچژگکی]", text) else code
    return None


def call_language(agent_language: str, hint_text: str = "", written: bool = False) -> str:
    """The language for a call: what the lead wrote or asked for, if the call can speak it; else the assistant's.
    written=True for the lead's own typed message, where Hindi, Telugu or Tamil in English letters ("rate entha
    andi") also counts: they get the call in that language. Not used mid-call, where speech-to-text spells words."""
    wanted = detect_language(hint_text)
    if not wanted and written:
        from .lead_reply import detect
        typed = detect(hint_text) or ""
        wanted = typed.replace("-Latn", "-IN") if typed.endswith("-Latn") else None
    if wanted and wanted in ai_registry.voice_languages() and (wanted in ai_registry.phone_languages() or not wanted.endswith("-IN")):
        return wanted
    return agent_language
