"""House rules added to every picture, video and ad-text request, so the first result is one the owner can use.

Owner, 2026-12-18: "a set of instructions in the backend which will make our generations better to satisfy the users
with the first result", then "add different rules for different business ... remaining should be learned while the
users use the product". Three layers, joined by mediator.enrich (app/mediator.py):
  1. BASE: what every good result needs, any business.
  2. TRADES: what works for that kind of business (matched from the request, else the account's industry).
  3. learned(): what owners keep asking to change (pictures, videos, ads), thumbs-down reasons, ad words they rewrote by
     hand and their ad with the cheapest leads, read from data AIMVA already stores, so it needs no new table.
"""
import re
import time
from collections import Counter

from . import mediator

BASE = {
    "image": ("Real professional photo for a local business ad: one clear subject, sharp focus, natural flattering light, "
              "people, places and products that fit this business and its customers (local look, right age, gender and "
              "dress), clean background with room for a headline, natural hands and faces, no watermark, no stray text."),
    "video": ("Open on a close-up or movement in the first second, never a posed portrait. One clear subject and setting "
              "that fit this business and its customers, steady smooth camera, bright natural light, natural hands and "
              "faces, no watermark, nobody talks to camera unless the lines are given (music and natural sound instead). "
              "Clean footage only: no words, letters, numbers, captions, logos, title cards or end cards anywhere (AIMVA "
              "adds the text afterwards), and keep one side of the frame calm and uncluttered for it. The picture stays "
              "full-frame to the last second, no blank panels or fades to white."),
    "copy": ("Lead with what the customer gets, in plain everyday words. Keep the business name, prices, discounts and dates "
             "exactly as given and never invent any. End with one clear action (call, WhatsApp or book). Short sentences a "
             "phone reader gets in 3 seconds. No hype like 'best ever' or 'guaranteed'."),
}

# trade: (keywords, look for pictures and videos, words for ad text). Keep each short.
TRADES = {
    "beauty": (("salon", "beauty", "makeup", "bridal", "spa", "parlour", "parlor", "hair", "nail", "mehndi", "skin"),
               "the finished look up close, glowing skin, a before-to-after reveal or the client's delighted mirror moment",
               "name the service and the occasion (wedding, festival, party); speak to how they will look and feel"),
    "restaurant": (("restaurant", "cafe", "café", "food", "bakery", "cake", "biryani", "kitchen", "dhaba", "sweets", "catering", "pizza"),
                   "the hero dish close up and steaming, rich true colours, hands serving or sharing, warm light",
                   "name the dish and the price or combo; add timing (tonight, this weekend) and delivery or table booking"),
    "retail": (("shop", "store", "boutique", "clothing", "fashion", "saree", "jewel", "footwear", "mobile", "electronics", "furniture", "grocery", "mart"),
               "the product as the hero, true colours and textures, a real person using or wearing it, the price easy to show",
               "name the product, the price or discount and stock or time limit; say where to buy or how to order"),
    "healthcare": (("clinic", "doctor", "dental", "dentist", "hospital", "physio", "eye", "skin clinic", "diagnostic", "pharmacy", "ayurved", "homeopath"),
                   "clean bright clinic, calm reassured patients, caring staff, no blood, needles or graphic medical detail",
                   "be calm and factual; never promise cures or results; name the treatment, the doctor's experience and how to book"),
    "fitness": (("gym", "fitness", "yoga", "zumba", "crossfit", "trainer", "dance", "martial"),
                "real people mid-workout, energy and motion, a friendly trainer, a bright clean space",
                "lead with the goal (lose weight, get strong, feel fit); name the trial or joining offer and timings"),
    "education": (("school", "coaching", "tuition", "academy", "institute", "classes", "course", "training", "college"),
                  "focused, happy students with a teacher, a real classroom or screen, results boards only if real",
                  "name the course, the exam or skill and the batch start date; offer a free demo class; never promise ranks"),
    "real_estate": (("real estate", "property", "flat", "apartment", "villa", "plot", "builder", "realty", "rent"),
                    "the property in golden-hour light, wide clean rooms, a family at home, the neighbourhood nearby",
                    "name the location, size, price range and possession date; offer a site visit"),
    "services": (("plumber", "electrician", "repair", "cleaning", "pest", "interior", "carpenter", "painter", "ac service", "laundry", "salon at home", "movers", "packers"),
                 "a uniformed professional at work in a real home, a clear before and after, tidy finished result",
                 "name the service, the area served and how fast you come; give a price or free inspection and a call or WhatsApp action"),
    "auto": (("car", "bike", "auto", "garage", "showroom", "tyre", "driving school", "two wheeler"),
             "the vehicle gleaming in natural light, a real owner, the workshop clean and organised",
             "name the model or service, the price or EMI and the offer end date; offer a test ride or service booking"),
    "events": (("wedding", "event", "photograph", "decor", "caterer", "banquet", "hall", "dj", "planner"),
               "real celebrations, joyful guests, rich decor, candid emotional moments",
               "name the occasion and what is included; mention dates filling up only if true; offer a call to check availability"),
    "travel": (("travel", "tour", "hotel", "resort", "homestay", "holiday", "trip"),
               "the place at its best, people relaxed and smiling, true colours, no fake skies",
               "name the place, nights and price per person, what is included and the booking deadline"),
    "finance": (("loan", "insurance", "finance", "tax", "accountant", "ca ", "invest", "bank"),
                "a calm, trusted adviser with a real family or shop owner, simple clean office, no cash piles",
                "plain, careful words; never promise returns or approval; name the service and offer a free consultation"),
    "pets": (("pet", "dog", "cat", "vet", "grooming"),
             "happy healthy animals with their owners, natural moments, clean clinic or groomed coat",
             "name the service and price; speak to the pet's comfort and the owner's peace of mind"),
}

