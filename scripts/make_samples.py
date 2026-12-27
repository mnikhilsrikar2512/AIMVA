"""The sample websites on AIMVA's own landing page, made by the same builder customers get (made-up businesses).

    backend/.venv/bin/python scripts/make_samples.py          writes frontend/public/samples/*.html and their photos
    node frontend/scripts/shoot-samples.mjs /tmp/shots        photographs them with the Chrome on this computer
    backend/.venv/bin/python scripts/make_samples.py /tmp/shots   turns those into the .webp pictures

Run all three after the website designs change, or the landing page keeps selling the old ones.
"""
import base64
import hashlib
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "frontend" / "public" / "samples"
os.environ.setdefault("DATABASE_URL", "sqlite://")
sys.path.insert(0, str(ROOT / "backend"))

SITES = {  # key: trade, scheme, colours, name, place, headline, what they do
    "cafe": ("food", "food:cover/1/0", ("#7a2410", "#ffc53d"), "Annapurna Tiffins", "Indiranagar, Bengaluru", "Hot tiffins from 6 in the morning", ["Idli and vada", "Ghee dosa", "Lemon rice", "Filter coffee"]),
    "salon": ("beauty", "beauty:doors/0/0", ("#8f1d5b", "#f4b8a0"), "Green Leaf Unisex Salon", "Baner, Pune", "Hair and skin, done with care", ["Haircut", "Facial", "Hair colour", "Bridal makeup"]),
    "dental": ("clinic", "clinic:rail/0/0", ("#0f6b62", "#ffc857"), "Smile Studio Dental", "Jubilee Hills, Hyderabad", "Gentle care for your teeth", ["Teeth cleaning", "Braces", "Root canal", "Children's teeth"]),
    "fitness": ("fitness", "fitness:cover/0/0", ("#141a2a", "#ffab00"), "Stride Fitness Studio", "Adyar, Chennai", "Train strong, close to home", ["Weight training", "Personal training", "Group classes"]),
    "coaching": ("education", "education:card/1/1", ("#22308f", "#ffd43b"), "Vidya Coaching Centre", "Vijayawada", "Small classes, clear teaching", ["Maths", "Physics", "Chemistry"]),
    "homes": ("realestate", "realestate:split/2/2", ("#123a5c", "#e3b341"), "Skyline Homes", "Whitefield, Bengaluru", "Find your next home near the metro", ["2 BHK flats", "Villas", "Plots"]),
}
ABOUT = {  # what these made-up owners said about themselves, as a real owner would at sign-up
    "cafe": "We grind our batter every night. Open 6 am to 9 pm, closed on Monday. Office orders are packed the same morning.",
    "salon": "For women and men. Open 10 am to 8 pm.",
    "dental": "Children are welcome here. Open 9 am to 7 pm.",
    "fitness": "Come and see the floor first. Open 5 am to 10 pm.",
    "coaching": "Classes 8 to 12, in English and Telugu. Evening batches from 5 pm.",
    "homes": "We show you the flat before you decide.",
}
QUIET = """<script>/* AIMVA sample: forms here don't send anything */
document.addEventListener('submit',function(e){e.preventDefault();e.stopImmediatePropagation();
var b=document.getElementById('aimva-sample');if(b){b.textContent='This is a sample page, so nothing was sent. Your own page sends leads straight to AIMVA.';b.style.background='#a35700';}},true);
</script>"""
NOTE = """<div id="aimva-sample" style="position:fixed;left:50%;bottom:16px;transform:translateX(-50%);z-index:2147483647;max-width:calc(100% - 32px);background:#0f2b2d;color:#fff;font:500 13px/1.4 system-ui,sans-serif;padding:10px 16px;border-radius:999px;box-shadow:0 10px 30px rgba(0,0,0,.25);text-align:center">Sample page made with AIMVA's page builder · <a href="/" style="color:#f4a21c;font-weight:600">Back to AIMVA</a></div>"""


def pages():
    from app import site_studio
    from app.plain_words import CTA
    from app.routers.sites import FIELD_LABELS, Brief
    from app.site_looks import add_look
    from app.site_motion import add_style
    from app.site_stock import _uri, default_media
    kept = set()

    def photo(m):
        data = base64.b64decode(m.group(1))
        if len(data) < 12_000:  # the light and surface pictures stay in the page
            return m.group(0)
        name = hashlib.sha1(data).hexdigest()[:10] + ".webp"
        (OUT / "img" / name).write_bytes(data)
        kept.add(name)
        return f"/samples/img/{name}"

    for key, (trade, scheme, (ink, mark), name, place, headline, does) in SITES.items():
        b = Brief(business=name, trade=trade, industry=trade, drawn=scheme, headline=headline, features=does, offer=does[0], address=place,
                  palette="brand", primary=ink, accent=mark, motion="calm", cta=CTA.get(trade, "Book now"), form_fields=["name", "phone"],
                  sections=["features", "about"], about=ABOUT[key])
        media = default_media(trade, name, "", " ".join(does), trade)
        if key == "homes":  # as with an owner who has pictures of the place: nobody gets these photos by default
            media = {"hero": _uri("realestate-hero"), "gallery": [_uri("realestate-g1"), _uri("realestate-g2")]}
        html = site_studio.render(b, key, {}, media, trade, "", "", FIELD_LABELS)
        html = add_look(add_style(html, "calm", ""), "clean")
        html = re.sub(r"data:image/webp;base64,([A-Za-z0-9+/=]+)", photo, html)
        html = html.replace("<head>", "<head>" + QUIET, 1).replace("</body>", NOTE + "</body>", 1)
        (OUT / f"{key}.html").write_text(html)
    for f in (OUT / "img").glob("*.webp"):
        if f.name not in kept:
            f.unlink()


def pictures(shots: Path):
    from PIL import Image
    for name, photo in (("who-salon", "beauty-hero"), ("who-tutor", "education-g1")):  # "Who it's for"
        Image.open(ROOT / "backend/app/stock" / f"{photo}.webp").convert("RGB").save(OUT / f"{name}.webp", quality=74, method=6)
    for key in SITES:
        wide, phone = (Image.open(shots / f"{key}-{x}.png").convert("RGB") for x in ("wide", "phone"))
        for name, im, size, crop in (("wide", wide, 960, None), ("full", phone, 480, None), ("d", wide, 960, 10 / 16), ("m", phone, 560, 1212 / 560)):
            if crop:
                im = im.crop((0, 0, im.width, round(im.width * crop)))
            im = im.resize((size, round(im.height * size / im.width)), Image.LANCZOS)
            im.save(OUT / f"{key}-{name}.webp", quality=74, method=6)
            if not crop:
                print(key, name, round(im.height / im.width, 3))


if __name__ == "__main__":
    pictures(Path(sys.argv[1])) if len(sys.argv) > 1 else pages()
