"""Default photos for pages whose owner hasn't added any (2026-11-27): four per kind of business (a hero and three
for the gallery), made with AIMVA's own picture engine and kept in app/stock. They are embedded in the page like the
owner's own photos, so published pages, exports and the editor all show them without another request.
The businesses in them are fictional: no words, logos or brand names."""
import base64
import re
from functools import lru_cache
from pathlib import Path

from .site_studio import preset_for

STOCK = Path(__file__).resolve().parent / "stock"


def stock_set(industry: str = "", business: str = "", page_type: str = "") -> str:
    if page_type == "real_estate" or re.search(r"real estate|realty|apartment|villa|plot|property|builder|homes\b",
                                               f"{industry} {business}".lower()):
        return "realestate"
    return preset_for(industry, business)


@lru_cache(maxsize=64)
def _uri(name: str) -> str:
    f = STOCK / f"{name}.webp"
    return "data:image/webp;base64," + base64.b64encode(f.read_bytes()).decode() if f.is_file() else ""


def default_media(industry: str = "", business: str = "", page_type: str = "", about: str = "", trade: str = "") -> dict:
    s = trade if (STOCK / f"{trade}-hero.webp").is_file() else stock_set(industry, business, page_type)
    if s == "general":  # "Laxmi & Sons" says nothing: what they sell does
        s = preset_for(about)
    if not (STOCK / f"{s}-hero.webp").is_file():  # none beats a stranger's shop
        return {"hero": "", "gallery": [], "logo": ""}
    names = _fitting(s, f"{industry} {business} {about}")
    if not names:
        return {"hero": "", "gallery": [], "logo": ""}
    return {"hero": _uri(f"{s}-{names[0]}"), "gallery": [g for g in (_uri(f"{s}-{n}") for n in names[1:]) if g], "logo": ""}


def _fitting(s: str, words: str) -> list:
    """The set's photos that show what this business does. A sofa shop with a washing machine on its page looks careless,
    so none is better than a wrong one: the page and posts then use drawings and colour."""
    if s == "realestate":  # architect's models we rendered (scripts/render), as a sample photo would pass for a home on sale
        sold = [n for n, pat in (("m4", r"flat|bhk|apartment|tower"), ("m2", r"villa|house|duplex|bungalow"), ("m3", r"plot|land\b|layout|acre")) if re.search(pat, words, re.I)]
        return ["m1", "m2", "m3", "m4"] if len(sold) != 1 else sold + (["m1"] if sold == ["m4"] else [])
    if s == "shop" and not re.search(r"kirana|grocer|provision|general store|super ?market|rice|dal\b|daily needs", words, re.I):
        return []  # they show rice, dal, oil and soap
    if s == "repairs":  # an air conditioner, and a toolbox by a washing machine
        return ["hero", "g1"] if _COOLING.search(words) else ["g1"] if re.search(r"washing machine|plumb|pipe|leak|electric|wiring", words, re.I) else []
    if s == "clinic" and not re.search(r"dent|teeth|tooth|smile|orthodon", words, re.I):
        return ["g2"]  # the other three show a dentist's chair
    if s == "fashion" and not re.search(r"sar[ei]+s?\b|silk|ethnic|handloom", words, re.I):
        return []  # both show sarees
    if s == "food" and re.search(r"pickle|biryani|sweets?\b|juice|pizza|burger|chicken|mutton|cater", words, re.I):
        return []  # idli, dosa, filter coffee
    if s == "education" and re.search(r"driving|danc|music|swim|cook", words, re.I):
        return []  # classrooms
    if s == "beauty" and re.search(r"mehn?di|henna", words, re.I):
        return ["g2"]  # the bride
    if s == "beauty" and _WOMEN.search(words):
        return ["g3", "g1", "g2"]  # a ladies' salon: the beauty hero shows a man's haircut, so lead with the women's floor
    return ["hero", "g1", "g2", "g3"]


_COOLING = re.compile(r"\bac\b|a/c|air[ -]?con|cooling|fridge|refrigerat|appliance", re.I)


def sample_names(trade: str, industry: str, words: str) -> list:
    """The default photos' names for a trade (app/plain_words.TRADES), best first; [] when there are none."""
    s = trade if (STOCK / f"{trade}-hero.webp").is_file() else stock_set(industry, words)
    if s == "realestate":  # a sample building would pass for one of their listings
        return []
    return [f"{s}-{n}" for n in _fitting(s, words) if (STOCK / f"{s}-{n}.webp").is_file()]


_WOMEN = re.compile(r"\b(?:ladies|lady|women|womens|women's|female|girls|bridal|brides?|parlou?r)\b", re.I)


# What each default set shows, for the page AI ("remove the classroom photo"). Keyed by set name.
SHOWS = {"education": "a classroom photo (students and a teacher)", "clinic": "a clinic photo (doctor and patient)",
         "beauty": "a salon photo (stylist and customer)", "food": "a food or restaurant photo",
         "fitness": "a gym or workout photo", "fashion": "a clothes shop photo", "bakery": "a cake photo",
         "repairs": "a home repair photo", "realestate": "a photo of homes or an apartment",
         "general": "a general business photo"}


@lru_cache(maxsize=1)
def _by_uri() -> dict:
    out = {}
    for f in STOCK.glob("*.webp"):
        kind, _, slot = f.stem.rpartition("-")
        out[_uri(f.stem)] = f"one of AIMVA's sample photos: {SHOWS.get(kind, 'a sample photo')}" + (
            " (the big top picture)" if slot == "hero" else "")
    return out


@lru_cache(maxsize=1)
def _names() -> dict:
    return {_uri(f.stem): f.stem for f in STOCK.glob("*.webp")}


def name_of(data_uri: str) -> str:
    """Which default photo this is ("food-g1"), or "" for the owner's own pictures."""
    return _names().get(data_uri, "")


def describe(data_uri: str) -> str:
    """A short description of a default photo, or "" for the owner's own pictures."""
    return _by_uri().get(data_uri, "")
