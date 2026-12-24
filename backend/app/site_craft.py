"""Pages drawn for one kind of shop, not one formula recoloured (owner, 2026-12-24: "the colour palette usage is not
right ... not making me feel like AIMVA is putting any effort to build the website").

Rules every page here keeps:
- three colours with fixed jobs: `ink` is the shop's colour and fills the big blocks, `mark` is only for the next step
  and the ornament, white is the ground. No tinted band for each section.
- services are shown once; a photo or a drawing sits with them. No stand-in icons, no filler "how it works".
- the form opens with the question this shop would ask first; the ticks go into the message the owner receives.
"""
import html as H
import re

E = H.escape

# ask: the form's question. options: ticks ([] = the business's own services). lead: words before the ticks in the message.
TRADES = {
    "fashion": {"cta": "Ask what's in stock", "lede": "Come and see them, or tell us what you are looking for first.",
                "offer": "What you will find", "ask": "What are you shopping for?", "lead": "Shopping for",
                "options": ["A wedding", "A festival", "A gift", "Office wear", "Every day"], "send": "Send"},
    "repairs": {"cta": "Tell us the problem", "lede": "Tell us what is wrong and we will call you back.",
                "offer": "What we fix", "ask": "What is the problem?", "lead": "Problem", "options": [], "send": "Request a call"},
    "shop": {"cta": "Make your list", "lede": "Tick what you need and send us the list.",
             "offer": "In the shop", "ask": "Your list", "lead": "I need", "options": [], "send": "Send my list"},
}
_PROBLEMS = [  # what goes wrong, by what the business says it repairs: questions for the visitor, not claims
    (r"\bac\b|air ?con|cooling", ["Not cooling", "Water leaking", "Making a noise", "Won't switch on", "Due for service", "New installation"]),
    (r"plumb|pipe|leak|\btap\b|bathroom", ["Tap or pipe leaking", "Blocked drain", "No water", "Low water pressure", "New fitting"]),
    (r"electric|wiring|\bfan\b|switch", ["No power", "Switch or socket not working", "Fan not working", "New wiring", "Light fitting"]),
]
_DRAW = {  # simple drawings of what is on the shelf, in the page's own colours
    "sack": '<path class="b" d="M26 44c-8 18-10 46-4 66h76c6-20 4-48-4-66z"/><path class="a" d="M30 44c10-6 50-6 60 0l-8-16c-10 5-34 5-44 0z"/><path class="w" d="M38 62h44v28H38z"/>',
    "bottle": '<path class="a" d="M50 12h20v14H50z"/><path class="b" d="M48 28h24v10c12 6 16 14 16 26v46H32V64c0-12 4-20 16-26z"/><path class="w" d="M42 66h36v28H42z"/>',
    "packet": '<path class="b" d="M28 22h64l-4 10 4 10v68H28V42l4-10z"/><path class="a" d="M40 52h40v32H40z"/><path class="w" d="M34 28h52v5H34z"/>',
    "soap": '<path class="b" d="M20 58h80v52H20z"/><path class="a" d="M20 58l12-16h80l-12 16z"/><path class="w" d="M34 72h52v16H34z"/>',
    "jar": '<path class="a" d="M36 18h48v14H36z"/><path class="b" d="M32 36h56c6 6 6 12 6 20v54H26V56c0-8 0-14 6-20z"/><path class="w" d="M38 60h44v28H38z"/>',
}
_SHELF = [("sack", r"rice|dal|atta|flour|grain|pulse|sugar"), ("bottle", r"oil|juice|drink|milk|ghee|shampoo"),
          ("packet", r"snack|biscuit|chip|noodle|tea|coffee|masala|spice"), ("soap", r"soap|household|clean|detergent|toilet")]


def _drawing(name: str) -> str:
    kind = next((k for k, pat in _SHELF if re.search(pat, name, re.I)), "jar")
    d = _DRAW[kind]  # three together, so the shelf looks stocked
    return (f'<svg viewBox="0 0 200 110" aria-hidden="true"><g transform="translate(-4 27.5) scale(.75)">{d}</g>'
            f'<g transform="translate(114 27.5) scale(.75)">{d}</g><g class="f" transform="translate(40 0)">{d}</g></svg>')


