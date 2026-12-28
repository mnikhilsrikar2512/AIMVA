"""What this owner's own past Meta ads teach: for businesses that ran ads before they came to AIMVA.

Once the owner connects Facebook, AIMVA reads the last 12 months of their ad account (each ad's words, picture,
audience, spend and results) and keeps a short lesson in `onboarding_answers["meta_history"]`:

  patterns   the word patterns (ad_insights.PATTERNS) that got this business cheaper leads than its other ads
  examples   the owner's own best ads, for tone and structure (old prices and offers are never reused as facts)
  picture    a short note on what the cheap-lead pictures share that the costly ones don't (one vision call)
  audience   the ages, gender and interests that brought the cheapest results

Every writer and picture brief already reads ad_insights.hint / picture_hint, and new ad drafts read audience(), so
the lesson shapes the owner's first AIMVA ad. The owner is told in one line wherever Meta is
connected (frontend PastAdsNote, owner 2026-12-27).
It refreshes once a month from the nightly run, so AIMVA's own campaigns in that account feed it too.

Read-only on Meta (ads_read, already in the connect scope). Any failure leaves the old lesson in place.
"""
import base64
import logging
import re
from datetime import date, timedelta
from typing import Optional

import httpx
from sqlalchemy import delete
from sqlalchemy.orm import Session

from .ad_insights import BETTER, MIN_ADS, PATTERNS, tags
from .config import settings
from .models import Job, User, utcnow

log = logging.getLogger("aimva.ad_history")
DAYS = 365
MAX_ADS = 500
MIN_RESULTS = 2       # an ad needs this many results before its cost per result counts as "best"
MIN_SPEND_ADS = 4     # fewer ads with spend than this: too little to learn from, nothing is saved
KEY = "meta_history"
TIMEOUT = 45
STATUSES = ["ACTIVE", "PAUSED", "ARCHIVED", "DELETED", "CAMPAIGN_PAUSED", "ADSET_PAUSED", "WITH_ISSUES", "DISAPPROVED",
            "IN_PROCESS", "PENDING_REVIEW"]
# Results Meta counts for a lead or a chat. Several lead types count the same lead twice, so the largest one is used.
LEAD_TYPES = ("lead", "onsite_conversion.lead_grouped", "leadgen_grouped", "offsite_conversion.fb_pixel_lead",
              "onsite_web_lead")
CHAT_TYPES = ("onsite_conversion.messaging_conversation_started_7d",)
AD_FIELDS = ("id,name,creative{title,body,image_url,thumbnail_url,video_id,object_type,object_story_spec,asset_feed_spec},"
             "adset{targeting}")


# ---- reading Meta ----------------------------------------------------------------------------------------------
def _get(path: str, token: str, params: Optional[dict] = None) -> dict:
    url = path if path.startswith("http") else f"{settings.meta_graph}/{path.lstrip('/')}"
    r = httpx.get(url, params={**(params or {}), "access_token": token} if not path.startswith("http") else None,
                  timeout=TIMEOUT)
    if r.status_code >= 400:
        raise httpx.HTTPStatusError(f"Meta {r.status_code}", request=r.request, response=r)
    return r.json() if r.content else {}


def _pages(path: str, token: str, params: dict, cap: int) -> list:
    out, data = [], _get(path, token, params)
    while True:
        out += data.get("data") or []
        nxt = (data.get("paging") or {}).get("next")
        if not nxt or len(out) >= cap:
            return out[:cap]
        data = _get(nxt, token)


def _results(actions) -> tuple:
    """(leads, chats) from an insights row's `actions`."""
    got = {a.get("action_type"): float(a.get("value") or 0) for a in (actions or []) if isinstance(a, dict)}
    leads = max([got.get(t, 0) for t in LEAD_TYPES] or [0])
    chats = max([got.get(t, 0) for t in CHAT_TYPES] or [0])
    return int(leads), int(chats)


def _span(today: Optional[date] = None) -> str:
    today = today or date.today()
    return '{"since":"%s","until":"%s"}' % ((today - timedelta(days=DAYS)).isoformat(), today.isoformat())


def pick_account(token: str) -> str:
    """The owner's ad account that has spent the most, when they haven't chosen one yet ("" if none)."""
    rows = _pages("me/adaccounts", token, {"fields": "id,amount_spent", "limit": 50}, 200)
    rows = [r for r in rows if float(r.get("amount_spent") or 0) > 0]
    return str(max(rows, key=lambda r: float(r.get("amount_spent") or 0))["id"]) if rows else ""


