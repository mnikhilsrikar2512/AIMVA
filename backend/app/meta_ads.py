"""Publishing a real Meta ad: campaign, ad set, picture or video, instant lead form and the ad itself.

Until now publishing to Meta made an empty campaign, so nothing could run. This builds the whole chain with the
Marketing API, from the campaign AIMVA drafted:

  page token  the owner's Facebook page (lead forms and ads run from a page), subscribed to the app for `leadgen`
  media       the picture (uploaded, Meta gives an image hash) or the video (uploaded, then Meta prepares it)
  lead form   name / phone / ... from campaign.lead_form, with the business's privacy notice (leads objective only)
  campaign    PAUSED: AIMVA never starts spending. The owner's Launch switches it on (routers/campaigns.py)
  ad set      daily budget, place (with a radius), ages, interests; ACTIVE, so the campaign switch alone runs it
  creative    headline, text, button, and where the button goes (the form, the page, or WhatsApp)
  ad          ACTIVE under the paused campaign; Meta reviews it before it can show

Every id Meta returns is kept in campaign.lead_form["meta"] as soon as it exists, so a publish that fails halfway
(a refused picture, a video Meta is still preparing) picks up where it stopped instead of making duplicates. A step is
redone only when what it was made from changed (each keeps a short fingerprint). The form id is also saved as
campaign.lead_form["form_id"], which switches on the lead webhook and the 5-minute poll in app/meta_leads.py.

Needs the owner's Meta connection with ads_management, pages_manage_ads, pages_read_engagement, leads_retrieval and
pages_manage_metadata (approved for AIMVA's Meta app in App Review before other businesses can use it), an ad account
and a Facebook page. Try it without spending on Meta's sandbox ad account: scripts/meta_sandbox.py, docs/META_ADS.md.
"""
import base64
import hashlib
import json
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

import httpx

from .config import settings
from .hashtags import with_tags
from .models import Campaign

log = logging.getLogger("aimva.meta_ads")
TIMEOUT = 60
VIDEO_WAIT_S = 90  # how long one publish waits for Meta to prepare an uploaded video before asking to try again
MAX_INTERESTS = 10

# What the owner wrote on the button -> Meta's call-to-action types (each list is checked in order).
_CTA_WORDS = [
    (r"quote|estimate", "GET_QUOTE"),
    (r"apply|admission|enrol", "APPLY_NOW"),
    (r"subscribe", "SUBSCRIBE"),
    (r"download|brochure", "DOWNLOAD"),
    (r"offer|claim|discount|deal", "GET_OFFER"),
    (r"book|appointment|visit|reserve|slot", "BOOK_NOW"),
    (r"sign|register|join|trial|demo|enquire|enquiry", "SIGN_UP"),
    (r"call|contact|talk|reach", "CONTACT_US"),
    (r"shop|buy|order", "SHOP_NOW"),
]
_LEAD_CTAS = {"GET_QUOTE", "APPLY_NOW", "SUBSCRIBE", "DOWNLOAD", "GET_OFFER", "SIGN_UP", "LEARN_MORE", "CONTACT_US"}
QUESTIONS = {"full_name": "FULL_NAME", "phone_number": "PHONE", "email": "EMAIL", "city": "CITY",
             "company_name": "COMPANY_NAME", "job_title": "JOB_TITLE"}


class MetaError(Exception):
    """Something the owner can act on (or a refusal from Meta, in Meta's words). status is the HTTP status to answer."""

    def __init__(self, message: str, status: int = 502, code: int = 0):
        super().__init__(message)
        self.status = status
        self.code = code  # Meta's own error code when Meta answered (100: no such object / bad parameter)


@dataclass
class Account:
    token: str            # the owner's Meta user token
    ad_account: str       # act_123...
    page_id: str
    currency: str = "INR"
    privacy_url: str = ""  # the business's privacy notice when the lead form doesn't name one
    special: str = ""      # Meta special ad category (HOUSING, EMPLOYMENT, FINANCIAL_PRODUCTS_SERVICES) or ""
    page_token: str = ""  # fetched during publish
    notes: list = field(default_factory=list)  # things the owner should know (an interest Meta doesn't know...)


# ---- small helpers ----------------------------------------------------------------------------------------------
def _act(account: str) -> str:
    a = str(account or "").strip()
    return a if a.startswith("act_") else f"act_{a}"


SPECIAL_HELP = ("Meta treats ads about homes, jobs, loans or insurance as a special ad category, with fewer targeting "
                "choices. Set the campaign's special category (targeting.special_category: housing, employment or "
                "financial) and press Launch again. Meta said: ")
WHATSAPP_HELP = ("WhatsApp ads need your Facebook page linked to your WhatsApp Business number. On Facebook open your "
                 "page → Settings → Linked accounts → WhatsApp, link the number, then press Launch again.")


PAYMENT_HELP = ("Your Meta ad account has no payment method yet. Add a card or UPI in Meta's Billing and payment "
                "center (business.facebook.com/billing_hub), then press Launch again. Nothing has been spent.")