def _options(trade: str, b, feats: list) -> list:
    if TRADES[trade]["options"]:
        return TRADES[trade]["options"]
    if trade == "repairs":
        text = " ".join([*feats, b.offer, b.business]).lower()
        hits = [(m.start(), o) for pat, o in _PROBLEMS if (m := re.search(pat, text))]
        if hits:
            return min(hits)[1]
    return feats


def top_label(b, preset: str) -> str:
    from .plain_words import CTA
    return TRADES[preset]["cta"] if b.cta == CTA.get(preset) else b.cta


def fits(b, preset: str, lang: str) -> bool:
    # shortcut: the ready questions are in English, so other languages keep the usual page until these are translated.
    return b.drawn and preset in TRADES and lang == "en"


def render(b, preset: str, c: dict, media: dict, fields: str, second: str, extra: str, own_words: bool) -> tuple:
    """(main html, css) for a trade drawn here. `extra` is the proof, prices, reviews and questions the owner gave."""
    t = TRADES[preset]
    feats = [f["title"] for f in c.get("features", [])]
    texts = {f["title"]: f.get("text") or "" for f in c.get("features", [])}
    cta = top_label(b, preset)
    hero_img, pics = media.get("hero") or "", (media.get("gallery") or [])[:3]
    img = lambda src, cls, extra="": f'<img class="{cls}" src="{E(src)}" alt="{E(b.business)}" {extra} decoding="async">'  # noqa: E731
    lede = c["subheadline"] if own_words else t["lede"]
    where = f'<p class="k-where">{E(b.location_line)}</p>' if b.location_line else ""
    copy = f'{where}<h1>{E(c["headline"])}</h1><p class="k-lede">{E(lede)}</p>'
    ticks = "".join(f'<label class="k-tick"><input type="checkbox" value="{E(o)}"><span>{E(o)}</span></label>' for o in _options(preset, b, feats))
    message = "" if "message" in b.form_fields else '<input type="hidden" name="message">'
    form = (f'<form data-aimva-lead data-lead="{E(t["lead"])}"><fieldset class="k-ask"><legend>{E(t["ask"])}</legend><div class="k-ticks">{ticks}</div></fieldset>'
            f'<div class="k-fields">{fields}{message}<button class="btn wide" type="submit" data-label="{E(cta)}">{E(t["send"])}</button>'
            '<p class="small">We only use your details to reply to you.</p></div></form>')
    names = "".join(f'<li><h3>{E(f)}</h3>{f"<p>{E(texts[f])}</p>" if texts[f] else ""}</li>' for f in feats)
    book = f'<section class="k-book" id="contact" data-aimva-section="form"><div class="wrap">{form}</div></section>'
    offer = (f'<section class="k-offer{" has-pic" if pics else ""}" data-aimva-section="features">'
             + (img(pics[0], "k-side", 'loading="lazy"') if pics else "")
             + f'<div class="k-list"><h2>{E(t["offer"])}</h2><ul>{names}</ul></div></section>') if feats else ""
    more = ('<section class="k-more" data-aimva-section="gallery"><div class="wrap">' + "".join(img(p, "", 'loading="lazy"') for p in pics[1:]) + "</div></section>") if pics[1:] else ""
    photo = img(hero_img, "k-photo", 'fetchpriority="high"') if hero_img else ""
    act = f'<div class="actions"><a class="btn" href="#contact">{E(cta)}</a>{second}</div>'
    hero = f'<section class="k-hero{" has-pic" if hero_img else ""}" data-aimva-section="hero"><div class="k-copy">{copy}{act}</div>{photo}</section>'
    if preset == "repairs":
        main = hero + book + offer + more + extra
    elif preset == "shop":
        # the sign fills the wall: as large as its longest word allows, smaller when it is a long line
        size = min(11.5, 100 / max(len(w) for w in c["headline"].split())) if len(c["headline"]) <= 36 else 5.4
        copy = copy.replace("<h1>", f'<h1 style="--hs:{size:.1f}vw">', 1)
        shelf = "".join(f'<li>{_drawing(f)}<h3>{E(f)}</h3>{f"<p>{E(texts[f])}</p>" if texts[f] else ""}</li>' for f in feats)
        main = (f'<section class="k-hero" data-aimva-section="hero"><div class="k-awning" aria-hidden="true"></div><div class="wrap k-counter"><div class="k-copy">{copy}{act}</div>'
                f'<div class="k-slip" id="contact">{form}</div></div></section>'
                f'<section class="k-shelf" data-aimva-section="features"><div class="wrap"><h2>{E(t["offer"])}</h2><ul>{shelf}</ul></div></section>' + more + extra)
    else:
        main = hero + '<div class="k-border" aria-hidden="true"></div>' + offer + more + extra + book + '<div class="k-border flip" aria-hidden="true"></div>'
    return main + _SCRIPT, _BASE + _CSS[preset]


