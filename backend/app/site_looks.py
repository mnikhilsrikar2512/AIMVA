"""Page looks: the visual finish laid over a generated page when it is served (owner 2026-11-30: glassmorphism,
claymorphism, minimalism, skeuomorphism "and similar", chosen by the backend).

Plain names for owners, never design jargon. One look per page, never mixed. Each look is a small block of CSS (plus a
few lines of script for the looks that need the page's own backgrounds to step aside); no fonts or pictures to
download, so a look costs a cheap phone nothing.

The backend picks the look (pick()):
1. each kind of business has a short list of looks that suit it (a clinic gets calm looks, a restaurant warm ones);
2. among those, the one fewest pages of the same kind already use, so neighbouring salons don't all look alike;
3. once a look has enough real visitors (MIN_VISITS) on pages of that kind, the look whose visitors fill the form
   most often wins most of the time (simple counts: leads / visits, no model). Looks owners switch TO count as votes.
Stored in the brief as "finish" (the brief's "look" is the template's own older setting). The owner can always change it in the editor; their pick is kept ("finish_by": "owner") and never re-picked.
"""
import random
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

# (id, name, hint)
LOOKS = [
    ("clean", "Clean", "Simple and airy. Thin lines, no clutter."),
    ("glass", "Glass", "Frosted see-through panels over soft colour."),
    ("soft", "Soft", "Puffy, rounded, friendly. Like soft clay."),
    ("classic", "Classic", "Real-feeling buttons and paper cards."),
    ("bold", "Bold", "Thick outlines and solid shadows. Hard to miss."),
    ("editorial", "Editorial", "Magazine feel: elegant headings, fine rules."),
    ("aurora", "Aurora", "Gentle colour glow behind the page."),
    ("flat", "Flat", "Solid colour blocks, no shadows. Crisp and quick."),
    ("retro", "Retro", "Glossy, bubbly early-2000s fun. For shops and cafes."),
]
LOOK_IDS = tuple(x[0] for x in LOOKS)

# Which looks suit which kind of business (playbook ids from app/quality.py; anything else uses "default").
FIT = {
    "healthcare": ("clean", "soft", "glass"),
    "real_estate": ("editorial", "glass", "clean", "classic"),
    "beauty": ("soft", "glass", "editorial", "aurora", "retro"),
    "restaurant": ("classic", "bold", "editorial", "soft", "retro"),
    "education": ("clean", "aurora", "soft", "bold"),
    "saas": ("clean", "glass", "aurora", "bold", "flat"),
    "services": ("clean", "classic", "editorial", "soft"),
    "fitness": ("bold", "clean", "aurora", "flat"),
    "retail": ("bold", "soft", "aurora", "clean", "flat", "retro"),
    "default": ("clean", "glass", "soft", "editorial", "aurora", "bold", "classic", "flat"),
}
MIN_VISITS = 150  # visitors on pages of one kind with one look before its form-fill rate is trusted
EXPLOIT = 0.7  # how often the best-converting look is picked once there is enough data (the rest keeps exploring)


def public() -> list:
    return [{"id": i, "name": n, "hint": h} for i, n, h in LOOKS]


def clean(v) -> Optional[str]:
    v = str(v or "").strip().lower()
    alias = {"minimal": "clean", "minimalism": "clean", "glassmorphism": "glass", "claymorphism": "soft", "clay": "soft",
             "skeuomorphism": "classic", "neobrutalism": "bold", "brutalism": "bold", "magazine": "editorial", "gradient": "aurora"}
    v = alias.get(v, v)
    return v if v in LOOK_IDS else None


def look_of(site) -> Optional[str]:
    return clean(((getattr(site, "brief", None) or {}).get("finish")))