_cache: dict = {}


def trade_for(idea: str = "", industry: str = "") -> str:
    for text in (idea, industry):
        t = f" {(text or '').lower()} "
        for key, (words, _look, _copy) in TRADES.items():
            if key.replace("_", " ") in t or any(w in t for w in words):
                return key
    return ""


def rules(kind: str, idea: str = "", industry: str = "") -> str:
    base = BASE.get(kind, "")
    trade = trade_for(idea, industry)
    if not base or not trade:
        return base
    _words, look, copy = TRADES[trade]
    return f"{base} For this kind of business: {copy if kind == 'copy' else look}."


def _norm(text: str) -> str:
    return re.sub(r"[^a-z ]", "", (text or "").lower()).strip()[:60]


# Owners ask for the same thing in many words ("too dark", "brighter pls"): each wish is counted once under one name.
WISHES = [(label, re.compile(rx, re.I)) for label, rx in (
    ("make it brighter", r"\bbright|\blighter\b|too dark|lighten"),
    ("make the words bigger and easier to read", r"\b(?:bigger|larger|readable|clearer)\b.{0,20}\b(?:text|words?|fonts?|letters?|headline)\b|"
                                                 r"\b(?:text|words?|fonts?|letters?|headline)\b.{0,20}\b(?:bigger|larger|small|readable|clearer)\b"),
    ("use fewer words", r"\bshort(?:er|en)?\b|\b(?:less|fewer) (?:text|words)\b|too long|too much text|\bcrisp\b"),
    ("make it feel more premium", r"premium|luxur|classy|elegant|\brich look"),
    ("keep it simple and uncluttered", r"\bsimpl|\bclean(?:er)?\b|clutter|minimal|too (?:busy|crowded)"),
    ("show Indian people and places", r"\bindian?\b.{0,20}\b(?:people|faces?|models?|look|family|girl|woman|women|man|men)\b|foreign(?:er)?\b|\bdesi\b"),
    ("make it look real, not made by a computer", r"realistic|more real|looks? (?:fake|ai)\b|natural"),
    ("show the product closer", r"\bclose(?:r|[- ]?up)\b|zoom in"),
    ("show the price when there is one", r"\b(?:add|show|mention|put|include|write)\b.{0,20}\b(?:price|rate|cost|fees?)\b"),
    ("name the area", r"\b(?:add|show|mention|put|include|write)\b.{0,20}\b(?:area|location|address|city)\b"),
    ("sound warmer and friendlier", r"\bwarm|friendl|casual|less formal"),
    ("sound more professional", r"professional|(?<!less )\bformal"))]


def wishes(ask: str) -> list:
    """The named wishes in a change request, else its own words."""
    found = [label for label, rx in WISHES if rx.search(ask or "")]
    return found or [w for w in [_norm(ask)] if w]


def _asks(db, kind: str) -> list:
    """(owner, what they typed, their industry) for the latest change requests of this kind."""
    from .models import Asset, MadeVersion, User
    if kind == "copy":
        rows = (db.query(MadeVersion.user_id, MadeVersion.request, User.industry).join(User, User.id == MadeVersion.user_id)
                .filter(MadeVersion.kind == "campaign", MadeVersion.request != "", MadeVersion.number > 1)  # 1 is the first ask, not a change
                .order_by(MadeVersion.id.desc()).limit(500).all())
        return [tuple(r) for r in rows]
    rows = (db.query(Asset.user_id, Asset.params, User.industry).join(User, User.id == Asset.user_id)
            .filter(Asset.kind == kind).order_by(Asset.id.desc()).limit(500).all())
    # videos keep the change request as "request", pictures as "instruction"
    return [(uid, (p or {}).get("request") or (p or {}).get("instruction") or "", ind) for uid, p, ind in rows]