# The ticks become the first line of the message; anything the visitor typed stays.
_SCRIPT = """<script>(function(){var f=document.querySelector('form[data-lead]');if(!f)return;var m=f.querySelector('[name=message]'),last='';
f.addEventListener('change',function(e){if(!e.target.closest('.k-ticks'))return;
var on=[].slice.call(f.querySelectorAll('.k-ticks input:checked')).map(function(x){return x.value}),v=on.length?f.dataset.lead+': '+on.join(', ')+'. ':'';
m.value=v+(last&&m.value.indexOf(last)===0?m.value.slice(last.length):m.value);last=v})})()</script>"""

_BASE = """
body{background:#fff}header.top{background:#fff}main>section[class^=k-]:not(#x){padding:0;background:none}
h1,h2,h3{letter-spacing:-.015em}.btn{border-radius:var(--kr)!important}
.k-hero h1{max-width:12ch;margin:0}.k-where{font-weight:600;margin-bottom:18px}.k-lede{font-size:clamp(1.15rem,1.6vw,1.35rem);max-width:34ch;margin:22px 0 32px}
.k-photo,.k-side,.k-more img{display:block;width:100%;height:100%;object-fit:cover}
main .k-book form[data-aimva-lead],main .k-slip form[data-aimva-lead]{background:none!important;border:0!important;box-shadow:none!important;padding:0!important;border-radius:0!important}
.k-ask{border:0;min-width:0}.k-ask legend{font-family:var(--kd);color:inherit;line-height:1.05;padding:0}
.k-tick{position:relative;cursor:pointer;display:block}.k-tick input{position:absolute;opacity:0;width:100%;height:100%;inset:0;cursor:pointer}
.k-tick span{display:flex;align-items:center;min-height:56px;font-weight:600}
.k-tick input:focus-visible+span{outline:3px solid var(--mark);outline-offset:3px}
.k-more .wrap{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,320px),1fr));gap:20px;padding:0 0 112px}.k-more img{aspect-ratio:4/3}
.k-offer h2,.k-shelf h2{font-size:clamp(2rem,3.4vw,3rem);line-height:1.05}
@media(max-width:900px){.k-hero h1{max-width:none}.k-more .wrap{padding-bottom:72px}}
"""
_TWO = """
.k-book form>*{grid-column:2}.k-book form>.k-ask{grid-column:1;grid-row:1/span 2}.k-book form{row-gap:0;grid-template-rows:auto 1fr}.k-book form>.k-fields~*{margin-top:14px!important}
.k-book form{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(320px,.85fr);column-gap:clamp(32px,6vw,88px);align-items:start}
.k-fields{background:#fff;color:var(--text);padding:32px;border-radius:var(--kr)}.k-ask legend{font-size:clamp(2.2rem,4.2vw,3.6rem);margin-bottom:36px}
main>section.k-book:not(#x){background:var(--ink);color:#fff;padding:clamp(64px,8vw,112px) 0}
@media(max-width:900px){.k-book form{grid-template-columns:minmax(0,1fr);grid-template-rows:none}.k-ask{margin-bottom:32px}.k-book form>*,.k-book form>.k-ask{grid-column:1;grid-row:auto}.k-fields{padding:24px 20px}}
"""
_TEMPLE = ("url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='48' height='56'%3E%3Cpath d='M0 0h48v5H0zM0 10h48v2H0z"
           "M24 54L4 20h40zM24 44l10-18H14z' fill-rule='evenodd'/%3E%3Ccircle cx='0' cy='40' r='4'/%3E%3Ccircle cx='48' cy='40' r='4'/%3E%3C/svg%3E\")")
