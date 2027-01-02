"""Tags that help an ad get found: #hashtags for social posts and search words for search ads. Made from the business's own facts: no extra AI generation, so no extra cost.

People on Instagram follow and search tags like #HyderabadDentist or #KukatpallySalon, so a post carrying the
business's place and trade gets found by people nearby. Tags are: the business, place + trade, place, trade, and a
few common tags for the trade. At most MAX tags (Instagram allows 30; a handful reads better and isn't spammy).
"""
import re

MAX = 8

# trade words found in the industry -> (the trade word used in tags, common tags for it)
TRADES = [
    (r"dent", "Dentist", ["DentalCare", "SmileMakeover", "HealthyTeeth"]),
    (r"salon|beauty|hair|spa|makeup|bridal", "Salon", ["HairStyle", "BeautySalon", "BridalMakeup"]),
    (r"real ?estate|propert|realty|apartment|villa|plot|builder", "RealEstate", ["DreamHome", "NewLaunch", "FlatsForSale"]),
    (r"gym|fitness|yoga|workout", "Gym", ["FitnessGoals", "WorkoutMotivation", "HealthyLifestyle"]),
    (r"restaurant|cafe|food|bakery|kitchen|catering|biryani", "Food", ["Foodie", "FoodLovers", "IndianFood"]),
    (r"coach|tuition|academy|school|institute|class|education", "Classes", ["Learning", "StudyTips", "Education"]),
    (r"clinic|doctor|hospital|health|physio|derma|skin", "Clinic", ["HealthCare", "Wellness", "FamilyClinic"]),
    (r"cloth|fashion|boutique|saree|apparel", "Boutique", ["Fashion", "EthnicWear", "ShopLocal"]),
    (r"car|bike|auto|garage|service cent", "CarService", ["CarCare", "AutoService", "CarLovers"]),
    (r"interior|furniture|decor", "Interiors", ["InteriorDesign", "HomeDecor", "HomeInterior"]),
]


# Kept out of every tag and search word so ads stay inside ad platform rules: nothing that implies a person's health
# condition, money trouble, religion, caste, politics or other personal traits (personal-attribute rules), no
# promises of results, and nothing that sounds like a government scheme or an award the business never got.
BLOCKED = re.compile(
    r"diabet|obes|weight ?loss|fat ?loss|depress|anxiety|cancer|\bhiv\b|\baids\b|\bstd\b|infertil|\bivf\b|pregnan|abortion|erectile|"
    r"addict|rehab|debt|bankrupt|loan|credit|bad ?credit|caste|religio|hindu|muslim|christian|sikh|jain|dalit|"
    r"politic|\bbjp\b|congress|election|guarante|cure|miracle|100 ?%|cheapest|no ?1|number ?one|award|certified|"
    r"government|govt|sarkari|pradhan|yojana|modi|official", re.I)


def allowed(word: str) -> bool:
    return bool(word) and not BLOCKED.search(word)


def tag(*words) -> str:
    """'Sri Dental', 'care' -> '#SriDentalCare' (letters and digits only, Indian scripts kept)."""
    parts = re.findall(r"[^\W_]+", " ".join(str(w or "") for w in words).replace("'", "").replace("’", ""))
    return "#" + "".join(p[:1].upper() + p[1:] for p in parts) if parts else ""


# AIMVA's own trades (app/house_rules.py) said in a word TRADES above knows
_KNOWN = {"fitness": "gym", "beauty": "salon", "restaurant": "restaurant", "education": "coaching", "healthcare": "clinic",
          "real_estate": "real estate", "auto": "car", "retail": "", "services": ""}


def trade_words(kind: str, industry: str = "") -> str:
    """The industry to make tags from: the owner's own words when they name a trade, else the trade that was worked out."""
    if any(re.search(p, industry or "", re.I) for p, _, _ in TRADES):
        return industry
    said = (industry or "").replace("_", " ")
    return _KNOWN.get(kind, "") or ("" if said.strip().lower() in ("services", "other") else said)


def build(business: str = "", industry: str = "", place: str = "", about: str = "") -> list:
    """`about`: what this ad offers ("kickboxing"), so its own tag comes right after the business."""
    place = re.split(r"[,/|·-]", str(place or ""))[0].strip()
    trade, common = "", []
    for pattern, word, extra in TRADES:
        if re.search(pattern, str(industry or ""), re.I):
            trade, common = word, extra
            break
    if not trade and industry:
        trade = tag(industry)[1:][:30]
    out = []
    for t in (tag(business), tag(about), tag(about, place) if about and place else "", tag(place, trade) if place and trade else "", tag(place),
              tag(trade), *(tag(c) for c in common), "#ShopLocal"):
        if t and len(t) > 2 and allowed(t) and t.lower() not in [o.lower() for o in out]:
            out.append(t[:40])
    return out[:MAX]


def clean(tags) -> list:
    """What the owner typed ('#a b, #c') -> ['#a', '#b', '#c'], at most MAX."""
    words = tags if isinstance(tags, list) else re.split(r"[\s,]+", str(tags or ""))
    out = []
    for w in words:
        t = tag(str(w).lstrip("#"))
        if t and t.lower() not in [o.lower() for o in out]:
            out.append(t[:40])
    return out[:MAX]


def with_tags(text: str, tags) -> str:
    """The ad text with its hashtags on a last line (none added twice)."""
    tags = [t for t in clean(tags) if allowed(t) and t.lower() not in str(text or "").lower()]
    return f"{text}\n\n{' '.join(tags)}".strip() if tags else str(text or "")


SEARCH_WORD = {"Dentist": "dentist", "Salon": "salon", "RealEstate": "flats", "Gym": "gym", "Food": "restaurant",
               "Classes": "coaching classes", "Clinic": "clinic", "Boutique": "boutique", "CarService": "car service",
               "Interiors": "interior designer"}


def keywords(business: str = "", industry: str = "", place: str = "") -> list:
    """Search words people type, like 'dentist in kukatpally' or 'dentist near me' (for search ads)."""
    place = re.split(r"[,/|·-]", str(place or ""))[0].strip().lower()
    word = ""
    for pattern, trade, _ in TRADES:
        if re.search(pattern, str(industry or ""), re.I):
            word = SEARCH_WORD[trade]
            break
    word = word or str(industry or "").strip().lower()[:40]
    out = [f"{word} in {place}" if word and place else "", f"{word} near me" if word else "",
           f"best {word} in {place}" if word and place else "", f"{word} {place}" if word and place else "",
           str(business or "").strip().lower()[:60]]
    return [k for i, k in enumerate(out) if k and allowed(k) and k not in out[:i]][:MAX]


def fill(c, industry: str = "") -> None:
    """Give a campaign its hashtags and search words at launch when it has none yet. Done for the owner, never asked."""
    cr = dict(c.creative or {})
    business = str(c.name or "").split(" · ")[0]
    place = str((c.targeting or {}).get("locations") or "")
    if not cr.get("hashtags"):
        cr["hashtags"] = build(business, industry, place)
    if not cr.get("keywords"):
        cr["keywords"] = keywords(business, industry, place)
    c.creative = cr
