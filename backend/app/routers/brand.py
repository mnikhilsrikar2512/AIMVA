"""Brand kit: the user's brand memory (logos, colours, voice, style) used across all generators."""
import io
import re
from functools import lru_cache
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse, Response
from PIL import Image, ImageOps
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .. import malware
from ..brand import UPLOADS, BadImage, get_kit, save_upload, suggest_palette
from ..db import get_db
from ..models import BrandAsset, BrandKit, User
from ..security import current_person, current_user, rate_limit
from ..workspaces import role_in

router = APIRouter(tags=["brand"])
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
MAX_ASSETS = 24


def asset_out(a: BrandAsset) -> dict:
    return {"id": a.id, "kind": a.kind, "filename": a.filename, "url": f"/api/files/{a.path}",
            "width": a.width, "height": a.height, "is_primary": a.is_primary, "created_at": a.created_at.isoformat()}


def kit_out(kit: Optional[BrandKit], assets: list) -> dict:
    base = {"name": "", "tagline": "", "colors": [], "voice": "friendly", "voice_notes": "", "style": [],
            "audience": "", "avoid": ""}
    if kit:
        base = {k: getattr(kit, k) for k in base}
    logos = [a for a in assets if a.kind == "logo"]
    return {**base, "logos": [asset_out(a) for a in logos], "images": [asset_out(a) for a in assets if a.kind == "image"],
            "is_set_up": bool(kit and (kit.colors or kit.style or kit.name)) or bool(logos)}


def _assets(db: Session, user_id: int) -> list:
    return list(db.scalars(select(BrandAsset).where(BrandAsset.user_id == user_id)
                           .order_by(BrandAsset.is_primary.desc(), BrandAsset.id.desc())))


@router.get("/api/brand")
def get_brand(user: User = Depends(current_user), db: Session = Depends(get_db)):
    out = kit_out(get_kit(db, user.id), _assets(db, user.id))
    if not out["name"] or not out["colors"]:
        # Start from what setup and the first page already know (layman walkthrough 2026-11-29: an empty kit with
        # "Skyline Homes" as the example). Shown as a start; saved only when the owner saves.
        from .. import brand_book as bb
        book = bb.build(db, user)
        out = {**out, "name": out["name"] or book.get("name", ""), "colors": out["colors"] or list(book.get("colors") or [])[:8]}
    from ..brand_source import found_logo
    found = None if out["logos"] else found_logo(user)
    return {**out, "found_logo": {"url": f"/api/files/{found['path']}", "from": found["from"]} if found else None}


class FoundLogoIn(BaseModel):
    use: bool