def _own_words(db, user) -> str:
    """How this owner writes: their latest hand edits to AIMVA's ad words, and their ad with the cheapest leads."""
    from sqlalchemy import false, func, select
    from .ad_insights import BETTER
    from .models import Campaign, Lead, MadeVersion
    def said(creative):
        c = creative or {}
        return " / ".join(re.sub(r"\s+", " ", str(c.get(k) or ""))[:90].strip() for k in ("headline", "text") if c.get(k))
    out, last = [], {}
    rows = (db.query(MadeVersion).filter(MadeVersion.user_id == user.id, MadeVersion.kind == "campaign")
            .order_by(MadeVersion.id.desc()).limit(100).all())
    edits = []
    for v in reversed(rows):
        now = said((v.data or {}).get("creative"))
        if v.note == "Edited by hand" and now and last.get(v.ref_id) and now != last[v.ref_id]:
            edits.append(f"“{last[v.ref_id]}” became “{now}”")
        last[v.ref_id] = now
    if edits:
        out.append("The owner rewrote AIMVA's ad words by hand; write the way they do, but don't reuse the facts: " + "; ".join(edits[-2:]) + ".")
    ads = db.execute(select(Campaign.creative, Campaign.spend, func.count(Lead.id)).join(Lead, Lead.campaign_id == Campaign.id)
                     .where(Campaign.user_id == user.id, Campaign.spend > 0, Lead.is_test.is_(false()))
                     .group_by(Campaign.id)).all()
    ads = [(said(c), float(spend), n) for c, spend, n in ads if said(c)]
    if len(ads) > 1:
        best = min(ads, key=lambda a: a[1] / a[2])
        rest = [a for a in ads if a is not best]
        usual = sum(a[1] for a in rest) / sum(a[2] for a in rest)
        if best[2] >= 5 and best[1] / best[2] <= BETTER * usual:  # a few lucky leads prove nothing
            out.append(f"Their ad that brought the cheapest leads said: “{best[0]}”. Learn from its angle and tone; its prices and offers may be over.")
    return " ".join(out)


def learned(db, user, kind: str, idea: str = "") -> str:
    """What owners asked to change (pictures, videos and ads), marked down (thumbs-down reasons) or rewrote, as a short note.

    Two scopes: this owner's own repeats (2+), and the same trade across owners (3+ from 2+ owners; for ads only the named
    WISHES cross over, never an owner's own words). Cached 10 min."""
    if db is None or user is None or kind not in ("image", "video", "copy"):
        return ""
    trade = trade_for(idea, getattr(user, "industry", "")) or "any"
    key = (user.id, kind, trade)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < 600:
        return hit[1]
    from .models import Feedback
    from .routers.feedback import REASON_LABELS
    named = {label for label, _ in WISHES}
    mine, theirs, owners = Counter(), Counter(), {}
    for uid, typed, industry in _asks(db, kind):
        same_trade = (trade_for("", industry or "") or "any") == trade
        for ask in wishes(typed):
            if uid == user.id:
                mine[ask] += 1
            if same_trade and (kind != "copy" or ask in named):
                theirs[ask] += 1
                owners.setdefault(ask, set()).add(uid)
    downs = Counter(r for (r,) in db.query(Feedback.reason).filter(
        Feedback.user_id == user.id, Feedback.target_kind == kind, Feedback.rating < 0, Feedback.reason != "").limit(200))
    bits = [a for a, n in mine.most_common(3) if n >= 2]
    bits += [a for a, n in theirs.most_common(5) if n >= 3 and len(owners[a]) >= 2 and a not in bits][:3]
    note = ""
    if bits:
        note = "Owners like this one often ask to: " + "; ".join(bits) + ". Do that from the start."
    worst = [REASON_LABELS.get(r, r).lower() for r, n in downs.most_common(2) if n >= 2]
    if worst:
        note += f" Past results were marked down for: {', '.join(worst)}. Avoid that."
    if kind == "copy":
        note += " " + _own_words(db, user)
    _cache[key] = (time.time(), note.strip())
    return note.strip()


@mediator.register_enricher
def house_rules(db=None, user=None, kind: str = "", idea: str = "") -> str:
    text = rules(kind, idea, getattr(user, "industry", "") if user is not None else "")
    extra = learned(db, user, kind, idea)
    return f"{text} {extra}".strip()
