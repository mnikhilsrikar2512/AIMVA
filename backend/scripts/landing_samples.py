"""Builds the public site's sample pages with the real page builder (template mode, no AI, no keys).

Pictures: python -m scripts.sample_images (once; they're kept in frontend/public/samples/img).
Run from backend/:  python -m scripts.landing_samples
Then take the screenshots:  cd ../frontend && node scripts/sample-shots.cjs
"""
import re
from pathlib import Path

import json

from app import site_studio as ST
from app.routers.sites import FIELD_LABELS, Brief, _form_script, build_html
from app.site_motion import add_style
from app.site_looks import add_look
from scripts.sample_images import PICTURES, path_for

OUT = (Path(__file__).resolve().parents[2] / "frontend" / "public" / "samples")
# Example businesses. Keep them fictional: no real brand names.
briefs = {
 "dental": Brief(address="Road No. 36, Jubilee Hills, Hyderabad", whatsapp="+91 90000 11001", business="Smile Studio Dental", industry="Dental clinic", headline="Painless root canal in one visit",
   subheadline="Gentle care in Jubilee Hills, Hyderabad. Same-week appointments.", offer="Free check-up this month",
   cta="Book a free check-up", features=["Painless root canal", "Clear aligners", "Kids' dentistry", "Open till 9 pm"],
   primary="#0b6b67", accent="#f4a21c", layout="split", look="modern", page_type="service", use_ai=False,
   sections=["features","gallery","testimonials","faq"], faqs=[{"q":"Do you take walk-ins?","a":"Yes, until 8 pm."}],
   testimonials=[{"name":"Ravi K.","quote":"No pain at all. Done in one visit.","role":"Patient"}]),
 "coaching": Brief(address="Benz Circle, Vijayawada", whatsapp="+91 90000 11002", business="Vidya Coaching Centre", industry="Coaching institute", headline="JEE and NEET coaching that fits after school",
   subheadline="Small batches of 20 in Vijayawada. Weekly tests, doubt sessions in Telugu or English.", offer="Free demo class",
   cta="Book a demo class", features=["Batches of 20", "Weekly mock tests", "Telugu or English", "Evening timings"],
   primary="#1e3a8a", accent="#f59e0b", layout="bento", look="bold", page_type="service", use_ai=False, sections=["features","gallery","pricing"],
   pricing=[{"name":"Foundation","price":"₹2,500/mo","features":["Class 9-10","3 days a week"]},{"name":"JEE/NEET","price":"₹4,500/mo","features":["Class 11-12","6 days a week"]}]),
 "homes": Brief(business="Skyline Homes", industry="Real estate", headline="2 & 3 BHK homes near the metro",
   subheadline="RERA approved. Possession December 2027. Whitefield, Bengaluru.", offer="Free site visit this weekend",
   cta="Book a site visit", features=["Clubhouse", "Swimming pool", "Kids play area", "24x7 security", "Power backup"],
   primary="#0b3d2e", accent="#c9a45c", layout="showcase", look="elegant", page_type="real_estate", use_ai=False),
 "cafe": Brief(address="12th Main, Indiranagar, Bengaluru", whatsapp="+91 90000 11004", business="Annapurna Tiffins", industry="Cafe", headline="Fresh filter coffee and tiffin from 7 am",
   subheadline="Idli, dosa and pongal in Indiranagar. Order on WhatsApp for pickup.", offer="10% off your first order",
   cta="Order on WhatsApp", features=["Filter coffee", "Ghee dosa", "Open 7 am", "Pickup in 10 min"],
   primary="#7c2d12", accent="#f4a21c", layout="centered", look="playful", page_type="restaurant", use_ai=False,
   sections=["features","gallery"]),
 "salon": Brief(address="Baner Road, Pune", whatsapp="+91 90000 11005", business="Green Leaf Unisex Salon", industry="Beauty salon", headline="Haircuts, hair spa and bridal makeup in Baner",
   subheadline="Walk in or book a slot after work. Open till 9 pm, Pune.", offer="20% off your first haircut",
   cta="Book a slot", features=["Haircut and styling", "Hair spa", "Bridal makeup", "Open till 9 pm"],
   primary="#166534", accent="#d4a017", layout="split", look="elegant", page_type="service", use_ai=False,
   sections=["features","gallery","faq"], faqs=[{"q":"Do I need to book?","a":"Walk-ins are welcome. Booking keeps your slot."}]),
 "fitness": Brief(address="LB Road, Adyar, Chennai", whatsapp="+91 90000 11006", business="Stride Fitness Studio", industry="Fitness studio", headline="Group workouts and personal training in Adyar",
   subheadline="6 am to 10 pm, Chennai. Small classes and a coach who knows your name.", offer="Free trial class",
   cta="Book a free trial", features=["Strength classes", "Morning yoga", "Personal training", "Diet guidance"],
   primary="#9a3412", accent="#facc15", layout="bento", look="bold", page_type="service", use_ai=False,
   sections=["features","gallery","pricing"],
   pricing=[{"name":"Group classes","price":"₹2,000/mo","features":["Unlimited classes"]},{"name":"Personal training","price":"₹6,000/mo","features":["12 sessions","Diet plan"]}]),
}


