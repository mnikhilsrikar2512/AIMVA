"""Looks for NEW pictures and videos: the "/" menu and the style button beside the prompt box.

Owner (2026-11-30): "they should be able to give what kind they need like animation, cinematic etc with a / before
them". One list serves both: `kinds` says where a look makes sense (a timelapse is a video thing). The words added
to the prompt are written for any engine and never name an artist, studio or film. They name what a viewer would see (light
rays through haze, a contact shadow) and not what 3D software calls it. Old ids stay so saved settings
and the admin's Advanced menu keep working. Add a look by adding a row.
"""
from typing import Optional

# (id, name, hint shown in the menu, words added to the prompt, kinds)
_ROWS = [
    ("photographic", "Realistic photo", "Looks like a real camera shot",
     "realistic professional photograph, natural light, true-to-life colours, sharp focus", ("image", "video")),
    ("cinematic", "Cinematic", "Movie look, dramatic light",
     "cinematic film still, one strong light from the side or behind with visible rays through light haze, bright edge light on the subject, rich colour grade, soft highlights, shallow depth of field, subtle film grain", ("image", "video")),
    ("animation", "3D animation", "Bright, rounded animated-film look",
     "3D animated feature film style, soft rounded shapes, expressive characters, warm colourful lighting, light glowing softly through skin and leaves, soft contact shadows", ("image", "video")),
    ("anime", "Anime", "Japanese anime, clean lines",
     "Japanese anime style, clean line art, cel shading, vivid colours", ("image", "video")),
    ("cartoon", "Cartoon", "Fun, simple 2D cartoon",
     "playful 2D cartoon, bold outlines, flat bright colours, simple friendly shapes", ("image", "video")),
    ("illustration", "Illustration", "Clean digital drawing",
     "clean modern digital illustration, vibrant colours, crisp shapes", ("image", "video")),
    ("3d_render", "3D render", "Smooth studio 3D",
     "polished 3D render, large soft studio light, materials that differ clearly (matte clay, satin plastic, clear glass, brushed metal), soft dark contact shadows where things touch, a faint reflection on the floor, a thin bright edge light", ("image", "video")),
    ("watercolor", "Watercolour", "Soft hand-painted look",
     "delicate watercolour painting on textured paper, soft washes and bleeding edges", ("image", "video")),
    ("sketch", "Pencil sketch", "Hand-drawn in pencil",
     "detailed graphite pencil sketch on white paper, hatching and shading", ("image", "video")),
    ("claymation", "Clay", "Handmade clay figures",
     "stop-motion clay animation look, everything sculpted from soft modelling clay, visible fingerprints, soft studio light", ("image", "video")),
    ("flat", "Flat design", "Simple shapes, solid colours",
     "flat vector design, simple geometric shapes, solid colours, no gradients", ("image", "video")),
    ("pixel_art", "Pixel art", "Retro video-game pixels",
     "pixel art, crisp square pixels, limited colour palette, retro 16-bit game look", ("image", "video")),
    ("wool_felt", "Wool felt", "Soft handmade felt figures",
     "needle-felted wool figures and sets, fuzzy fibre texture, handmade stop-motion feel, cosy soft light", ("image", "video")),
    ("low_poly", "Retro low-poly", "Chunky faceted 3D",
     "retro low-poly 3D, visible flat-shaded facets, simple geometry, bright clean colours", ("image", "video")),
    ("storybook", "Storybook", "Children's picture-book painting",
     "children's picture-book illustration, gouache and coloured pencil texture, warm gentle colours, whimsical", ("image", "video")),
    ("toy_bricks", "Toy bricks", "Built from plastic toy bricks",
     "everything built from generic interlocking plastic toy bricks, studs visible, glossy plastic, miniature toy world, no brand logos", ("image", "video")),
    ("minimal_product", "Product shot", "Clean studio product photo",
     "minimal commercial product photography, seamless background, soft even light, a small dark contact shadow under the product and a gentle wide one, fine surface texture visible", ("image", "video")),
    ("vintage", "Vintage", "Warm, faded retro film",
     "vintage 1970s film look, warm faded colours, soft grain, slight vignette", ("image", "video")),
    ("bw", "Black & white", "Timeless monochrome",
     "black and white, high contrast, rich tones", ("image", "video")),
    ("neon", "Neon", "Glowing lights, night mood",
     "neon glow that spills onto nearby surfaces, wet ground with coloured reflections, light haze, dark background, vivid pink and cyan light, futuristic night mood", ("image", "video")),
    ("slow_motion", "Slow motion", "Smooth, slowed-down action",
     "smooth slow motion, high frame rate, every movement graceful and clear", ("video",)),
    ("timelapse", "Timelapse", "Time speeds past",
     "timelapse, time passing quickly, moving light and clouds, steady camera", ("video",)),
    ("documentary", "Documentary", "Real, handheld, honest",
     "documentary style, natural available light, subtle handheld camera, real candid moments", ("video",)),
]

STYLES = [{"id": i, "name": n, "hint": h, "prompt": p, "kinds": list(k)} for i, n, h, p, k in _ROWS]
_BY_ID = {s["id"]: s for s in STYLES}
PRESETS = {s["id"]: s["prompt"] for s in STYLES}


def get(style_id: Optional[str]) -> Optional[dict]:
    return _BY_ID.get((style_id or "").strip().lstrip("/").lower())


def public(kind: str) -> list:
    """What the menu shows for pictures or videos: no prompt words (owners pick a look, not a recipe)."""
    return [{"id": s["id"], "name": s["name"], "hint": s["hint"]} for s in STYLES if kind in s["kinds"]]


def clean(v) -> Optional[str]:
    """The id to keep, or None. Empty means no look; an unknown one is refused with a plain message."""
    if v in (None, ""):
        return None
    s = get(v) if isinstance(v, str) else None
    if not s:
        raise ValueError("That style doesn't exist. Pick one from the list.")
    return s["id"]


def split_slash(prompt: str, kind: str) -> tuple:
    """(prompt without the command, style id or None). "/cinematic a chai stall at dusk" picks Cinematic even when
    the words arrive typed (from Home, a phone keyboard, an old screen). Only a known look counts: "/2 offer" stays."""
    import re
    m = re.match(r"\s*/([a-z0-9_&-]+)\b\s*", prompt or "", re.I)
    if not m:
        return prompt, None
    key = m.group(1).lower()
    s = get(key) or next((x for x in STYLES if x["name"].lower().replace(" ", "") == key.replace("-", "")), None)
    if not s or kind not in s["kinds"]:
        return prompt, None
    rest = prompt[m.end():].strip()
    return (rest or prompt), s["id"]
