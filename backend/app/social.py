"""Post a picture or video AIMVA made to the owner's Facebook page and Instagram, now or at a chosen time.

Uses the Meta connection the owner already made for ads, plus posting permissions (pages_manage_posts,
instagram_basic, instagram_content_publish). Meta fetches the file itself from a short-lived signed link
(/api/public/media/{token}), because Instagram only accepts a public address. Instagram needs an Instagram business
or creator account linked to the Facebook page.

Each post is a SocialPost row and one "social_post" job that runs at post_at. Every target is done once: what Meta
already accepted is remembered in results, so a retry only finishes what's missing.
"""
import logging
import time
from datetime import datetime
from typing import Optional

import jwt
from sqlalchemy.orm import Session

from .config import settings
from .models import SocialPost, utcnow

log = logging.getLogger("aimva.social")

MEDIA_TTL_S = 6 * 3600
MEDIA_PURPOSE = "social-media"
IG_WAIT_S = 90  # Instagram processes a video before it can be published; the job retries after this
TARGETS = ("facebook", "instagram")

RECONNECT = ("Meta needs your permission to post for you. Open Settings → Accounts, press Reconnect on Meta and allow "
             "posting to your page and Instagram, then try again.")
NO_IG = ("Your Facebook page has no Instagram business account linked. In the Instagram app open Settings → Account "
         "type and tools → Switch to professional account, then link it to your Facebook page, and try again.")


class PostError(Exception):
    pass


def media_token(user_id: int, path: str, fit: bool = False) -> str:
    body = {"u": user_id, "f": path, "p": MEDIA_PURPOSE, "exp": int(time.time()) + MEDIA_TTL_S}
    if fit:
        body["fit"] = 1  # for Instagram: a picture outside its shapes is padded to the nearest one it takes
    return jwt.encode(body, settings.secret_key, "HS256")


