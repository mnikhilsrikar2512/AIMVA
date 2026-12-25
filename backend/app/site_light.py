"""One light over the whole page, and grounds made of something (owner, 2026-12-24: a list of 3D terms such as normal maps,
roughness, soft directional shadows, caustics and fractal trees, "use them in our generations meaningfully").

A generated page has flat blocks of the shop's colour. Here each block becomes a surface that suits the trade (cloth, brushed
metal, plaster) with one lamp at the top left: sun through a window, leaf shadows, light through water. Every shadow on the
page falls away from that same lamp. The heavy work is done once by scripts/make_light.py; a page carries two small grey
pictures (under 15 KB together), nothing runs or moves, and a phone paints them like any other background.

Words stay readable by construction: under white text the light only ever darkens the colour (multiply), under dark text it
lifts it (soft-light). A dark colour is lifted a little first, or its shade would not show; lit() stops where text would suffer.
"""
import base64
from functools import lru_cache
from pathlib import Path

LIGHT = Path(__file__).resolve().parent / "light"
# trade: what its walls are made of, then three lights; the page's ornament number picks one, so neighbours differ.
TRADES = {
    "fashion": ("weave", ("drape", "window", "lamp")),
    "repairs": ("brushed", ("beams", "lamp", "blinds")),
    "shop": ("paper", ("lamp", "branches", "blinds")),
    "food": ("plaster", ("fronds", "lamp", "window")),
    "bakery": ("paper", ("window", "lamp", "branches")),
    "beauty": ("grain", ("drape", "fronds", "water")),
    "fitness": ("rubber", ("beams", "blinds", "lamp")),
    "clinic": ("grain", ("water", "window", "lamp")),
    "education": ("slate", ("window", "branches", "lamp")),
    "realestate": ("concrete", ("window", "fronds", "blinds")),
}


@lru_cache(maxsize=None)
def _uri(name: str) -> str:
    return "data:image/webp;base64," + base64.b64encode((LIGHT / f"{name}.webp").read_bytes()).decode()


def _brighter(c: str, part: float) -> str:
    """The same colour under more light: every channel scaled up, so navy turns to a clearer blue and not to grey."""
    return "#" + "".join(f"{min(255, round(int(c[i:i + 2], 16) * (1 + part) + 24 * part)):02x}" for i in (1, 3, 5))


def lit(ink: str, mark: str) -> str:
    """The colour where the lamp falls on it: as light as white text (5:1) and the accent's large lettering (3:1) allow."""
    from .design_intel import HEX, contrast
    if not HEX.match(ink):
        return ink
    accent = mark if HEX.match(mark) and contrast(ink, mark) >= 3 else "#ffffff"
    for part in (.8, .65, .5, .35, .2, .1):
        c = _brighter(ink, part)
        if contrast(c, "#ffffff") >= 5 and contrast(c, accent) >= 3:
            return c
    return ink


def veil(mark: str, on_mark: str) -> int:
    """How much plain accent colour (in %) lies over its own surface, so dark text reads (4.5:1) in the deepest shade."""
    from .design_intel import HEX, contrast
    if not (HEX.match(mark) and HEX.match(on_mark)):
        return 40
    for part in (40, 55, 70, 85):
        c = "#"
        for i in (1, 3, 5):
            m = int(mark[i:i + 2], 16) / 255
            under = m * .7  # the deepest grain in any surface; then the darkest corner of any light, in soft light
            under -= .2 * under * (1 - under)
            c += f"{round((m * part + under * (100 - part)) / 100 * 255):02x}"
        if contrast(c, on_mark) >= 4.5:
            return part
    return 100


def css(trade: str, ornament: int, ink: str, mark: str, on_mark: str) -> str:
    """The page's surface and light, for the coloured grounds. "" for a trade with none."""
    if trade not in TRADES:
        return ""
    surface, lights = TRADES[trade]
    blend = "normal,multiply,multiply" if on_mark.lower() in ("#fff", "#ffffff") else "normal,soft-light,multiply"
    return (f':root{{--surface:url({_uri(surface)});--lamp:url({_uri(lights[ornament % 3])});--lit:{lit(ink, mark)};--lit2:color-mix(in srgb,var(--ink2) 72%,var(--lit))}}'
            + _CSS.replace("MARKBLEND", blend).replace("VEIL", f"{veil(mark, on_mark)}%"))


# Grounds, then what stands on them. A shadow is two: a tight dark one where things touch and a wide soft one down and to the right.
_CSS = """
.k :is(.on-ink,.on-deep){background-image:var(--lamp),var(--surface);background-size:cover,256px;background-blend-mode:multiply}
.k .on-ink{background-color:var(--lit)}.k .on-deep{background-color:var(--lit2)}
.k .on-mark{--veil:linear-gradient(color-mix(in srgb,var(--mark) VEIL,transparent) 0 0);background-image:var(--veil),var(--lamp),var(--surface);background-size:auto,cover,256px;background-blend-mode:MARKBLEND}
@media(min-width:901px){.k .on-ink.half:has(>.k-img){background-size:50% 100%,256px}}
.k .k-foot{background:none}
body:has(.k)>footer{background-color:var(--lit2);background-image:var(--lamp),var(--surface);background-size:cover,256px;background-blend-mode:multiply}
/* the usual page, for the trades and languages with no drawn one */
body:not(.s-clinic) :is(.moment,.tile),.band-in{background-image:var(--lamp),var(--surface);background-size:cover,256px;background-blend-mode:multiply}
.k{--drop:1px 2px 3px rgba(0,0,0,.2),10px 18px 36px -10px rgba(0,0,0,.42)}
.k .on-ink .k-fields,.k .on-mark .k-fields,.k .on-deep .k-fields{box-shadow:var(--drop)}.k .k-slip .k-fields{box-shadow:none}
.k .k-slip,.k .k-sign{box-shadow:var(--drop)}
.k .k-tiles{box-shadow:1px 2px 3px rgba(0,0,0,.14),10px 24px 44px -18px rgba(0,0,0,.42)}
.k .k-fan .k-card{border:6px solid #fff!important;box-shadow:var(--drop)!important;filter:brightness(calc(1 - var(--d)*.13))}
.k .k-door{box-shadow:inset 16px 0 22px -16px rgba(0,0,0,.55)}
.k .k-orn:not(.o-awning,.o-bunting,.o-drip){box-shadow:0 2px 6px rgba(0,0,0,.22);z-index:1}.k .k-orn:is(.o-awning,.o-bunting,.o-drip){filter:drop-shadow(1px 4px 4px rgba(0,0,0,.24));overflow:visible;z-index:1}
.k .k-orn.flip:not(.o-awning,.o-bunting,.o-drip){box-shadow:0 -2px 6px rgba(0,0,0,.22)}
.k .btn:not(.ghost){box-shadow:inset 0 1px 0 rgba(255,255,255,.34),inset 0 -2px 0 rgba(0,0,0,.14),1px 3px 8px -2px rgba(0,0,0,.4)!important}
.k .drawn .front,.k .k-stock .front{filter:drop-shadow(3px 2px 3px rgba(0,0,0,.34))}
@media(max-width:900px){.k .k-door{box-shadow:inset 0 14px 18px -16px rgba(0,0,0,.55)}.k .k-fan .k-card{border-width:4px!important}}
@media(forced-colors:active){.k :is(.on-ink,.on-deep,.on-mark),footer,.moment,.band-in,.tile{background-image:none!important}}
"""
