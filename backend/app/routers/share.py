"""What an owner sends to customers: brochures, vouchers, price lists, photos, videos, and links to their own pages.

Every file has a short public link (/api/public/f/<id>-<signature>). A connected WhatsApp number sends the file itself
when WhatsApp takes that kind; otherwise the link goes in the message, so a file can also go in an offer or from the
owner's own WhatsApp. Deleting the file ends its link. The owner can allow AIMVA to send a file by itself when a
customer asks for it (`auto`); nothing is allowed until they say so.
"""
import hashlib
import hmac
import io
import re
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .. import malware
from ..brand import UPLOADS
from ..config import settings
from ..db import get_db
from ..models import Asset, BookingSettings, ReferenceFile, Site, User
from ..pictures import OPENABLE
from ..security import client_ip, current_user, rate_limit
from .references import _save

router = APIRouter(tags=["share"])
KINDS = {"send": False, "send_auto": True}  # ReferenceFile.kind -> may AIMVA send it when a customer asks
MAX_BYTES = 30 * 1024 * 1024
MAX_FILES = 100
CAPTION = 1024  # WhatsApp's limit for the words under a file
OFFICE = {".docx": "vnd.openxmlformats-officedocument.wordprocessingml.document", ".xlsx": "vnd.openxmlformats-officedocument.spreadsheetml.sheet",
          ".pptx": "vnd.openxmlformats-officedocument.presentationml.presentation"}
OLD_OFFICE = {".doc": "msword", ".xls": "vnd.ms-excel", ".ppt": "vnd.ms-powerpoint"}
# What WhatsApp takes as a real attachment, and up to what size. Anything else goes as a link.
NATIVE = {"image/jpeg": ("image", 5), "image/png": ("image", 5), "video/mp4": ("video", 16), "video/3gpp": ("video", 16),
          "audio/mpeg": ("audio", 16), "audio/ogg": ("audio", 16), "audio/mp4": ("audio", 16), "audio/amr": ("audio", 16)}
WRONG = ("AIMVA can send pictures, PDF, Word, Excel, PowerPoint, text, video (MP4) and sound files. "
         "Programs, zip files and web pages are blocked to keep your customers safe.")


def kind_of(filename: str, data: bytes) -> tuple:
    """(content type, extension), judged by what is inside, not only by the name."""
    ext = Path(filename).suffix.lower()
    try:
        with Image.open(io.BytesIO(data), formats=OPENABLE) as im:
            fmt = im.format
            im.verify()
        if fmt in OPENABLE:
            return f"image/{fmt.lower()}", {"JPEG": "jpg"}.get(fmt, fmt.lower())
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        pass
    if ext in (".heic", ".heif"):
        raise HTTPException(400, "HEIC photos aren't supported yet. Export as JPG from Photos and upload again.")
    if data[:5] == b"%PDF-":
        return "application/pdf", "pdf"
    if ext in OFFICE and data[:2] == b"PK":
        return f"application/{OFFICE[ext]}", ext[1:]
    if ext in OLD_OFFICE and data[:4] == b"\xd0\xcf\x11\xe0":
        return f"application/{OLD_OFFICE[ext]}", ext[1:]
    if ext in (".txt", ".csv") and b"\x00" not in data[:4096]:
        return "text/plain", ext[1:]
    if data[4:8] == b"ftyp":
        brand = data[8:12]
        if brand in (b"heic", b"heix", b"mif1", b"avif"):
            raise HTTPException(400, "This kind of photo isn't supported yet. Save it as JPG and upload again.")
        return (("video/quicktime", "mov") if brand == b"qt  " else ("audio/mp4", "m4a") if brand == b"M4A "
                else ("video/3gpp", "3gp") if brand[:3] == b"3gp" else ("video/mp4", "mp4"))
    if ext == ".mp3" and (data[:3] == b"ID3" or (data[0] == 0xFF and data[1:2] and data[1] & 0xE0 == 0xE0)):
        return "audio/mpeg", "mp3"
    if data[:4] == b"OggS":
        return "audio/ogg", "ogg"
    if data[:5] == b"#!AMR":
        return "audio/amr", "amr"
    raise HTTPException(400, WRONG)