def _text(creative: dict) -> tuple:
    """(headline, body) from a creative, whichever way it was made (plain, page post, or several variants)."""
    head, body = creative.get("title") or "", creative.get("body") or ""
    spec = creative.get("object_story_spec") or {}
    link = spec.get("link_data") or {}
    video = spec.get("video_data") or {}
    head = head or link.get("name") or video.get("title") or ""
    body = body or link.get("message") or video.get("message") or ""
    feed = creative.get("asset_feed_spec") or {}
    if not head and feed.get("titles"):
        head = (feed["titles"][0] or {}).get("text") or ""
    if not body and feed.get("bodies"):
        body = (feed["bodies"][0] or {}).get("text") or ""
    return str(head)[:200], str(body)[:800]


def fetch(token: str, account: str, today: Optional[date] = None) -> list:
    """Every ad that spent money in the last year: [{id, spend, leads, chats, headline, text, video, picture, targeting}]."""
    act = account if str(account).startswith("act_") else f"act_{account}"
    params = {"level": "ad", "fields": "ad_id,spend,actions", "time_range": _span(today), "limit": 200,
              "filtering": '[{"field":"ad.effective_status","operator":"IN","value":%s}]'
                           % str(STATUSES).replace("'", '"')}
    try:
        rows = _pages(f"{act}/insights", token, params, MAX_ADS)
    except httpx.HTTPStatusError:  # an older API version refusing a status: the live and paused ads still teach
        params.pop("filtering")
        rows = _pages(f"{act}/insights", token, params, MAX_ADS)
    stats = {}
    for r in rows:
        spend = float(r.get("spend") or 0)
        if spend <= 0 or not r.get("ad_id"):
            continue
        leads, chats = _results(r.get("actions"))
        stats[str(r["ad_id"])] = {"spend": spend, "leads": leads, "chats": chats}
    ids = list(stats)
    out = []
    for i in range(0, len(ids), 50):  # Meta reads up to 50 objects in one call
        got = _get("", token, {"ids": ",".join(ids[i:i + 50]), "fields": AD_FIELDS})
        for ad_id, ad in (got or {}).items():
            c = (ad or {}).get("creative") or {}
            head, body = _text(c)
            out.append({"id": ad_id, **stats.get(ad_id, {}), "headline": head, "text": body,
                        "video": bool(c.get("video_id") or str(c.get("object_type") or "").upper() == "VIDEO"),
                        "picture": c.get("image_url") or c.get("thumbnail_url") or "",
                        "targeting": ((ad or {}).get("adset") or {}).get("targeting") or {}})
    return out


def fetch_people(token: str, account: str, today: Optional[date] = None) -> list:
    """Who actually answered: [{age, gender, spend, results}] across the account, by Meta's age and gender bands."""
    act = account if str(account).startswith("act_") else f"act_{account}"
    rows = _pages(f"{act}/insights", token, {"level": "account", "fields": "spend,actions", "breakdowns": "age,gender",
                                            "time_range": _span(today), "limit": 100}, 200)
    out = []
    for r in rows:
        leads, chats = _results(r.get("actions"))
        out.append({"age": str(r.get("age") or ""), "gender": str(r.get("gender") or ""),
                    "spend": float(r.get("spend") or 0), "results": leads + chats})
    return out


# ---- learning --------------------------------------------------------------------------------------------------
def _cpr(ads: list) -> Optional[float]:
    res = sum(a["results"] for a in ads)
    return sum(a["spend"] for a in ads) / res if res else None


def _ages(band: str) -> tuple:
    m = re.match(r"(\d+)\D+(\d+)?", band or "")
    if not m:
        return 0, 0
    return int(m.group(1)), int(m.group(2) or 65)


def learn_audience(ads: list, people: list) -> dict:
    """{age_min, age_max, genders, interests} that brought the cheapest results. Empty keys are left out."""
    out = {}
    bands = [p for p in people if p["spend"] > 0 and p["age"] and p["gender"] in ("male", "female", "unknown")]
    total_res = sum(p["results"] for p in bands)
    if total_res >= 10:
        avg = sum(p["spend"] for p in bands) / total_res
        by_age = {}
        for p in bands:
            a = by_age.setdefault(p["age"], [0.0, 0])
            a[0] += p["spend"]
            a[1] += p["results"]
        # Age bands that bring results at no more than the average cost, joined into one range.
        good = sorted(_ages(b) for b, (s, n) in by_age.items() if n >= 2 and s / n <= avg)
        if good and (good[0][0], good[-1][1]) != (18, 65):
            lo, hi = max(18, good[0][0]), min(65, good[-1][1])
            if hi - lo >= 10:
                out["age_min"], out["age_max"] = lo, hi
        by_g = {g: [sum(p["spend"] for p in bands if p["gender"] == g), sum(p["results"] for p in bands if p["gender"] == g)]
                for g in ("male", "female")}
        # One gender only when it brought at least 85% of results and the other cost at least twice as much each.
        for g, other in (("female", "male"), ("male", "female")):
            s, n = by_g[g]
            so, no = by_g[other]
            if n and n >= 0.85 * total_res and (not no or (so / no) >= 2 * (s / n)):
                out["genders"] = [2 if g == "female" else 1]
    # Interests from the ad sets of the cheapest ads that named any.
    named = [a for a in ads if a["results"] >= MIN_RESULTS]
    named.sort(key=lambda a: a["spend"] / a["results"])
    interests = []
    for a in named[:5]:
        for spec in (a.get("targeting") or {}).get("flexible_spec") or []:
            for i in (spec or {}).get("interests") or []:
                name = str((i or {}).get("name") or "").strip()
                if name and name not in interests:
                    interests.append(name)
    if interests:
        out["interests"] = ", ".join(interests[:5])
    return out