_CSS = {
    # A saree: one strong body colour, a contrast border woven along its edge, and the photo carries every other colour.
    "fashion": _TWO + """
:root{--kr:0px}main>section.k-hero:not(#x){background:var(--ink);color:#fff}
.k-hero.has-pic{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);min-height:min(82vh,720px)}
.k-copy{padding:72px clamp(24px,5vw,80px) 72px max(20px,calc((100vw - 1180px)/2));align-self:center}
.k-hero h1{color:#fff;font-weight:400;font-size:clamp(3rem,6vw,5.6rem);line-height:1.02}.k-hero .k-photo{max-height:760px}
.k-hero .btn{background:var(--mark);border-color:var(--mark);color:var(--onmark)}.k-hero .btn.ghost{background:none;color:#fff;border-color:rgba(255,255,255,.6)}
.k-border{height:56px;background:var(--ink);position:relative}.k-border::after{content:"";position:absolute;inset:0;background:var(--mark);-webkit-mask:TEMPLE 50% 0 repeat-x;mask:TEMPLE 50% 0 repeat-x}
.k-border.flip{transform:scaleY(-1);background:var(--ink)}
.k-offer.has-pic{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,1fr)}.k-side{max-height:720px;min-height:520px}
.k-list{padding:clamp(56px,7vw,104px) max(20px,calc((100vw - 1180px)/2)) clamp(56px,7vw,104px) clamp(24px,6vw,88px);align-self:center}
.k-list h2{font-size:1.25rem;font-family:inherit;font-weight:600;color:var(--muted);letter-spacing:0;margin-bottom:20px}.k-list ul{list-style:none}
.k-list h3{font-weight:400;font-size:clamp(2rem,3.7vw,3.4rem);line-height:1.3;color:var(--ink)}.k-list p{color:var(--muted);margin-bottom:12px}
.k-more .wrap{padding-top:20px}
.k-ticks{display:flex;flex-wrap:wrap;gap:12px}.k-tick span{padding:12px 24px;border:1.5px solid rgba(255,255,255,.55);font-size:1.1rem}
.k-tick input:checked+span{background:var(--mark);border-color:var(--mark);color:var(--onmark)}
footer{border:0}
@media(max-width:900px){.k-hero.has-pic,.k-offer.has-pic{grid-template-columns:1fr}.k-hero .k-photo{order:-1;aspect-ratio:1;height:auto}.k-side{min-height:0;aspect-ratio:4/3;height:auto}.k-copy{padding:40px 20px 48px}.k-list{padding:48px 20px 56px}}
""".replace("TEMPLE", _TEMPLE),
    # A job card: cool and plain so the one hot colour is always the way to get help.
    "repairs": _TWO + """
:root{--kr:6px}main>section.k-hero:not(#x){background:color-mix(in srgb,var(--ink) 8%,#fff)}
.k-hero.has-pic{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.05fr);min-height:min(74vh,640px)}
.k-copy{padding:64px clamp(24px,4vw,64px) 64px max(20px,calc((100vw - 1180px)/2));align-self:center}
.k-hero h1{color:var(--ink);font-size:clamp(2.7rem,5.2vw,4.9rem);line-height:1;font-weight:800}.k-hero .k-photo{max-height:700px;object-position:60% 40%}
.k-hero .btn{background:var(--mark);border-color:var(--mark);color:var(--onmark)}.k-hero .btn.ghost{background:none;color:var(--ink);border-color:var(--ink)}
.k-ticks{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px}
.k-tick span{min-height:104px;padding:16px 22px;border-radius:var(--kr);background:color-mix(in srgb,#000 22%,var(--ink));font-size:1.15rem;line-height:1.25}
.k-tick input:checked+span{background:#fff;color:var(--ink)}
.k-fields .btn{background:var(--mark);border-color:var(--mark);color:var(--onmark)}
.k-offer.has-pic{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);width:min(1180px,100% - 40px);margin:clamp(64px,8vw,112px) auto;gap:clamp(32px,6vw,88px);align-items:center}
.k-offer:not(.has-pic) .k-list{width:min(1180px,100% - 40px);margin:auto;padding:96px 0}.k-side{aspect-ratio:4/3;height:auto;border-radius:var(--kr);order:2}
.k-list h2{color:var(--ink);margin-bottom:28px}.k-list ul{list-style:none}.k-list li{border-top:2px solid var(--ink);padding:18px 0 22px}
.k-list h3{font-size:1.5rem;color:var(--ink)}.k-list p{color:var(--muted)}
@media(max-width:900px){.k-hero.has-pic,.k-offer.has-pic{grid-template-columns:minmax(0,1fr)}.k-hero .k-photo{aspect-ratio:4/3;height:auto}.k-copy{padding:40px 20px}.k-side{order:0}.k-tick span{min-height:72px;font-size:1.05rem}}
""",
    # A painted shop front: signboard yellow, lettering with a painted shade, a striped awning and the list on the counter.
    "shop": """
:root{--kr:10px}header.top{background:var(--mark)}header.top .brand{color:var(--sign)}header.top .btn.ghost{color:var(--sign);border-color:var(--sign)}
main>section.k-hero:not(#x){background:var(--mark);color:var(--onmark)}
.k-awning{height:64px;background:repeating-linear-gradient(90deg,var(--ink) 0 64px,#fff 64px 128px);
--s:radial-gradient(circle at 32px 32px,#000 31.5px,transparent 32px) 0 0/64px 64px repeat-x,linear-gradient(#000,#000) 0 0/100% 32px no-repeat;-webkit-mask:var(--s);mask:var(--s)}
.k-counter{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(340px,.8fr);gap:clamp(32px,6vw,80px);align-items:start;padding:56px 0 0}
.k-hero h1{color:var(--sign);font-weight:800;font-size:clamp(3rem,var(--hs),9.4rem);line-height:.88;max-width:none;text-shadow:.035em .035em 0 var(--mark),.07em .07em 0 #fff}
.k-hero .k-copy{padding:24px 0 72px}.k-hero .btn{background:var(--ink);border-color:var(--ink);color:#fff}.k-hero .actions .btn.ghost{background:none;color:var(--sign);border-color:var(--sign)}
.k-slip{background:#fff;color:var(--text);padding:36px 32px 28px;margin-bottom:-72px;position:relative;box-shadow:0 18px 40px -18px rgba(0,0,0,.4)}
.k-slip::before{content:"";position:absolute;left:0;right:0;top:-9px;height:10px;background:radial-gradient(circle at 8px 0,transparent 6px,#fff 6.5px) 0 0/16px 10px}
.k-ask{margin-bottom:26px}.k-ask legend{font-size:2.1rem;font-weight:800;color:var(--ink);margin-bottom:10px}
.k-tick span{border-bottom:1.5px dashed color-mix(in srgb,var(--ink) 40%,#fff);font-size:1.12rem;gap:14px;min-height:50px}
.k-tick span::before{content:"";width:22px;height:22px;flex:none;border:2px solid var(--ink);border-radius:5px;background:#fff}
.k-tick input:checked+span::before{background:var(--ink) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 18 18'%3E%3Cpath d='M4 9.5l3.2 3.2L14 5.5' fill='none' stroke='%23fff' stroke-width='2.6'/%3E%3C/svg%3E") center/18px no-repeat}
.k-tick input:focus-visible+span{outline-color:var(--ink)}
main>section.k-shelf:not(#x){padding:clamp(120px,12vw,168px) 0 112px;background:#fff}.k-shelf h2{color:var(--ink);font-weight:800;margin-bottom:56px}
.k-shelf ul{list-style:none;display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));row-gap:48px}
.k-shelf li{text-align:center}.k-shelf svg{width:min(250px,92%);display:block;margin:0 auto}.k-shelf .f path{stroke:#fff;stroke-width:3;paint-order:stroke}.k-shelf h3{border-top:12px solid var(--ink);padding:18px 8px 0;font-size:1.3rem;color:var(--text)}.k-shelf p{color:var(--muted);padding:4px 10px 0}
.k-shelf .a{fill:var(--mark)}.k-shelf .b{fill:var(--ink)}.k-shelf .w{fill:#fff}
@media(max-width:900px){.k-counter{grid-template-columns:minmax(0,1fr);padding-top:28px}.k-hero .k-copy{padding:12px 0 8px}.k-hero h1{font-size:max(2.9rem,calc(var(--hs)*1.6))}.k-slip{padding:30px 22px 22px}.k-shelf ul{grid-template-columns:1fr 1fr}}
""",
}