def stats(db: Session, playbook: str) -> dict:
    """{look: {"pages": n, "visits": v, "leads": l, "owner_picks": k}} over every page of this kind of business."""
    from .models import Lead, Site
    out = {i: {"pages": 0, "visits": 0, "leads": 0, "owner_picks": 0} for i in LOOK_IDS}
    rows = db.execute(select(Site.slug, Site.brief, Site.visits)).all()
    slugs = {}
    for slug, brief, visits in rows:
        brief = brief or {}
        look = clean(brief.get("finish"))
        if not look or (brief.get("finish_kind") or "default") != playbook:
            continue
        o = out[look]
        o["pages"] += 1
        o["visits"] += int(visits or 0)
        o["owner_picks"] += 1 if brief.get("finish_by") == "owner" else 0
        slugs[slug] = look
    if slugs:
        for ref, n in db.execute(select(Lead.source_ref, func.count()).where(Lead.source == "website", Lead.source_ref.in_(list(slugs)))
                                 .group_by(Lead.source_ref)).all():
            out[slugs[ref]]["leads"] += int(n)
    return out


def pick(db: Session, playbook: str, rng: Optional[random.Random] = None) -> str:
    """The look for a new page of this kind of business (see the module notes)."""
    rng = rng or random
    kind = playbook if playbook in FIT else "default"
    options = list(FIT[kind])
    st = stats(db, kind)
    proven = [o for o in options if st[o]["visits"] >= MIN_VISITS]
    if len(proven) >= 2 and rng.random() < EXPLOIT:
        return max(proven, key=lambda o: (st[o]["leads"] + 1) / (st[o]["visits"] + 20))
    # Spread: the least-used suitable look, where looks owners chose by hand count as half a page less (a vote).
    least = min(st[o]["pages"] - 0.5 * st[o]["owner_picks"] for o in options)
    return rng.choice([o for o in options if st[o]["pages"] - 0.5 * st[o]["owner_picks"] == least])


# ---- the looks themselves --------------------------------------------------------------------------------------
# Selectors cover our templates and AI-written pages alike (the same families the motion kit uses).
# "tiles" and "cards" are the rows around them: a look on those turned the whole section dark and hid its heading.
_CARDS = ".f,.card,.plan,.t-feat,.hl,[class*=card]:not([class*=cards]),[class*=feature],[class*=service]:not(section),[class*=tile]:not([class*=tiles]),[class*=testimonial],[class*=review]"
_BTNS = "a.btn,.btn,button:not([class*=close]):not([aria-label]),[type=submit],a[class*=button],a[class*=cta]"
_FORM = "form[data-aimva-lead]"
_FIELDS = "input:not([type=hidden]):not([type=checkbox]):not([type=radio]),textarea,select"