@router.post("/api/brand/found-logo")
def answer_found_logo(body: FoundLogoIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The owner's yes or no to the logo read from their website or brochure. Nothing wears it before the yes."""
    from ..brand import asset_bytes
    from ..brand_source import LOGO_KEY, found_logo, logo_colours
    found = found_logo(user)
    if not found:
        raise HTTPException(404, "That logo isn't there any more. Please add it again.")
    answers = dict(user.onboarding_answers or {})
    answers.pop(LOGO_KEY)
    user.onboarding_answers = answers
    if not body.use:
        db.commit()
        (UPLOADS / found["path"]).unlink(missing_ok=True)
        return {"asset": None, "suggested_colors": []}
    a = BrandAsset(user_id=user.id, kind="logo", filename=f"Logo from your {found['from']}", path=found["path"],
                   content_type=found["content_type"], width=found["width"], height=found["height"],
                   is_primary=not any(x.kind == "logo" for x in _assets(db, user.id)))
    db.add(a)
    db.commit()
    return {"asset": asset_out(a), "suggested_colors": logo_colours(asset_bytes(a))}


class BrandIn(BaseModel):
    name: str = Field("", max_length=160)
    tagline: str = Field("", max_length=200)
    colors: List[str] = Field(default_factory=list, max_length=8)
    voice: Literal["friendly", "professional", "bold", "playful", "luxury"] = "friendly"
    voice_notes: str = Field("", max_length=1000)
    style: List[str] = Field(default_factory=list, max_length=12)
    audience: str = Field("", max_length=300)
    avoid: str = Field("", max_length=1000)

    @field_validator("colors")
    @classmethod
    def _hex(cls, v):
        bad = [c for c in v if not HEX.match(c)]
        if bad:
            raise ValueError(f"Colours must be hex like #6d5dfc (got {bad[0]!r}).")
        return list(dict.fromkeys(c.lower() for c in v))

    @field_validator("style")
    @classmethod
    def _style(cls, v):
        return [s.strip()[:40] for s in dict.fromkeys(v) if s.strip()]


@router.put("/api/brand")
def save_brand(body: BrandIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    kit = get_kit(db, user.id) or BrandKit(user_id=user.id)
    for k, v in body.model_dump().items():
        setattr(kit, k, v.strip() if isinstance(v, str) else v)
    db.add(kit)
    db.commit()
    return kit_out(kit, _assets(db, user.id))


# ---- the brand book: one page every generator reads (see app/brand_book.py) -------------------------------
@router.get("/api/brand/book")
def brand_book(user: User = Depends(current_user), db: Session = Depends(get_db)):
    from .. import brand_book as bb
    book = bb.build(db, user)
    return {**book, "markdown": bb.markdown(book), "voices": list(bb.VOICES)}


@router.put("/api/brand/book")
def save_brand_book(body: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from .. import brand_book as bb
    if len(str(body)) > 8000:
        raise HTTPException(400, "That's too much for a brand book.")
    book = bb.save_edits(db, user, body)
    return {**book, "markdown": bb.markdown(book), "voices": list(bb.VOICES)}


@router.get("/api/brand/book.md", response_class=PlainTextResponse)
def brand_book_md(user: User = Depends(current_user), db: Session = Depends(get_db)):
    from .. import brand_book as bb
    return PlainTextResponse(bb.markdown(bb.build(db, user)), media_type="text/markdown; charset=utf-8",
                             headers={"Content-Disposition": 'attachment; filename="brand-book.md"'})


# ---- online presence: what their existing website shows (see app/presence.py) -----------------------------
class PresenceIn(BaseModel):
    url: str = Field(min_length=4, max_length=300)


@router.get("/api/presence")
def get_presence(user: User = Depends(current_user)):
    from .. import presence
    return presence.out(presence.get(user))


@router.post("/api/presence")
def learn_presence(body: PresenceIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from .. import presence
    from ..security import rate_limit
    rate_limit(f"presence:{user.id}", 6, 3600)
    return presence.out(presence.learn(db, user, body.url))


@router.delete("/api/presence")
def forget_presence(user: User = Depends(current_user), db: Session = Depends(get_db)):
    from .. import presence
    presence.forget(db, user)
    return {"known": False}


@router.post("/api/brand/assets")
async def upload_asset(file: UploadFile = File(...), kind: Literal["logo", "image"] = Form("logo"),
                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    rate_limit(f"brandup:{user.id}", 40, 600)
    if len(_assets(db, user.id)) >= MAX_ASSETS:
        raise HTTPException(400, f"You can keep up to {MAX_ASSETS} brand files. Delete some first.")
    data = await file.read(5 * 1024 * 1024 + 1)
    malware.scan(data, user.id)
    try:
        info = save_upload(user.id, data)
    except BadImage as e:
        raise HTTPException(400, str(e))
    first_logo = kind == "logo" and not db.scalar(select(BrandAsset.id).where(
        BrandAsset.user_id == user.id, BrandAsset.kind == "logo"))
    a = BrandAsset(user_id=user.id, kind=kind, filename=(file.filename or "upload")[:200], is_primary=first_logo, **info)
    db.add(a)
    db.commit()
    out = {"asset": asset_out(a)}
    if kind == "logo":
        from ..brand_source import logo_colours
        out["suggested_colors"] = logo_colours(data)
    return out


def _own_asset(db: Session, user: User, asset_id: int) -> BrandAsset:
    a = db.get(BrandAsset, asset_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "File not found.")
    return a


@router.post("/api/brand/assets/{asset_id}/primary")
def make_primary(asset_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _own_asset(db, user, asset_id)
    db.execute(update(BrandAsset).where(BrandAsset.user_id == user.id, BrandAsset.kind == a.kind).values(is_primary=False))
    a.is_primary = True
    db.commit()
    return kit_out(get_kit(db, user.id), _assets(db, user.id))


@router.delete("/api/brand/assets/{asset_id}")
def delete_asset(asset_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = _own_asset(db, user, asset_id)
    (UPLOADS / a.path).unlink(missing_ok=True)
    was_primary, kind = a.is_primary, a.kind
    db.delete(a)
    db.commit()
    if was_primary:  # promote the next logo so generators always have one to use
        nxt = db.scalar(select(BrandAsset).where(BrandAsset.user_id == user.id, BrandAsset.kind == kind)
                        .order_by(BrandAsset.id.desc()))
        if nxt:
            nxt.is_primary = True
            db.commit()
    return kit_out(get_kit(db, user.id), _assets(db, user.id))


@router.get("/api/brand/assets/{asset_id}/palette")
def palette(asset_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from ..brand import asset_bytes
    return {"colors": suggest_palette(asset_bytes(_own_asset(db, user, asset_id)))}


@lru_cache(maxsize=256)
def _small_picture(path: str, changed: int, width: int) -> Optional[bytes]:
    """The picture at most `width` wide, as WebP, kept in memory. None when it is already that small or can't be read."""
    try:
        with Image.open(path) as img:
            if img.width <= width or getattr(img, "is_animated", False):
                return None
            img = ImageOps.exif_transpose(img)
            img.thumbnail((width, width * 4))
            out = io.BytesIO()
            img.convert("RGBA" if "A" in img.getbands() or "transparency" in img.info else "RGB").save(out, "WEBP", quality=82)
            return out.getvalue()
    except Exception:  # noqa: BLE001  a picture we can't shrink is sent as it is
        return None


@router.get("/api/files/{path:path}")
def serve_file(path: str, w: Optional[Literal["480", "640", "960"]] = None, person: User = Depends(current_person), db: Session = Depends(get_db)):
    """Private files: only people in the project that owns a file can view it, whichever project is open
    (so the Projects grid can show every project's cover, not just the open one's).
    ?w= sends a picture at that width, for previews: the full file is many times larger than a phone can show."""
    # Resolve first, then require the real file to sit inside one project's folder that this person belongs to,
    # so "6/../99/x" can't step into another account's uploads.
    root = UPLOADS.resolve()
    f = (UPLOADS / path).resolve()
    rel = f.relative_to(root).parts if root in f.parents else ()
    if len(rel) < 2 or not rel[0].isdigit() or not role_in(db, person, int(rel[0])) or not f.is_file():
        raise HTTPException(404, "File not found.")
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "private, max-age=86400",
               # an uploaded file can never run as a page on the app's origin
               "Content-Security-Policy": "default-src 'none'; img-src 'self'; media-src 'self'; style-src 'unsafe-inline'; sandbox"}
    if w and f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
        small = _small_picture(str(f), f.stat().st_mtime_ns, int(w))
        if small:
            return Response(small, media_type="image/webp", headers=headers)
    return FileResponse(f, headers=headers)
