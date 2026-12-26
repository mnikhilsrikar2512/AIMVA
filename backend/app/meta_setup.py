"""One pop-up Meta setup, with Facebook Login for Business (design: hands-off Meta ads plan, item 1).

The owner presses Connect Meta and sees one Meta pop-up, where they pick (or create) their business portfolio,
Facebook Page and Instagram account. Meta gives AIMVA a business integration system-user token for that business:
it has no expiry date, so there is no 60-day reconnect. Right after, this job finishes the rest without asking:

1. reads which business the token belongs to (refuses blocked portfolios, see below);
2. picks the business's one usable rupee ad account, or makes one (INR, Indian time) when there is none;
3. finds the ad account's pixel (Meta "dataset"), or makes one, so lead-quality signals can be sent;
4. picks the Page when there is only one and finishes its empty About and pictures (page_setup).

Two things stay with the owner, because Meta only lets the account holder do them: adding a payment method and
accepting the lead ads terms for the Page. Launch shows each as one deep link (see ready()).

Blocked portfolios (settings.meta_blocked_businesses, always including "planorahub") are never changed: nothing is
made in them and nothing is remembered from them; the owner is asked to pick another business.

Switched on by META_LOGIN_CONFIG_ID. Without it the ordinary Facebook login stays exactly as before.
"""
import logging
from typing import Optional

from .config import settings
from .models import utcnow

log = logging.getLogger("aimva.meta_setup")

ADS_TASKS = ["MANAGE", "ADVERTISE", "ANALYZE"]
# Set by AIMVA from Meta's answers, never by the browser (integrations PATCH refuses them).
LOCKED = {"business_id", "business_name", "system_user_id", "token_kind", "ad_account_created", "pixel_created",
          "setup_done_at", "setup_problem", "blocked_business"}
BLOCKED_HELP = ("This Meta business can't be used with AIMVA. Press Connect Meta again and pick or create a "
                "different business in the Meta pop-up.")


def on() -> bool:
    """The one pop-up login is used only when the Meta app has its Login for Business configuration."""
    return bool(settings.meta_app_id and settings.meta_login_config_id)


def is_system_token(tokens: dict) -> bool:
    """A Login for Business code exchange with a system-user configuration answers a token without expires_in.
    A user token (the old login, or a config set to user tokens) always says when it expires."""
    return bool(tokens.get("access_token")) and not tokens.get("expires_in")


def blocked(business_id: str, name: str) -> bool:
    keys = {str(business_id or "").strip().lower(), " ".join(str(name or "").split()).lower()}
    return bool(keys & set(settings.meta_blocked_businesses)) or any(
        b and b in (name or "").lower() for b in settings.meta_blocked_businesses)


def business_of(token: str) -> dict:
    """{"system_user_id", "business_id", "business_name"} for this token. Raises MetaError if Meta won't say."""
    from .meta_ads import _call
    me = _call("GET", "me", token, "Meta business", params={"fields": "id,name,client_business_id"})
    bid = str(me.get("client_business_id") or "")
    name = ""
    if bid:
        try:
            name = str(_call("GET", bid, token, "Meta business", params={"fields": "id,name"}).get("name") or "")
        except Exception:  # noqa: BLE001  the name is only for display and the block check by name
            name = ""
    return {"system_user_id": str(me.get("id") or ""), "business_id": bid, "business_name": name}


def _usable(rows: list) -> list:
    return [a for a in rows if a.get("account_status") in (1, None) and str(a.get("currency") or "INR").upper() == "INR"]


def ensure_ad_account(token: str, biz: dict, label: str) -> Optional[dict]:
    """The ad account to run from: {"id", "currency", "created"}. One usable rupee account is picked; several
    leave the choice to the owner (None); none at all (or none in rupees) makes a new INR account in the business."""
    from .meta_ads import MetaError, _call, ad_accounts
    rows = _usable(ad_accounts(token))
    if len(rows) == 1:
        return {"id": str(rows[0]["id"]), "currency": "INR", "created": False}
    if rows or not biz.get("business_id"):
        return None
    made = _call("POST", f"{biz['business_id']}/adaccount", token, "new ad account", data={
        "name": (label or "AIMVA ads")[:90], "currency": "INR", "timezone_id": settings.meta_timezone_id,
        "end_advertiser": biz["business_id"], "media_agency": "NONE", "partner": "NONE"})
    act = str(made.get("id") or "")
    if not act and made.get("account_id"):
        act = f"act_{made['account_id']}"
    if not act:
        raise MetaError("Meta didn't make the ad account. Press Connect Meta again in a minute.")
    if biz.get("system_user_id"):  # the business key needs a role on the account it just made
        try:
            _call("POST", f"{act}/assigned_users", token, "ad account access",
                  data={"user": biz["system_user_id"], "tasks": ADS_TASKS})
        except MetaError:
            log.info("meta_setup: assigned_users refused for %s (may already have access)", act)
    try:
        tz = _call("GET", act, token, "ad account", params={"fields": "timezone_name,currency"})
        if tz.get("timezone_name") and tz["timezone_name"] not in ("Asia/Kolkata", "Asia/Calcutta"):
            log.warning("meta_setup: new ad account %s is in %s, check META_TIMEZONE_ID", act, tz["timezone_name"])
    except MetaError:
        pass
    return {"id": act, "currency": "INR", "created": True}