def _css(look: str) -> str:
    c, b, f, i = _CARDS, _BTNS, _FORM, _FIELDS
    sel = lambda s, extra="": ",".join(x.strip() + extra for x in s.split(","))  # noqa: E731
    if look == "clean":
        return (f"{sel(c)}{{box-shadow:none!important;border:1px solid color-mix(in srgb,var(--am-fg,#0f172a) 10%,transparent)!important;border-radius:14px!important}}"
                f"{sel(b)}{{box-shadow:none!important;background-image:none!important;border-radius:10px!important}}"
                f"{f}{{box-shadow:none!important;border:1px solid color-mix(in srgb,var(--am-fg,#0f172a) 12%,transparent)!important;border-radius:16px!important}}"
                f"{sel(i)}{{border-radius:10px!important;box-shadow:none!important}}"
                "h1,h2{letter-spacing:-.02em}")
    if look == "glass":
        panel = ("background-color:rgba(255,255,255,.66)!important;-webkit-backdrop-filter:blur(14px) saturate(1.4);backdrop-filter:blur(14px) saturate(1.4);"
                 "border:1px solid rgba(255,255,255,.7)!important;border-radius:20px!important;"
                 # liquid-glass edge: a bright rim at the top-left and a soft inner glow
                 "box-shadow:inset 1px 1px 0 rgba(255,255,255,.9),inset -1px -1px 0 rgba(255,255,255,.25),inset 0 0 24px rgba(255,255,255,.35),0 10px 30px -12px rgba(15,23,42,.25)!important")
        dark = ("background-color:rgba(15,23,42,.58)!important;border-color:rgba(255,255,255,.14)!important")
        return (f"html.am-look-bg body{{background:radial-gradient(40% 50% at 12% 18%,color-mix(in srgb,var(--am-p,#6366f1) 30%,transparent),transparent 70%),"
                "radial-gradient(45% 55% at 88% 60%,color-mix(in srgb,var(--am-a,#f59e0b) 26%,transparent),transparent 70%),var(--am-bg,#fff) fixed!important}"
                f"{sel(c)},{f}{{{panel}}}"
                f"html.am-dark :is({c}),html.am-dark {f}{{{dark}}}"
                f"{sel(b)}{{border-radius:999px!important}}"
                f"{sel(i)}{{background:rgba(255,255,255,.75)!important;border-radius:12px!important}}"
                f"html.am-dark :is({i}){{background:rgba(15,23,42,.6)!important}}")
    if look == "soft":
        clay = ("border:0!important;border-radius:28px!important;background-color:color-mix(in srgb,var(--am-p,#6366f1) 6%,var(--am-bg,#fff))!important;"
                "box-shadow:0 18px 36px -18px color-mix(in srgb,var(--am-p,#6366f1) 45%,transparent),inset 6px 6px 14px rgba(255,255,255,.7),inset -6px -6px 14px rgba(0,0,0,.06)!important")
        return (f"{sel(c)},{f}{{{clay}}}"
                f"html.am-dark :is({c}),html.am-dark {f}{{box-shadow:0 18px 36px -18px rgba(0,0,0,.6),inset 4px 4px 10px rgba(255,255,255,.06),inset -4px -4px 10px rgba(0,0,0,.35)!important}}"
                f"{sel(b)}{{border-radius:999px!important;box-shadow:0 10px 20px -8px color-mix(in srgb,var(--am-p,#6366f1) 60%,transparent),inset 0 -3px 0 rgba(0,0,0,.15),inset 0 2px 0 rgba(255,255,255,.35)!important}}"
                f"{sel(i)}{{border-radius:16px!important;border-color:transparent!important;box-shadow:inset 3px 3px 8px rgba(0,0,0,.08),inset -3px -3px 8px rgba(255,255,255,.7)!important}}"
                "img{border-radius:22px}")
    if look == "classic":
        return (f"{sel(b)}{{background-image:linear-gradient(180deg,rgba(255,255,255,.28),rgba(0,0,0,.12))!important;border:1px solid rgba(0,0,0,.28)!important;"
                "border-radius:8px!important;box-shadow:inset 0 1px 0 rgba(255,255,255,.45),0 2px 4px rgba(0,0,0,.25)!important;text-shadow:0 -1px 0 rgba(0,0,0,.25)}"
                f"{sel(b, ':active')}{{box-shadow:inset 0 2px 5px rgba(0,0,0,.3)!important}}"
                f"{sel(c)},{f}{{border:1px solid rgba(0,0,0,.12)!important;border-radius:10px!important;box-shadow:inset 0 1px 0 rgba(255,255,255,.8),0 1px 2px rgba(0,0,0,.08),0 6px 14px -6px rgba(0,0,0,.2)!important}}"
                f"html:not(.am-dark) :is({c}),html:not(.am-dark) {f}{{background-color:#fffcf5!important}}"
                f"{sel(i)}{{border-radius:6px!important;box-shadow:inset 0 2px 3px rgba(0,0,0,.12)!important;border:1px solid rgba(0,0,0,.22)!important}}")
    if look == "bold":
        ink = "var(--am-fg,#0f172a)"
        return (f"{sel(c)},{f}{{border:2.5px solid {ink}!important;border-radius:8px!important;box-shadow:6px 6px 0 {ink}!important}}"
                f"{sel(b)}{{border:2.5px solid {ink}!important;border-radius:8px!important;box-shadow:4px 4px 0 {ink}!important;background-image:none!important;font-weight:800!important}}"
                f"{sel(b, ':hover')}{{transform:translate(-2px,-2px)!important;box-shadow:6px 6px 0 {ink}!important}}"
                f"{sel(i)}{{border:2px solid {ink}!important;border-radius:6px!important;box-shadow:none!important}}"
                "h1,h2{font-weight:900!important;letter-spacing:-.03em}")
    if look == "editorial":
        serif = "'Iowan Old Style','Palatino Linotype',Palatino,Georgia,'Noto Serif',serif"
        return (f"h1,h2,h3{{font-family:{serif}!important;font-weight:600!important;letter-spacing:-.01em}}"
                f"{sel(c)}{{box-shadow:none!important;border:0!important;border-top:1px solid color-mix(in srgb,var(--am-fg,#0f172a) 35%,transparent)!important;"
                "border-radius:0!important;background-color:transparent!important;padding-top:18px!important}"
                f"{f}{{box-shadow:none!important;border:1px solid color-mix(in srgb,var(--am-fg,#0f172a) 25%,transparent)!important;border-radius:2px!important}}"
                f"{sel(b)}{{border-radius:2px!important;box-shadow:none!important;background-image:none!important;letter-spacing:.04em}}"
                f"{sel(i)}{{border-radius:2px!important}}")
    if look == "aurora":
        return ("html.am-look-bg body{background:radial-gradient(60% 45% at 15% 0%,color-mix(in srgb,var(--am-p,#6366f1) 22%,transparent),transparent 70%),"
                "radial-gradient(50% 40% at 90% 30%,color-mix(in srgb,var(--am-a,#ec4899) 20%,transparent),transparent 70%),"
                "radial-gradient(60% 50% at 40% 100%,color-mix(in srgb,var(--am-p,#22d3ee) 16%,transparent),transparent 70%),var(--am-bg,#fff) fixed!important}"
                f"{sel(c)},{f}{{border-radius:20px!important;border:1px solid color-mix(in srgb,var(--am-p,#6366f1) 18%,transparent)!important;"
                "box-shadow:0 20px 40px -24px color-mix(in srgb,var(--am-p,#6366f1) 55%,transparent)!important}"
                # no gradient on buttons: an outline button would get a coloured fill under its coloured words
                f"{sel(b)}{{border-radius:999px!important;box-shadow:0 10px 24px -12px color-mix(in srgb,var(--am-p,#6366f1) 70%,transparent)!important}}")
    if look == "flat":
        return (f"{sel(c)},{f}{{box-shadow:none!important;border:0!important;border-radius:8px!important;background-color:color-mix(in srgb,var(--am-p,#6366f1) 7%,var(--am-bg,#fff))!important}}"
                f"{sel(b)}{{box-shadow:none!important;background-image:none!important;border:0!important;border-radius:6px!important}}"
                f"{sel(b, ':hover')}{{transform:none!important;filter:brightness(1.08)!important}}"
                f"{sel(i)}{{box-shadow:none!important;border-radius:6px!important;border:2px solid color-mix(in srgb,var(--am-fg,#0f172a) 12%,transparent)!important}}")
    if look == "retro":
        chrome = "linear-gradient(135deg,#fdfbff,#e6e9f5 40%,#fff 55%,#dfe4f2)"
        return (f"{sel(c)},{f}{{border-radius:22px!important;border:2px solid transparent!important;"
                f"background:linear-gradient(var(--am-bg,#fff),var(--am-bg,#fff)) padding-box,linear-gradient(120deg,#ff9ad5,#9ad0ff,#b9ffcf,#ffe59a) border-box!important;"
                "box-shadow:0 12px 26px -14px rgba(120,80,200,.45)!important}"
                f"{sel(b)}{{border-radius:999px!important;border:1px solid rgba(0,0,0,.15)!important;"
                "background-image:linear-gradient(180deg,rgba(255,255,255,.55),rgba(255,255,255,0) 50%,rgba(0,0,0,.08))!important;"
                "box-shadow:inset 0 2px 0 rgba(255,255,255,.7),0 6px 14px -6px rgba(0,0,0,.35)!important}"
                f"{sel(i)}{{border-radius:999px!important;background-image:{chrome}!important;border:1px solid rgba(0,0,0,.15)!important}}"
                f"html.am-dark :is({i}){{background-image:none!important}}"
                f"textarea{{border-radius:18px!important}}")
    return ""