# Finish and motion per sample (owner 2026-11-30: show the new generation options on the landing page). Spread so the
# rail shows different ones; each fits its business (app/site_looks.py FIT).
STYLE = {"homes": ("editorial", "smooth"), "dental": ("soft", "smooth"), "coaching": ("aurora", "smooth"),
         "cafe": ("retro", "carousel"), "salon": ("glass", "carousel"), "fitness": ("bold", "flip")}


def media(key: str) -> dict:
    """The sample's pictures, linked relative to the page (both sit in public/samples). Missing ones are left out."""
    rel = lambda name: f"img/{path_for(key, name).name}" if path_for(key, name).exists() else ""
    names = [n for n, _, _ in PICTURES.get(key, [])]
    return {"hero": rel("hero") if "hero" in names else "", "gallery": [g for g in (rel(n) for n in names if n != "hero") if g], "logo": ""}


# Forms on the samples never send: the guard stops the submit and the bar says why.
GUARD = """<script>/* AIMVA sample: forms here don't send anything */
document.addEventListener('submit',function(e){e.preventDefault();e.stopImmediatePropagation();
var b=document.getElementById('aimva-sample');if(b){b.textContent='This is a sample page, so nothing was sent. Your own page sends leads straight to AIMVA.';b.style.background='#a35700';}},true);
</script>"""
BAR = """<style>@media(max-width:820px){#aimva-sample{bottom:84px!important}}</style><div id="aimva-sample" style="position:fixed;left:50%;bottom:16px;transform:translateX(-50%);z-index:2147483647;max-width:calc(100% - 32px);background:#0f2b2d;color:#fff;font:500 13px/1.4 system-ui,sans-serif;padding:10px 16px;border-radius:999px;box-shadow:0 10px 30px rgba(0,0,0,.25);text-align:center">Sample page made with AIMVA's page builder · <a href="/" style="color:#f4a21c;font-weight:600">Back to AIMVA</a></div>"""


# Studio pages (the default design since 2026-11-27) with words the AI writer wrote once from these briefs, kept here
# so the samples rebuild without keys. Real estate keeps the Showcase microsite.
COPY = json.loads((Path(__file__).with_name("landing_samples_copy.json")).read_text())


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for key, brief in briefs.items():
        if key in COPY:
            html = ST.render(brief, key, COPY[key], media(key), ST.preset_for(brief.industry, brief.business),
                             _form_script(key, brief.thank_you), "", FIELD_LABELS)
            how = "studio"
        else:
            html, how = build_html(brief, key, media=media(key))
        finish, motion = STYLE.get(key, (None, "calm"))
        html = add_look(add_style(html, motion), finish)  # what visitors get when a page is served
        html = html.replace("<head>", "<head>" + GUARD + '<meta name="robots" content="noindex">', 1)
        html = re.sub(r"</body>", lambda _: BAR + "</body>", html, count=1)
        (OUT / f"{key}.html").write_text(html)
        print(key, how, len(html))


if __name__ == "__main__":
    main()