LEADGEN_TOS_HELP = ("Your Facebook page hasn't accepted Meta's lead ads terms yet. Open "
                    "https://www.facebook.com/ads/leadgen/tos while logged in as the page's admin, pick the page, "
                    "press Accept, then press Launch again.")


def _fail(r: httpx.Response, what: str) -> MetaError:
    try:
        err = (r.json() or {}).get("error") or {}
    except ValueError:
        err = {}
    msg = str(err.get("error_user_msg") or err.get("message") or r.text[:200] or f"HTTP {r.status_code}")
    log.warning("Meta refused %s: %s", what, json.dumps(err)[:500] if err else r.text[:300])
    low = f"{msg} {err.get('message', '')} {err.get('error_user_title', '')}".lower()
    if "special ad categor" in low or "special_ad_categor" in low:
        return MetaError(SPECIAL_HELP + msg[:200], 400)
    if err.get("error_subcode") == 1359188 or "payment method" in low:
        return MetaError(PAYMENT_HELP, 400)
    if err.get("error_subcode") == 1815089 or "lead generation terms" in low:
        return MetaError(LEADGEN_TOS_HELP, 400)
    if "whatsapp" in low and what in ("audience and budget", "ad"):
        return MetaError(WHATSAPP_HELP, 400)
    return MetaError(f"Meta didn't accept the {what}: {msg[:300]}", code=int(err.get("code") or 0))


def _call(method: str, path: str, token: str, what: str, **kw) -> dict:
    url = path if path.startswith("http") else f"{settings.meta_graph}/{path.lstrip('/')}"
    try:
        if method == "GET":
            r = httpx.get(url, params={**kw.pop("params", {}), "access_token": token}, timeout=TIMEOUT)
        else:
            data = {k: (json.dumps(v) if isinstance(v, (dict, list)) else v) for k, v in kw.pop("data", {}).items()}
            r = httpx.post(url, data={**data, "access_token": token}, files=kw.pop("files", None), timeout=TIMEOUT)
    except httpx.HTTPError as e:
        raise MetaError(f"Couldn't reach Meta for the {what} ({type(e).__name__}). Try again in a minute.")
    if r.status_code >= 400:
        raise _fail(r, what)
    return r.json() if r.content else {}


def _sig(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:16]


def cta_type(cta: str, destination: str = "form") -> str:
    if destination == "whatsapp":
        return "WHATSAPP_MESSAGE"
    words = (cta or "").lower()
    for pattern, kind in _CTA_WORDS:
        if re.search(pattern, words):
            if destination == "form" and kind == "BOOK_NOW":
                return "SIGN_UP"  # Meta refuses Book now with a lead form (seen in the sandbox, subcode 1856030)
            if destination == "form" and kind not in _LEAD_CTAS:
                break
            return kind
    return "LEARN_MORE"


def destination(c: Campaign) -> str:
    """form (instant lead form), whatsapp (click to WhatsApp) or page (traffic to the business's page)."""
    if (c.creative or {}).get("destination") == "whatsapp":
        return "whatsapp"
    return "form" if c.objective == "leads" else "page"


# ---- special ad categories ----------------------------------------------------------------------------------------
# Meta requires ads for housing, jobs and financial products to say so (in India too), and then limits their targeting:
# all ages 18-65, no PIN codes, at least about 25 km around a place, no detailed interests.
SPECIAL = {"housing": "HOUSING", "employment": "EMPLOYMENT", "financial": "FINANCIAL_PRODUCTS_SERVICES"}
_SPECIAL_WORDS = [
    (r"real[\s_-]?estate|propert|apartment|flat|villa|plot|housing|builder|realtor|rent(al)?\b|pg\b|hostel", "housing"),
    (r"recruit|hiring|\bjobs?\b|placement|staffing|vacanc", "employment"),
    (r"\bloans?\b|credit card|insurance|nbfc|finance|lending|mutual fund|investment", "financial"),
]
SPECIAL_MIN_KM = 25


def special_category(c: Campaign, industry: str = "") -> str:
    """The Meta special category this campaign falls under: the owner's choice on the campaign, else from the
    business's industry. "none" on the campaign turns it off."""
    chosen = str((c.targeting or {}).get("special_category") or "").strip().lower()
    if chosen in ("none", "no"):
        return ""
    if chosen in SPECIAL:
        return SPECIAL[chosen]
    if chosen.upper() in SPECIAL.values():
        return chosen.upper()
    text = (industry or "").lower()
    for pattern, key in _SPECIAL_WORDS:
        if re.search(pattern, text):
            return SPECIAL[key]
    return ""


# ---- targeting --------------------------------------------------------------------------------------------------
def _search(acct: Account, kind: str, q: str, **params) -> list:
    return _call("GET", "search", acct.token, "location search" if kind == "adgeolocation" else "interest search",
                 params={"type": kind, "q": q, **params}).get("data", [])