def ensure_pixel(token: str, act: str, label: str) -> tuple:
    """(pixel id, made now?). The ad account's first pixel, else a new one. ("", False) if Meta refuses."""
    from .meta_ads import MetaError, _act, _call
    try:
        found = _call("GET", f"{_act(act)}/adspixels", token, "pixel", params={"fields": "id,name", "limit": 5}).get("data", [])
        if found:
            return str(found[0]["id"]), False
        made = _call("POST", f"{_act(act)}/adspixels", token, "new pixel", data={"name": f"{label or 'AIMVA'} pixel"[:100]})
        return str(made.get("id") or ""), bool(made.get("id"))
    except MetaError:
        log.info("meta_setup: no pixel for %s", act, exc_info=True)
        return "", False


def leadgen_terms_url(page_id: str) -> str:
    """Meta's own page where the Page's admin accepts the lead ads terms (one tap)."""
    return f"https://www.facebook.com/ads/leadgen/tos?page_id={page_id}" if page_id else "https://www.facebook.com/ads/leadgen/tos"


def leadgen_terms(token: str, page_id: str) -> Optional[bool]:
    """Whether the Page has accepted the lead ads terms. None when Meta doesn't say (never blocks Launch)."""
    from .meta_ads import MetaError, _call
    if not page_id:
        return None
    try:
        page_token = _call("GET", page_id, token, "Facebook page", params={"fields": "access_token"}).get("access_token") or token
        v = _call("GET", page_id, page_token, "Facebook page", params={"fields": "leadgen_tos_accepted"}).get("leadgen_tos_accepted")
    except MetaError:
        return None
    return v if isinstance(v, bool) else None


def _forget_unreachable(token: str, meta: dict) -> None:
    """An ad account or Page remembered from an earlier login (or another business) that this business key can't
    reach is forgotten, so it is picked again from what the owner shared in the pop-up."""
    from .meta_ads import MetaError, _act, ad_accounts, pages
    try:
        if meta.get("ad_account_id") and _act(meta["ad_account_id"]) not in {_act(a.get("id")) for a in ad_accounts(token)}:
            if meta.pop("pixel_created", None):  # a pixel AIMVA made on that account goes with it
                meta.pop("dataset_id", None)
            for k in ("ad_account_id", "currency", "ad_account_created"):
                meta.pop(k, None)
        if meta.get("page_id") and str(meta["page_id"]) not in {p["id"] for p in pages(token)}:
            meta.pop("page_id", None)
            meta.pop("page_name", None)
    except MetaError:
        pass  # Meta didn't answer: keep what was there


def queue(db, user_id: int, bg=None) -> None:
    """Finish setup in the background right after the pop-up. Never raises."""
    from . import jobs
    try:
        jobs.start(bg, db, "meta_setup", {"user_id": user_id}, user_id=user_id,
                   key=f"meta_setup:{user_id}:{utcnow().isoformat()}", max_attempts=3)
    except Exception:  # noqa: BLE001
        log.info("meta_setup: couldn't queue for %s", user_id, exc_info=True)


def setup(db, user_id: int) -> dict:
    """The job's work. Returns what it did. Raises on a Meta outage, so the job retries."""
    from . import meta_ads, page_setup
    from .models import User
    from .routers.integrations import oauth_access_token
    from .services import get_integration
    integ = get_integration(db, user_id, "meta")
    token = oauth_access_token(db, user_id, "meta")
    if not integ or not token:
        return {"skipped": "not connected"}
    meta = dict(integ.meta or {})
    biz = business_of(token)
    if blocked(biz["business_id"], biz["business_name"]):
        # Nothing from that portfolio is kept: not its ids, not the token.
        log.warning("meta_setup: user %s picked a blocked business; connection dropped", user_id)
        integ.secret = ""
        integ.meta = {"blocked_business": True, "setup_problem": BLOCKED_HELP}
        db.commit()
        return {"blocked": True}
    meta.update({k: v for k, v in biz.items() if v})
    meta.pop("setup_problem", None)
    _forget_unreachable(token, meta)
    user = db.get(User, user_id)
    from .made import _business
    label = _business(user) if user else ""
    label = "" if label == "our business" else label
    if not meta.get("ad_account_id"):
        try:
            acct = ensure_ad_account(token, biz, label)
        except meta_ads.MetaError as e:
            if str(e).startswith("Couldn't reach Meta"):
                raise  # Meta is down for a moment: the job tries again
            acct, meta["setup_problem"] = None, str(e)[:300]
        if acct:
            meta.update({"ad_account_id": acct["id"], "currency": acct["currency"]})
            if acct["created"]:
                meta["ad_account_created"] = True
    if meta.get("ad_account_id") and not meta.get("dataset_id"):
        pixel, made = ensure_pixel(token, meta["ad_account_id"], label)
        if pixel:
            meta["dataset_id"] = pixel
            if made:
                meta["pixel_created"] = True
    meta["setup_done_at"] = utcnow().isoformat()
    integ.meta = meta
    db.commit()
    if not meta.get("page_id"):  # one Page: picked and finished quietly; several: the owner picks one in Launch
        page_setup.queue(db, user_id, "auto")
    return {"ad_account": meta.get("ad_account_id"), "dataset": meta.get("dataset_id")}


def run(user_id: int) -> None:
    from .db import SessionLocal
    db = SessionLocal()
    try:
        setup(db, user_id)
    finally:
        db.close()
