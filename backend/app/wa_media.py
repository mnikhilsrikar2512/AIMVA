"""Voice notes, photos and files a customer sends on WhatsApp.

The webhook only says that something arrived, so a job (kind wa_media) fetches it, keeps it privately for the owner, and
turns a voice note into words. Then the normal automatic reply runs on those words (app/auto_reply.py). A photo, or a
voice note nobody could make out, gets a short honest answer instead, and the owner is told.

A message with something attached is stored as its words, then "📎 <name>" and the private address on their own lines.
"""
import logging
import re
import struct
import uuid
from datetime import timedelta
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

import httpx
from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import lead_reply, malware, opt_out, speech
from .brand import UPLOADS
from .config import settings
from .db import SessionLocal
from .models import Lead, WaMessage, utcnow
from .security import decrypt_json
from .services import get_integration, score_lead

log = logging.getLogger("aimva.wa_media")
MAX_BYTES = 16 * 1024 * 1024
MAX_A_DAY = 30       # per customer: a flood of files costs disk and listening money
PIECE_S = 28         # the listening service takes under 30 seconds at a time
MAX_LISTEN_S = 300
NAMES = {"audio": "Voice note", "image": "Photo", "video": "Video", "document": "File"}
EXT = {"audio": ".ogg", "image": ".jpg", "video": ".mp4"}
_KEPT = re.compile(r"\n?📎 [^\n]*\n/api/files/(\d+/received/[0-9a-f]{32}\.\w{2,5})\s*$")


def words(body: str) -> str:
    """What a message says, without the attachment lines: for the AI, translations and rules."""
    return _KEPT.sub("", body or "").removeprefix("🎤 ").strip()


def kept_file(body: str) -> str:
    m = _KEPT.search(body or "")
    return m[1] if m else ""


def forget(user_id: int, bodies) -> None:
    """Delete the files of messages being deleted."""
    for body in bodies:
        rel = kept_file(body)
        if rel.startswith(f"{user_id}/"):
            (UPLOADS / rel).unlink(missing_ok=True)


# ---- long voice notes, in pieces the listening service takes ---------------------------------------------------------
def _crc_table() -> list:
    table = []
    for i in range(256):
        r = i << 24
        for _ in range(8):
            r = ((r << 1) ^ 0x04C11DB7) if r & 0x80000000 else r << 1
        table.append(r & 0xFFFFFFFF)
    return table


_CRC = _crc_table()


def _page(head: bytes, body: bytes, granule: int, seq: int, last: bool) -> bytes:
    """One Ogg page again, with its new time, number and checksum."""
    flags = (head[5] & ~4) | (4 if last else 0)
    raw = head[:5] + bytes([flags]) + struct.pack("<q", granule) + head[14:18] + struct.pack("<I", seq) + b"\0\0\0\0" + head[26:] + body
    crc = 0
    for b in raw:
        crc = ((crc << 8) & 0xFFFFFFFF) ^ _CRC[(crc >> 24) ^ b]
    return raw[:22] + struct.pack("<I", crc) + raw[26:]


def split_voice(data: bytes, piece_s: int = PIECE_S) -> tuple:
    """(seconds, [pieces]) of an Opus voice note. (0, [data]) for any other sound: its length isn't known."""
    pages, at = [], 0
    while data[at:at + 4] == b"OggS" and len(data) >= at + 27:
        n = 27 + data[at + 26]
        size = sum(data[at + 27:at + n])
        pages.append((data[at:at + n], data[at + n:at + n + size], struct.unpack("<q", data[at + 6:at + 14])[0]))
        at += n + size
    if not pages or not pages[0][1].startswith(b"OpusHead"):
        return 0, [data]
    first = next((i for i, p in enumerate(pages) if p[2] > 0), len(pages))
    heads, sound = pages[:first], pages[first:]
    seconds = max((p[2] for p in sound), default=0) / 48000
    if seconds <= piece_s:
        return seconds, [data]
    pieces, now, base, end = [], [], 0, 0
    for i, p in enumerate(sound):
        now.append(p)
        end = max(end, p[2])
        ahead = sound[i + 1] if i + 1 < len(sound) else None
        # Cut before the piece would run over, but never in the middle of a packet (flag 1: "continued").
        if ahead is None or (ahead[2] - base > piece_s * 48000 and not ahead[0][5] & 1):
            rows = [(h, b, 0) for h, b, _ in heads] + [(h, b, max(0, g - base) if g >= 0 else g) for h, b, g in now]
            pieces.append(b"".join(_page(h, b, g, k, k == len(rows) - 1) for k, (h, b, g) in enumerate(rows)))
            now, base = [], end
    return seconds, pieces