def _place(acct: Account, text: str, country: str) -> Optional[dict]:
    """Meta's best match for a place the owner typed ("Kukatpally, Hyderabad"), trying the whole text, then each part."""
    tries = [text] + [p.strip() for p in re.split(r"[,/]", text) if p.strip() and p.strip() != text]
    for q in tries:
        found = _search(acct, "adgeolocation", q, country_code=country,
                        location_types=json.dumps(["city", "subcity", "neighborhood", "region", "zip"]))
        if found:
            return found[0]
    return None


def targeting(c: Campaign, acct: Account) -> dict:
    t = c.targeting or {}
    country = str(t.get("country") or "IN").upper()[:2]
    age_min = max(18, min(65, int(t.get("age_min") or 18)))
    age_max = max(age_min, min(65, int(t.get("age_max") or 65)))
    where = str(t.get("locations") or "").strip()
    radius = float(t.get("radius_km") or 0)
    if acct.special:
        if (age_min, age_max) != (18, 65):
            acct.notes.append("Meta shows ads in this category to all adults, so the age range is 18 to 65.")
        age_min, age_max = 18, 65
        if radius and radius < SPECIAL_MIN_KM:
            acct.notes.append(f"Meta's smallest area for this category is {SPECIAL_MIN_KM} km, so the ad covers {SPECIAL_MIN_KM} km.")
            radius = SPECIAL_MIN_KM
    # By default the owner's area, ages and interests are hard limits. With "widen" on, Meta may reach past the ages
    # and interests (they become suggestions; the area stays) for more reach. Never for special categories.
    widen = bool(t.get("widen")) and not acct.special
    if widen:
        age_max = 65  # Meta needs the top age open when it may widen the audience
    out = {"age_min": age_min, "age_max": age_max,
           "targeting_automation": {"advantage_audience": 1 if widen else 0},
           # Only where the owner picked (Facebook, Instagram or both); Meta picks the spots inside each (feed,
           # Stories, Reels...). Messenger and other apps are left out: the owner never chose them.
           "publisher_platforms": places(c)}
    genders = [g for g in (t.get("genders") or []) if g in (1, 2)]
    if genders and acct.special:
        acct.notes.append("Meta shows ads in this category to everyone, so the ad isn't limited to men or women.")
    elif len(genders) == 1:
        out["genders"] = genders
    if not where:
        out["geo_locations"] = {"countries": [country]}
    else:
        p = _place(acct, where, country)
        if not p:
            raise MetaError(f"Meta doesn't know the place “{where}”. Write a city or area Meta can find, like “Hyderabad”.", 400)
        kind = p.get("type")
        if radius and p.get("latitude") is not None and p.get("longitude") is not None:
            out["geo_locations"] = {"custom_locations": [{"latitude": p["latitude"], "longitude": p["longitude"],
                                                          "radius": max(1, min(80, round(radius))), "distance_unit": "kilometer"}]}
        elif kind == "city":
            city = {"key": str(p["key"])}
            if radius:  # Meta takes 17-80 km around a city
                city.update(radius=max(17, min(80, round(radius))), distance_unit="kilometer")
                if radius < 17:
                    acct.notes.append(f"Meta's smallest area around a city is 17 km, so the ad covers 17 km around {p.get('name', where)}.")
            out["geo_locations"] = {"cities": [city]}
        elif kind == "region":
            out["geo_locations"] = {"regions": [{"key": str(p["key"])}]}
        elif kind == "zip":
            if acct.special:
                raise MetaError("Meta doesn't allow PIN-code targeting for this kind of ad. Write the city or area instead.", 400)
            out["geo_locations"] = {"zips": [{"key": str(p["key"])}]}
        else:  # neighborhood / subcity
            out["geo_locations"] = {"neighborhoods" if kind == "neighborhood" else "subcities": [{"key": str(p["key"])}]}
    wanted = t.get("interests") or ""
    wanted = wanted if isinstance(wanted, list) else re.split(r",|;|\band\b|\n", str(wanted))
    if acct.special:
        if any(str(w).strip() for w in wanted):
            acct.notes.append("Meta doesn't allow interest targeting for this kind of ad, so it reaches everyone in the area.")
        return out
    interests, missing = [], []
    for w in [str(x).strip() for x in wanted if str(x).strip()][:MAX_INTERESTS]:
        if w.lower() in ("anyone", "everyone", "all"):
            continue
        hit = _search(acct, "adinterest", w)
        if hit:
            if not any(i["id"] == str(hit[0]["id"]) for i in interests):
                interests.append({"id": str(hit[0]["id"]), "name": hit[0].get("name", w)})
        else:
            missing.append(w)
    if interests:
        out["flexible_spec"] = [{"interests": interests}]
    if missing:
        acct.notes.append("Meta has no interest called " + ", ".join(f"“{m}”" for m in missing) +
                          (", so the ad reaches everyone else you picked." if interests else ", so the ad reaches everyone in the area and age range."))
    return out


