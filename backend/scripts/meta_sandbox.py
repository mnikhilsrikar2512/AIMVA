"""Try real Meta publishing against Meta's sandbox ad account: the same code the Launch button runs, no money spent.

Sandbox ad accounts accept campaigns, ad sets, creatives and ads exactly like a real account, but never deliver or
charge. Set these in backend/.env (how to get them: docs/META_ADS.md):

    META_SANDBOX_ACCESS_TOKEN=EAA...        # a token with ads_management for the sandbox account (+ pages_manage_ads)
    META_SANDBOX_AD_ACCOUNT_ID=act_123...   # the sandbox ad account
    META_SANDBOX_PAGE_ID=1234...            # a Facebook page you admin (lead forms and ads run from a page)

Then, from the backend folder:

    .venv/bin/python scripts/meta_sandbox.py --image ~/Desktop/ad.png            # lead ad with an instant form
    .venv/bin/python scripts/meta_sandbox.py --image ad.png --whatsapp           # click-to-WhatsApp ad
    .venv/bin/python scripts/meta_sandbox.py --image ad.png --place Kukatpally --radius 8 --interests "Dentistry"
    .venv/bin/python scripts/meta_sandbox.py --delete C123                       # remove a test campaign

It prints every id Meta returned. Nothing is written to AIMVA's database. Refuses to run with ENVIRONMENT=production.
"""
import argparse
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

import httpx  # noqa: E402

from app import meta_ads  # noqa: E402
from app.config import settings  # noqa: E402
from app.models import Campaign  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--image", help="a picture file or https URL for the ad")
    ap.add_argument("--video", help="an https URL of a video for the ad (instead of a picture)")
    ap.add_argument("--place", default="Hyderabad")
    ap.add_argument("--radius", type=float, default=0, help="km around the place")
    ap.add_argument("--interests", default="")
    ap.add_argument("--budget", type=float, default=500, help="daily budget in rupees (never spent in the sandbox)")
    ap.add_argument("--whatsapp", action="store_true", help="click-to-WhatsApp instead of a lead form")
    ap.add_argument("--privacy", default="https://example.com/privacy", help="privacy policy link for the lead form")
    ap.add_argument("--delete", metavar="CAMPAIGN_ID", help="delete a test campaign (and everything under it)")
    a = ap.parse_args()

    if settings.is_production:
        print("Refusing to run with ENVIRONMENT=production. This is for the sandbox only.")
        return 2
    token, account, page = settings.meta_sandbox_token, settings.meta_sandbox_ad_account, settings.meta_sandbox_page
    missing = [n for n, v in (("META_SANDBOX_ACCESS_TOKEN", token), ("META_SANDBOX_AD_ACCOUNT_ID", account),
                              ("META_SANDBOX_PAGE_ID", page)) if not v]
    if missing:
        print("Set these in backend/.env first: " + ", ".join(missing) + " (see docs/META_ADS.md).")
        return 2

    if a.delete:
        r = httpx.delete(f"{settings.meta_graph}/{a.delete}", params={"access_token": token}, timeout=30)
        print("Deleted." if r.status_code < 400 else f"Meta answered {r.status_code}: {r.text[:300]}")
        return 0 if r.status_code < 400 else 1

    if not (a.image or a.video):
        print("Give the ad a picture (--image file-or-url) or a video (--video https-url).")
        return 2
    if a.image and not a.image.startswith("https://") and not Path(a.image).expanduser().is_file():
        print(f"No picture file at {a.image}. Drag a real .png or .jpg from Finder into Terminal after --image.")
        return 2

    def load(url: str, kind: str) -> bytes:
        f = Path(url).expanduser()
        return f.read_bytes() if f.is_file() else meta_ads.load_media(url, kind)

    c = Campaign(id=0, user_id=0, platform="meta", name="AIMVA sandbox test", objective="leads", daily_budget=a.budget,
                 creative={"headline": "Painless root canal", "text": "Same-day appointments. Leave your number and we'll "
                                                                      "message you on WhatsApp.",
                           "cta": "Send message" if a.whatsapp else "Book an appointment",
                           "destination": "whatsapp" if a.whatsapp else "page",
                           "image_url": a.image or "", "video_url": a.video or ""},
                 targeting={"locations": a.place, "radius_km": a.radius, "age_min": 22, "age_max": 55, "interests": a.interests},
                 lead_form={"fields": ["full_name", "phone_number"], "privacy_url": a.privacy})
    acct = meta_ads.Account(token=token, ad_account=account, page_id=page)
    print(f"Publishing to {account} (page {page}) with Graph {settings.meta_graph_version}...")
    try:
        ids = meta_ads.publish(c, acct, load=load)
    except meta_ads.MetaError as e:
        print(f"Stopped: {e}")
        if "Facebook page" in str(e) and "Unsupported get request" in str(e):  # usually the address-bar profile id instead of the API page id
            try:
                found = meta_ads.pages(token)
                print("Pages this token can reach (use the id as META_SANDBOX_PAGE_ID):" if found else
                      "This token can't reach any page: press Get Token again and tick your page in the Facebook popup.")
                for pg in found:
                    print(f"  {pg['id']}  {pg['name']}")
            except meta_ads.MetaError:
                pass
        made = {k: v for k, v in ((c.lead_form or {}).get("meta") or {}).items() if not k.endswith("_sig")}
        if made:
            print(f"Made before it stopped: {made}")
        return 1
    for k, v in ids.items():
        if not k.endswith("_sig"):
            print(f"  {k:12} {v}")
    for n in acct.notes:
        print(f"  note: {n}")
    print(f"Done. The campaign is PAUSED. Remove it with: scripts/meta_sandbox.py --delete {ids['campaign_id']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
