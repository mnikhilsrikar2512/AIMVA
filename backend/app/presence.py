"""Online presence: what an already-running business shows the world, read once and reused everywhere (owner
2026-11-30: "users who already are in the market ... analyze their presence and work better").

The owner pastes their website (or it came in as the link at setup). We read that one page, the way the page importer
does, and keep three things in `onboarding_answers["presence"]` (per project, no new table):

  facts   what they sell, prices, area, phone, colour and how their words sound. The brand book uses these where the
          owner has not said otherwise, so pictures, pages, ads and WhatsApp replies match the business they already are.
  links   their own social and listing pages found on the site (Instagram, Facebook, Google Maps, YouTube, JustDial ...)
  gaps    plain-words things a customer would miss on that page (no WhatsApp button, no prices, no reviews link ...)

Only the owner's own page is fetched, only when they ask (or gave the link at setup), with the same private-network
guard as every other download. Nothing here scrapes social sites, and nothing shown to the owner names a provider or
explains how the page was read (project rules).
"""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from .models import User

log = logging.getLogger("aimva.presence")

FACT_KEYS = {"business": 120, "subheadline": 300, "about": 600, "offer": 200, "audience": 300, "location_line": 80,
             "address": 200, "phone": 30, "whatsapp": 30, "primary": 7, "price_from": 40, "tone": 120}
SOCIAL = [  # (key, label, pattern) - first match on the page wins
    ("instagram", "Instagram", r"https?://(?:www\.)?instagram\.com/[A-Za-z0-9_.]{2,30}/?"),
    ("facebook", "Facebook", r"https?://(?:www\.|m\.)?facebook\.com/[A-Za-z0-9_.\-/]{2,80}"),
    ("google", "Google Maps", r"https?://(?:maps\.app\.goo\.gl/[A-Za-z0-9]+|g\.page/[A-Za-z0-9_\-/]+|(?:www\.)?google\.[a-z.]+/maps[^\s\"'<>]*)"),
    ("youtube", "YouTube", r"https?://(?:www\.)?youtube\.com/(?:@|c/|channel/)[A-Za-z0-9_\-]{2,60}"),
    ("justdial", "JustDial", r"https?://(?:www\.)?justdial\.com/[^\s\"'<>]{4,200}"),
    ("linkedin", "LinkedIn", r"https?://(?:www\.|in\.)?linkedin\.com/(?:company|in)/[A-Za-z0-9_\-]{2,80}"),
]
_SOCIAL = [(k, label, re.compile(p, re.I)) for k, label, p in SOCIAL]
PRICE = re.compile(r"(?:₹|rs\.?\s?|inr\s?)\s?\d|\d\s?(?:/-|rupees)", re.I)
REVIEWS = re.compile(r"\breviews?\b|\btestimonials?\b|\bratings?\b|★|⭐|google reviews", re.I)
ACTION = re.compile(r"\bbook\b|\bcall (?:us|now)\b|\benquire\b|\benquiry\b|\bget (?:a )?(?:quote|appointment)\b|"
                    r"\bcontact us\b|\bschedule\b|\bappointment\b", re.I)


def links_of(html: str) -> dict:
    out = {}
    for key, _, rx in _SOCIAL:
        m = rx.search(html)
        if m:
            url = m.group(0).rstrip("/\"'")
            if key == "facebook" and re.search(r"facebook\.com/(?:sharer|share|plugins|tr|dialog)", url, re.I):
                continue  # share buttons, not their page
            out[key] = url[:300]
    return out