PLACES = ("facebook", "instagram")


def places(c: Campaign) -> list:
    """Where the ad shows: the owner's pick in targeting.placements, both when nothing (or nothing valid) is picked."""
    got = (c.targeting or {}).get("placements")
    got = [p for p in PLACES if isinstance(got, list) and p in got]
    return got or list(PLACES)


IG_NOTE = ("Your Facebook page has no Instagram account linked, so on Instagram the ad shows with your page's name and "
           "picture. Link your Instagram in the page's settings to show it from your Instagram account.")


def linked_instagram(acct: Account) -> str:
    """The Instagram business account linked to the page, or "" (asked on its own, so a page Meta won't describe
    this way never stops a launch)."""
    try:
        got = _call("GET", acct.page_id, acct.page_token or acct.token, "Instagram account",
                    params={"fields": "instagram_business_account"})
    except MetaError:
        return ""
    return str((got.get("instagram_business_account") or {}).get("id") or "")


def instagram_id(acct: Account, linked: str) -> str:
    """The Instagram account the ad runs from: the one linked to the page, else the page's own Instagram stand-in
    (Meta's page-backed account, made once if the page has none). "" if Meta won't give either; the ad then still
    runs on Instagram under the page's name."""
    if linked:
        return linked
    tok = acct.page_token or acct.token
    try:
        rows = _call("GET", f"{acct.page_id}/page_backed_instagram_accounts", tok, "Instagram account").get("data") or []
        if rows and rows[0].get("id"):
            got = str(rows[0]["id"])
        else:
            got = str(_call("POST", f"{acct.page_id}/page_backed_instagram_accounts", tok, "Instagram account").get("id") or "")
    except MetaError as e:
        log.info("No Instagram account for page %s: %s", acct.page_id, e)
        got = ""
    acct.notes.append(IG_NOTE)
    return got


# ---- media ------------------------------------------------------------------------------------------------------
def load_media(url: str, kind: str) -> bytes:
    """The bytes of a picture or video AIMVA made or the owner uploaded (stored files, or an https URL)."""
    from . import providers as P
    from .brand import UPLOADS
    if url.startswith("/api/files/"):
        f = (UPLOADS / url[len("/api/files/"):]).resolve()
        if UPLOADS.resolve() not in f.parents or not f.is_file():
            raise MetaError(f"The ad's {'video' if kind == 'video' else 'picture'} file is missing. Pick another one.", 400)
        return f.read_bytes()
    if not url.startswith("https://"):
        raise MetaError("The ad's picture has no address Meta can use. Pick another picture.", 400)
    try:
        return P.download(url, P.MAX_VIDEO_BYTES if kind == "video" else P.MAX_IMAGE_BYTES, "the picture host")
    except P.ProviderError as e:
        raise MetaError(f"Couldn't fetch the ad's picture: {e}", 400)


def _image_hash(acct: Account, data: bytes) -> str:
    body = _call("POST", f"{_act(acct.ad_account)}/adimages", acct.token, "picture",
                 data={"bytes": base64.b64encode(data).decode()})
    images = body.get("images") or {}
    first = next(iter(images.values()), {}) if isinstance(images, dict) else {}
    if not first.get("hash"):
        raise MetaError("Meta didn't return the uploaded picture. Try again.")
    return first["hash"]


def _video_id(acct: Account, url: str, load: Callable) -> str:
    path = f"{_act(acct.ad_account)}/advideos"
    if url.startswith("https://"):
        body = _call("POST", path, acct.token, "video", data={"file_url": url, "name": "AIMVA ad video"})
    else:
        body = _call("POST", path, acct.token, "video", data={"name": "AIMVA ad video"},
                     files={"source": ("ad.mp4", load(url, "video"), "video/mp4")})
    if not body.get("id"):
        raise MetaError("Meta didn't return the uploaded video. Try again.")
    return str(body["id"])


def _video_ready(acct: Account, video_id: str, wait_s: float) -> None:
    deadline = time.monotonic() + wait_s
    while True:
        st = (_call("GET", video_id, acct.token, "video", params={"fields": "status"}).get("status") or {}).get("video_status")
        if st == "ready":
            return
        if st == "error":
            raise MetaError("Meta couldn't use this video. Try another video or a picture.", 400)
        if time.monotonic() >= deadline:
            raise MetaError("Meta is still preparing the video. Press Launch again in a minute.", 409)
        time.sleep(3)


def _thumbnail(acct: Account, video_id: str) -> str:
    thumbs = _call("GET", f"{video_id}/thumbnails", acct.token, "video cover").get("data", [])
    best = next((t for t in thumbs if t.get("is_preferred")), thumbs[0] if thumbs else {})
    return best.get("uri", "")


