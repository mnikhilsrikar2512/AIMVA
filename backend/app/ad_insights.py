"""What works in ads, learned from AIMVA's own campaigns, plus festival nudges and a legal look at competitors' ads.

Competitor ad libraries can't be used here: Google's Ads Transparency Center has no API (scraping breaks its terms) and
Meta's Ad Library API only returns political ads for India. AIMVA's own results are better anyway: they show cost per
lead, which no public ad library does. Only patterns are shared between customers (never words, names or numbers),
and only when at least MIN_OWNERS different businesses stand behind them, so nobody's ad can be traced back.
Meta ads are left out: Meta allows an advertiser's data to help that advertiser only (Developer Policies 10.7).
"""
import re
from datetime import date, timedelta
from typing import Optional
from urllib.parse import quote

from sqlalchemy import func, select, false
from sqlalchemy.orm import Session

from .models import Campaign, Lead, User, utcnow

MIN_OWNERS = 3   # different businesses behind a pattern before it's shared
MIN_ADS = 3      # ads on each side of a comparison
BETTER = 0.8     # a pattern counts when its cost per lead is at most 80% of the rest

# Pattern -> (test on the ad's words, tip for the writer)
PATTERNS = {
    "price": (r"₹|\brs\.?\s?\d|\bfrom\s+\d|\d+\s?/-", "state the price or a 'from' price up front"),
    "offer": (r"\d+\s?%|\boff\b|\bfree\b|\bdiscount|\boffer\b", "lead with a concrete offer"),
    "place": (r"📍|\bnear\b|\bin\s+[A-Z][a-z]+|\barea\b", "name the area or landmark"),
    "question": (r"\?", "open with a question to the customer"),
    "urgency": (r"\btoday\b|\blimited\b|\bonly\b|\blast\b|\bends?\b", "give a real reason to act now"),
    "proof": (r"\byears?\b|\bcustomers?\b|\bclients?\b|\breviews?\b|★|\brated\b", "show proof such as years in business"),
    "short": (None, "keep the headline under 30 characters"),
}

# Festivals worth an ad (dates of moving festivals are approximate: check them each year).
FESTIVALS = [
    ("2026-12-25", "Christmas"), ("2027-01-01", "New Year"), ("2027-01-14", "Sankranti / Pongal"),
    ("2027-01-26", "Republic Day"), ("2027-02-14", "Valentine's Day"), ("2027-03-10", "Eid al-Fitr"),
    ("2027-03-22", "Holi"), ("2027-04-07", "Ugadi / Gudi Padwa"), ("2027-04-14", "Vishu / Baisakhi"),
    ("2027-08-15", "Independence Day"), ("2027-08-17", "Raksha Bandhan"), ("2027-09-04", "Ganesh Chaturthi"),
    ("2027-09-12", "Onam"), ("2027-10-09", "Dussehra"), ("2027-10-29", "Diwali"), ("2027-12-25", "Christmas"),
]
FESTIVE = re.compile(r"diwali|deepavali|holi|eid|christmas|xmas|pongal|sankranti|onam|navratri|dussehra|durga|ganesh|"
                     r"rakhi|raksha|ugadi|new year|festive|festival", re.I)


def tags(headline: str, text: str) -> set:
    words = f"{headline}\n{text}"
    out = {k for k, (rx, _) in PATTERNS.items() if rx and re.search(rx, words, re.I if k != "place" else 0)}
    if headline and len(headline) < 30:
        out.add("short")
    return out


def _ads(db: Session, industry: str) -> list:
    """(owner, spend, leads, tags) for every campaign in this industry that has spent money, except on Meta (see top)."""
    if not industry:
        return []
    leads = (select(Lead.campaign_id, func.count(Lead.id).label("n")).where(Lead.campaign_id.is_not(None), Lead.is_test.is_(false()))
             .group_by(Lead.campaign_id).subquery())
    rows = db.execute(select(Campaign.user_id, Campaign.spend, Campaign.creative, func.coalesce(leads.c.n, 0))
                      .join(User, User.id == Campaign.user_id).outerjoin(leads, leads.c.campaign_id == Campaign.id)
                      .where(User.industry == industry, Campaign.spend > 0, Campaign.platform != "meta")).all()
    out = []
    for uid, spend, creative, n in rows:
        c = creative or {}
        if c.get("headline") or c.get("text"):
            out.append((uid, float(spend), int(n), tags(c.get("headline") or "", c.get("text") or "")))
    return out


