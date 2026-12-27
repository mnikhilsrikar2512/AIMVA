"""Studio pages: AIMVA's art-directed page design. The AI writes only the words (as JSON, checked against the brief);
the design comes from a preset made for the kind of business, so every page has a real type scale, a palette with
depth, varied section rhythm and one memorable device, instead of whatever CSS a writer improvises.

Presets (chosen from the industry): education, clinic, food, beauty, fitness, general. Each sets the palette, the
typefaces, a background texture and the hero's signature device. Nothing on the page is invented: numbers, prices,
reviews and contact details come only from the brief.
"""
import html as H
import json
import re
from typing import Optional

from .site_showcase import icon

E = H.escape

PRESETS = {
    # paper, ink (deep brand), ink2 (darker), mark (accent), pop (second accent), text, muted, card
    "education": {"paper": "#ECEFFA", "ink": "#1F2E78", "ink2": "#111A4A", "mark": "#FFD84D", "pop": "#E2553A",
                  "text": "#1E2340", "muted": "#596079", "card": "#FFFFFF",
                  "fonts": "Bricolage+Grotesque:opsz,wght@12..96,500;12..96,700;12..96,800&family=Instrument+Sans:wght@400;500;600",
                  "display": "'Bricolage Grotesque'", "body": "'Instrument Sans'", "radius": "18px", "texture": "graph"},
    "clinic": {"paper": "#E4F1EE", "ink": "#0F6F68", "ink2": "#08393A", "mark": "#9FE0D2", "pop": "#F4A65D",
               "text": "#10302F", "muted": "#4D6866", "card": "#FFFFFF",
               "fonts": "Fraunces:opsz,wght@9..144,500;9..144,650&family=Manrope:wght@400;500;700",
               "display": "'Fraunces'", "body": "'Manrope'", "radius": "28px", "texture": "rings"},
    "food": {"paper": "#FBEEDB", "ink": "#7A1F2B", "ink2": "#3E0D16", "mark": "#F2A900", "pop": "#2F6B3B",
             "text": "#2A1418", "muted": "#6E5458", "card": "#FFFFFF",
             "fonts": "Young+Serif&family=Work+Sans:wght@400;500;700",
             "display": "'Young Serif'", "body": "'Work Sans'", "radius": "22px", "texture": "leaf"},
    "beauty": {"paper": "#F2E6DF", "ink": "#1F3B2D", "ink2": "#11231A", "mark": "#D9B45A", "pop": "#E6C3B8",
               "text": "#1B241F", "muted": "#5D665F", "card": "#FFFFFF",
               "fonts": "Cormorant+Garamond:wght@500;600;700&family=Jost:wght@400;500;600",
               "display": "'Cormorant Garamond'", "body": "'Jost'", "radius": "999px", "texture": "arcs"},
    "fitness": {"paper": "#EAEAE2", "ink": "#1B1B3A", "ink2": "#0E0E22", "mark": "#FF5A1F", "pop": "#3D4BFF",
                "text": "#15152B", "muted": "#55556B", "card": "#FFFFFF",
                "fonts": "Barlow+Condensed:wght@700;800&family=Barlow:wght@400;500;600",
                "display": "'Barlow Condensed'", "body": "'Barlow'", "radius": "6px", "texture": "stripes"},
    "realestate": {"paper": "#F3EFE6", "ink": "#1E4D3A", "ink2": "#0F2A1F", "mark": "#C9A24A", "pop": "#7FA88E",
                   "text": "#1A2620", "muted": "#5A6660", "card": "#FFFFFF",
                   "fonts": "DM+Serif+Display&family=Inter:wght@400;500;600",
                   "display": "'DM Serif Display'", "body": "'Inter'", "radius": "14px", "texture": "dots"},
    "fashion": {"paper": "#FAF1F3", "ink": "#6B1F4F", "ink2": "#36102A", "mark": "#D4A017", "pop": "#C8553D",
                "text": "#2A1622", "muted": "#6E5866", "card": "#FFFFFF",
                "fonts": "Marcellus&family=Figtree:wght@400;500;700",
                "display": "'Marcellus'", "body": "'Figtree'", "radius": "4px", "texture": "arcs"},
    "bakery": {"paper": "#FFF3EC", "ink": "#8A3B52", "ink2": "#4A1D2B", "mark": "#F4B6A6", "pop": "#5B8C7B",
               "text": "#3A1F27", "muted": "#7A5C64", "card": "#FFFFFF",
               "fonts": "DynaPuff:wght@500;600&family=Nunito:wght@400;600;800",
               "display": "'DynaPuff'", "body": "'Nunito'", "radius": "26px", "texture": "dots"},
    "repairs": {"paper": "#EEF3F8", "ink": "#123C69", "ink2": "#0A2240", "mark": "#FF9F1C", "pop": "#2E8B8B",
                "text": "#14243A", "muted": "#53647A", "card": "#FFFFFF",
                "fonts": "Archivo:wght@600;700;800&family=IBM+Plex+Sans:wght@400;500;600",
                "display": "'Archivo'", "body": "'IBM Plex Sans'", "radius": "8px", "texture": "stripes"},
    "shop": {"paper": "#F1F6EA", "ink": "#2F5D2A", "ink2": "#183415", "mark": "#FFC83D", "pop": "#D9482B",
             "text": "#1D2B1A", "muted": "#586653", "card": "#FFFFFF",
             "fonts": "Baloo+2:wght@600;800&family=Mukta:wght@400;500;600",
             "display": "'Baloo 2'", "body": "'Mukta'", "radius": "12px", "texture": "graph"},
    "general": {"paper": "#EAEFF7", "ink": "#22356B", "ink2": "#141F40", "mark": "#F6B93B", "pop": "#2BB3A3",
                "text": "#1A2236", "muted": "#566079", "card": "#FFFFFF",
                "fonts": "Sora:wght@500;600;700&family=DM+Sans:wght@400;500;700",
                "display": "'Sora'", "body": "'DM Sans'", "radius": "16px", "texture": "dots"},
}

# Each trade gets its own page shape, not just colours: the hero's composition, how services are shown, and where
# the form sits (in the hero, or in its own booking section near the end).
STRUCTURE = {
    "education": {"hero": "split", "features": "rows",
                  "order": ["hero", "features", "moment", "gallery", "steps", "quotes", "prices", "faq", "book"]},
    "clinic": {"hero": "arch", "features": "cards",
               "order": ["hero", "features", "moment", "gallery", "quotes", "prices", "steps", "faq", "book"]},
    "food": {"hero": "fullbleed", "features": "menu",
             "order": ["hero", "features", "gallery", "moment", "quotes", "prices", "steps", "book", "faq"]},
    "beauty": {"hero": "portrait", "features": "service-menu",
               "order": ["hero", "features", "moment", "gallery", "quotes", "prices", "steps", "faq", "book"]},
    "fitness": {"hero": "poster", "features": "tiles",
                "order": ["hero", "features", "moment", "gallery", "prices", "quotes", "steps", "faq", "band"]},
    "realestate": {"hero": "fullbleed", "features": "cards",
                   "order": ["hero", "features", "gallery", "moment", "steps", "quotes", "prices", "faq", "book"]},
    "fashion": {"hero": "portrait", "features": "cards",
                "order": ["hero", "gallery", "features", "moment", "quotes", "prices", "steps", "faq", "book"]},
    "bakery": {"hero": "arch", "features": "menu",
               "order": ["hero", "gallery", "features", "steps", "moment", "quotes", "prices", "faq", "book"]},
    "repairs": {"hero": "split", "features": "tiles",
                "order": ["hero", "features", "steps", "moment", "gallery", "prices", "quotes", "faq", "book"]},
    "shop": {"hero": "poster", "features": "tiles",
             "order": ["hero", "features", "moment", "steps", "gallery", "prices", "quotes", "faq", "band"]},
    "general": {"hero": "sheet", "features": "rows",
                "order": ["hero", "moment", "features", "gallery", "quotes", "prices", "steps", "faq", "band"]},
}