def whatsapp_linked(acct: Account) -> None:
    """Before anything is made for a click-to-WhatsApp ad: is the page linked to a WhatsApp number? The Graph API leaves
    an empty field out of its answer, so a page with no whatsapp_number is treated as not linked. If Meta refuses the
    question itself, carry on: a missing link is then caught when Meta refuses the ad set (_fail gives the same steps)."""
    try:
        info = _call("GET", acct.page_id, acct.page_token or acct.token, "WhatsApp check", params={"fields": "whatsapp_number"})
    except MetaError as e:
        log.info("WhatsApp link check skipped for page %s: %s", acct.page_id, e)
        return
    if not str(info.get("whatsapp_number") or "").strip():
        raise MetaError(WHATSAPP_HELP, 400)


# ---- the chain --------------------------------------------------------------------------------------------------
def privacy_url(c: Campaign, link: str, default: str = "") -> str:
    """The business's privacy notice for the lead form: one the owner gave, else the one AIMVA serves for their page."""
    given = str((c.lead_form or {}).get("privacy_url") or "").strip()
    if given.startswith("https://") or given.startswith("http://localhost"):
        return given
    if default:
        return default
    m = re.match(r"^(https?://[^?#]+?/s/[a-z0-9-]+)", link or "")
    if m:
        return f"{m.group(1)}/privacy"
    raise MetaError("Meta lead forms need a privacy policy link. Publish your page first (AIMVA adds a privacy notice "
                    "to it), or add your own privacy policy link to the lead form.", 400)


def _form(c: Campaign, acct: Account, link: str) -> str:
    lf = c.lead_form or {}
    fields = [f for f in (lf.get("fields") or ["full_name", "phone_number"]) if f in QUESTIONS] or ["full_name", "phone_number"]
    biz = (c.name.split(" · ")[0] or c.name)[:60]
    body = {
        # Meta wants form names unique per page; a rebuilt form (or a re-run) would clash without the time.
        "name": f"{c.name[:80]} · form #{c.id} · {time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime())}",
        "locale": lf.get("locale") or "en_US",
        "questions": [{"type": QUESTIONS[f]} for f in fields],
        "privacy_policy": {"url": privacy_url(c, link, acct.privacy_url), "link_text": "Privacy notice"},
        "thank_you_page": {"title": (lf.get("thank_you") or "Thanks, we'll be in touch soon")[:60],
                           "body": f"{biz} will message you on WhatsApp shortly."[:200],
                           **({"button_type": "VIEW_WEBSITE", "button_text": "Visit our page", "website_url": link}
                              if link.startswith("https://") else {"button_type": "NONE"})},
        "block_display_for_non_targeted_viewer": True,
    }
    if lf.get("call_back"):  # the person's own yes before the assistant rings them (meta_leads.said_call_me)
        body["questions"].append({"type": "CUSTOM", "key": "call_me", "label": "Can we call you back about this?",
                                  "options": [{"key": "yes", "value": "Yes, call me"}, {"key": "no", "value": "No, WhatsApp is fine"}]})
    if lf.get("higher_intent"):  # an extra "review your answers" screen: fewer, more serious leads
        body["is_optimized_for_quality"] = True
    out = _call("POST", f"{acct.page_id}/leadgen_forms", acct.page_token or acct.token, "lead form", data=body)
    return str(out["id"])


MAX_VARIANTS = 5  # Meta's dynamic creative takes up to 10 pictures and 5 headlines/texts; 5 keeps a small budget learning


def _uniq(first, more) -> list:
    out = []
    for v in [first] + (more if isinstance(more, list) else []):
        v = str(v or "").strip()
        if v and v not in out:
            out.append(v)
    return out[:MAX_VARIANTS]


def _variants(c: Campaign, dest: str) -> Optional[dict]:
    """Several pictures, headlines or texts for one ad, so Meta shows each and keeps the ones that get replies.
    None when there is only one of each, or for video and WhatsApp ads (kept as a single ad)."""
    cr = c.creative or {}
    if cr.get("video_url") or dest == "whatsapp":
        return None
    v = {"images": _uniq(cr.get("image_url"), cr.get("images")),
         "headlines": [h[:255] for h in _uniq(cr.get("headline") or c.name, cr.get("headlines"))],
         "texts": [with_tags(t, cr.get("hashtags"))[:2000] for t in _uniq(cr.get("text"), cr.get("texts"))]}
    return v if max(len(x) for x in v.values()) > 1 else None


def _creative_spec(c: Campaign, acct: Account, dest: str, ids: dict, link: str) -> dict:
    spec = _story(c, acct, dest, ids, link)
    if ids.get("instagram_id") and "instagram" in places(c):
        spec["instagram_user_id"] = ids["instagram_id"]  # was instagram_actor_id before Marketing API v22
    return spec