def winning_patterns(db: Session, industry: str) -> list:
    """[(pattern, how much cheaper per lead, 0-1)], best first. Empty until there's enough data to be fair."""
    ads = _ads(db, industry)
    found = []
    for key in PATTERNS:
        yes = [a for a in ads if key in a[3]]
        no = [a for a in ads if key not in a[3]]
        if len(yes) < MIN_ADS or len(no) < MIN_ADS or len({a[0] for a in yes}) < MIN_OWNERS:
            continue
        ly, ln = sum(a[2] for a in yes), sum(a[2] for a in no)
        if not ly or not ln:
            continue
        ratio = (sum(a[1] for a in yes) / ly) / (sum(a[1] for a in no) / ln)
        if ratio <= BETTER:
            found.append((key, round(1 - ratio, 2)))
    return sorted(found, key=lambda f: -f[1])


def upcoming(today: Optional[date] = None, days: int = 21) -> list:
    """[(name, days away)] for festivals in the next `days` days."""
    today = today or date.today()
    out = []
    for d, name in FESTIVALS:
        gap = (date.fromisoformat(d) - today).days
        if 0 <= gap <= days:
            out.append((name, gap))
    return out


# Country of the business -> how to adapt a European reference (owner, 2026-12-20: India gets an Indian feel, the US an
# American one, the UK and EU need no change). Only tone, offers and imagery change; the structure stays.
EU_UK = {"GB", "IE", "DE", "FR", "NL", "ES", "IT", "SE", "BE", "PL", "PT", "AT", "DK", "FI", "GR", "CZ", "RO", "HU"}
FEEL = {"IN": "India: the way Indian customers talk and decide, rupee prices, local areas and landmarks, Indian festivals "
              "and family occasions, Indian people and places in any picture",
        "US": "the United States: the way American customers talk and decide, dollar prices, American neighborhoods, "
              "holidays and people in any picture"}
_PHONE = [("+91", "IN"), ("+1", "US"), ("+44", "GB"), ("+353", "IE"), ("+49", "DE"), ("+33", "FR"), ("+31", "NL"),
          ("+34", "ES"), ("+39", "IT")]


def business_country(db: Session, user: User) -> str:
    """Two-letter country of the business, from what it already told AIMVA (no extra question): the country its ads
    target, else its phone number's country code, else the install's time zone (India by default)."""
    from .config import settings
    c = db.scalar(select(Campaign).where(Campaign.user_id == user.id).order_by(Campaign.id.desc()))
    chosen = str(((c.targeting or {}).get("country") if c else "") or "").upper()[:2]
    if chosen:
        return chosen
    prof = dict((user.onboarding_answers or {}).get("profile") or {})
    phone = re.sub(r"[^\d+]", "", str(prof.get("phone") or getattr(user, "phone", "") or ""))
    for prefix, cc in sorted(_PHONE, key=lambda p: -len(p[0])):
        if phone.startswith(prefix):
            return cc
    return "IN" if settings.tz_offset_minutes == 330 else ""


def country_line(country: str) -> str:
    """How a writer should adapt a European reference to this business's country, or "" (UK/EU or unknown)."""
    feel = FEEL.get(country)
    return (f"These come from ads in Europe: keep what makes them work, but write for {feel}. Change only what needs "
            "changing to catch attention there.") if feel else ""