def _sig(rid: int) -> str:
    return hmac.new(settings.secret_key.encode(), f"share:{rid}".encode(), hashlib.sha256).hexdigest()[:20]


def link(r: ReferenceFile) -> str:
    return f"{settings.public_url.rstrip('/')}/api/public/f/{r.id}-{_sig(r.id)}"


def native(r: ReferenceFile) -> str:
    """image | video | audio | document when WhatsApp can carry the file itself, "" when only the link can go."""
    if r.content_type.startswith(("application/", "text/")):
        return "document"
    kind, mb = NATIVE.get(r.content_type, ("", 0))
    return kind if r.size <= mb * 1024 * 1024 else ""


def note(r: ReferenceFile) -> str:
    """How a sent file reads in a chat, and the words that carry it when only text can go."""
    return f"📎 {r.filename}\n{link(r)}"


def file_out(r: ReferenceFile) -> dict:
    return {"id": r.id, "filename": r.filename, "size": r.size, "type": r.content_type, "auto": KINDS[r.kind],
            "url": link(r), "text": note(r), "as_link": not native(r)}


def own_file(db: Session, user_id: int, rid: int) -> ReferenceFile:
    r = db.get(ReferenceFile, rid)
    if not r or r.user_id != user_id or r.kind not in KINDS or not (UPLOADS / r.path).is_file():
        raise HTTPException(404, "That file isn't here any more. Add it again.")
    return r


def website(db: Session, user_id: int) -> str:
    s = db.scalar(select(Site).where(Site.user_id == user_id, Site.published.is_(True)).order_by(Site.id.desc()))
    return (s.deploy_url or f"{settings.public_url}/s/{s.slug}") if s else ""


def _files(db: Session, user_id: int) -> list:
    return list(db.scalars(select(ReferenceFile).where(ReferenceFile.user_id == user_id, ReferenceFile.kind.in_(KINDS))
                           .order_by(ReferenceFile.id.desc())))


def _add(db: Session, user: User, filename: str, data: bytes) -> dict:
    if not data:
        raise HTTPException(400, "That file is empty.")
    if len(data) > MAX_BYTES:
        raise HTTPException(400, f"That file is over {MAX_BYTES // 1024 // 1024} MB. Send a smaller one.")
    if db.scalar(select(func.count(ReferenceFile.id)).where(ReferenceFile.user_id == user.id, ReferenceFile.kind.in_(KINDS))) >= MAX_FILES:
        raise HTTPException(400, f"You can keep up to {MAX_FILES} files here. Delete some first.")
    malware.scan(data, user.id)
    ctype, ext = kind_of(filename, data)
    if ctype.startswith("image/") and (ctype not in NATIVE or len(data) > 5 * 1024 * 1024):  # WhatsApp: JPG or PNG up to 5 MB
        from .social import as_jpeg
        data, ctype, ext = as_jpeg(io.BytesIO(data), 2400), "image/jpeg", "jpg"
    stem = re.sub(r"[\x00-\x1f\x7f/\\\u202a-\u202e\u2066-\u2069]", "", Path(filename).stem).strip()[:120] or "File"
    r = _save(db, user, "send", f"{stem}.{ext}", ctype, ext, data, "", 0, 0)
    db.commit()
    return file_out(r)


@router.get("/api/share")
def list_share(user: User = Depends(current_user), db: Session = Depends(get_db)):
    from .. import booking
    s = db.scalar(select(BookingSettings).where(BookingSettings.user_id == user.id))
    links = [("Your website", website(db, user.id)), ("Your booking page", booking.page_url(s) if s and s.confirmed else "")]
    made = db.scalars(select(Asset).where(Asset.user_id == user.id, Asset.status == "done", Asset.url.like("/api/files/%"))
                      .order_by(Asset.id.desc()).limit(8))
    return {"files": [file_out(r) for r in _files(db, user.id)], "links": [{"label": n, "url": u} for n, u in links if u],
            "made": [{"id": a.id, "kind": a.kind, "url": a.url} for a in made]}


@router.post("/api/share")
async def upload(file: UploadFile = File(...), user: User = Depends(current_user), db: Session = Depends(get_db)):
    rate_limit(f"share:{user.id}", 60, 600)
    return _add(db, user, file.filename or "File", await file.read(MAX_BYTES + 1))