def _story(c: Campaign, acct: Account, dest: str, ids: dict, link: str) -> dict:
    cr = c.creative or {}
    cta_value = ({"lead_gen_form_id": ids["form_id"]} if dest == "form"
                 else {"app_destination": "WHATSAPP"} if dest == "whatsapp" else {"link": link})
    cta = {"type": cta_type(cr.get("cta", ""), dest), "value": cta_value}
    text, headline = with_tags(str(cr.get("text") or ""), cr.get("hashtags"))[:2000], str(cr.get("headline") or c.name)[:255]
    # Lead and WhatsApp ads still need a link on the creative; the business's page, else Meta's documented placeholder.
    # (A facebook.com/<page id> link is refused for new-style pages: "No permission to access this profile", 1341012.)
    fallback = link if link.startswith("https://") else "https://fb.me/"
    if ids.get("video_id"):
        video = {"video_id": ids["video_id"], "message": text, "title": headline, "call_to_action": cta}
        video.update({"image_hash": ids["image_hash"]} if ids.get("image_hash") else {"image_url": ids.get("video_thumb", "")})
        return {"page_id": acct.page_id, "video_data": video}
    if ids.get("variants"):
        return {"page_id": acct.page_id}  # the pictures and words go in asset_feed_spec (_asset_feed)
    return {"page_id": acct.page_id, "link_data": {"image_hash": ids["image_hash"], "link": fallback, "message": text,
                                                   "name": headline, "call_to_action": cta}}


def _asset_feed(c: Campaign, dest: str, ids: dict, link: str, var: dict) -> dict:
    cr = c.creative or {}
    kind = cta_type(cr.get("cta", ""), dest)
    feed = {"images": [{"hash": ids[f"image_hash_{i}" if i else "image_hash"]} for i in range(len(var["images"]))],
            "titles": [{"text": h} for h in var["headlines"]],
            "bodies": [{"text": t} for t in var["texts"] or [""]],
            "ad_formats": ["SINGLE_IMAGE"], "call_to_action_types": [kind],
            "link_urls": [{"website_url": link if link.startswith("https://") else "https://fb.me/"}]}
    if dest == "form":
        feed["call_to_actions"] = [{"type": kind, "value": {"lead_gen_form_id": ids["form_id"]}}]
    return feed


