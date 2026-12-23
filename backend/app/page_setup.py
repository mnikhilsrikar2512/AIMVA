"""Finish the owner's Facebook Page for them once it is connected: the About text, phone, website, profile picture
and cover, from what AIMVA already knows about the business.

Only empty things are filled. Anything the owner already wrote or uploaded on Facebook stays as it is, so this can
never overwrite their work. Each part is tried on its own: a part Meta refuses (an old Page type, a missing
permission) is skipped and the rest still go through. Runs once per Page as a background job after the Page is
chosen or picked automatically (jobs kind "page_setup"); the owner isn't asked anything.
"""
import logging
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import Asset, Site, User

log = logging.getLogger(__name__)
ABOUT_MAX = 255  # Facebook's limit for a Page's short "about" text


def queue(db: Session, user_id: int, page_id: str, bg=None) -> None:
    """Fill this Page once, shortly after it is chosen. Never raises: setup must not fail over it."""
    if not page_id:
        return
    from . import jobs
    try:
        jobs.start(bg, db, "page_setup", {"user_id": user_id, "page_id": str(page_id)}, user_id=user_id,
                   key=f"page_setup:{user_id}:{page_id}", max_attempts=2)
    except Exception:  # noqa: BLE001
        log.info("page_setup: couldn't queue for %s", user_id, exc_info=True)


def about_text(user: User) -> str:
    """One or two plain sentences about the business, in Facebook's short-about limit."""
    from .made import _business, _profile
    p = _profile(user)
    name, offer = _business(user), " ".join(str(p.get("offer") or "").split()).rstrip(".")
    where = " ".join(str(p.get("area") or p.get("city") or "").split())
    if not offer:
        return ""
    text = f"{name}: {offer}" if name.lower() not in offer.lower() else offer
    if where and where.split(",")[0].lower() not in text.lower():
        text += f", in {where}"
    text += "."
    if len(text) > ABOUT_MAX:
        text = text[:ABOUT_MAX - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return text


def _website(db: Session, user: User) -> str:
    s = db.scalar(select(Site).where(Site.user_id == user.id, Site.published.is_(True)).order_by(Site.id.desc()))
    return f"{settings.public_url.rstrip('/')}/s/{s.slug}" if s else ""


def _picture(db: Session, user: User, size: str) -> Optional[str]:
    """The newest picture the owner made for this slot ("fb-profile" / "fb-cover"), as an /api/files URL."""
    for a in db.scalars(select(Asset).where(Asset.user_id == user.id, Asset.kind == "image", Asset.status == "done")
                        .order_by(Asset.id.desc()).limit(200)):
        if (a.params or {}).get("size") == size and (a.url or "").startswith("/api/files/"):
            return a.url
    return None


def _logo(db: Session, user: User) -> Optional[str]:
    from .brand import primary_logo
    logo = primary_logo(db, user.id)
    return f"/api/files/{logo.path}" if logo and logo.path else None


def fill(db: Session, user: User, page_id: str) -> dict:
    """{"filled": [...], "skipped": [...]}. Raises social.PostError when there is no working Meta connection."""
    from . import meta_ads, social
    acct = social.account(db, user.id)  # picks the only Page when none was chosen yet
    if page_id == "auto":
        page_id = str(acct.page_id)
    if str(acct.page_id) != str(page_id):
        return {"filled": [], "skipped": ["page changed"]}
    token = acct.page_token or acct.token
    have = meta_ads._call("GET", page_id, token, "Facebook page",
                          params={"fields": "about,phone,website,cover,picture{is_silhouette}"})
    filled, skipped = [], []

    def put(what: str, **data):
        try:
            meta_ads._call("POST", page_id, token, f"Facebook page {what}", data=data)
            filled.append(what)
        except meta_ads.MetaError as e:
            skipped.append(f"{what}: {e}")

    from .made import _profile
    about, phone, site = about_text(user), str(_profile(user).get("phone") or "").strip(), _website(db, user)
    if about and not have.get("about"):
        put("about", about=about)
    if phone and not have.get("phone"):
        put("phone", phone=phone)
    if site and not have.get("website"):
        put("website", website=site)

    if ((have.get("picture") or {}).get("data") or {}).get("is_silhouette", False):
        url = _picture(db, user, "fb-profile") or _logo(db, user)
        if url:
            try:
                meta_ads._call("POST", f"{page_id}/picture", token, "Facebook profile picture",
                               data={"picture": social.public_link(user.id, url)})
                filled.append("profile picture")
            except meta_ads.MetaError as e:
                skipped.append(f"profile picture: {e}")
    if not have.get("cover"):
        url = _picture(db, user, "fb-cover")
        if url:
            try:
                photo = meta_ads._call("POST", f"{page_id}/photos", token, "Facebook cover upload",
                                       data={"url": social.public_link(user.id, url), "published": "false"})
                put("cover", cover=str(photo.get("id") or ""))
            except meta_ads.MetaError as e:
                skipped.append(f"cover: {e}")
    return {"filled": filled, "skipped": skipped}


def run(user_id: int, page_id: str) -> None:
    """The job. A refusal is logged, not retried: what can't be filled now the owner can still do on Facebook."""
    from .db import SessionLocal
    from .social import PostError
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        if not user:
            return
        try:
            out = fill(db, user, page_id)
        except PostError as e:
            log.info("page_setup: %s not filled (%s)", user_id, e)
            return
        except Exception as e:  # noqa: BLE001 - Meta refused the read itself (old page, missing permission)
            log.info("page_setup: %s not filled (%s)", user_id, type(e).__name__)
            return
        log.info("page_setup: user %s page %s filled %s skipped %s", user_id, page_id, out["filled"], len(out["skipped"]))
    finally:
        db.close()
