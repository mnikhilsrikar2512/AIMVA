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
    if s == "realestate" or not (STOCK / f"{s}-hero.webp").is_file():  # none beats a stranger's shop, or a home the owner doesn't sell
        return {"hero": "", "gallery": [], "logo": ""}
    names = ["hero", "g1", "g2", "g3"]
    if s == "repairs" and not _COOLING.search(f"{industry} {business} {about}"):
        names = ["g1"]  # the big photo shows an air conditioner: wrong for a plumber, so only the toolbox
    if s == "beauty" and _WOMEN.search(f"{industry} {business} {about}"):
        names = ["g3", "g1", "g2"]  # a ladies' salon: the beauty hero shows a man's haircut, so lead with the women's floor
    return {"hero": _uri(f"{s}-{names[0]}"), "gallery": [g for g in (_uri(f"{s}-{n}") for n in names[1:]) if g], "logo": ""}


_COOLING = re.compile(r"\bac\b|a/c|air[ -]?con|cooling|fridge|refrigerat|appliance", re.I)


def sample_names(trade: str, industry: str, words: str) -> list:
    """The default photos' names for a trade (app/plain_words.TRADES), best first; [] when there are none."""
    s = trade if (STOCK / f"{trade}-hero.webp").is_file() else stock_set(industry, words)
    if s == "realestate":  # a sample building would pass for one of their listings
        return []
    names = (["g3", "g2", "g1"] if s == "beauty" and _WOMEN.search(words) else
             ["g1"] if s == "repairs" and not _COOLING.search(words) else ["hero", "g1", "g2", "g3"])
    return [f"{s}-{n}" for n in names if (STOCK / f"{s}-{n}.webp").is_file()]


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


def describe(data_uri: str) -> str:
    """A short description of a default photo, or "" for the owner's own pictures."""
    return _by_uri().get(data_uri, "")