def publish(c: Campaign, acct: Account, load: Optional[Callable] = None, video_wait_s: Optional[float] = None) -> dict:
    """Make the campaign, ad set, creative and ad on Meta. Returns the ids (also saved in c.lead_form["meta"]).

    Raises MetaError; the ids made so far are already on the campaign, so the caller should commit before answering."""
    cr, dest, load = c.creative or {}, destination(c), load or load_media
    if c.daily_budget <= 0:
        raise MetaError("Set a daily budget before launching on Meta.", 400)
    image_url, video_url = str(cr.get("image_url") or ""), str(cr.get("video_url") or "")
    if not (image_url or video_url):
        raise MetaError("Add a picture or video to the ad before launching.", 400)
    link = str(cr.get("link") or "")
    if dest == "page" and not link.startswith("https://"):
        raise MetaError("This ad sends people to your page, but the page isn't online yet. Publish it first.", 400)
    ids = dict((c.lead_form or {}).get("meta") or {})
    check_currency(acct)
    check_account(acct, c.daily_budget)

    def save():
        lf = {**(c.lead_form or {}), "meta": dict(ids)}
        if ids.get("form_id"):
            lf["form_id"] = ids["form_id"]
        c.lead_form = lf

    def step(name: str, sig: str, make: Callable[[], dict]) -> None:
        if ids.get(name) and ids.get(f"{name}_sig") == sig:
            return
        if ids.get(name) and name in _SPENDS:
            # Made by an earlier Launch that stopped halfway, and the ad changed since (budget, area, words...).
            # The old one must go first: an old ad set left ACTIVE would spend alongside the new one.
            _retire(acct, ids[name], _SPENDS[name])
            ids.pop(name)
            save()
        ids.update(make())
        ids[f"{name}_sig"] = sig
        save()

    page = _call("GET", acct.page_id, acct.token, "Facebook page", params={"fields": "access_token,name"})
    acct.page_token = page.get("access_token") or ""
    if "instagram" in places(c) and "instagram_id" not in ids:
        ids["instagram_id"] = instagram_id(acct, linked_instagram(acct))
        save()
    if dest == "whatsapp" and not ids.get("whatsapp_checked"):
        whatsapp_linked(acct)
        ids["whatsapp_checked"] = True
    if dest == "form" and not ids.get("subscribed"):
        try:  # so each new lead reaches the webhook within seconds (the 5-minute poll is the backup)
            _call("POST", f"{acct.page_id}/subscribed_apps", acct.page_token or acct.token, "lead alerts",
                  data={"subscribed_fields": "leadgen"})
            ids["subscribed"] = True
        except MetaError as e:
            log.warning("Page %s not subscribed to leadgen: %s", acct.page_id, e)

    if image_url:
        step("image_hash", _sig(image_url), lambda: {"image_hash": _image_hash(acct, load(image_url, "image"))})
    var = _variants(c, dest) if image_url else None
    ids["variants"] = bool(var)
    for i, url in enumerate((var or {}).get("images", [])[1:], start=1):
        step(f"image_hash_{i}", _sig(url), lambda url=url: {f"image_hash_{i}": _image_hash(acct, load(url, "image"))})
    if video_url:
        step("video_id", _sig(video_url), lambda: {"video_id": _video_id(acct, video_url, load)})
        _video_ready(acct, ids["video_id"], VIDEO_WAIT_S if video_wait_s is None else video_wait_s)
        if not ids.get("image_hash"):
            ids["video_thumb"] = ids.get("video_thumb") or _thumbnail(acct, ids["video_id"])
            save()
    if dest == "form":
        lf = c.lead_form or {}
        step("form_id", _sig(lf.get("fields"), lf.get("privacy_url"), lf.get("thank_you"), lf.get("higher_intent"),
                             lf.get("call_back"), link),
             lambda: {"form_id": _form(c, acct, link)})

    objective = {"form": "OUTCOME_LEADS", "whatsapp": "OUTCOME_ENGAGEMENT", "page": "OUTCOME_TRAFFIC"}[dest]
    camp = {"name": c.name, "objective": objective, "status": "PAUSED",
            "special_ad_categories": [acct.special] if acct.special else [],
            "buying_type": "AUCTION", "is_adset_budget_sharing_enabled": "false"}
    if acct.special:
        camp["special_ad_category_country"] = [str((c.targeting or {}).get("country") or "IN").upper()[:2]]
    step("campaign_id", _sig(objective, acct.special), lambda: {"campaign_id": str(_call(
        "POST", f"{_act(acct.ad_account)}/campaigns", acct.token, "campaign", data=camp)["id"])})

    target = targeting(c, acct)
    goal = {"form": ("LEAD_GENERATION", "ON_AD"), "whatsapp": ("CONVERSATIONS", "WHATSAPP"),
            "page": ("LINK_CLICKS", "WEBSITE")}[dest]
    adset = {"name": f"{c.name} · people", "campaign_id": ids["campaign_id"],
             "daily_budget": int(round(c.daily_budget * 100)),  # in paise (the account currency's smallest unit)
             "billing_event": "IMPRESSIONS", "optimization_goal": goal[0], "destination_type": goal[1],
             "bid_strategy": "LOWEST_COST_WITHOUT_CAP", "targeting": target, "status": "ACTIVE"}
    if dest != "page":
        adset["promoted_object"] = {"page_id": acct.page_id}
    if var:
        adset["is_dynamic_creative"] = True  # Meta mixes the pictures and words and keeps the ones that work
    step("adset_id", _sig(ids["campaign_id"], adset), lambda: {"adset_id": str(_call(
        "POST", f"{_act(acct.ad_account)}/adsets", acct.token, "audience and budget", data=adset)["id"])})

    spec = _creative_spec(c, acct, dest, ids, link)
    body = {"name": f"{c.name} · ad", "object_story_spec": spec}
    if var:
        body["asset_feed_spec"] = _asset_feed(c, dest, ids, link, var)

    def make_creative() -> dict:
        try:
            return {"creative_id": str(_call("POST", f"{_act(acct.ad_account)}/adcreatives", acct.token, "ad", data=body)["id"])}
        except MetaError as e:
            if not (spec.get("instagram_user_id") and "instagram" in str(e).lower()):
                raise
            # Meta won't let this ad account use that Instagram account: run it on Instagram under the page instead.
            log.warning("Creative refused with Instagram account %s, retrying without: %s", spec["instagram_user_id"], e)
            spec.pop("instagram_user_id")
            ids["instagram_id"] = ""
            acct.notes.append(IG_NOTE)
            return {"creative_id": str(_call("POST", f"{_act(acct.ad_account)}/adcreatives", acct.token, "ad", data=body)["id"])}
    step("creative_id", _sig(body), make_creative)

    step("ad_id", _sig(ids["adset_id"], ids["creative_id"]), lambda: {"ad_id": str(_call(
        "POST", f"{_act(acct.ad_account)}/ads", acct.token, "ad", data={
            "name": f"{c.name} · ad", "adset_id": ids["adset_id"], "creative": {"creative_id": ids["creative_id"]},
            "status": "ACTIVE"})["id"])})
    ids["notes"] = list(dict.fromkeys(acct.notes))[:6]  # kept on the campaign: what Meta changed from what the owner set
    save()
    return ids


_SPENDS = {"campaign_id": "campaign", "adset_id": "audience and budget", "ad_id": "ad"}


def _retire(acct: Account, object_id: str, what: str) -> None:
    """Delete a campaign, ad set or ad an earlier, unfinished Launch made, before its replacement is made."""
    try:
        _call("POST", object_id, acct.token, f"earlier {what}", data={"status": "DELETED"})
    except MetaError as e:
        if e.code == 100:  # already gone (deleted in Ads Manager, or with its campaign)
            return
        raise MetaError(f"Couldn't remove the earlier {what} on Meta, so nothing new was made (both would spend). "
                        "Press Launch again in a minute.", e.status)