def media_claims(token: str) -> Optional[dict]:
    try:
        d = jwt.decode(token, settings.secret_key, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None
    return d if d.get("p") == MEDIA_PURPOSE and d.get("f") else None


def media_path(token: str) -> Optional[str]:
    """The /api/files path a signed media link stands for, or None when it's wrong or expired."""
    d = media_claims(token)
    return d.get("f") if d else None


def public_link(user_id: int, media_url: str, fit: bool = False) -> str:
    rel = media_url[len('/api/files/'):]
    return f"{settings.public_url.rstrip('/')}/api/public/media/{media_token(user_id, rel, fit)}"


def _transient(e: Exception) -> bool:
    """Meta couldn't be reached (timeout, network): worth another try later, not a failed post."""
    return str(e).startswith("Couldn't reach Meta")


def _err(e: Exception) -> str:
    msg = str(e)
    low = msg.lower()
    if "permission" in low or "(#200)" in low or "(#10)" in low or "oauth" in low:
        return RECONNECT
    return msg[:400]


def _facebook(acct, post: SocialPost, link: str) -> str:
    from .meta_ads import _call
    token = acct.page_token or acct.token
    if post.kind == "video":
        out = _call("POST", f"{acct.page_id}/videos", token, "Facebook post",
                    data={"file_url": link, "description": post.caption})
    else:
        out = _call("POST", f"{acct.page_id}/photos", token, "Facebook post", data={"url": link, "message": post.caption})
    return str(out.get("post_id") or out.get("id") or "")


def _instagram_id(acct) -> str:
    from .meta_ads import _call
    ig = (_call("GET", acct.page_id, acct.page_token or acct.token, "Instagram account",
                params={"fields": "instagram_business_account"}).get("instagram_business_account") or {}).get("id")
    if not ig:
        raise PostError(NO_IG)
    return str(ig)


def _instagram(acct, post: SocialPost, link: str, state: dict) -> str:
    """Creates the Instagram container (once), waits for it to be ready, publishes it. Returns the media id."""
    from .meta_ads import _call
    token = acct.page_token or acct.token
    ig = _instagram_id(acct)
    if not state.get("container"):
        data = {"caption": post.caption}
        data.update({"media_type": "REELS", "video_url": link} if post.kind == "video" else {"image_url": link})
        state["container"] = str(_call("POST", f"{ig}/media", token, "Instagram post", data=data).get("id") or "")
    deadline = time.monotonic() + (IG_WAIT_S if post.kind == "video" else 20)
    while True:
        st = _call("GET", state["container"], token, "Instagram post", params={"fields": "status_code"}).get("status_code")
        if st in (None, "FINISHED"):
            break
        if st == "PUBLISHED":  # an earlier try went through but its answer got lost: never post it twice
            return state["container"]
        if st == "ERROR":
            state.pop("container", None)
            raise PostError("Instagram couldn't use this file. Videos must be 3 to 90 seconds, pictures JPG.")
        if time.monotonic() > deadline:
            raise RuntimeError("Instagram is still processing the video")  # the job retries and picks the container up
        time.sleep(3)
    return str(_call("POST", f"{ig}/media_publish", token, "Instagram post", data={"creation_id": state["container"]}).get("id") or "")


def account(db: Session, user_id: int):
    """The owner's Meta login and page, ready to post, or PostError."""
    from . import meta_ads
    from .routers.campaigns import _meta_page
    from .routers.integrations import oauth_access_token
    from .services import get_integration
    from fastapi import HTTPException
    token = oauth_access_token(db, user_id, "meta")
    integ = get_integration(db, user_id, "meta")
    if not token or not integ:
        raise PostError("Connect Meta first: Settings → Accounts → Meta.")
    try:
        page_id = _meta_page(db, integ, token)
    except HTTPException as e:
        raise PostError(str(e.detail))
    db.commit()  # _meta_page may remember the only page
    acct = meta_ads.Account(token=token, ad_account="", page_id=page_id)
    try:
        acct.page_token = meta_ads._call("GET", page_id, token, "Facebook page", params={"fields": "access_token"}).get("access_token") or ""
    except meta_ads.MetaError as e:
        raise PostError(_err(e))
    return acct


def check_ready(db: Session, user_id: int, targets) -> None:
    """PostError when a planned post couldn't go out: said while the owner is approving, not days later."""
    from .meta_ads import MetaError
    acct = account(db, user_id)
    if "instagram" in targets:
        try:
            _instagram_id(acct)
        except MetaError as e:
            raise PostError(_err(e))


def publish(db: Session, post: SocialPost) -> None:
    """Post to each target not done yet. Sets status posted / partly / failed. Raises RuntimeError to be retried."""
    from .meta_ads import MetaError
    results = dict(post.results or {})
    try:
        acct = account(db, post.user_id)
    except PostError as e:
        if _transient(e):
            raise RuntimeError(str(e))
        post.status, post.error = "failed", str(e)[:500]
        db.commit()
        return
    retry = False
    for t in post.targets or []:
        state = dict(results.get(t) or {})
        if state.get("id"):
            continue
        link = public_link(post.user_id, post.media_url, fit=t == "instagram")
        try:
            state["id"] = _facebook(acct, post, link) if t == "facebook" else _instagram(acct, post, link, state)
            if not state["id"]:
                raise PostError("Meta didn't confirm the post. Check your page before trying again.")
            state.pop("error", None)
        except RuntimeError as e:
            state["error"], retry = str(e), True
        except (MetaError, PostError) as e:
            state["error"] = _err(e)
            retry = retry or _transient(e)
        results[t] = state
        post.results = dict(results)
        db.commit()
    done = [t for t in post.targets if (results.get(t) or {}).get("id")]
    if retry:
        raise RuntimeError(next((results[t]["error"] for t in post.targets if (results.get(t) or {}).get("error")),
                                "Meta is still working on it"))
    post.status = "posted" if len(done) == len(post.targets) else "partly" if done else "failed"
    post.error = "" if post.status == "posted" else next((results[t]["error"] for t in post.targets
                                                          if (results.get(t) or {}).get("error")), "")[:500]
    post.posted_at = utcnow() if done else None
    db.commit()
    tell_owner(db, post)


def tell_owner(db: Session, post: SocialPost) -> None:
    """A post that didn't fully go out: the owner hears it, since a planned post fails while nobody is looking."""
    if post.status not in ("failed", "partly"):
        return
    from .mailer import send_email
    from .models import User
    owner = db.get(User, post.user_id)
    if not owner:
        return
    names = {"facebook": "Facebook", "instagram": "Instagram"}
    done = [names[t] for t in post.targets if ((post.results or {}).get(t) or {}).get("id")]
    head = f"Your post went to {' and '.join(done)}, but not everywhere." if done else "Your post didn't go out."
    try:
        send_email(owner.email, "Your post needs a look", f"{head}\n\n{post.error}\n\nOpen AIMVA: {settings.frontend_url}/app")
    except Exception as e:  # noqa: BLE001  a failed email mustn't undo the post's state
        log.warning("couldn't email owner about post %s: %s", post.id, e)


def run(post_id: int) -> None:
    """Job: publish one post when it's due (skipped if the owner cancelled it meanwhile)."""
    from sqlalchemy import update
    from .db import SessionLocal
    db = SessionLocal()
    try:
        claimed = db.execute(update(SocialPost).where(SocialPost.id == post_id, SocialPost.status.in_(("scheduled", "posting")))
                             .values(status="posting")).rowcount
        db.commit()
        if not claimed:
            return
        post = db.get(SocialPost, post_id)
        try:
            publish(db, post)
        except Exception as e:
            db.rollback()
            post = db.get(SocialPost, post_id)
            if _last_attempt(db, post_id):  # no more tries: say so, instead of a post that looks planned forever
                done = [t for t in post.targets if ((post.results or {}).get(t) or {}).get("id")]
                post.status = "partly" if done else "failed"
                post.error = (str(e) if isinstance(e, RuntimeError) else "Posting didn't finish. Try again.")[:500]
                post.posted_at = utcnow() if done else None
                db.commit()
                tell_owner(db, post)
                return
            post.status = "scheduled"  # the job retries; the next run picks up where this one stopped
            db.commit()
            raise
    finally:
        db.close()


def _last_attempt(db: Session, post_id: int) -> bool:
    from sqlalchemy import select
    from .models import Job
    j = db.scalar(select(Job).where(Job.key == f"social_post:{post_id}"))
    return j is None or j.attempts >= j.max_attempts


def schedule(db: Session, bg, post: SocialPost, now: Optional[datetime] = None) -> None:
    from . import jobs
    delay = max(0.0, (post.post_at - (now or utcnow())).total_seconds())
    jobs.start(bg if delay < 30 else None, db, "social_post", {"post_id": post.id}, user_id=post.user_id,
               key=f"social_post:{post.id}", delay_s=delay, max_attempts=4)