# Glass and Aurora need the page's own flat section backgrounds to step aside so the glow shows through. Only plain
# backgrounds the same as the page's (or white) are cleared; photos, colour bands and the hero stay as they are.
_BG_JS = r"""<script data-aimva-look>(function(){var d=document,root=d.documentElement;
function rgb(c){var m=(c||'').match(/\d*\.?\d+/g);if(!m||m.length<3)return null;m=m.map(Number);if(/^color\(/.test(c)){var x=m.slice(0,3).map(function(v){return v*255});if(m.length>3)x.push(m[3]);return x}return m.slice(0,4)}
var bb=rgb(getComputedStyle(d.body).backgroundColor)||[255,255,255];
function same(c){return c&&(c.length<4||c[3]>0.05)&&Math.abs(c[0]-bb[0])+Math.abs(c[1]-bb[1])+Math.abs(c[2]-bb[2])<24||(c&&c[0]>247&&c[1]>247&&c[2]>247)}
[].slice.call(d.querySelectorAll('body>*,main>*,section,[data-aimva-section]')).forEach(function(s){var cs=getComputedStyle(s);
 if((cs.backgroundImage||'none')==='none'&&same(rgb(cs.backgroundColor))&&!s.matches('form,nav,header,[data-aimva-section=hero]'))s.style.backgroundColor='transparent'});
root.classList.add('am-look-bg')})();</script>"""