def gaps_of(html: str, text: str, url: str, facts: dict, links: dict) -> list:
    """What a customer looking at this page would miss, most costly first. Plain words, never more than five."""
    low = html.lower()
    gaps = []
    if len(text) < 400:
        return []  # a page built by scripts shows us almost nothing: saying "no prices" would be a guess, so say nothing
    if not facts.get("whatsapp") and "wa.me/" not in low and "whatsapp" not in low:
        gaps.append({"key": "whatsapp", "text": "No WhatsApp button, so people who don't want to call have no quick way to ask."})
    if "tel:" not in low:
        gaps.append({"key": "call", "text": "The phone number can't be tapped to call from a phone."})
    if not ACTION.search(text):
        gaps.append({"key": "action", "text": "Nothing on the page tells a visitor what to do next, like book or ask for a price."})
    if not PRICE.search(text) and not facts.get("price_from"):
        gaps.append({"key": "prices", "text": "No prices or starting price, so many visitors leave to compare elsewhere."})
    if not REVIEWS.search(text) and "google" not in links:
        gaps.append({"key": "reviews", "text": "No reviews or Google Maps link, which is what new customers check first."})
    if 'name="viewport"' not in low and "name=viewport" not in low:
        gaps.append({"key": "mobile", "text": "The page isn't set up for phones, where most of your customers will see it."})
    if url.lower().startswith("http://"):
        gaps.append({"key": "secure", "text": "The site isn't secure (no https), so browsers warn visitors."})
    if "instagram" not in links and "facebook" not in links:
        gaps.append({"key": "social", "text": "No Instagram or Facebook link, so people can't see your recent work."})
    return gaps[:5]


# Page titles that say the page is empty, shut or broken. Taken as the business's name, they ended up on its website.
_NOT_A_NAME = re.compile(r"\W*(?:coming soon|under (?:construction|maintenance)|(?:error )?(?:40[0134]|50[0234])(?:\W.*(?:not found|error|forbidden|unauthori[sz]ed|unavailable|gateway|bad request).*)?|(?:page )?not found|"
                         r"access denied|forbidden|log ?in|sign ?in|"
                         r"home(?: ?page)?|index|untitled(?: document)?|welcome|just a moment.*|default .*page|.*\b(?:is for sale|domain is parked|parked domain))\W*", re.I)


def clean_facts(found: dict, services=None) -> dict:
    """The facts worth keeping from what a website or brochure said, each cut to length."""
    facts = {k: str(found[k]).strip()[:n] for k, n in FACT_KEYS.items() if found.get(k) and str(found[k]).strip()}
    if facts.get("business"):  # "Sabka Dentist – Top Dental Clinic Chain In India | Best ..." -> "Sabka Dentist"
        facts["business"] = re.split(r"\s[|\-–—:]\s", facts["business"])[0].strip()[:80]
        if _NOT_A_NAME.fullmatch(facts["business"]):
            facts.pop("business")
    if facts.get("primary") and not re.fullmatch(r"#[0-9a-f]{6}", facts["primary"]):
        facts.pop("primary")
    services = [str(f)[:80] for f in services or []][:6]
    return {**facts, **({"services": services} if services else {})}


def learn(db: Session, ws: User, url: str) -> dict:
    """Read the owner's page and keep what we found on the project. Raises HTTPException (plain words) on a bad link."""
    from fastapi import HTTPException
    from . import brand_source
    from .brand import save_upload
    from .quality import visible_text
    from .routers.sites import read_site
    found, page, final, _ = read_site(db, ws.id, url)
    facts = clean_facts(found, found.get("features"))
    if facts.get("primary") and (brand_source.neutral(facts["primary"]) or not brand_source.own_site(final)):
        facts.pop("primary")  # a white page background, or Instagram's own colour: not theirs
    if not brand_source.own_site(final):
        facts.pop("business", None)  # an Instagram or Maps page is titled with the platform's name
    links = links_of(page)
    if not facts and not links:
        raise HTTPException(422, "We couldn't find any business details on that page. Try your home or contact page.")
    cover = brand_source.site_cover(page, final)
    logo_colors = brand_source.offer_logo(ws, brand_source.site_logo(page, final), "website")
    result = {"colors": list(dict.fromkeys([*([facts["primary"]] if facts.get("primary") else []), *logo_colors]))[:3],
              "url": final[:300], "read_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "facts": facts, "links": links, "gaps": gaps_of(page, visible_text(page), final, facts, links),
              "cover": save_upload(ws.id, cover)["path"] if cover else ""}
    answers = dict(ws.onboarding_answers or {})
    if isinstance(answers.get("presence"), dict):
        answers.pop("presence")  # an older read kept here; setup's list of social channels stays untouched
    ws.onboarding_answers = {**answers, SITE_KEY: result}
    db.commit()
    return result