# Every new page gets its own shape (owner, 2026-11-29: "the same structure with just the colour and context
# changed"). The trade's own shape is the first page; after that the hero, the services block and the order of the
# middle sections vary, never repeating a recent page. The shape is saved in the brief, so edits and rebuilds keep it.
HEROES = ["split", "arch", "fullbleed", "portrait", "poster", "sheet"]
FEATURE_KINDS = ["rows", "cards", "menu", "service-menu", "tiles"]
ORDER_MOVES = 4  # ways of ordering the middle sections


def shape_of(preset: str) -> str:
    s = STRUCTURE.get(preset, STRUCTURE["general"])
    return f"{s['hero']}/{s['features']}/0"


# Other shapes that suit the trade, so the first pages of two salons don't look alike. Every hero here leads with a photo.
ALSO = {
    "education": ["arch/cards/2", "portrait/tiles/0"], "clinic": ["split/rows/2", "portrait/service-menu/0"],
    "food": ["split/menu/1", "portrait/menu/1"], "beauty": ["arch/service-menu/1", "fullbleed/cards/0"],
    "fitness": ["fullbleed/tiles/2", "split/rows/0"], "realestate": ["split/cards/1", "arch/rows/0"],
    "fashion": ["fullbleed/tiles/1", "split/cards/1"], "bakery": ["split/cards/1", "portrait/menu/0"],
    "repairs": ["fullbleed/cards/2", "poster/rows/0"],
}
# Motion that suits the trade (app/site_motion.py): things to look at glide or turn; a page people open in a hurry stays calm.
MOTION = {
    "beauty": ("smooth", "carousel"), "food": ("carousel", "smooth"), "bakery": ("flip", "smooth"), "fashion": ("flip", "smooth"),
    "shop": ("flip", "calm"), "fitness": ("smooth", "flip"), "realestate": ("smooth", "carousel"), "education": ("calm", "smooth"),
}
# The kind of business the page finishes are grouped by (app/site_looks.py FIT).
LOOK_KIND = {"clinic": "healthcare", "food": "restaurant", "bakery": "restaurant", "fashion": "retail", "shop": "retail",
             "repairs": "services", "fitness": "fitness", "realestate": "real_estate"}


def preset_of(b) -> str:
    """The page design for a brief: the trade worked out at sign-up, else its words. "Laxmi & Sons" says nothing, so then what they sell."""
    if getattr(b, "trade", "") in PRESETS:
        return b.trade
    found = preset_for(b.industry, b.business)
    return found if found != "general" else preset_for(b.offer)


def motion_for(preset: str, seed: int, photos: int) -> str:
    fits = [m for m in MOTION.get(preset, ("calm",)) if m != "carousel" or photos >= 4]  # the ring needs four pictures
    return fits[seed % len(fits)]


def pick_shape(preset: str, recent: list, rng=None, seed: int = 0) -> str:
    """A shape for a new page: one of the trade's own first (by `seed`), then one unlike the recent pages (different hero and services)."""
    import random
    rng = rng or random.Random()
    used = {r for r in recent if r}
    own = [shape_of(preset), *ALSO.get(preset, [])]
    first = own[seed % len(own)]
    if first not in used:
        return first
    heroes_used = {r.split("/")[0] for r in used}
    feats_used = {r.split("/")[1] for r in used if r.count("/") == 2}
    heroes = [h for h in HEROES if h not in heroes_used] or HEROES
    feats = [f for f in FEATURE_KINDS if f not in feats_used] or FEATURE_KINDS
    for _ in range(20):
        s = f"{rng.choice(heroes)}/{rng.choice(feats)}/{rng.randrange(ORDER_MOVES)}"
        if s not in used:
            return s
    return f"{rng.choice(HEROES)}/{rng.choice(FEATURE_KINDS)}/{rng.randrange(ORDER_MOVES)}"


def layout_for(preset: str, shape: str = "") -> dict:
    base = STRUCTURE.get(preset, STRUCTURE["general"])
    parts = (shape or "").split("/")
    if len(parts) != 3 or parts[0] not in HEROES or parts[1] not in FEATURE_KINDS or not parts[2].isdigit():
        return base
    hero, feats, move = parts[0], parts[1], int(parts[2]) % ORDER_MOVES
    order = [x for x in base["order"] if x not in ("book", "band")]
    end = "band" if hero in ("sheet", "poster") else "book"  # the form is in the hero, or in its own section at the end
    middle = order[1:]
    if move == 1:    # pictures first, then what you offer
        middle = sorted(middle, key=lambda x: {"gallery": 0, "features": 1}.get(x, 2))
    elif move == 2:  # the promise, then how it works, before the details
        middle = sorted(middle, key=lambda x: {"moment": 0, "steps": 1, "features": 2}.get(x, 3))
    elif move == 3:  # prices and questions early for people ready to decide
        middle = sorted(middle, key=lambda x: {"features": 0, "prices": 1, "faq": 2}.get(x, 3))
    return {"hero": hero, "features": feats, "order": ["hero", *middle, end]}


_PRESET_WORDS = [
    ("realestate", r"real estate|realty|apartment|villa|plots?\b|property|properties|builder|homes\b|flats?\b|bhk"),
    ("education", r"coach|tuition|school|class|academy|institute|tutor|exam|jee|neet|learning|course|training centre"),
    ("clinic", r"dent|clinic|doctor|health|physio|hospital|skin|derma|eye|care|pharma|diagnostic|ayur|wellness"),
    ("food", r"cafe|café|restaurant|tiffin|food|kitchen|sweets|catering|cloud kitchen|biryani|dhaba|tea|coffee"),
    ("beauty", r"salon|spa|beauty|makeup|bridal|parlour|parlor|nail|hair"),
    ("fashion", r"saree|sari\b|boutique|fashion|cloth|garment|textile|tailor|kurti|lehenga|dress"),
    ("bakery", r"cakes?\b|baker|cupcake|pastr"),
    ("repairs", r"repair|plumb|electric|appliance|mechanic|pest control|carpent|service cent|\bac service|air condition"),
    ("shop", r"kirana|grocer|super ?market|general store|provision|daily needs"),
    ("fitness", r"gym|fitness|yoga|crossfit|sport|dance|martial|zumba|pilates|studio fit"),
]


def preset_for(industry: str, business: str = "") -> str:
    """The trade whose word comes first, so "Beauty and Wellness" is beauty, not clinic. Ties keep the list order."""
    text = f"{industry} {business}".lower()
    hits = [(m.start(), i, k) for i, (k, pat) in enumerate(_PRESET_WORDS) if (m := re.search(pat, text))]
    return min(hits)[2] if hits else "general"


# ---- copy -------------------------------------------------------------------------------------------------------
COPY_LIMITS = {"headline": 72, "subheadline": 190, "hero_note": 48, "statement": 120, "features_title": 60,
               "features_intro": 180, "steps_title": 50, "band_title": 70, "band_text": 170, "form_title": 44}


# What the strongest small-business sites in each trade put first, gathered from 2026 roundups of well-reviewed
# local-business sites (dental, tutoring, cafés, salons, gyms) and landing-page studies: one clear outcome headline,
# one main action, proof right under it, availability and price made visible, real photos, a consistent identity.
# These are content patterns for the writer, not anyone's design.
TRADE_PATTERNS = {
    "education": "Lead with the exam or class and the city. Make batch size, test rhythm, language and timings easy to "
                 "find, because parents compare those first. The offer is a no-pressure demo class.",
    "clinic": "Lead with the treatment or check-up and the area. Reassure (gentle, painless, clear costs) using only "
              "the facts given, and make opening hours and how to book obvious. Never make medical promises.",
    "food": "Lead with the signature dishes and the neighbourhood. Make hours, how to order (WhatsApp, pickup, delivery) "
            "and how fast it is easy to find. Describe food plainly and appetisingly, without superlatives.",
    "beauty": "Lead with the main services and the area. Make booking easy and timings clear; speak to the occasion "
              "(after work, weddings) using only the facts given.",
    "fitness": "Lead with the type of training and the area. Make the trial, timings and coaching style easy to find. "
               "Never promise body results.",
    "realestate": "Lead with the project or homes and the locality. Make approvals, location advantages and how to book "
                  "a site visit easy to find, using only the facts given. Never promise returns or prices not given.",
    "fashion": "Lead with what they sell and the occasion it is for. Make the area, timings and how to see the collection easy "
               "to find. Describe fabrics and styles only when the facts name them.",
    "bakery": "Lead with what is made to order and for which celebration. Make how to order, how early to order and pickup or "
              "delivery easy to find, using only the facts given.",
    "repairs": "Lead with the problem solved and the area covered. Make calling, what gets repaired and what happens after "
               "calling obvious. Never promise a time, price or guarantee not given.",
    "shop": "Lead with what people can buy and the neighbourhood. Make timings, delivery and how to order easy to find, using "
            "only the facts given.",
    "general": "Lead with what the customer gets and where. Make how to get started, timings and contact easy to find.",
}