def listen(data: bytes, ext: str) -> tuple:
    """(words, why not). why: "" heard, "off" can't listen here or too long, "unheard" nothing could be made out."""
    if not speech.listens():
        return "", "off"
    seconds, pieces = split_voice(data)
    if seconds > MAX_LISTEN_S:
        return "", "off"
    said = [(speech.transcribe(p, f"voice.{ext}") or {}).get("text", "").strip() for p in pieces]
    text = " ".join(x for x in said if x)[:4000]
    return text, "" if text else "unheard"


# ---- the job -----------------------------------------------------------------------------------------------------------
def _fetch(token: str, media_id: str) -> Optional[bytes]:
    """The file from WhatsApp, or None when it can't be had. A network problem raises, so the job tries again."""
    auth = {"Authorization": f"Bearer {token}"}
    r = httpx.get(f"{settings.meta_graph}/{media_id}", headers=auth, timeout=30)
    if r.status_code >= 500:
        r.raise_for_status()
    info = r.json() if r.status_code < 400 else {}
    url = urlparse(str(info.get("url") or ""))
    # The access token goes with this request, so only ever to Meta.
    if url.scheme != "https" or not (url.hostname or "").endswith((".fbsbx.com", ".facebook.com", ".whatsapp.net")):
        return None
    if int(info.get("file_size") or 0) > MAX_BYTES:
        return None
    data = b""
    with httpx.stream("GET", url.geturl(), headers=auth, timeout=60) as r:
        if r.status_code >= 500:
            r.raise_for_status()
        if r.status_code >= 400:
            return None
        for chunk in r.iter_bytes():
            data += chunk
            if len(data) > MAX_BYTES:
                return None
    return data


def run(user_id: int, message_id: int, lead_id: int, media_id: str, kind: str, filename: str = "", caption: str = "") -> None:
    from . import auto_reply
    db = SessionLocal()
    try:
        m = db.get(WaMessage, message_id)
        if not m or m.user_id != user_id:
            return
        if kept_file(m.body):  # a second try of this job: the file is here already
            why = "" if words(m.body) else "unheard" if kind == "audio" else "got"
        else:
            why = _keep(db, m, lead_id, media_id, kind, filename, caption)
        if why != "lost":  # nothing honest to tell the customer: the chat stays on the owner's waiting list
            auto_reply.reply(db, user_id, message_id, lead_id, attached=why)
    finally:
        db.close()


def _keep(db: Session, m: WaMessage, lead_id: int, media_id: str, kind: str, filename: str, caption: str) -> str:
    """Save the file on the message, and the words of a voice note. Returns why there are no words to answer ("" = there are)."""
    from .routers import share
    from .routers.leads import add_event
    lead = db.get(Lead, lead_id)
    integ = get_integration(db, m.user_id, "whatsapp")
    today = db.scalar(select(func.count(WaMessage.id)).where(
        WaMessage.user_id == m.user_id, WaMessage.contact == m.contact, WaMessage.direction == "in", WaMessage.body.contains("/received/"),
        WaMessage.created_at > utcnow() - timedelta(days=1))) or 0
    if not integ or today >= MAX_A_DAY:
        return "" if caption else "lost"
    data = _fetch(decrypt_json(integ.secret).get("access_token"), media_id)
    name = re.sub(r"[\x00-\x1f\x7f/\\\u202a-\u202e\u2066-\u2069]", "", filename).strip()[:120] or NAMES[kind]
    try:
        if not data:
            raise HTTPException(400, "missing")
        malware.scan(data, m.user_id)
        _, ext = share.kind_of(filename or f"x{EXT.get(kind, '')}", data)
    except HTTPException:
        m.body = f"{caption}\n[{name}: this file couldn't be opened safely]".strip()
        db.commit()
        return "" if caption else "unheard" if kind == "audio" else "lost"
    rel = Path(str(m.user_id)) / "received" / f"{uuid.uuid4().hex}.{ext}"
    (UPLOADS / rel).parent.mkdir(parents=True, exist_ok=True)
    (UPLOADS / rel).write_bytes(data)
    text, why = listen(data, ext) if kind == "audio" else (caption, "" if caption else "got")
    said = f"🎤 {text}" if kind == "audio" and text else text
    m.body = f"{said}\n📎 {name}\n/api/files/{rel}".strip()
    if kind == "audio" and text:
        opt_out.on_inbound(db, m.user_id, m.contact, text)
        if lead:
            lead.message = f"{lead.message}\n{text}".strip()
            lead_reply.remember_language(lead, text)
            lead.score = score_lead(lead)
    elif lead and kind != "audio":
        add_event(db, lead, "note", f"Sent a {NAMES[kind].lower()}", caption or name, agent="concierge")
    db.commit()
    if lead and (why or kind != "audio"):
        from .alerts import on_attachment
        try:
            on_attachment(db, lead, NAMES[kind].lower())
        except Exception:
            log.exception("Attachment alert failed for lead %s", lead.id)
    return why