# Setup saves the owner's list of social channels under "presence", so the website read has its own key. Reads
# made before the split sit under "presence" as a dict and still count.
SITE_KEY = "site_read"


def get(ws: User) -> Optional[dict]:
    answers = ws.onboarding_answers or {}
    found = answers.get(SITE_KEY)
    if not isinstance(found, dict):
        found = answers.get("presence")
    return found if isinstance(found, dict) and found else None


def forget(db: Session, ws: User) -> None:
    answers = dict(ws.onboarding_answers or {})
    answers.pop(SITE_KEY, None)
    if isinstance(answers.get("presence"), dict):
        answers.pop("presence")
    ws.onboarding_answers = answers
    db.commit()


# ---- the social pages the owner gives at sign-up ----------------------------------------------------------------
# What a page shows anyone the link is sent to (its name, picture, followers), read once, only for the owner's own link.
# Their posts need the account connected. {kind: (its hosts, the address of a bare name; "" = only a full link works)}
SOCIALS_KEY = "socials"
SOCIAL_SITES = {
    "instagram": (r"instagram\.com", "https://www.instagram.com/{}/"), "facebook": (r"facebook\.com|fb\.com", "https://www.facebook.com/{}"),
    "youtube": (r"youtube\.com|youtu\.be", "https://www.youtube.com/@{}"), "linkedin": (r"linkedin\.com", "https://www.linkedin.com/company/{}"),
    "x": (r"x\.com|twitter\.com", "https://x.com/{}"), "pinterest": (r"pinterest\.[a-z.]+|pin\.it", "https://www.pinterest.com/{}/"),
    "threads": (r"threads\.(?:net|com)", "https://www.threads.com/@{}"), "telegram": (r"t\.me", "https://t.me/{}"),
    "google": (r"google\.[a-z.]+|goo\.gl|g\.page", ""), "justdial": (r"justdial\.com", ""), "other": (r"[\w-]+(?:\.[\w-]+)+", "")}
_WALL = re.compile(r"\blog ?in\b|\bsign (?:in|up)\b|\bjoin\b|\bnot found\b|\bjust a moment\b|\baccess denied\b|"
                   r"^(?:instagram|facebook|youtube|linkedin|pinterest|threads|x|twitter|google maps|justdial)$", re.I)
_COUNT = r"([\d][\d.,]*\s?[KMB]?)\+?\s+"


def social_link(kind: str, said: str) -> str:
    """The page's address from a link or a bare name ("@glowstudio"). "" when it isn't one of that site's pages."""
    hosts, page = SOCIAL_SITES[kind]
    said = said.strip()
    if re.match(rf"(?:https?://)?(?:[\w-]+\.)*(?:{hosts})/\S+$", said, re.I) or (kind == "other" and re.fullmatch(rf"(?:https?://)?{hosts}/?", said)):
        return re.sub(r"^(?:https?://)?", "https://", said, flags=re.I)[:500]
    name = re.fullmatch(r"@?([A-Za-z0-9_.\-]{2,60})", said)
    return page.format(name.group(1)) if page and name else ""


