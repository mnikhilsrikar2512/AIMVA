"""Google Ads, LinkedIn ads and Razorpay payments are off until each is tested live (settings.feature_*)."""
from app.config import settings


def test_flags_are_off_by_default(auth_client):
    me = auth_client.get("/api/auth/me").json()["user"]
    assert me["features"] == {"google_ads": False, "linkedin_ads": False, "payments": False,
                              "google_calendar": False}
    assert settings.ad_platforms() == ("meta", "other")


def test_google_and_linkedin_campaigns_are_refused(auth_client):
    for platform in ("google", "linkedin"):
        r = auth_client.post("/api/campaigns", json={"platform": platform, "name": "Test ad"})
        assert r.status_code == 409 and "isn't available yet" in r.json()["detail"]
    assert auth_client.post("/api/campaigns", json={"platform": "meta", "name": "Test ad"}).status_code == 200


def test_linkedin_is_hidden_from_integrations(auth_client):
    rows = {i["provider"] for i in auth_client.get("/api/integrations").json()}
    assert "linkedin" not in rows and "google" in rows  # Google stays: sign-in and Sheets sync use it
    assert auth_client.get("/api/integrations/linkedin/connect").status_code == 404


def test_payments_stay_off_even_with_keys(auth_client, monkeypatch):
    for k in ("RAZORPAY_KEY_ID", "RAZORPAY_KEY_SECRET", "RAZORPAY_WEBHOOK_SECRET", "RAZORPAY_PLAN_STARTER"):
        monkeypatch.setenv(k, "x")
    assert auth_client.get("/api/billing").json()["payments_enabled"] is False
    assert auth_client.post("/api/billing/checkout", json={"plan": "starter"}).status_code >= 400


def test_flags_turn_on(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "feature_linkedin_ads", True)
    assert auth_client.get("/api/auth/me").json()["user"]["features"]["linkedin_ads"] is True
    assert "linkedin" in {i["provider"] for i in auth_client.get("/api/integrations").json()}


def test_one_switch_hides_untested_modules_in_production(monkeypatch):
    from app.config import hide_untested_default
    monkeypatch.delenv("PILOT_HIDE_UNTESTED", raising=False)
    assert hide_untested_default("production") is True
    assert hide_untested_default("development") is False
    monkeypatch.setenv("PILOT_HIDE_UNTESTED", "false")
    assert hide_untested_default("production") is False


def test_hidden_checkout_is_refused(auth_client):
    r = auth_client.post("/api/billing/checkout", json={"plan": "starter"})
    assert r.status_code == 409 and "coming soon" in r.json()["detail"]
