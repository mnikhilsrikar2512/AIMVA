"""What long-running ads in Europe say, from Meta's Ad Library API, as a reference for a trade before AIMVA has its own
results (owner, 2026-12-20).

Meta's Ad Library API returns ordinary business ads only when they were shown in the EU or UK (everywhere else it
returns political ads only), so the reference comes from there. Ads have no cost or lead figures in the library, so an
ad still running after LONG_RUN_DAYS stands for "it works": businesses don't keep paying for ads that bring nothing.
Only patterns are kept (ad_insights.PATTERNS: a price up front, a concrete offer, the area named...), never anyone's
words, names or pictures. The writer then adapts tone, offers and imagery to the business's own country
(ad_insights.country_line).

API only, no scraping. Needs META_AD_LIBRARY_TOKEN: a user token from a Meta account that finished identity
confirmation (facebook.com/ID) and accepted the Ad Library API terms (facebook.com/ads/library/api). Without it this
does nothing. Refreshed weekly per trade by the scheduler; reads come from a small file, never a live call.
"""
import json
import logging
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

import httpx

from .config import BASE_DIR, settings

log = logging.getLogger("aimva.ad_library")
CACHE = Path(os.getenv("AD_LIBRARY_CACHE") or BASE_DIR / "data" / "ad_library.json")
REFRESH = timedelta(days=7)
LONG_RUN_DAYS = 30
MIN_ADS = 12          # long-running ads needed before a trade's patterns are used
MIN_SHARE = 0.35      # a pattern counts when at least this share of long-running ads use it...
LIFT = 1.15           # ...and they use it more often than ads that stopped or are new
# Where the library has business ads: the EU's larger markets and the UK (English and other languages both fine,
# only the patterns are read).
COUNTRIES = ["GB", "IE", "DE", "FR", "NL", "ES", "IT", "SE", "BE", "PL"]
FIELDS = "ad_creative_bodies,ad_creative_link_titles,ad_delivery_start_time,ad_delivery_stop_time"
TIMEOUT = 30
PER_TICK = 5  # trades searched per scheduler tick, so one tick never waits long on Meta


def _load() -> dict:
    try:
        return json.loads(CACHE.read_text())
    except (OSError, ValueError):
        return {}


def _save(data: dict) -> None:
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(CACHE)


def search_word(industry: str) -> str:
    """The trade word to search the library for ("Dental clinic" -> "dentist")."""
    import re
    from .hashtags import SEARCH_WORD, TRADES
    for pattern, trade, _ in TRADES:
        if re.search(pattern, str(industry or ""), re.I):
            return SEARCH_WORD[trade]
    return str(industry or "").strip().lower()[:40]


def _days(start: str, stop: str, now: datetime) -> int:
    def parse(s):
        try:
            d = datetime.fromisoformat(str(s)[:10])
            return d.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    a, b = parse(start), parse(stop) if stop else now
    return (b - a).days if a and b else 0


def fetch(word: str, token: str, now: Optional[datetime] = None, pages: int = 3) -> list:
    """[(headline, text, days it has run, still running)] for business ads about `word` shown in the EU/UK."""
    now = now or datetime.now(timezone.utc)
    now = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    params = {"search_terms": word, "ad_type": "ALL", "ad_active_status": "ALL", "ad_reached_countries": json.dumps(COUNTRIES),
              "fields": FIELDS, "limit": 100, "access_token": token}
    url, out = f"{settings.meta_graph}/ads_archive", []
    for _ in range(pages):
        r = httpx.get(url, params=params, timeout=TIMEOUT)
        if r.status_code >= 400:
            log.warning("Ad Library search for %r refused: %s", word, r.text[:300])
            break
        body = r.json()
        for ad in body.get("data", []):
            title = " ".join(ad.get("ad_creative_link_titles") or [])[:200]
            text = " ".join(ad.get("ad_creative_bodies") or [])[:1000]
            if title or text:
                out.append((title, text, _days(ad.get("ad_delivery_start_time", ""), ad.get("ad_delivery_stop_time", ""), now),
                            not ad.get("ad_delivery_stop_time")))
        url, params = (body.get("paging") or {}).get("next"), {}
        if not url:
            break
    return out


def patterns_of(ads: list) -> list:
    """[(pattern, share of long-running ads using it)], best first. Empty when there are too few long-running ads."""
    from .ad_insights import PATTERNS, tags
    long = [tags(h, t) for h, t, days, _ in ads if days >= LONG_RUN_DAYS]
    rest = [tags(h, t) for h, t, days, _ in ads if days < LONG_RUN_DAYS]
    if len(long) < MIN_ADS:
        return []
    found = []
    for key in PATTERNS:
        share = sum(key in t for t in long) / len(long)
        base = (sum(key in t for t in rest) / len(rest)) if rest else 0
        if share >= MIN_SHARE and (not rest or share >= base * LIFT):
            found.append((key, round(share, 2)))
    return sorted(found, key=lambda f: -f[1])[:4]


def refresh(industries, now: Optional[datetime] = None) -> int:
    """Scheduler: search each trade at most once every REFRESH. Returns how many trades were searched."""
    token = settings.meta_ad_library_token
    if not token:
        return 0
    now = now or datetime.now(timezone.utc)
    now = now if now.tzinfo else now.replace(tzinfo=timezone.utc)
    data, done = _load(), 0
    for word in sorted({search_word(i) for i in industries if i}):
        if not word or done >= PER_TICK:
            continue
        seen = (data.get(word) or {}).get("at", 0)
        if time.time() - seen < REFRESH.total_seconds():
            continue
        try:
            ads = fetch(word, token, now)
        except (httpx.HTTPError, ValueError) as e:
            log.warning("Ad Library search for %r failed: %s", word, e)
            continue
        data[word] = {"at": time.time(), "ads": len(ads), "patterns": patterns_of(ads)}
        done += 1
    if done:
        _save(data)
    return done


def patterns(industry: str) -> list:
    """The saved reference patterns for a trade: [(pattern, share)] or []."""
    return [tuple(p) for p in (_load().get(search_word(industry)) or {}).get("patterns") or []]
