"""The words a new picture carries when the owner didn't type any, so every picture comes out as a finished ad.

AIMVA's pictures are for posts, ads and status updates, and a bare photo still needs a headline and a button before
it can go out. When the prompt names no words, a short headline and a button are written from the idea and the
brand, in the idea's own language, and typeset by app/text_layers.py. Nothing is invented: no price, discount, date
or claim that the owner didn't give. Without an AI writer, the brand's own name and tagline stand in.
"""
import json
import re
from typing import Callable, Optional

# Prompts for pictures that aren't ads by themselves: a page photo, a background, a logo. Those stay word-free.
NOT_AN_AD = re.compile(r"\b(?:no|without) (?:text|words|lettering|writing)\b|\bbackground\b|\bbackdrop\b|\btexture\b|"
                       r"\bpattern\b|\bwallpaper\b|\bwebsite\b|\bweb ?page\b|\blanding page\b|\bhero (?:image|photo)\b|"
                       r"\bicon\b|\blogo\b|\bmock-?up\b|\bclean (?:photo|shot)\b|\bplain (?:photo|picture|image)\b|"
                       r"\bstock (?:photo|image)\b|\bjust (?:the|a) (?:photo|picture|image)\b", re.I)

SYSTEM = (
    "You write the words printed on an Indian small business's ad picture. Reply with JSON only: "
    '{"options": [{"kicker": "", "headline": "", "button": ""}]}, with three different options, the strongest first: the one '
    'that makes the right customer stop and that a competitor could not print by changing the name. '
    "headline: at most 6 words, specific to the idea, about what the customer gets or feels, not praise. "
    "kicker: an optional 1 to 3 word label above it (the occasion, the service or the place), or empty. "
    "button: a 1 to 3 word call to action such as Book now, Order now, Call us, Visit today. "
    "Write in the same language and script as the idea; romanized Hindi or Telugu stays romanized. "
    "Never invent a price, discount, offer, date, number or claim that the idea and brand don't state. "
    "No hashtags, emojis, quotes or exclamation marks."
)


def _clean(s, words: int) -> str:
    s = re.sub(r"[\"“”#!]|[\U0001F300-\U0001FAFF]", "", str(s or "")).strip(" .,-–—:")
    s = re.sub(r"\s+", " ", s)
    return s if s and len(s.split()) <= words and len(s) <= 60 else ""


def _numbers(s: str) -> set:
    return set(re.findall(r"\d[\d,.]*", s or ""))


def from_writer(write: Callable[..., Optional[str]], idea: str, brand: str) -> Optional[dict]:
    try:
        text = write(f"Idea for the picture: {idea}\nBrand: {brand or 'not given'}", system=SYSTEM, max_tokens=300)
    except Exception:  # noqa: BLE001 - the brand's own words stand in
        return None
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    from .think import WORN
    options = data.get("options") if isinstance(data.get("options"), list) else [data]
    for o in options:
        if not isinstance(o, dict):
            continue
        headline, kicker, button = _clean(o.get("headline"), 7), _clean(o.get("kicker"), 3), _clean(o.get("button"), 3)
        if not headline or WORN.search(headline):
            continue
        if _numbers(f"{kicker} {headline}") - _numbers(f"{idea} {brand}"):
            continue  # a number the owner never gave (a price, a discount) is never printed
        return {"words": f"{kicker}: {headline}" if kicker else headline, "button": button}
    return None


def from_brand(name: str, tagline: str) -> Optional[dict]:
    name, tagline = _clean(name, 5), _clean(tagline, 9)
    if tagline:
        return {"words": f"{name}: {tagline}" if name and len(name.split()) <= 3 else tagline, "button": ""}
    if name:
        return {"words": name, "button": ""}
    return None


def write_words(write: Optional[Callable[..., Optional[str]]], idea: str, kit) -> Optional[dict]:
    """{"words": "kicker: headline" or "headline", "button": str} for a picture whose prompt gave no words, or None
    when it shouldn't carry any (a page photo, a background) or there's nothing true to say."""
    if NOT_AN_AD.search(idea or ""):
        return None
    name, tagline = getattr(kit, "name", "") or "", getattr(kit, "tagline", "") or ""
    brand = ", ".join(x for x in (name, tagline) if x)
    return (from_writer(write, idea, brand) if write else None) or from_brand(name, tagline)