def copy_prompt(b, playbook_rules: str = "", reference: str = "", preset: str = "") -> str:
    facts = {k: v for k, v in b.model_dump(include={"business", "industry", "audience", "offer", "headline", "subheadline",
                                                     "features", "about", "address", "location_line", "chips"}).items() if v}
    return (f"Write the words for a landing page in {b.language}. Facts: {json.dumps(facts, ensure_ascii=False)}. "
            "Return ONLY a JSON object with: " + ", ".join(f"{k} (max {n} chars)" for k, n in COPY_LIMITS.items())
            + ', features (one object {"title": max 40 chars, "text": max 130 chars} for each fact in features, in order), '
            'steps (exactly 3 objects {"title": max 34, "text": max 110}: send the form, hear back from the business, get the '
            'offer; mention no codes, vouchers, apps, payments or rules that aren\'t in the facts), '
            'proof (an object {"value": a number or short figure copied exactly from the facts, "label": max 60 chars} '
            "only if the facts contain a meaningful count such as a batch size, years or number of branches, never a time "
            "of day or a price; otherwise null). "
            "Voice: plain, specific, warm; sentence case; no exclamation marks; no clichés like 'unlock', 'elevate', "
            "'journey', 'world-class'. Never invent numbers, prices, awards, reviews, contact details or facts not given, "
            "and no claims nobody can check (best, premier, leading, No. 1). The headline names what the customer gets. "
            + TRADE_PATTERNS.get(preset or preset_for(b.industry, b.business), TRADE_PATTERNS["general"])
            + playbook_rules + (f"\n\nBackground from the business:\n{reference[:5000]}" if reference else ""))


def parse_copy(out: str, b) -> dict:
    """The writer's JSON, trimmed to the limits; anything malformed or not grounded in the brief is dropped."""
    m = re.search(r"\{.*\}", out or "", re.S)
    try:
        data = json.loads(m.group(0)) if m else {}
    except ValueError:
        data = {}
    if not isinstance(data, dict):
        data = {}
    c: dict = {k: str(data[k]).strip()[:n] for k, n in COPY_LIMITS.items() if isinstance(data.get(k), str) and data[k].strip()}
    feats = [f for f in data.get("features") or [] if isinstance(f, dict) and isinstance(f.get("title"), str) and f["title"].strip()]
    if feats:
        c["features"] = [{"title": f["title"].strip()[:40], "text": str(f.get("text") or "").strip()[:130]} for f in feats[:6]]
    steps = [s for s in data.get("steps") or [] if isinstance(s, dict) and isinstance(s.get("title"), str)]
    if len(steps) == 3:
        c["steps"] = [{"title": s["title"].strip()[:34], "text": str(s.get("text") or "").strip()[:110]} for s in steps]
    p = data.get("proof")
    if isinstance(p, dict) and str(p.get("value") or "").strip():
        value = str(p["value"]).strip()[:12]
        known = json.dumps(b.model_dump(), ensure_ascii=False).lower()
        clock = re.search(rf"{re.escape(value.lower())}\s*(?:am|pm|a\.m|p\.m|:\d|o'clock)", known)
        if value.lower() in known and not clock:  # a count the owner gave, never a made-up one or a time of day
            c["proof"] = {"value": value, "label": str(p.get("label") or "").strip()[:60]}
    return c


_KEEP_CAPITAL = re.compile(r"[A-Z]{2}|(?:English|Hindi|Telugu|Tamil|Kannada|Urdu|South|North|Indian|Chinese)\b")  # "AC repair", "English"


def default_copy(b) -> dict:
    """Words built from the brief alone, used when there's no writer or a field is missing."""
    feats = [x for x in b.features if x.strip()][:6]
    counts = [(re.search(r"\d[\d,]*\+?", f), f) for f in feats if not re.search(r"\d\s*(?:am|pm|a\.m|p\.m|:\d)|₹|rs\.?\s*\d|%|\d\s*(?:-\s*)?(?:&\s*\d\s*)?(?:bhk|bed|kg|ton|lit|ml|gm)|(?:class|std|grade|sem)\w*\s*\d", f, re.I)]  # "2 BHK flats" names a size, it isn't a figure to boast about
    num, num_fact = next(((m.group(0), f) for m, f in counts if m), ("", ""))
    headline = b.headline or (b.offer and f"{b.offer} at {b.business}") or b.business
    where = getattr(b, "location_line", "") or ""
    # Say what they do, for whom and where ("Haircuts, facials and bridal makeup for women in Kondapur"), not
    # "Glow Salon, Salon / beauty" (owner, 2026-12-17: the output must make sense to a customer).
    items = [f if i == 0 or _KEEP_CAPITAL.match(f) else f[0].lower() + f[1:] for i, f in enumerate(feats[:3]) if len(f) <= 40]
    what = ", ".join(items[:-1]) + f" and {items[-1]}" if len(items) >= 2 else ""
    sub = " ".join(x for x in [what or b.business, f"for {b.audience}" if b.audience else "", f"in {where}" if where else ""] if x)
    return {
        "headline": headline,
        "subheadline": b.subheadline or (sub + "." if (what or b.audience or where) else f"{b.business}, {b.industry}".strip(", ")),
        # the note above the headline never repeats it: the deal when the headline is something else, else the place
        "hero_note": (b.offer if b.offer and b.offer.strip(". ") not in headline else where) or "", "statement": "", "features_title": f"Why {b.business}", "features_intro": "",
        "features": [{"title": f, "text": ""} for f in feats], "steps_title": "How it works",
        "steps": [{"title": "Tell us what you need", "text": "Fill in the short form. It takes less than a minute."},
                  {"title": "Hear back quickly", "text": f"{b.business} gets back to you shortly."},
                  {"title": "Pick a time", "text": f"Choose a slot that suits you{(', and get ' + b.offer.rstrip('.').lower()) if b.offer and len(b.offer) < 40 else ''}."}],
        "band_title": b.offer or "Ready when you are", "band_text": b.subheadline or "",
        "form_title": b.form_title or b.cta, **({"proof": {"value": num, "label": num_fact}} if num else {}),
    }


# ---- page ------------------------------------------------------------------------------------------------------
TEXTURES = {
    "graph": "background-image:linear-gradient(var(--line) 1px,transparent 1px),linear-gradient(90deg,var(--line) 1px,transparent 1px);background-size:28px 28px",
    "rings": "background-image:repeating-radial-gradient(circle at 85% 20%,transparent 0 38px,var(--line) 38px 39px)",
    "leaf": "background-image:repeating-linear-gradient(115deg,transparent 0 22px,var(--line) 22px 23px)",
    "arcs": "background-image:radial-gradient(circle at 100% 0,transparent 0 140px,var(--line) 140px 141px,transparent 141px 220px,var(--line) 220px 221px,transparent 221px)",
    "stripes": "background-image:repeating-linear-gradient(-55deg,transparent 0 14px,var(--line) 14px 16px)",
    "dots": "background-image:radial-gradient(var(--line) 1.2px,transparent 1.6px);background-size:22px 22px",
}


