"""Posts to the owner's Facebook page and Instagram (app/social.py does the posting)."""
from datetime import datetime, timedelta
from typing import List, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .. import hashtags, social
from ..brand import UPLOADS
from ..db import get_db
from ..models import SocialPost, User, utcnow
from ..security import current_user, rate_limit
from .whatsapp import _to_utc

router = APIRouter(tags=["social"])

MAX_AHEAD = timedelta(days=60)
VIDEO = (".mp4", ".mov", ".webm")


def post_out(p: SocialPost) -> dict:
    return {"id": p.id, "media_url": p.media_url, "kind": p.kind, "caption": p.caption, "targets": p.targets,
            "post_at": p.post_at.isoformat() + "Z", "status": p.status, "error": p.error,
            "done": [t for t in p.targets if ((p.results or {}).get(t) or {}).get("id")],
            "posted_at": p.posted_at.isoformat() + "Z" if p.posted_at else None}


def _own_file(user: User, url: str) -> str:
    """The media's path under this project's uploads, or 400."""
    rel = url[len("/api/files/"):] if url.startswith("/api/files/") else ""
    f = (UPLOADS / rel).resolve()
    if not rel or UPLOADS.resolve() / str(user.id) not in f.parents or not f.is_file():
        raise HTTPException(400, "Pick a picture or video from this project.")
    return rel


class PostIn(BaseModel):
    media_url: str = Field(max_length=500)
    caption: str = Field("", max_length=2200)  # Instagram's limit
    targets: List[Literal["facebook", "instagram"]] = Field(min_length=1, max_length=2)
    post_at: Optional[datetime] = None  # empty = now


@router.post("/api/social/posts")
def create_post(body: PostIn, bg: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _own_file(user, body.media_url)
    if "instagram" in body.targets and body.media_url.lower().endswith(".webm"):
        raise HTTPException(400, "Instagram only takes MP4 or MOV videos. Post this one to Facebook, or make the video again.")
    now = utcnow()
    post_at = _to_utc(body.post_at) if body.post_at else now
    if post_at < now - timedelta(minutes=1):
        raise HTTPException(400, "Pick a time from now on.")
    if post_at > now + MAX_AHEAD:
        raise HTTPException(400, "You can plan a post up to 60 days ahead.")
    rate_limit(f"social:{user.id}", 30, 86400)
    p = SocialPost(user_id=user.id, media_url=body.media_url, caption=body.caption.strip(),
                   kind="video" if body.media_url.lower().endswith(VIDEO) else "image",
                   targets=list(dict.fromkeys(body.targets)), post_at=post_at, results={})
    db.add(p)
    db.commit()
    social.schedule(db, bg, p, now)
    return post_out(p)


@router.get("/api/social/posts")
def list_posts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [post_out(p) for p in db.scalars(select(SocialPost).where(SocialPost.user_id == user.id)
                                           .order_by(SocialPost.post_at.desc()).limit(50))]


@router.delete("/api/social/posts/{pid}")
def cancel_post(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    r = db.execute(update(SocialPost).where(SocialPost.id == pid, SocialPost.user_id == user.id,
                                            SocialPost.status == "scheduled").values(status="cancelled"))
    db.commit()
    p = db.get(SocialPost, pid)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Post not found.")
    if not r.rowcount:
        raise HTTPException(409, f"This post is already {p.status}.")
    return post_out(p)


@router.get("/api/social/caption")
def caption(user: User = Depends(current_user)):
    """A starting caption: the business's own hashtags (no AI cost). The owner writes the words above them."""
    from ..made import _business, _profile
    prof = _profile(user)
    tags = hashtags.build(_business(user), f"{user.industry or ''} {prof.get('industry', '')}".strip(),
                          prof.get("area") or prof.get("city") or "")
    return {"hashtags": tags}


@router.get("/api/public/media/{token}")
def public_media(token: str):
    """Signed, short-lived link Meta fetches a post's picture or video from. Nothing else is reachable here."""
    rel = social.media_path(token)
    f = (UPLOADS / rel).resolve() if rel else None
    if not f or UPLOADS.resolve() not in f.parents or not f.is_file():
        raise HTTPException(404)
    headers = {"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"}
    if f.suffix.lower() in (".png", ".webp", ".gif"):  # Instagram only takes JPEG pictures
        return Response(_as_jpeg(f), media_type="image/jpeg", headers=headers)
    return FileResponse(f, headers=headers)


def _as_jpeg(f) -> bytes:
    import io
    from PIL import Image
    img = Image.open(f)
    img.load()
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        flat = Image.new("RGB", img.size, (255, 255, 255))
        flat.paste(img, mask=img.getchannel("A"))
        img = flat
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=92)
    return buf.getvalue()