def learn(ads: list, people: Optional[list] = None) -> dict:
    """The lesson from one account's ads (see module doc). {} when there isn't enough to be fair."""
    ads = [{**a, "results": int(a.get("leads") or 0) + int(a.get("chats") or 0)} for a in ads if float(a.get("spend") or 0) > 0]
    if len(ads) < MIN_SPEND_ADS or not sum(a["results"] for a in ads):
        return {}
    avg = _cpr(ads)
    lesson = {"ads": len(ads), "spend": round(sum(a["spend"] for a in ads), 2),
              "results": sum(a["results"] for a in ads), "cpr": round(avg, 2)}
    worded = [{**a, "tags": tags(a.get("headline") or "", a.get("text") or "")} for a in ads if a.get("headline") or a.get("text")]
    pats = []
    for key in PATTERNS:
        yes = [a for a in worded if key in a["tags"]]
        no = [a for a in worded if key not in a["tags"]]
        if len(yes) < MIN_ADS or len(no) < MIN_ADS:
            continue
        cy, cn = _cpr(yes), _cpr(no)
        if cy and cn and cy / cn <= BETTER:
            pats.append([key, round(1 - cy / cn, 2)])
    lesson["patterns"] = sorted(pats, key=lambda p: -p[1])[:3]
    best = sorted([a for a in worded if a["results"] >= MIN_RESULTS], key=lambda a: a["spend"] / a["results"])
    lesson["examples"] = [{"headline": a["headline"][:80], "text": " ".join(a["text"].split())[:300]}
                          for a in best[:3] if a["spend"] / a["results"] <= avg]
    aud = learn_audience(ads, people or [])
    if aud:
        lesson["audience"] = aud
    return lesson


def _picture_bytes(url: str) -> bytes:
    try:
        r = httpx.get(url, timeout=20, follow_redirects=True)
        if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/") and len(r.content) < 4_000_000:
            return r.content
    except httpx.HTTPError:
        pass
    return b""