def reference(db: Session, user: Optional[User], industry: str) -> str:
    """What long-running ads for this trade in Europe do (app/ad_library.py), adapted to the business's country."""
    from . import ad_library
    pats = ad_library.patterns(industry)[:3]
    if not pats:
        return ""
    line = ("Ads for this kind of business that keep running for months tend to "
            + "; ".join(PATTERNS[k][1] for k, _ in pats) + ". Use these only where the facts allow; never invent prices or offers.")
    adapt = country_line(business_country(db, user)) if user else ""
    return f"{line} {adapt}".strip()


def picture_hint(db: Session, user: User) -> str:
    """For an ad picture: look and feel for the business's country, plus the reference's offer style. "" if nothing."""
    from .ad_history import picture_hint as own_pictures
    own = own_pictures(user)
    bits = [own] if own else []
    country = business_country(db, user)
    if country in FEEL:
        bits.append(f"the people, places and styling should feel natural to customers in {'India' if country == 'IN' else 'the United States'}")
    from . import ad_library
    pats = dict(winning_patterns(db, user.industry) or ad_library.patterns(user.industry))
    if "offer" in pats or "price" in pats:
        bits.append("leave clear space for an offer or price line")
    return "; ".join(bits)


def hint(db: Session, industry: str, today: Optional[date] = None, user: Optional[User] = None) -> str:
    """One line for an AI writer: what wins leads in this trade, and any festival coming up. "" when there's nothing.
    This business's own past ads come first (app/ad_history.py), then AIMVA's results across the trade; until there are
    enough, the European reference (adapted to the country) fills in."""
    from .ad_history import copy_hint
    own = copy_hint(user)
    bits = [own] if own else []
    pats = winning_patterns(db, industry)[:3]
    if pats:
        bits.append("In ads for this kind of business, the ones that got the cheapest leads "
                    + "; ".join(PATTERNS[k][1] for k, _ in pats) + ". Use these only where the facts allow; never invent prices or offers.")
    else:
        ref = reference(db, user, industry)
        if ref:
            bits.append(ref)
    fest = upcoming(today, 14)
    if fest:
        bits.append(f"{fest[0][0]} is {fest[0][1]} days away: a festive angle fits if the business has a real festive offer.")
    return " ".join(bits)


def peers_festive(db: Session, user: User, now=None, days: int = 7) -> int:
    """How many other businesses in the same trade started a festive ad in the last `days` days (0 if fewer than MIN_OWNERS)."""
    if not user.industry:
        return 0
    since = (now or utcnow()) - timedelta(days=days)
    rows = db.execute(select(Campaign.user_id, Campaign.name, Campaign.creative).join(User, User.id == Campaign.user_id)
                      .where(User.industry == user.industry, Campaign.user_id != user.id, Campaign.created_at >= since)).all()
    owners = {uid for uid, name, c in rows
              if FESTIVE.search(f"{name} {(c or {}).get('headline', '')} {(c or {}).get('text', '')}")}
    return len(owners) if len(owners) >= MIN_OWNERS else 0


def trend_line(db: Session, user: User, now=None) -> str:
    """A sentence for the nightly summary, or "". Festival a week or two out, plus what similar businesses are doing."""
    today = (now.date() if now else date.today())
    fest = [f for f in upcoming(today, 14) if f[1] >= 3]
    n = peers_festive(db, user, now)
    if fest and n:
        return f"{fest[0][0]} is in {fest[0][1]} days and {n} businesses like yours started festive ads this week."
    if fest:
        return f"{fest[0][0]} is in {fest[0][1]} days: a festive offer ad started now has time to learn."
    if n:
        return f"{n} businesses like yours started festive ads this week."
    return ""


def competitor_link(competitor: str) -> str:
    """Google's free ad library, opened on a competitor's website (or name) for India. The owner looks; we don't scrape."""
    c = (competitor or "").strip()
    domain = re.sub(r"^https?://(www\.)?", "", c).split("/")[0]
    if "." in domain and " " not in domain:
        return f"https://adstransparency.google.com/?region=IN&domain={quote(domain)}"
    return f"https://adstransparency.google.com/?region=IN&query={quote(c)}" if c else "https://adstransparency.google.com/?region=IN"
