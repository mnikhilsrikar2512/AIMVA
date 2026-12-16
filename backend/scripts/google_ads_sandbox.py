"""Try real Google Ads publishing against a Google Ads test account: the same code the Publish button runs, no money spent.

Test accounts accept budgets and campaigns like a real account but never serve ads or charge. A developer token that
only has Test access (still waiting for Google's review) already works on them. Set these in backend/.env (how to get
them: docs/INTEGRATIONS.md, "Google Ads test account"):

    GOOGLE_ADS_SANDBOX_DEVELOPER_TOKEN=...       # from the API Center of a real (production) manager account
    GOOGLE_ADS_SANDBOX_REFRESH_TOKEN=1//...      # OAuth refresh token with the adwords scope, for the test manager's login
    GOOGLE_ADS_SANDBOX_LOGIN_CUSTOMER_ID=123...  # the test manager account (10 digits)
    GOOGLE_ADS_SANDBOX_CUSTOMER_ID=456...        # the test client account under it (10 digits)
    # Optional: GOOGLE_ADS_SANDBOX_CLIENT_ID / _CLIENT_SECRET, else GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET are used.

Then, from the backend folder:

    .venv/bin/python scripts/google_ads_sandbox.py                                  # paused Search campaign, 500/day
    .venv/bin/python scripts/google_ads_sandbox.py --budget 300 --name "Dental test"
    .venv/bin/python scripts/google_ads_sandbox.py --delete customers/456/campaigns/789   # remove a test campaign

It prints every resource name Google returned. Nothing is written to AIMVA's database. Refuses to run with
ENVIRONMENT=production.
"""
import argparse
import sys
from pathlib import Path
from types import SimpleNamespace

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

import httpx  # noqa: E402
from fastapi import HTTPException  # noqa: E402

from app import ad_platforms  # noqa: E402
from app.config import settings  # noqa: E402
from app.models import Campaign  # noqa: E402


def access_token(client_id: str, client_secret: str, refresh: str) -> str:
    r = httpx.post("https://oauth2.googleapis.com/token", timeout=30, data={
        "client_id": client_id, "client_secret": client_secret, "refresh_token": refresh, "grant_type": "refresh_token"})
    if r.status_code >= 400:
        try:
            err = r.json()
            msg = f"{err.get('error')}: {err.get('error_description', '')}"
        except ValueError:
            msg = r.text[:300]
        raise SystemExit(f"Google didn't give an access token ({r.status_code}) {msg}. "
                         "Make a new refresh token with the adwords scope (docs/INTEGRATIONS.md).")
    return r.json()["access_token"]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--name", default="AIMVA sandbox test")
    ap.add_argument("--budget", type=float, default=500, help="daily budget in the account's currency (never spent)")
    ap.add_argument("--delete", metavar="CAMPAIGN_RESOURCE", help="remove a test campaign, e.g. customers/1/campaigns/2")
    a = ap.parse_args()

    if settings.is_production:
        print("Refusing to run with ENVIRONMENT=production. This is for Google Ads test accounts only.")
        return 2
    s = settings
    client_id = s.google_ads_sandbox_client_id or s.google_client_id
    client_secret = s.google_ads_sandbox_client_secret or s.google_client_secret
    need = (("GOOGLE_ADS_SANDBOX_DEVELOPER_TOKEN", s.google_ads_sandbox_developer_token),
            ("GOOGLE_ADS_SANDBOX_REFRESH_TOKEN", s.google_ads_sandbox_refresh_token),
            ("GOOGLE_ADS_SANDBOX_LOGIN_CUSTOMER_ID", s.google_ads_sandbox_login_customer_id),
            ("GOOGLE_ADS_SANDBOX_CUSTOMER_ID", s.google_ads_sandbox_customer_id),
            ("GOOGLE_ADS_SANDBOX_CLIENT_ID or GOOGLE_CLIENT_ID", client_id),
            ("GOOGLE_ADS_SANDBOX_CLIENT_SECRET or GOOGLE_CLIENT_SECRET", client_secret))
    missing = [n for n, v in need if not v]
    if missing:
        print("Set these in backend/.env first: " + ", ".join(missing) + " (see docs/INTEGRATIONS.md).")
        return 2

    customer = ad_platforms._digits(s.google_ads_sandbox_customer_id)
    manager = ad_platforms._digits(s.google_ads_sandbox_login_customer_id)
    token = access_token(client_id, client_secret, s.google_ads_sandbox_refresh_token)

    # Run the app's own code, but with the test account instead of an owner's saved connection (no database).
    s.google_ads_developer_token = s.google_ads_sandbox_developer_token
    ad_platforms.get_integration = lambda db, user_id, provider: SimpleNamespace(
        meta={"ads_customer_id": customer, "ads_login_customer_id": manager})

    if a.delete:
        _, headers = ad_platforms._google(None, 0, token)
        r = httpx.post(f"{ad_platforms.GOOGLE_ADS}/customers/{customer}/campaigns:mutate", headers=headers, timeout=30,
                       json={"operations": [{"remove": a.delete}]})
        if r.status_code >= 400:
            print(f"Google Ads answered {r.status_code}: {r.text[:500]}")
            return 1
        print("Deleted.")
        return 0

    c = Campaign(id=0, user_id=0, platform="google", name=a.name, objective="leads", daily_budget=a.budget,
                 creative={}, targeting={})
    print(f"Publishing to test account {customer} (manager {manager}) with Google Ads API {ad_platforms.GOOGLE_ADS_VERSION}...")
    try:
        ad_platforms.google_publish(None, c, token)
    except HTTPException as e:
        print(f"Stopped: {e.detail}")
        return 1
    print(f"  campaign     {c.external_id}")
    print(f"  status       {c.status}")
    try:  # read it back, through the app's own sync, to prove reporting works too
        ad_platforms.google_sync(None, c, token)
        print(f"  synced       spend {c.spend}, impressions {c.impressions}, clicks {c.clicks}")
    except HTTPException as e:
        print(f"  sync failed: {e.detail}")
    print(f"Done. The campaign is PAUSED. Remove it with: scripts/google_ads_sandbox.py --delete {c.external_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
