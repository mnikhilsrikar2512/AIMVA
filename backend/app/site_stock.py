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
    if page_type == "real_estate" or re.search(r"real estate|realty|apartment|villa|plot|property|builder|homes?\b",
                                               f"{industry} {business}".lower()):
        return "realestate"
    return preset_for(industry, business)


@lru_cache(maxsize=64)
def _uri(name: str) -> str:
    f = STOCK / f"{name}.webp"
    return "data:image/webp;base64," + base64.b64encode(f.read_bytes()).decode() if f.is_file() else ""


def default_media(industry: str = "", business: str = "", page_type: str = "") -> dict:
    s = stock_set(industry, business, page_type)
    if not (STOCK / f"{s}-hero.webp").is_file():  # no photos for this trade: none beats a stranger's shop
        return {"hero": "", "gallery": [], "logo": ""}
    return {"hero": _uri(f"{s}-hero"), "gallery": [g for g in (_uri(f"{s}-g{i}") for i in (1, 2, 3)) if g], "logo": ""}