def check_currency(acct: Account) -> None:
    """AIMVA budgets are rupees. An ad account billed in another currency would read ₹500 as 500 dollars (or euros).
    Also stops early, before anything is made on Meta, for the account problems Meta would refuse later: a disabled
    or unpaid account, or a daily budget under the account's minimum."""
    info = _call("GET", _act(acct.ad_account), acct.token, "ad account", params={"fields": "currency"})
    acct.currency = str(info.get("currency") or acct.currency or "INR").upper()
    if acct.currency != "INR":
        raise MetaError(f"This Meta ad account is billed in {acct.currency}, but AIMVA budgets are in rupees, so "
                        f"the ad would spend in {acct.currency}. Choose an ad account billed in Indian rupees (INR) "
                        "from ⋯ → Choose the ad account.", 400)


BLOCKED_ACCOUNT = {2: "is disabled by Meta", 3: "has an unpaid balance", 100: "is being closed", 101: "is closed",
                   7: "is under review by Meta"}


def check_account(acct: Account, daily_budget: float) -> None:
    """The account checks Meta would otherwise fail on half-way through a launch. A field Meta doesn't answer is
    skipped (never blocks a launch on our side)."""
    try:
        info = _call("GET", _act(acct.ad_account), acct.token, "ad account",
                     params={"fields": "account_status,min_daily_budget"})
    except MetaError:
        return
    billing = f"https://business.facebook.com/billing_hub/payment_settings?asset_id={_act(acct.ad_account)[4:]}"
    status = info.get("account_status")
    if isinstance(status, int) and status in BLOCKED_ACCOUNT:
        raise MetaError(f"This Meta ad account {BLOCKED_ACCOUNT[status]}, so Meta won't run ads from it. Sort it out "
                        f"in Meta's billing and account settings ({billing}), or choose another ad account.", 400)
    try:
        least = int(info.get("min_daily_budget") or 0) / 100  # Meta answers in paise
    except (TypeError, ValueError):
        least = 0
    if least and daily_budget < least:
        raise MetaError(f"Meta's smallest daily budget for this ad account is ₹{least:,.0f}. Raise the daily budget "
                        f"to at least that and launch again.", 400)


def keep_ids(old: Optional[dict], new: Optional[dict]) -> dict:
    """A lead form edited or restored from an older version keeps the ids of what is live on Meta: losing form_id
    would stop new leads coming in, and losing the rest would make a second campaign on the next Launch."""
    new, old = dict(new or {}), old or {}
    for k in ("meta", "form_id"):
        if k in old:
            new[k] = old[k]
    return new


def set_budget(c: Campaign, token: str) -> None:
    """Send a new daily budget to the published ad set."""
    adset = ((c.lead_form or {}).get("meta") or {}).get("adset_id")
    if adset:
        _call("POST", adset, token, "new budget", data={"daily_budget": int(round(c.daily_budget * 100))})


def ad_accounts(token: str) -> list:
    """The ad accounts this Meta login can run ads from: [{id, name, currency, account_status}]."""
    return _call("GET", "me/adaccounts", token, "list of ad accounts",
                 params={"fields": "id,name,currency,account_status", "limit": 100}).get("data", [])


def has_payment(token: str, account: str) -> Optional[bool]:
    """Whether Meta shows a card or UPI on this ad account, so Launch can point to Meta's billing page first.
    Only a nudge, never a block: prepaid balances can look unfunded here. None when Meta doesn't say."""
    try:
        a = _call("GET", _act(account), token, "ad account", params={"fields": "funding_source,funding_source_details"})
    except MetaError:
        return None
    return bool(a.get("funding_source") or (a.get("funding_source_details") or {}).get("type"))


def billing_url(account: str, business_id: str = "") -> str:
    """Meta's own page for adding a payment method to this ad account (opened in the right business when known)."""
    biz = f"&business_id={business_id}" if str(business_id or "").isdigit() else ""
    return f"https://business.facebook.com/billing_hub/payment_settings/?asset_id={_act(account)[4:]}{biz}"


def only_ad_account(token: str) -> Optional[dict]:
    """The owner's one usable ad account (active, billed in rupees), so they aren't asked to pick from a list of one.
    None when there are none or several (then they choose), or Meta doesn't answer."""
    try:
        rows = [a for a in ad_accounts(token) if a.get("account_status") in (1, None) and str(a.get("currency") or "INR").upper() == "INR"]
    except MetaError:
        return None
    return rows[0] if len(rows) == 1 else None


def pages(token: str) -> list:
    """The Facebook pages this Meta login can run ads for: [{id, name}] (never their page tokens)."""
    rows = _call("GET", "me/accounts", token, "list of Facebook pages", params={"fields": "id,name,tasks", "limit": 100}).get("data", [])
    return [{"id": str(p["id"]), "name": p.get("name", "")} for p in rows
            if not p.get("tasks") or {"ADVERTISE", "MANAGE"} & set(p.get("tasks") or [])]