def _preview(html: str) -> dict:
    """The name, words, followers and picture in a page's own share preview. {} when it only shows a login screen."""
    import html as H
    from .brand_source import _attr
    meta = {}
    for tag in re.findall(r"<meta\b[^>]*>", html, re.I):
        meta.setdefault((_attr(tag, "property") or _attr(tag, "name")).lower(), H.unescape(_attr(tag, "content")))
    title = " ".join(meta.get("og:title", "").split())
    if not title or _WALL.search(title):
        return {}
    name = re.split(r"\s\(@|\s[|•]\s|\s-\sYouTube$", title)[0].strip()[:120]
    words = " ".join(meta.get("og:description", "").split())
    followers = re.search(_COUNT + r"(?:followers|subscribers)", words, re.I)
    posts = re.search(_COUNT + r"posts", words, re.I)
    about = re.split(r"talking about this\.|followers on LinkedIn\.", words)[-1].strip()
    if re.search(r"See (?:Instagram )?photos|\d followers", about, re.I):  # the site's words, not theirs
        about = ""
    return {"name": name, "about": about[:600], "followers": followers.group(1) if followers else "",
            "posts": posts.group(1) if posts else "", "picture": meta.get("og:image", "")}


def learn_social(db: Session, ws: User, kind: str, said: str) -> dict:
    """Keep one of the owner's social pages, with what its preview shows. `read` is False when the site shows us nothing."""
    from fastapi import HTTPException
    from . import providers as P
    from .brand import BadImage, save_upload
    url = social_link(kind, said)
    if not url:
        raise HTTPException(400, "That doesn't look like the right link. Open the page, copy its address and paste it here.")
    got, picture = {}, ""
    try:
        got = _preview(P.download(url, 5 * 1024 * 1024, "that page", timeout=12).decode("utf-8", errors="replace"))
        if got.get("picture", "").startswith("https://"):
            picture = save_upload(ws.id, P.download(got["picture"], 3 * 1024 * 1024, "that page", timeout=8))["path"]
    except P.ProviderError as e:
        if "(404)" in e.message and not got:
            raise HTTPException(400, "We couldn't find that page. Check the name or paste its link.")
    except BadImage:
        pass
    facts = {k: v for k, v in (("business", got.get("name")), ("offer", (got.get("about") or "")[:200])) if v}
    result = {"url": url, "read": bool(got), "facts": facts, "followers": got.get("followers", ""), "posts": got.get("posts", ""),
              "cover": picture}
    answers = ws.onboarding_answers or {}
    ws.onboarding_answers = {**answers, SOCIALS_KEY: {**(answers.get(SOCIALS_KEY) or {}), kind: result}}
    db.commit()
    return result


def socials(ws: User) -> dict:
    return (ws.onboarding_answers or {}).get(SOCIALS_KEY) or {}


def instagram(ws: User) -> str:
    """Their Instagram name: the page they gave at sign-up, else the link on their website. "" when neither says."""
    linked = (socials(ws).get("instagram") or {}).get("url") or ((get(ws) or {}).get("links") or {}).get("instagram") or ""
    m = re.search(r"instagram\.com/([A-Za-z0-9_.]{2,30})", linked)
    return m.group(1) if m else ""


def out(p: Optional[dict]) -> dict:
    """What the owner sees: found facts in plain labels, their pages, and what to fix. Never how it was read."""
    if not p:
        return {"known": False}
    labels = dict((k, label) for k, label, _ in SOCIAL)
    return {"known": True, "url": p.get("url", ""), "read_at": p.get("read_at", ""), "facts": p.get("facts") or {},
            "links": [{"key": k, "label": labels.get(k, k), "url": u} for k, u in (p.get("links") or {}).items()],
            "gaps": p.get("gaps") or []}


def learn_quietly(db: Session, ws: User, url: str) -> None:
    """The read of a link given at setup. A dead or odd link is simply skipped: setup never fails over it."""
    try:
        learn(db, ws, url)
    except Exception as e:  # noqa: BLE001 - a link we can't read is not an error the owner needs to see
        log.info("presence: skipped link for %s (%s)", ws.id, type(e).__name__)
        db.rollback()
