"""Live listening for browser practice calls (owner, 2026-12-03: "real-time calls").

The browser streams its microphone (16 kHz, 16-bit PCM) over a WebSocket; AIMVA passes it straight to Sarvam's
streaming speech-to-text, whose own voice detection says when the caller has finished. The reply is written and
spoken at once, so the agent answers about a second sooner than recording, uploading and then transcribing.

  POST /api/voice/calls/{cid}/live-token   a short-lived pass for one call (normal sign-in)
  WS   /api/public/voice/live/{token}      binary PCM frames in; JSON events out:
       {"type": "ready"} · {"type": "speaking"} · {"type": "thinking"} · {"type": "reply", heard, reply, audio_url, call}
       · {"type": "error", "message"}
"""
import asyncio
import base64
import json
import logging
import time

import jwt
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from .. import ai_registry, speech
from ..config import settings
from ..db import SessionLocal, get_db
from ..models import Call, User
from ..security import current_user

router = APIRouter(tags=["voice"])
log = logging.getLogger("aimva.voice_live")
PURPOSE = "voice-live"
TOKEN_TTL_S = 10 * 60


def live_available() -> bool:
    e = ai_registry.resolve("stt")
    return bool(e.live and e.provider == "sarvam")


@router.post("/api/voice/calls/{cid}/live-token")
def live_token(cid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.get(Call, cid)
    if not c or c.user_id != user.id or c.status != "active":
        raise HTTPException(404, "Call not found.")
    if c.channel != "browser" or not live_available():
        raise HTTPException(409, "Live listening isn't available for this call.")
    token = jwt.encode({"c": cid, "u": user.id, "p": PURPOSE, "exp": int(time.time()) + TOKEN_TTL_S}, settings.secret_key, "HS256")
    return {"token": token}


def _turn(cid: int, uid: int, text: str, lang):
    from .voice import _browser_turn
    db = SessionLocal()
    try:
        user, c = db.get(User, uid), db.get(Call, cid)
        if not user or not c or c.status != "active":
            return None
        return {**_browser_turn(db, user, c, text, BackgroundTasks(), written=False, heard=lang), "heard": text}
    finally:
        db.close()


@router.websocket("/api/public/voice/live/{token}")
async def live(ws: WebSocket, token: str):
    try:
        d = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
        assert d.get("p") == PURPOSE
    except Exception:
        await ws.close(code=4401)
        return
    cid, uid = d["c"], d["u"]
    await ws.accept()
    e = ai_registry.resolve("stt")
    if not (e.live and e.provider == "sarvam"):
        await ws.send_json({"type": "error", "message": "Live listening isn't available."})
        await ws.close()
        return
    from sarvamai import AsyncSarvamAI
    client = AsyncSarvamAI(api_subscription_key=e.key)
    try:
        async with client.speech_to_text_streaming.connect(
                language_code="unknown", model=e.model or "saaras:v4", sample_rate="16000", vad_signals="true",
                input_audio_codec="pcm_s16le", mode="transcribe") as stt:
            await ws.send_json({"type": "ready"})
            busy = asyncio.Event()  # while a reply is being made, the caller's audio is not sent on

            async def mic():
                while True:
                    frame = await ws.receive_bytes()
                    if not busy.is_set() and frame:
                        await stt.transcribe(audio=base64.b64encode(frame).decode(), encoding="audio/wav", sample_rate=16000)

            async def ears():
                async for msg in stt:
                    kind = getattr(msg, "type", "")
                    if kind == "events" and getattr(msg.data, "signal_type", "") == "START_SPEECH":
                        await ws.send_json({"type": "speaking"})
                    elif kind == "data":
                        text = (getattr(msg.data, "transcript", "") or "").strip()
                        if not text:
                            continue
                        busy.set()
                        await ws.send_json({"type": "thinking", "heard": text})
                        out = await run_in_threadpool(_turn, cid, uid, text, getattr(msg.data, "language_code", None))
                        if out is None:
                            await ws.send_json({"type": "error", "message": "This call has ended."})
                            return
                        await ws.send_json({"type": "reply", **json.loads(json.dumps(out, default=str))})
                        busy.clear()
                        if out.get("status") != "active":
                            return

            done, pending = await asyncio.wait([asyncio.create_task(mic()), asyncio.create_task(ears())],
                                               return_when=asyncio.FIRST_COMPLETED)
            for t in pending:
                t.cancel()
    except WebSocketDisconnect:
        return
    except Exception as exc:  # the supplier dropped or refused: the browser falls back to recording
        log.warning("Live listening stopped for call %s: %r", cid, exc)
        try:
            await ws.send_json({"type": "error", "message": "Live listening stopped. Tap the mic to carry on."})
        except Exception:
            pass
    try:
        await ws.close()
    except Exception:
        pass