@router.post("/api/share/made/{asset_id}")
def add_made(asset_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """A picture or video made in AIMVA, ready to send. Copied, so the link shows this file and nothing else."""
    rate_limit(f"share:{user.id}", 60, 600)
    a = db.get(Asset, asset_id)
    f = (UPLOADS / a.url[len("/api/files/"):]).resolve() if a and a.user_id == user.id and a.url.startswith("/api/files/") else None
    if not f or (UPLOADS / str(user.id)).resolve() not in f.parents or not f.is_file():
        raise HTTPException(404, "That picture isn't in this project.")
    return _add(db, user, f"{'Video' if a.kind == 'video' else 'Picture'} {a.id}{f.suffix}", f.read_bytes())


class FileIn(BaseModel):
    auto: bool


@router.patch("/api/share/{rid}")
def allow(rid: int, body: FileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = own_file(db, user.id, rid)
    r.kind = "send_auto" if body.auto else "send"
    db.commit()
    return file_out(r)


@router.delete("/api/share/{rid}")
def remove(rid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = db.get(ReferenceFile, rid)
    if not r or r.user_id != user.id or r.kind not in KINDS:
        raise HTTPException(404, "File not found.")
    (UPLOADS / r.path).unlink(missing_ok=True)
    db.delete(r)
    db.commit()
    return {"ok": True}


@router.get("/api/public/f/{key}")
def open_file(key: str, request: Request, db: Session = Depends(get_db)):
    rate_limit(f"share-open:{client_ip(request)}", 120, 60)
    m = re.fullmatch(r"(\d{1,12})-([0-9a-f]{20})", key)
    r = db.get(ReferenceFile, int(m[1])) if m and hmac.compare_digest(m[2], _sig(int(m[1]))) else None
    f = (UPLOADS / r.path).resolve() if r and r.kind in KINDS else None
    if not f or UPLOADS.resolve() not in f.parents or not f.is_file():
        raise HTTPException(404, "This file is no longer shared. Ask the business to send it again.")
    shown = r.content_type.startswith(("image/", "video/", "audio/")) or r.content_type == "application/pdf"
    return FileResponse(f, media_type=r.content_type, filename=r.filename, content_disposition_type="inline" if shown else "attachment",
                        headers={"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=3600", "X-Robots-Tag": "noindex",
                                 "Referrer-Policy": "no-referrer"})


# ---- AIMVA sends it when a customer asks ----------------------------------------------------------------------------
_THING = re.compile(r"\b(?:brochures?|broucher|catalog(?:ue)?s?|menu|price ?list|rate ?(?:card|list)|pdf|voucher|coupon|leaflet|flyer|floor ?plans?)\b"
                    r"|ब्रोशर|कैटलॉग|मेन्यू|रेट लिस्ट|బ్రోచర్|மெனு", re.I)
_SEND = re.compile(r"\b(?:send|share|forward|bhej\w*|pamp\w*|anupp\w*|kalis\w*)\b|भेज|పంప|அனுப்ப", re.I)
_SITE = re.compile(r"\b(?:web ?site|web ?page|web ?link)\b|वेबसाइट|వెబ్‌?సైట్", re.I)
_NO = re.compile(r"\b(?:don'?t|do not|no need|already (?:got|have)|not received)\b", re.I)


def _names(text: str) -> set:
    return {w for w in re.findall(r"[^\W\d_]{4,}", text.lower())} - {"send", "share", "please", "your", "with", "file", "have"}


def asked_for(db: Session, user_id: int, text: str) -> Optional[object]:
    """The file (ReferenceFile) or website address (str) this message asks for, only among what may go by itself."""
    if _NO.search(text):
        return None
    if _THING.search(text) or _SEND.search(text):
        files = [r for r in _files(db, user_id) if KINDS[r.kind]]
        said = _names(text)
        best = sorted(files, key=lambda r: -len(_names(Path(r.filename).stem) & said))[:1]
        if best and _names(Path(best[0].filename).stem) & said:
            return best[0]
        if len(files) == 1 and _THING.search(text):
            return files[0]
    return website(db, user_id) or None if _SITE.search(text) else None