def _fields(b, labels: dict) -> str:
    from .design_intel import AUTOFILL
    out = []
    for f in b.form_fields:
        req = " required" if f in ("name", "phone") or (f == "email" and "phone" not in b.form_fields) else ""
        label = labels.get(f, f.title())
        if f == "message":
            out.append(f'<label class="fld"><span>{E(label)}</span><textarea name="message" rows="3"></textarea></label>')
        else:
            typ = {"phone": "tel", "email": "email", "preferred_date": "date"}.get(f, "text")
            fill = f' autocomplete="{AUTOFILL[f]}"' if f in AUTOFILL else ""
            out.append(f'<label class="fld"><span>{E(label)}</span><input name="{f}" type="{typ}"{req}{fill}></label>')
    if b.contact_mode != "own_phone":
        out.append('<label class="cb"><input type="checkbox" name="callback" value="yes"> '
                   'Call me now: our assistant will ring you within a minute</label>')
    return "".join(out)


def _readable_ink(colour: str) -> str:
    """The owner's main colour, darkened just enough to carry white button text and to be read as text on the
    near-white page (WCAG 1.4.3, 4.5:1). A light logo colour (yellow, mint) as given made buttons unreadable."""
    import colorsys

    from .design_intel import HEX, contrast
    if not HEX.match(colour or ""):
        return PRESETS["general"]["ink"]
    h, light, s = colorsys.rgb_to_hls(*(int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    while contrast(colour, "#ffffff") < 5 and light > 0:  # a little over 4.5, for the tinted page and lighter mixes of it
        light -= 0.02  # only darker, same hue and strength: mixing in black turned a pale pink into grey-brown
        colour = "#" + "".join(f"{round(max(0, x) * 255):02x}" for x in colorsys.hls_to_rgb(h, max(0, light), s))
    return colour


def _accent(ink: str, mark: str, own: str, text: str) -> str:
    """The accent, lightened in its own hue until it shows on the main colour (3:1) and carries button text (4.5:1).
    A logo with one colour has no second one, so the trade's own accent stands in."""
    import colorsys

    from .design_intel import HEX, contrast
    if not HEX.match(mark or ""):
        return own
    hls = lambda c: colorsys.rgb_to_hls(*(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)))  # noqa: E731
    gap = abs(hls(ink)[0] - hls(mark)[0])
    if contrast(ink, mark) < 2 and (min(gap, 1 - gap) < 0.07 or hls(mark)[2] < 0.25):
        mark = own
    h, light, sat = hls(mark)
    while light < 0.95 and (contrast(ink, mark) < 3 or max(contrast(mark, text), contrast(mark, "#ffffff")) < 4.5):
        light += 0.02
        mark = "#" + "".join(f"{round(min(1, x) * 255):02x}" for x in colorsys.hls_to_rgb(h, min(1, light), sat))
    return mark


def _on(bg: str, dark: str) -> str:
    """White or the page's dark text on a coloured block, whichever reads (4.5:1)."""
    from .design_intel import HEX, contrast
    if not HEX.match(bg or ""):
        return "#ffffff"
    return "#ffffff" if contrast(bg, "#ffffff") >= 4.5 else dark


def _sign(p: dict) -> str:
    """Large lettering on the accent colour: the main colour when it reads there (3:1), else plain dark or white."""
    from .design_intel import HEX, contrast
    return p["ink"] if HEX.match(p["ink"]) and HEX.match(p["mark"]) and contrast(p["ink"], p["mark"]) >= 3 else p["on_mark"]


def render(b, slug: str, copy: dict, media: dict, preset: str, form_script: str, tracking: str, labels: dict,
           lang: str = "en", shape: str = "") -> str:
    p = PRESETS.get(preset, PRESETS["general"])
    if getattr(b, "palette", "auto") == "brand":
        main, second_colour = b.primary, b.accent
        if _on(main, "") != "#ffffff" and _on(second_colour, "") == "#ffffff":
            main, second_colour = second_colour, main  # a yellow and maroon logo: the maroon carries the text, the yellow stays yellow
        ink = _readable_ink(main)
        p = {**p, "ink": ink, "mark": _accent(ink, second_colour, p["mark"], p["text"]), "ink2": f"color-mix(in srgb,{ink} 62%,#000)",
             "paper": f"color-mix(in srgb,{ink} 4%,#fff)"}
    from . import site_craft, site_light
    drawn = site_craft.fits(b, preset, lang)  # a page drawn for this kind of shop
    p = {**p, **(site_craft.fonts(b, preset) if drawn else {}), "on_mark": _on(p["mark"], p["text"])}
    brand = f'<img class="logo" src="{E(media["logo"])}" alt="{E(b.business)}">' if media.get("logo") else f'<p class="brand">{E(b.business)}</p>'
    c = {**default_copy(b), **{k: v for k, v in copy.items() if v}}
    wa = re.sub(r"\D", "", b.whatsapp)
    second = (f'<a class="btn ghost" href="tel:{E(b.phone)}">Call {E(b.phone)}</a>' if b.shows_phone
              else f'<a class="btn ghost" href="https://wa.me/{wa}" target="_blank" rel="noopener">WhatsApp us</a>' if wa
              else '<a class="btn ghost" href="#contact">Request a call back</a>' if b.contact_mode != "own_phone" else "")
    facts = ([f"From {b.price_from}"] if getattr(b, "price_from", "") else []) + [f["title"] for f in c.get("features", [])]
    facts = facts[:3]
    hero_img = media.get("hero") or ""
    note = f'<p class="note"><mark>{E(c["hero_note"])}</mark></p>' if c.get("hero_note") else ""
    facts_html = f'<ul class="facts">{"".join(f"<li>{icon(x, 18)}<span>{E(x)}</span></li>" for x in facts)}</ul>' if facts else ""
    actions = f'<div class="actions"><a class="btn" href="#contact">{E(b.cta)}</a>{second}</div>'
    intro = f'{note}<h1>{E(c["headline"])}</h1><p class="lede">{E(c["subheadline"])}</p>{actions}{facts_html}'
    sheet = (f'<div class="sheet" id="contact"><h2>{E(c["form_title"])}</h2>'
             f'<form data-aimva-lead>{_fields(b, labels)}<button class="btn wide" type="submit">{E(b.cta)}</button></form>'
             '<p class="small">We only use your details to reply to you.</p></div>')
    pic = (lambda cls, prio=False: f'<figure class="{cls}"><img src="{E(hero_img)}" alt="{E(b.business)}"'
           + (' fetchpriority="high"' if prio else ' loading="lazy"') + ' decoding="async"></figure>') if hero_img else (lambda cls, prio=False: "")
    layout = layout_for(preset, shape)
    form_in_hero = layout["hero"] in ("sheet", "poster")
    if layout["hero"] == "arch":  # calm and centred; the photo sits under an arch with the next step floating on it
        hero = (f'<section class="hero hero-arch" data-aimva-section="hero"><div class="wrap center">{intro}</div>'
                + (f'<div class="wrap arch-stage">{pic("arch-pic", True)}<div class="float"><p>{E(c.get("hero_note") or b.offer or b.cta)}</p>'
                   f'<a class="btn" href="#contact">{E(b.cta)}</a></div></div>' if hero_img else "") + "</section>")
    elif layout["hero"] == "fullbleed":  # the food is the hero
        bg = f' style="--hero-img:url(&quot;{E(hero_img)}&quot;)"' if hero_img else ""
        hero = (f'<section class="hero hero-full{" has-pic" if hero_img else ""}" data-aimva-section="hero"{bg}>'
                f'<div class="wrap full-in">{intro}</div></section>')
    elif layout["hero"] == "split":  # copy beside a framed photo; the form waits in its own section further down
        hero = (f'<section class="hero hero-split" data-aimva-section="hero"><div class="wrap split-grid">'
                f'<div class="split-copy">{intro}</div>{pic("split-pic", True)}</div></section>')
    elif layout["hero"] == "portrait":  # a tall arched portrait beside elegant type
        hero = (f'<section class="hero hero-portrait" data-aimva-section="hero"><div class="wrap portrait-grid">'
                f'{pic("portrait-pic", True) or "<div class=portrait-pic art></div>"}<div class="portrait-copy">{intro}</div></div></section>')
    elif layout["hero"] == "poster":  # loud type across the page, then the photo and the form side by side
        hero = (f'<section class="hero hero-poster" data-aimva-section="hero"><div class="wrap">{note}<h1>{E(c["headline"])}</h1></div>'
                f'<div class="wrap poster-grid"><div>{pic("poster-pic", True)}<p class="lede">{E(c["subheadline"])}</p>{actions}</div>{sheet}</div></section>'
                + (f'<div class="marquee" aria-hidden="true"><div>{"".join(f"<span>{E(f["title"])}</span>" for f in c.get("features", []) * 4)}</div></div>'
                   if c.get("features") else ""))
    else:  # "sheet": text beside the form, photo below
        hero = (f'<section class="hero" data-aimva-section="hero"><div class="wrap hero-grid"><div class="hero-copy">{intro}</div>{sheet}</div>'
                + pic("hero-pic wrap", True) + "</section>")
    feats = c.get("features", [])
    head = f'<h2>{E(c["features_title"])}</h2>' + (f'<p class="intro">{E(c["features_intro"])}</p>' if c.get("features_intro") else "")
    kind = layout["features"]
    if not feats:
        features = ""
    elif kind == "cards":
        features = (f'<section class="feats feats-cards" data-aimva-section="features"><div class="wrap"><div class="center">{head}</div><div class="cards">'
                    + "".join(f'<div class="card"><span class="ic">{icon(f["title"], 24)}</span><h3>{E(f["title"])}</h3>'
                              + (f'<p>{E(f["text"])}</p>' if f.get("text") else "") + "</div>" for f in feats) + "</div></div></section>")
    elif kind in ("menu", "service-menu"):
        features = (f'<section class="feats feats-{kind}" data-aimva-section="features"><div class="wrap"><div class="center">{head}</div><ul class="menu">'
                    + "".join(f'<li><div class="mline"><h3>{E(f["title"])}</h3><span class="leader"></span><span class="mic">{icon(f["title"], 20)}</span></div>'
                              + (f'<p>{E(f["text"])}</p>' if f.get("text") else "") + "</li>" for f in feats) + "</ul></div></section>")
    elif kind == "tiles":
        features = (f'<section class="feats feats-tiles" data-aimva-section="features"><div class="wrap">{head}<div class="tiles">'
                    + "".join(f'<div class="tile"><span class="ic">{icon(f["title"], 30)}</span><h3>{E(f["title"])}</h3>'
                              + (f'<p>{E(f["text"])}</p>' if f.get("text") else "") + "</div>" for f in feats) + "</div></div></section>")
    else:
        rows = "".join(f'<li><span class="ic">{icon(f["title"], 22)}</span><div><h3>{E(f["title"])}</h3>'
                       + (f'<p>{E(f["text"])}</p>' if f.get("text") else "") + "</div></li>" for f in feats)
        features = (f'<section class="feats" data-aimva-section="features"><div class="wrap feats-grid"><div class="feats-head">{head}'
                    f'<a class="btn" href="#contact">{E(b.cta)}</a></div><ul class="rows">{rows}</ul></div></section>')
    book = "" if form_in_hero else (
        f'<section class="book" data-aimva-section="form"><div class="wrap book-grid"><div class="book-copy"><h2>{E(c["band_title"])}</h2>'
        + (f'<p>{E(c["band_text"])}</p>' if c.get("band_text") else "") + f'{facts_html}</div>{sheet}</div></section>')
    proof = c.get("proof")
    moment = ""
    if proof:
        moment = (f'<section class="moment" data-aimva-section="proof"><div class="wrap moment-grid"><p class="big">{E(proof["value"])}</p>'
                  f'<div><p class="moment-label">{E(proof["label"])}</p>'
                  + (f'<p class="moment-text">{E(c["statement"])}</p>' if c.get("statement") else "") + "</div></div></section>")
    elif c.get("statement"):
        moment = f'<section class="moment" data-aimva-section="statement"><div class="wrap"><p class="statement">{E(c["statement"])}</p></div></section>'
    gallery = ""
    if getattr(b, "motion", "") == "carousel" and hero_img and 0 < len(media.get("gallery") or []) < 4:
        media = {**media, "gallery": [hero_img, *media["gallery"]]}  # the turning gallery needs four pictures
    if media.get("gallery"):
        gallery = ('<section class="gallery" data-aimva-section="gallery"><div class="wrap"><h2>A look inside</h2><div class="pics">'
                   + "".join(f'<img src="{E(g)}" alt="{E(b.business)}" loading="lazy">' for g in media["gallery"][:6]) + "</div></div></section>")
    quotes = ""
    if b.testimonials:
        quotes = ('<section class="quotes" data-aimva-section="testimonials"><div class="wrap"><h2>What people say</h2><div class="qgrid">'
                  + "".join(f'<figure><blockquote>{E(t.quote)}</blockquote><figcaption>{E(t.name)}</figcaption></figure>' for t in b.testimonials)
                  + "</div></div></section>")
    prices = ""
    if b.pricing:
        prices = ('<section class="prices" data-aimva-section="pricing"><div class="wrap"><h2>Plans</h2><div class="pgrid">'
                  + "".join(f'<div class="plan{" hl" if x.highlight else ""}"><h3>{E(x.name)}</h3><p class="price">{E(x.price)}</p><ul>'
                            + "".join(f"<li>{E(i)}</li>" for i in x.features) + "</ul></div>" for x in b.pricing)
                  + "</div></div></section>")
    faq = ""
    if b.faqs:
        faq = ('<section class="faq" data-aimva-section="faq"><div class="wrap narrow"><h2>Questions</h2>'
               + "".join(f"<details><summary>{E(q.q)}</summary><p>{E(q.a)}</p></details>" for q in b.faqs) + "</div></section>")
    steps = ('<section class="steps" data-aimva-section="steps"><div class="wrap"><h2>' + E(c.get("steps_title") or "How it works")
             + '</h2><ol>' + "".join(f'<li><span class="n">{i}</span><h3>{E(s["title"])}</h3><p>{E(s["text"])}</p></li>'
                                     for i, s in enumerate(c["steps"], 1)) + "</ol></div></section>")
    band = (f'<section class="band" data-aimva-section="cta"><div class="wrap band-in"><div><h2>{E(c["band_title"])}</h2>'
            + (f'<p>{E(c["band_text"])}</p>' if c.get("band_text") else "")
            + f'</div><div class="actions"><a class="btn on-dark" href="#contact">{E(b.cta)}</a></div></div></section>')
    contact = [x for x in (E(b.address) if b.address else "",
                           f'<a href="tel:{E(b.phone)}">{E(b.phone)}</a>' if b.shows_phone else "",
                           f'<a href="https://wa.me/{wa}" target="_blank" rel="noopener">WhatsApp</a>' if wa else "",
                           f'<a href="mailto:{E(b.contact_email)}">{E(b.contact_email)}</a>' if b.contact_email else "") if x]
    footer = (f'<footer data-aimva-section="footer"><div class="wrap foot"><p class="brand">{E(b.business)}</p>'
              f'<p class="contact">{"".join(f"<span>{x}</span>" for x in contact)}</p></div></footer>')
    parts = {"hero": hero, "moment": moment, "features": features, "gallery": gallery, "quotes": quotes, "prices": prices,
             "steps": steps, "faq": faq, "band": band, "book": book}
    from .design_intel import FIELD_LINE
    main, craft_css, top = "".join(parts[k] for k in layout["order"]), "", b.cta
    if drawn:
        main, craft_css = site_craft.render(b, preset, c, media, _fields(b, labels), second, moment + quotes + prices + faq,
                                            bool(copy.get("subheadline") or b.subheadline), brand)
        top = site_craft.top_label(b, preset)
        craft_css = f":root{{--kd:{p['display']},Georgia,serif;--kb:{p['body']};--onmark:{p['on_mark']};--sign:{_sign(p)}}}" + craft_css
    light = site_light.css(preset, int(b.drawn[-1]) if drawn else 0, p["ink"], p["mark"], p["on_mark"])
    tex = TEXTURES[p["texture"]]
    css = f""":root{{--paper:{p['paper']};--ink:{p['ink']};--ink2:{p['ink2']};--mark:{p['mark']};--pop:{p['pop']};--text:{p['text']};
--muted:{p['muted']};--card:{p['card']};--r:{p['radius']};--line:color-mix(in srgb,var(--ink) 9%,transparent);--p:var(--ink);--a:var(--mark)}}
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font:400 1.0625rem/1.65 {p['body']},system-ui,sans-serif;color:var(--text);background:var(--paper);-webkit-font-smoothing:antialiased}}
h1,h2,h3,.big,.statement,.brand{{font-family:{p['display']},Georgia,serif;color:var(--ink2);letter-spacing:-.02em}}
img{{max-width:100%;display:block}}a{{color:inherit}}
.wrap{{width:min(1180px,100% - 40px);margin-inline:auto}}.narrow{{width:min(760px,100% - 40px)}}
header.top{{position:relative;z-index:2}}.top .wrap{{display:flex;justify-content:space-between;align-items:center;padding:22px 0}}
.brand{{font-size:1.35rem;font-weight:700}}.top .brand{{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden;overflow-wrap:break-word}}.top .btn{{white-space:nowrap;flex-shrink:0}}.logo{{max-height:46px;width:auto}}
.btn{{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:52px;padding:14px 26px;border-radius:min(var(--r),14px);
background:var(--ink);color:#fff;font-weight:600;text-decoration:none;border:2px solid var(--ink);cursor:pointer;font:inherit;font-weight:600}}
.btn.ghost{{background:transparent;color:var(--ink)}}.btn.wide{{width:100%}}
.btn.on-dark{{background:var(--mark);border-color:var(--mark);color:{p["on_mark"]}}}
.hero{{position:relative;padding:28px 0 96px;overflow:hidden}}.hero::before{{content:"";position:absolute;inset:0;{tex};
-webkit-mask-image:linear-gradient(180deg,#000 30%,transparent);mask-image:linear-gradient(180deg,#000 30%,transparent);z-index:-1}}
.hero-grid{{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(320px,.8fr);gap:56px;align-items:start;padding-top:40px}}
.note{{margin-bottom:22px;font-weight:600;color:var(--ink2)}}
.note mark{{--hl:color-mix(in srgb,var(--mark) 45%,transparent);background:linear-gradient(transparent 56%,var(--hl) 56%,var(--hl) 100%,transparent 100%) no-repeat 0 0/100% 100%;color:inherit;padding:0 4px}}
h1{{font-size:clamp(2.7rem,6.2vw,5.6rem);line-height:.98;font-weight:800;max-width:13ch}}
.lede{{font-size:clamp(1.1rem,1.5vw,1.3rem);color:var(--muted);max-width:52ch;margin:26px 0 34px}}
.actions{{display:flex;flex-wrap:wrap;gap:12px}}
.facts{{list-style:none;display:flex;flex-wrap:wrap;gap:10px 26px;margin-top:40px;color:var(--ink2);font-weight:600;font-size:.98rem}}
.facts li{{display:flex;align-items:center;gap:8px}}.facts svg{{color:var(--ink)}}
.hero-pic{{margin-top:56px}}.hero-pic img{{border-radius:min(var(--r),28px);aspect-ratio:21/9;object-fit:cover;width:100%;
box-shadow:0 40px 80px -40px color-mix(in srgb,var(--ink2) 55%,transparent);animation:rise 1.1s .35s cubic-bezier(.2,.7,.2,1) both}}
.sheet{{position:relative;background:var(--card);border-radius:min(var(--r),24px);padding:34px 30px 26px;
box-shadow:0 1px 0 color-mix(in srgb,var(--ink) 12%,transparent),0 30px 60px -30px color-mix(in srgb,var(--ink2) 45%,transparent)}}
.sheet h2{{font-size:1.6rem;line-height:1.15;margin-bottom:20px}}
.fld{{display:block;margin-bottom:14px}}.fld span{{display:block;font-size:.85rem;font-weight:600;color:var(--muted);margin-bottom:6px}}
.fld input,.fld textarea{{width:100%;font:inherit;font-size:1rem;padding:13px 14px;border:1.5px solid {FIELD_LINE};
border-radius:12px;background:var(--paper);color:var(--text)}}
.fld input:focus,.fld textarea:focus{{outline:2px solid var(--ink);border-color:var(--ink)}}
.cb{{display:flex;gap:10px;align-items:flex-start;font-size:.9rem;color:var(--muted);margin:4px 0 16px}}.cb input{{margin-top:4px;accent-color:var(--ink)}}
.small{{font-size:.8rem;color:var(--muted);margin-top:12px;text-align:center}}
.moment{{background:var(--ink2);color:#fff;padding:88px 0;position:relative;overflow:hidden}}
.moment::before{{content:"";position:absolute;inset:0;{tex};--line:rgba(255,255,255,.06)}}
.moment .wrap{{position:relative}}.moment-grid{{display:grid;grid-template-columns:auto 1fr;gap:48px;align-items:center}}
.big{{font-size:clamp(7rem,20vw,15rem);line-height:.8;font-weight:800;color:var(--mark);letter-spacing:-.05em}}
.moment-label{{font-family:{p['display']},serif;font-size:clamp(1.6rem,3vw,2.4rem);line-height:1.15;color:#fff;max-width:22ch}}
.moment-text{{color:rgba(255,255,255,.75);margin-top:14px;max-width:52ch}}
.statement{{font-size:clamp(1.9rem,4vw,3.2rem);line-height:1.12;color:#fff;max-width:24ch}}
.feats{{padding:112px 0}}.feats-grid{{display:grid;grid-template-columns:minmax(0,.8fr) minmax(0,1.2fr);gap:64px;align-items:start}}
.feats-head{{position:sticky;top:96px}}.feats-head h2,.steps h2,.quotes h2,.prices h2,.faq h2{{font-size:clamp(2rem,3.6vw,3rem);line-height:1.05}}
.feats-head p{{color:var(--muted);margin:18px 0 28px;max-width:40ch}}.feats-head h2+.btn{{margin-top:24px}}
.rows{{list-style:none}}.rows li{{display:grid;grid-template-columns:52px 1fr;gap:20px;padding:28px 0;border-top:1px solid color-mix(in srgb,var(--ink) 14%,transparent)}}
.rows li:last-child{{border-bottom:1px solid color-mix(in srgb,var(--ink) 14%,transparent)}}
.ic{{width:52px;height:52px;border-radius:50%;display:grid;place-items:center;background:color-mix(in srgb,var(--mark) 55%,#fff);color:var(--ink2)}}
.rows h3{{font-size:1.45rem;line-height:1.2;margin-bottom:6px}}.rows p{{color:var(--muted);max-width:56ch}}
.gallery{{padding:0 0 112px}}.gallery h2{{font-size:clamp(2rem,3.6vw,3rem);line-height:1.05;margin-bottom:32px}}.pics{{display:grid;grid-template-columns:1.5fr 1fr;grid-auto-rows:clamp(180px,22vw,290px);gap:14px}}.pics img{{width:100%;height:100%;object-fit:cover;border-radius:min(var(--r),20px)}}
.pics img:first-child{{grid-row:span 2}}.pics img:only-child{{grid-column:1/-1;object-position:50% 35%}}
.pics:has(>:is(img:nth-child(2),img:nth-child(4)):last-child){{grid-template-columns:1fr 1fr}}.pics:has(>:is(img:nth-child(2),img:nth-child(4)):last-child) img{{grid-area:auto}}
.quotes,.prices{{padding:0 0 112px}}.qgrid,.pgrid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:18px;margin-top:36px}}
.qgrid figure{{background:var(--card);padding:30px;border-radius:min(var(--r),20px)}}blockquote{{font-size:1.15rem;color:var(--ink2)}}figcaption{{margin-top:14px;color:var(--muted)}}
.plan{{background:var(--card);padding:30px;border-radius:min(var(--r),20px);border:1.5px solid color-mix(in srgb,var(--ink) 12%,transparent)}}.plan.hl{{border-color:var(--ink)}}
.price{{font-family:{p['display']},serif;font-size:2.2rem;color:var(--ink2);margin:6px 0 14px}}.plan ul{{padding-left:18px;color:var(--muted)}}
.faq{{padding:0 0 112px}}.faq details{{border-top:1px solid color-mix(in srgb,var(--ink) 14%,transparent);padding:20px 0}}.faq summary{{font-weight:600;font-size:1.1rem;cursor:pointer}}.faq details p{{color:var(--muted);margin-top:10px}}
.steps{{padding:0 0 112px}}.steps ol{{list-style:none;display:grid;grid-template-columns:repeat(3,1fr);gap:32px;margin-top:44px;counter-reset:s}}
.steps li{{position:relative;padding-top:26px;border-top:3px solid var(--ink)}}.n{{font-family:{p['display']},serif;font-size:3.2rem;line-height:1;color:var(--mark);font-weight:800;display:block;margin-bottom:12px;
-webkit-text-stroke:1.5px var(--ink2)}}.steps h3{{font-size:1.35rem;margin-bottom:6px}}.steps p{{color:var(--muted)}}
.band{{padding:0 0 96px}}.band-in{{background:var(--ink);color:#fff;border-radius:min(var(--r),32px);padding:56px clamp(28px,5vw,64px);display:flex;justify-content:space-between;
align-items:center;gap:32px;position:relative;overflow:hidden;isolation:isolate}}.band-in::before{{content:"";position:absolute;inset:0;{tex};--line:rgba(255,255,255,.08);z-index:-1}}
.band h2{{color:#fff;font-size:clamp(1.9rem,3.4vw,2.8rem);line-height:1.08;max-width:20ch}}.band p{{color:rgba(255,255,255,.8);margin-top:12px;max-width:50ch}}
footer{{border-top:1px solid color-mix(in srgb,var(--ink) 12%,transparent)}}.foot{{display:flex;justify-content:space-between;flex-wrap:wrap;gap:12px 32px;padding:32px 0}}
.foot .brand{{font-size:1.1rem}}.contact{{display:flex;flex-wrap:wrap;gap:6px 22px}}
.center{{text-align:center}}.center .lede,.center .intro{{margin-inline:auto}}.center .actions,.center .facts{{justify-content:center}}
.intro{{color:var(--muted);max-width:56ch;margin-top:14px}}
.hero-arch{{padding-bottom:0}}.hero-arch .center{{padding:56px 0 48px}}.hero-arch h1{{margin-inline:auto;max-width:16ch}}
.arch-stage{{position:relative;padding-bottom:40px}}.arch-pic img{{width:100%;aspect-ratio:16/8;object-fit:cover;border-radius:360px 360px 32px 32px}}
.float{{position:absolute;right:clamp(16px,5vw,64px);bottom:0;background:var(--card);border-radius:24px;padding:22px 24px;max-width:320px;
box-shadow:0 30px 60px -30px color-mix(in srgb,var(--ink2) 50%,transparent)}}.float p{{font-family:{p['display']},serif;font-size:1.25rem;color:var(--ink2);margin-bottom:14px;line-height:1.2}}
.feats-cards{{padding:112px 0}}.cards{{display:flex;flex-wrap:wrap;justify-content:center;gap:18px;margin-top:48px}}.cards .card{{flex:1 1 300px;max-width:380px}}
.card{{background:var(--card);border-radius:24px;padding:30px 28px;border:1px solid color-mix(in srgb,var(--ink) 10%,transparent)}}
.card:nth-child(even){{background:color-mix(in srgb,var(--mark) 22%,var(--card))}}.card .ic{{margin-bottom:18px}}.card h3{{font-size:1.4rem;margin-bottom:8px}}.card p{{color:var(--muted)}}
.s-clinic .moment{{background:color-mix(in srgb,var(--mark) 30%,var(--paper));color:var(--ink2)}}.s-clinic .moment::before{{--line:color-mix(in srgb,var(--ink) 10%,transparent)}}
.s-clinic .statement{{color:var(--ink2);margin-inline:auto;text-align:center}}
.hero-full{{min-height:min(88vh,760px);display:flex;align-items:flex-end;padding:0 0 72px;color:#fff;background:var(--ink2)}}
.hero-full.has-pic{{background:linear-gradient(90deg,color-mix(in srgb,var(--ink2) 72%,transparent),transparent 68%),linear-gradient(180deg,rgba(0,0,0,.05) 15%,color-mix(in srgb,var(--ink2) 92%,transparent) 82%),var(--hero-img) center/cover}}
.hero-full::before{{opacity:.5;--line:rgba(255,255,255,.08)}}.hero-full.has-pic::before{{display:none}}
.hero-full h1,.hero-full .lede,.hero-full .note,.hero-full .facts{{color:#fff}}.hero-full .lede{{color:rgba(255,255,255,.85)}}.hero-full .facts svg{{color:var(--mark)}}
.hero-full .btn{{background:var(--mark);border-color:var(--mark);color:var(--ink2)}}.hero-full .btn.ghost{{background:transparent;color:#fff;border-color:rgba(255,255,255,.6)}}
.hero-full .note mark{{color:var(--ink2)}}.full-in{{max-width:1180px}}.full-in h1{{max-width:14ch}}
.menu{{list-style:none;columns:2 340px;column-gap:72px;margin-top:52px}}.menu li{{break-inside:avoid;padding:18px 0}}
.mline{{display:flex;align-items:baseline;gap:12px}}.mline h3{{font-size:1.45rem;white-space:nowrap}}.leader{{flex:1;border-bottom:2px dotted color-mix(in srgb,var(--ink) 30%,transparent);transform:translateY(-6px)}}
.mic{{color:var(--mark)}}.menu p{{color:var(--muted);margin-top:6px;max-width:48ch}}.feats-menu,.feats-service-menu{{padding:112px 0}}
.feats-service-menu .menu{{columns:1;max-width:760px;margin-inline:auto}}.feats-service-menu .mline h3{{font-size:1.9rem}}.feats-service-menu .leader{{border-bottom:1px solid color-mix(in srgb,var(--mark) 70%,transparent)}}
.hero-split{{padding:40px 0 104px}}.split-grid{{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,.95fr);gap:64px;align-items:center}}
.split-pic{{position:relative;margin:0}}.split-pic::before{{content:"";position:absolute;inset:28px -18px -18px 28px;background:var(--mark);border-radius:var(--radius)}}
.split-pic img{{position:relative;width:100%;aspect-ratio:5/4;object-fit:cover;border-radius:var(--radius);box-shadow:0 30px 60px -30px rgba(0,0,0,.35)}}
.hero-portrait{{padding:24px 0 96px}}.portrait-grid{{display:grid;grid-template-columns:minmax(0,.85fr) minmax(0,1.15fr);gap:64px;align-items:center}}
.portrait-pic img,.portrait-pic[art]{{width:100%;aspect-ratio:4/5;object-fit:cover;border-radius:999px 999px 28px 28px;
background:linear-gradient(160deg,var(--ink),var(--ink2))}}.portrait-copy h1{{font-weight:600;font-size:clamp(3rem,6vw,5.6rem);line-height:.95}}
.s-beauty h1,.s-beauty h2,.s-beauty h3{{font-weight:600;letter-spacing:-.01em}}.s-beauty .btn{{border-radius:999px}}
.hero-poster{{padding:20px 0 0}}.hero-poster h1{{font-size:clamp(3.6rem,10.5vw,9.5rem);line-height:.86;max-width:none;text-transform:uppercase;letter-spacing:-.01em;margin-bottom:36px}}
.poster-grid{{display:grid;grid-template-columns:minmax(0,1.25fr) minmax(320px,.75fr);gap:40px;align-items:start;padding-bottom:72px}}
.poster-pic img{{width:100%;aspect-ratio:16/10;object-fit:cover;clip-path:polygon(0 0,100% 0,100% 86%,88% 100%,0 100%);border-radius:4px}}
.hero-poster .lede{{margin:24px 0 26px}}.s-fitness .btn{{background:var(--mark);border-color:var(--mark);color:{p['on_mark']};text-transform:uppercase;letter-spacing:.04em}}
.s-fitness .btn.ghost{{background:transparent;color:var(--ink2);border-color:var(--ink2)}}
.marquee{{background:var(--ink2);color:#fff;overflow:hidden;padding:18px 0;white-space:nowrap}}.marquee div{{display:inline-flex;gap:56px;animation:slide 30s linear infinite}}
.marquee span{{font-family:{p['display']},sans-serif;font-size:1.8rem;text-transform:uppercase}}.marquee span::after{{content:"";display:inline-block;width:12px;height:12px;background:var(--mark);margin-left:56px;transform:rotate(45deg) translateY(-4px)}}
@keyframes slide{{to{{transform:translateX(-50%)}}}}
.feats-tiles{{padding:104px 0}}.feats-tiles h2{{font-size:clamp(2.4rem,5vw,4rem);text-transform:uppercase}}
.tiles{{display:grid;grid-template-columns:repeat(auto-fit,minmax(250px,1fr));gap:14px;margin-top:40px}}
.tile{{background:var(--ink2);color:#fff;padding:32px 28px;border-radius:6px;min-height:220px;display:flex;flex-direction:column;justify-content:flex-end}}
.tile h3{{color:#fff;font-size:1.9rem;text-transform:uppercase;margin:16px 0 6px}}.tile p{{color:rgba(255,255,255,.82)}}.tile .ic{{background:rgba(255,255,255,.14);color:#fff}}
.tile:nth-child(3n+2){{background:var(--mark);color:{p['on_mark']}}}.tile:nth-child(3n+2) h3,.tile:nth-child(3n+2) p,.tile:nth-child(3n+2) .ic{{color:{p['on_mark']}}}
.book{{padding:0 0 112px}}.book-grid{{display:grid;grid-template-columns:minmax(0,1fr) minmax(320px,440px);gap:64px;align-items:center;
background:color-mix(in srgb,var(--ink) 7%,var(--paper));border-radius:min(var(--r),36px);padding:clamp(28px,5vw,64px)}}
.book-copy h2{{font-size:clamp(2rem,3.6vw,3rem);line-height:1.05}}.book-copy p{{color:var(--muted);margin-top:14px;max-width:46ch}}
.s-beauty .book-grid{{background:var(--ink2)}}.s-beauty .book-copy h2,.s-beauty .book-copy .facts{{color:#fff}}.s-beauty .book-copy p{{color:rgba(255,255,255,.75)}}.s-beauty .facts svg{{color:var(--mark)}}
.s-food .book-grid{{background:var(--ink2)}}.s-food .book-copy h2,.s-food .book-copy .facts{{color:#fff}}.s-food .book-copy p{{color:rgba(255,255,255,.78)}}.s-food .book-copy .facts svg{{color:var(--mark)}}
/* colour down the page, not white on white: a tinted hero, then sections that alternate tint, white and dark */
main>section:not(.hero):not(.moment):not(.band):not(.book){{padding:104px 0}}
.hero:not(.hero-full){{background:radial-gradient(55% 75% at 92% 0%,color-mix(in srgb,var(--mark) 42%,transparent),transparent 62%),
radial-gradient(45% 60% at 0% 100%,color-mix(in srgb,var(--ink) 16%,transparent),transparent 62%),var(--paper)}}
.feats{{background:color-mix(in srgb,var(--mark) 20%,var(--paper))}}
.feats .rows li,.feats .card{{border-color:color-mix(in srgb,var(--ink) 16%,transparent)}}
.gallery{{background:var(--ink2)}}.gallery h2{{color:#fff}}
.steps{{background:#fff}}.steps li{{border-top-color:var(--ink)}}
.quotes,.prices{{background:color-mix(in srgb,var(--ink) 8%,var(--paper))}}
.faq{{background:color-mix(in srgb,var(--mark) 14%,var(--paper))}}
.band,.book{{background:#fff;padding:0 0 104px}}.steps+.band,.steps+.book{{padding-top:0}}
footer{{background:var(--ink2);color:rgba(255,255,255,.75);border:0}}footer .brand{{color:#fff}}footer a{{color:#fff}}
.s-fitness .feats{{background:var(--paper)}}.s-fitness .gallery{{background:var(--mark)}}.s-fitness .gallery h2{{color:{p['on_mark']}}}
.s-clinic .feats{{background:color-mix(in srgb,var(--mark) 34%,var(--paper))}}.s-clinic .card{{background:#fff}}.s-clinic .card:nth-child(even){{background:color-mix(in srgb,var(--mark) 18%,#fff)}}
.s-beauty .feats{{background:color-mix(in srgb,var(--pop) 38%,var(--paper))}}
.s-food .feats{{background:color-mix(in srgb,var(--mark) 26%,var(--paper))}}
.s-food .gallery{{background:color-mix(in srgb,var(--pop) 16%,var(--paper))}}.s-beauty .gallery{{background:color-mix(in srgb,var(--mark) 22%,var(--paper))}}
.s-food .gallery h2,.s-beauty .gallery h2{{color:var(--ink2)}}
@keyframes rise{{from{{opacity:0;transform:translateY(26px)}}to{{opacity:1;transform:none}}}}
@keyframes sweep{{from{{background-size:0 100%}}to{{background-size:100% 100%}}}}
@keyframes settle{{from{{opacity:0;transform:translateY(40px) rotate(1.5deg)}}to{{opacity:1;transform:none}}}}
.hero-copy>*{{animation:rise .9s cubic-bezier(.2,.7,.2,1) both}}.hero-copy>*:nth-child(2){{animation-delay:.08s}}.hero-copy>*:nth-child(3){{animation-delay:.16s}}
.hero-copy>*:nth-child(4){{animation-delay:.24s}}.hero-copy>*:nth-child(5){{animation-delay:.32s}}
.note mark{{animation:sweep 1.1s .5s cubic-bezier(.6,0,.2,1) both}}.sheet{{animation:settle 1s .25s cubic-bezier(.2,.7,.2,1) both}}
@media(prefers-reduced-motion:reduce){{*,*::before{{animation:none!important;transition:none!important}}.marquee div{{animation:none}}}}
@media(max-width:900px){{.hero-grid,.feats-grid,.moment-grid,.portrait-grid,.poster-grid,.split-grid,.book-grid{{grid-template-columns:1fr}}
.float{{position:relative;z-index:1;margin-top:-40px;margin-inline:16px}}.arch-pic img{{border-radius:200px 200px 24px 24px;aspect-ratio:4/3}}.portrait-pic img{{aspect-ratio:1}}
.hero-full{{min-height:640px}}.menu{{columns:1}}.mline h3{{white-space:normal}}.feats-head{{position:static}}.steps ol{{grid-template-columns:1fr}}
.band-in{{flex-direction:column;align-items:flex-start}}.pics{{grid-template-columns:1fr 1fr}}.pics img:first-child{{grid-column:span 2;grid-row:auto}}.hero{{padding-bottom:64px}}
.feats{{padding:80px 0}}.moment{{padding:64px 0}}}}"""
    return f"""<!doctype html><html lang="{lang}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(b.seo_title or b.business)}</title><meta name="description" content="{E(b.seo_description or c['subheadline'])}">
<meta property="og:title" content="{E(b.seo_title or b.business)}"><meta property="og:description" content="{E(c['subheadline'])}">
<meta name="aimva:layout" content="studio"><meta name="aimva:preset" content="{preset}">
<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?family={p['fonts']}&display=swap" rel="stylesheet">{tracking}
<style>{css}{craft_css}{light}</style></head><body class="s-{preset}">
<header class="top"><div class="wrap">{brand}<a class="btn ghost" href="#contact">{E(top)}</a></div></header>
<main>{main}</main>{footer}{form_script}</body></html>"""