def picture_note(ads: list) -> str:
    """What the pictures of this owner's cheapest ads share that the costliest don't, in one line ("" if unsure)."""
    from . import google_media
    k = google_media.key()
    pics = [a for a in ads if a.get("picture") and float(a.get("spend") or 0) > 0]
    scored = sorted(pics, key=lambda a: float(a["spend"]) / max(1, int(a.get("leads") or 0) + int(a.get("chats") or 0)))
    if not k or len(scored) < 4:
        return ""
    best = [b for b in (_picture_bytes(a["picture"]) for a in scored[:3]) if b]
    worst = [b for b in (_picture_bytes(a["picture"]) for a in scored[-3:][::-1]) if b]
    if len(best) < 2 or not worst:
        return ""
    q = (f"The first {len(best)} pictures are a business's ads that got the cheapest customer enquiries; the last "
         f"{len(worst)} got the most expensive. In one short line (max 30 words), say what the cheap ones share in what "
         "they show and how (people or product, close or wide, setting, colours, how much text) that the expensive ones "
         "don't, as advice for the next picture. Don't name the business, any words in the pictures, or prices. If "
         "there is no clear difference, answer exactly: none")
    parts = [{"text": q}] + [{"inlineData": {"mimeType": google_media._mime(b), "data": base64.b64encode(b).decode()}}
                             for b in best + worst]
    model = google_media._env("GEMINI_MODEL", "gemini-3.5-flash")
    try:
        data = google_media._post(f"models/{model}:generateContent", k, {"contents": [{"role": "user", "parts": parts}],
                                  "generationConfig": {"temperature": 0, "maxOutputTokens": 120}}, timeout=60)
        text = " ".join("".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"]).split())
    except Exception:  # noqa: BLE001 - no note; the words and audience still teach
        log.info("ad_history: picture note failed", exc_info=True)
        return ""
    return "" if not text or text.lower().strip(" .") == "none" else text[:240]


# ---- the job and what generators read ------------------------------------------------------------------------
def get(user: User) -> dict:
    return dict((user.onboarding_answers or {}).get(KEY) or {})


def queue(db: Session, user_id: int, account: str = "auto", bg=None) -> None:
    """Read this owner's past ads once a month at most per account. Never raises: connecting mustn't fail over it."""
    if not settings.feature_meta_history:
        return
    from . import jobs
    try:
        jobs.start(bg, db, "meta_history", {"user_id": user_id, "account": str(account or "auto")}, user_id=user_id,
                   key=f"meta_history:{user_id}:{account or 'auto'}:{utcnow():%Y-%m}", max_attempts=2)
    except Exception:  # noqa: BLE001
        log.info("ad_history: couldn't queue for %s", user_id, exc_info=True)


def refresh_if_stale(db: Session, user: User) -> None:
    """From the nightly run: read again when the lesson is over 30 days old and Meta is connected."""
    from .services import get_integration
    integ = get_integration(db, user.id, "meta")
    if not integ or (integ.meta or {}).get("needs_reconnect"):
        return
    at = get(user).get("at") or ""
    if at and at >= (utcnow() - timedelta(days=30)).isoformat():
        return
    queue(db, user.id, (integ.meta or {}).get("ad_account_id") or "auto")


def save(db: Session, user: User, account: str, lesson: dict) -> None:
    answers = dict(user.onboarding_answers or {})
    answers[KEY] = {**lesson, "account": account, "at": utcnow().isoformat()}
    user.onboarding_answers = answers
    db.commit()


def forget(db: Session, user: User) -> None:
    """Meta disconnected: drop the lesson and its jobs, whose monthly key would stop a reconnect from reading again.
    Meta lets an advertiser's data serve that advertiser only (Developer Policies 10.7), so none is kept for others."""
    answers = dict(user.onboarding_answers or {})
    answers.pop(KEY, None)
    user.onboarding_answers = answers
    db.execute(delete(Job).where(Job.user_id == user.id, Job.kind == "meta_history"))


def run(user_id: int, account: str = "auto") -> None:
    """The job: read, learn, keep. A refusal or too little history leaves the previous lesson as it was."""
    from .db import SessionLocal
    from .routers.integrations import oauth_access_token
    from .services import get_integration
    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        token = oauth_access_token(db, user_id, "meta") if user else None
        if not token:
            return
        try:
            acct = account if account and account != "auto" else pick_account(token)
            if not acct:
                return
            ads = fetch(token, acct)
            try:
                people = fetch_people(token, acct)
            except httpx.HTTPError:
                people = []
            lesson = learn(ads, people)
            if not lesson:
                log.info("ad_history: user %s has too little ad history to learn from (%s ads)", user_id, len(ads))
                return
            note = picture_note(ads)
            if note:
                lesson["picture"] = note
        except httpx.HTTPError as e:
            log.info("ad_history: user %s not read (%s)", user_id, type(e).__name__)
            return
        db.expire_all()  # reading takes a while: Meta may have been disconnected meanwhile
        if not get_integration(db, user_id, "meta"):
            return
        save(db, user, acct, lesson)
        log.info("ad_history: user %s learned from %s ads", user_id, lesson.get("ads"))
    finally:
        db.close()


def copy_hint(user: Optional[User]) -> str:
    """For an ad writer: what this business's own past ads say. "" when nothing was learned."""
    h = get(user) if user else {}
    bits = []
    if h.get("patterns"):
        bits.append("This business's own past ads got their cheapest leads when they "
                    + "; ".join(PATTERNS[k][1] for k, _ in h["patterns"] if k in PATTERNS) + ".")
    if h.get("examples"):
        ex = " | ".join(f"{e['headline']}: {e['text']}".strip(": ") for e in h["examples"][:2])
        bits.append(f"Its best past ads, for tone and structure only (prices, dates and offers in them may be out of date: "
                    f"use only the facts given): \"{ex[:600]}\".")
    return " ".join(bits)


def picture_hint(user: Optional[User]) -> str:
    """For an ad picture brief: what this owner's cheapest-lead pictures had in common. "" when nothing was learned."""
    note = get(user).get("picture") if user else ""
    return f"this business's own best-performing ad pictures: {note}" if note else ""


def audience(user: Optional[User]) -> dict:
    """Ages, gender and interests for a new ad draft, from this owner's own results. {} when nothing was learned."""
    aud = dict(get(user).get("audience") or {}) if user else {}
    return {k: aud[k] for k in ("age_min", "age_max", "genders", "interests") if aud.get(k)}