# Self-check, every look: after the look is on, any card or form whose words no longer stand out from what is behind
# them (WCAG 4.5:1) gets a solid panel in the colour that makes them readable. A look must never cost a lead.
_GUARD_JS = r"""<script data-aimva-look-check>(function(){var d=document;
function rgb(c){var m=(c||'').match(/\d*\.?\d+/g);if(!m||m.length<3)return null;m=m.map(Number);if(/^color\(/.test(c)){var x=m.slice(0,3).map(function(v){return v*255});if(m.length>3)x.push(m[3]);return x}return m.slice(0,4)}
function lum(c){var a=c.slice(0,3).map(function(v){v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)});return .2126*a[0]+.7152*a[1]+.0722*a[2]}
function bgOf(e){for(;e&&e.nodeType===1;e=e.parentElement){var cs=getComputedStyle(e);if((cs.backgroundImage||'').indexOf('url(')>=0)return null;var c=rgb(cs.backgroundColor);if(c&&(c.length<4||c[3]>0.5))return c}return rgb(getComputedStyle(d.body).backgroundColor)||[255,255,255]}
function ratio(a,b){var x=lum(a),y=lum(b);return(Math.max(x,y)+.05)/(Math.min(x,y)+.05)}
[].slice.call(d.querySelectorAll('__CARDS__,form[data-aimva-lead]')).forEach(function(k){
 [].slice.call(k.querySelectorAll('h2,h3,h4,p,li,label,span')).slice(0,6).some(function(t){if(!(t.textContent||'').trim())return false;
  var fc=rgb(getComputedStyle(t).color),bc=bgOf(t);if(!fc||!bc)return false;if(ratio(fc,bc)>=4.5)return false;
  var light=lum(fc)>0.4;k.style.setProperty('background-color',light?'#0f172a':'#ffffff','important');k.setAttribute('data-am-fixed','contrast');return true})})})();</script>"""


def layer(look: Optional[str]) -> str:
    look = clean(look)
    if not look:
        return ""
    # Every finish gives the form a frame, so its fields never touch that frame's edge.
    out = f'<style data-aimva-look="{look}">{_css(look)}{_FORM}{{padding:clamp(14px,3vw,22px)!important}}</style>'
    if look in ("glass", "aurora"):
        out += _BG_JS
    return out + _GUARD_JS.replace("__CARDS__", _CARDS)


def add_look(html: str, look: Optional[str]) -> str:
    """The look's styles go last in <body>, after the page's own, so they win; once per page."""
    import re
    piece = layer(look)
    if not piece or "data-aimva-look" in (html or ""):
        return html
    if re.search(r"</body\s*>", html, re.I):
        return re.sub(r"</body\s*>", lambda m: piece + m.group(0), html, count=1, flags=re.I)
    return html + piece
