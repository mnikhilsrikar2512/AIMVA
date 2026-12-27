"""Posts to the owner's Facebook page and Instagram (app/social.py does the posting)."""
import re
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
IG_MAX_TAGS = 30
IG_SHAPES = (4 / 5, 1.91)  # the tallest and widest feed pictures Instagram accepts (width / height)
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


def _checked(body: PostIn, user: User, now: datetime) -> SocialPost:
    """The post, not saved yet, or 400 with what to change."""
    _own_file(user, body.media_url)
    if "instagram" in body.targets and body.media_url.lower().endswith(".webm"):
        raise HTTPException(400, "Instagram only takes MP4 or MOV videos. Post this one to Facebook, or make the video again.")
    if "instagram" in body.targets and len(re.findall(r"#\w", body.caption)) > IG_MAX_TAGS:
        raise HTTPException(400, f"Instagram takes at most {IG_MAX_TAGS} hashtags. Remove a few and post again.")
    post_at = _to_utc(body.post_at) if body.post_at else now
    if post_at < now - timedelta(minutes=1):
        raise HTTPException(400, "Pick a time from now on.")
    if post_at > now + MAX_AHEAD:
        raise HTTPException(400, "You can plan a post up to 60 days ahead.")
    return SocialPost(user_id=user.id, media_url=body.media_url, caption=body.caption.strip(),
                      kind="video" if body.media_url.lower().endswith(VIDEO) else "image",
                      targets=list(dict.fromkeys(body.targets)), post_at=post_at, results={})


@router.post("/api/social/posts")
def create_post(body: PostIn, bg: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)):
    now = utcnow()
    p = _checked(body, user, now)
    rate_limit(f"social:{user.id}", 30, 86400)
    db.add(p)
    db.commit()
    social.schedule(db, bg, p, now)
    return post_out(p)


def _taken(db: Session, user: User) -> set:
    """Files already planned or posted. A cancelled or failed one can be planned again."""
    return set(db.scalars(select(SocialPost.media_url).where(
        SocialPost.user_id == user.id, SocialPost.status.in_(("scheduled", "posting", "posted", "partly")))))


@router.get("/api/social/drafts")
def drafts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The first posts AIMVA made at sign-up that wait for the owner's yes."""
    from .. import page_kit
    from ..services import get_integration
    taken, meta = _taken(db, user), get_integration(db, user.id, "meta")
    return {"connected": bool(meta and meta.secret),
            "posts": [{"id": a.id, "url": a.url, "caption": a.params.get("caption", "")} for a in page_kit.made(db, user)
                      if a.params.get("size") == "1:1" and a.url not in taken]}


class PlanIn(BaseModel):
    posts: List[PostIn] = Field(min_length=1, max_length=10)


@router.post("/api/social/plan")
def plan_posts(body: PlanIn, bg: BackgroundTasks, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The owner approves several posts at once: all are planned, or none."""
    now = utcnow()
    rows = [_checked(x, user, now) for x in body.posts]
    rate_limit(f"social-plan:{user.id}", 20, 86400)
    try:
        social.check_ready(db, user.id, {t for p in rows for t in p.targets})
    except social.PostError as e:
        raise HTTPException(400, str(e))
    db.execute(select(User.id).where(User.id == user.id).with_for_update())  # a double press waits here
    urls = [p.media_url for p in rows]
    if len(set(urls)) < len(urls) or _taken(db, user) & set(urls):
        raise HTTPException(409, "One of these posts is already planned. Reload to see your plan.")
    db.add_all(rows)
    db.commit()
    for p in rows:
        social.schedule(db, bg, p, now)
    return [post_out(p) for p in rows]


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
    done = [t for t in p.targets if ((p.results or {}).get(t) or {}).get("id")]
    if done:  # stopped between retries: part of it is already out, so "cancelled" would be wrong
        p.status, p.error = "partly", f"You stopped it after it went to {' and '.join(done)}."
        p.posted_at = p.posted_at or utcnow()
        db.commit()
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
    claims = social.media_claims(token) or {}
    rel = claims.get("f")
    f = (UPLOADS / rel).resolve() if rel else None
    if not f or UPLOADS.resolve() not in f.parents or not f.is_file():
        raise HTTPException(404)
    headers = {"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"}
    fit = bool(claims.get("fit")) and f.suffix.lower() in (".png", ".webp", ".gif", ".jpg", ".jpeg")
    if fit or f.suffix.lower() in (".png", ".webp", ".gif"):  # Instagram only takes JPEG pictures
        try:
            return Response(_as_jpeg(f, fit), media_type="image/jpeg", headers=headers)
        except OSError:  # a picture Pillow can't read: send it as it is and let Meta say what it thinks
            pass
    return FileResponse(f, headers=headers)


def as_jpeg(f, longest: int = 0) -> bytes:
    """A JPEG of any picture, no longer than `longest` pixels a side."""
    return _as_jpeg(f, longest=longest)


def _as_jpeg(f, fit: bool = False, longest: int = 0) -> bytes:
    import io
    from PIL import Image
    img = Image.open(f)
    img.load()
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        flat = Image.new("RGB", img.size, (255, 255, 255))
        flat.paste(img, mask=img.getchannel("A"))
        img = flat
    if fit:
        img = _ig_shape(img.convert("RGB"))
    if longest:
        img.thumbnail((longest, longest))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=92)
    return buf.getvalue()


def _ig_shape(img):
    """A picture taller than 4:5 or wider than 1.91:1 padded to that shape (Instagram refuses others), in the
    picture's own edge colour so the bars read as part of it. Nothing is cut off."""
    from PIL import Image, ImageStat
    w, h = img.size
    tall, wide = IG_SHAPES
    if w / h < tall:
        size = (round(h * tall), h)
    elif w / h > wide:
        size = (w, round(w / wide))
    else:
        return img
    edge = img.crop((0, 0, w, max(1, h // 40))) if size[1] > h else img.crop((0, 0, max(1, w // 40), h))
    out = Image.new("RGB", size, tuple(int(v) for v in ImageStat.Stat(edge).mean[:3]))
    out.paste(img, ((size[0] - w) // 2, (size[1] - h) // 2))
    return out
