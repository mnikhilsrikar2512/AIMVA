"""The ad details an owner didn't type, filled in so a new ad is ready to read instead of half blank (owner, 2027-01-02:
"auto fill these and let the user edit"). Made from the business, its trade and what the ad offers: no AI call, no cost.

Order: what the owner typed, then what their own past ads proved (app/ad_history.py), then the start values here.
The start values are a sensible first guess for the trade, not measured results, and every one can be changed on the ad.
"Shown to" (women or men), call backs and reaching more people are never guessed: those stay the owner's choice.
"""
import re

from .house_rules import trade_for

# trade -> (youngest, oldest, interests, button). Names are ones Meta's own list is likely to know; any it doesn't are
# left out at launch and said (meta_ads). Clinics get no interests: an ad must not suggest it knows about someone's health.
START = {
    "fitness": (18, 50, ["Physical fitness", "Gyms"], "Sign up"),
    "beauty": (18, 55, ["Beauty salons", "Cosmetics"], "Book now"),
    "restaurant": (18, 60, ["Restaurants", "Food"], "Book now"),
    "retail": (18, 60, ["Shopping"], "Get offer"),
    "education": (18, 55, ["Education"], "Sign up"),
    "services": (23, 65, ["Home improvement"], "Get quote"),
    "auto": (21, 65, ["Automobiles"], "Get offer"),
    "healthcare": (18, 65, [], "Book now"),
}
# what the ad itself is about: first, ahead of the trade's own
ABOUT = [
    (r"kick ?-?boxing|muay", ["Kickboxing", "Martial arts"]), (r"\bboxing", ["Boxing"]), (r"karate|taekwondo|martial|judo", ["Martial arts"]),
    (r"yoga", ["Yoga"]), (r"zumba", ["Zumba"]), (r"danc", ["Dance"]), (r"crossfit", ["CrossFit"]), (r"swim", ["Swimming"]),
    (r"bridal|wedding|bride", ["Weddings"]), (r"\bhair", ["Hairdressing"]), (r"biryani", ["Biryani"]), (r"\bcakes?\b|bakery", ["Cakes"]),
    (r"coffee|cafe|café", ["Coffee"]), (r"saree|sari\b", ["Sari"]), (r"jewel", ["Jewellery"]), (r"furniture|sofa", ["Furniture"]),
    (r"interior", ["Interior design"]), (r"\bcars?\b", ["Cars"]), (r"\bbikes?\b|motorcycle", ["Motorcycles"]),
]
MAX_INTERESTS = 4


def trade(offer: str, business: str, industry: str) -> str:
    """The trade this ad is for. "Services" on an account says little, so the business's own name is read before it."""
    known = industry if industry.strip().lower() not in ("", "services", "other") else ""
    return next((t for t in (trade_for("", known), trade_for(offer), trade_for(business), trade_for("", industry)) if t), "")


def audience(kind: str, offer: str) -> dict:
    """{age_min, age_max, interests} to start from, without anything that isn't known for this trade."""
    from . import meta_ads
    if kind == "real_estate" or any(re.search(p, offer, re.I) for p, _ in meta_ads._SPECIAL_WORDS):
        return {}  # Meta doesn't allow ages or interests on housing, job and money ads
    low, high, usual, _ = START.get(kind, (18, 65, [], ""))
    mine = [i for pattern, names in ABOUT if kind != "healthcare" and re.search(pattern, offer, re.I) for i in names]
    return {"age_min": low, "age_max": high, "interests": ", ".join(list(dict.fromkeys(mine + usual))[:MAX_INTERESTS])}


def button(kind: str, offer: str) -> str:
    if re.search(r"\btrial\b|\bdemo\b|\bjoin", offer, re.I):
        return "Sign up"
    return START.get(kind, (0, 0, [], ""))[3]


def headlines(main: str, have: list, offer: str, business: str, place: str) -> list:
    """Up to 4 other headlines: the writer's, or with none, plain ones that only say what is already true."""
    from .agents.launch import clip
    from .text_layers import script_of
    offer = re.split(r"[,.;:\n]", offer.strip())[0].strip()
    business = "" if business.lower().startswith("our ") else business  # no name given yet
    extra = []
    if offer and not have and not any(script_of(w) for w in offer.split()):  # their own language: no English around it
        named = business and business.lower() not in offer.lower()
        extra = [f"{offer} at {business}" if named else "", f"{offer} in {place}" if place and place.lower() not in offer.lower() else f"{offer} near you",
                 f"Ask us about our {offer}", f"{business}: {offer}" if named else "", f"New to {business}? Start here" if business else ""]
    out, seen = [], {main.strip().lower()}
    for h in [*have, *(e[:1].upper() + e[1:] for e in extra if e and len(e) <= 40)]:
        h = clip(h, 40)
        if h and h.lower() not in seen:
            seen.add(h.lower())
            out.append(h)
    return out[:4]
