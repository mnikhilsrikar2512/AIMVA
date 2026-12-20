"""Google Ads and LinkedIn Ads: publish paused, switch on/off, sync results (HTTP mocked)."""
import json

import httpx
import pytest

from app import ad_platforms
from app.config import settings

from .helpers import connect
from .test_engage import new_campaign as _new_campaign


def new_campaign(c, platform="meta", **over):
    if platform == "google":  # a search ad needs the page it sends people to
        over.setdefault("creative", {"link": "https://acme.example/s/diwali", "headline": "Diwali offer on every visit today",
                                     "text": "Same-day visits. #diwali", "cta": "Book now"})
    return _new_campaign(c, platform=platform, **over)

G = ad_platforms.GOOGLE_ADS
LI = ad_platforms.LINKEDIN


@pytest.fixture
def google(db, monkeypatch, mock_http):
    monkeypatch.setattr(settings, "google_ads_developer_token", "DEVTOKEN")
    connect(db, "owner@example.com", "google", {"access_token": "gtok"},
            {"ads_customer_id": "123-456-7890", "ads_login_customer_id": "999-000-1111"})
    return {"group": mock_http.post(f"{G}/customers/1234567890/adGroups:mutate").respond(
                json={"results": [{"resourceName": "customers/1234567890/adGroups/5"}]}),
            "words": mock_http.post(f"{G}/customers/1234567890/adGroupCriteria:mutate").respond(json={"results": []}),
            "where": mock_http.post(f"{G}/customers/1234567890/campaignCriteria:mutate").respond(json={"results": []}),
            "ad": mock_http.post(f"{G}/customers/1234567890/adGroupAds:mutate").respond(json={"results": []})}


@pytest.fixture
def linkedin(db):
    connect(db, "owner@example.com", "linkedin", {"access_token": "ltok"},
            {"ad_account_id": "urn:li:sponsoredAccount:5001", "currency": "INR", "default_geo_urns": ["urn:li:geo:102713980"]})


def test_google_publish_creates_a_paused_search_campaign(auth_client, google, mock_http):
    budget = mock_http.post(f"{G}/customers/1234567890/campaignBudgets:mutate").respond(
        json={"results": [{"resourceName": "customers/1234567890/campaignBudgets/77"}]})
    camp = mock_http.post(f"{G}/customers/1234567890/campaigns:mutate").respond(
        json={"results": [{"resourceName": "customers/1234567890/campaigns/88"}]})
    c = new_campaign(auth_client, platform="google")
    p = auth_client.post(f"/api/campaigns/{c['id']}/publish").json()
    assert p["external_id"] == "customers/1234567890/campaigns/88" and p["status"] == "paused"
    req = budget.calls[0].request
    assert req.headers["developer-token"] == "DEVTOKEN" and req.headers["login-customer-id"] == "9990001111"
    assert req.headers["authorization"] == "Bearer gtok"
    assert json.loads(req.content)["operations"][0]["create"]["amountMicros"] == "25000000"
    create = json.loads(camp.calls[0].request.content)["operations"][0]["create"]
    assert create["status"] == "PAUSED" and create["campaignBudget"].endswith("/77") and create["advertisingChannelType"] == "SEARCH"
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 400  # not twice
    assert json.loads(google["group"].calls[0].request.content)["operations"][0]["create"]["campaign"].endswith("/88")
    ops = json.loads(google["words"].calls[0].request.content)["operations"]
    assert ops and ops[0]["create"]["keyword"]["matchType"] == "PHRASE" and ops[0]["create"]["adGroup"].endswith("/5")
    assert create["geoTargetTypeSetting"] == {"positiveGeoTargetType": "PRESENCE"}
    where = json.loads(google["where"].calls[0].request.content)["operations"][0]["create"]
    assert where["location"]["geoTargetConstant"] == "geoTargetConstants/2356"  # India, never worldwide
    ad = json.loads(google["ad"].calls[0].request.content)["operations"][0]["create"]["ad"]
    heads = [h["text"] for h in ad["responsiveSearchAd"]["headlines"]]
    assert 3 <= len(heads) <= 15 and all(len(h) <= 30 for h in heads) and heads[0] == "Diwali offer on every visit"
    descs = [d["text"] for d in ad["responsiveSearchAd"]["descriptions"]]
    assert 2 <= len(descs) <= 4 and all(len(d) <= 90 for d in descs) and "#" not in descs[0]
    assert ad["finalUrls"] == ["https://acme.example/s/diwali"]


def test_google_budget_is_whole_paise_and_needs_a_live_page(auth_client, google, mock_http):
    budget = mock_http.post(f"{G}/customers/1234567890/campaignBudgets:mutate").respond(json={"results": [{"resourceName": "b/1"}]})
    no_page = new_campaign(auth_client, platform="google", creative={"headline": "Hi"})
    r = auth_client.post(f"/api/campaigns/{no_page['id']}/publish")
    assert r.status_code == 400 and "page" in r.json()["detail"] and not budget.calls  # refused before anything is made
    mock_http.post(f"{G}/customers/1234567890/campaigns:mutate").respond(json={"results": [{"resourceName": "c/9"}]})
    odd = new_campaign(auth_client, platform="google", daily_budget=333.333)
    auth_client.post(f"/api/campaigns/{odd['id']}/publish")
    assert json.loads(budget.calls[0].request.content)["operations"][0]["create"]["amountMicros"] == "333330000"


def test_google_turn_on_and_sync(auth_client, google, mock_http):
    mock_http.post(f"{G}/customers/1234567890/campaignBudgets:mutate").respond(json={"results": [{"resourceName": "b/1"}]})
    mut = mock_http.post(f"{G}/customers/1234567890/campaigns:mutate").respond(
        json={"results": [{"resourceName": "customers/1234567890/campaigns/88"}]})
    c = new_campaign(auth_client, platform="google")
    auth_client.post(f"/api/campaigns/{c['id']}/publish")
    auth_client.patch(f"/api/campaigns/{c['id']}", json={"status": "active"})
    upd = json.loads(mut.calls[-1].request.content)["operations"][0]
    assert upd["update"]["status"] == "ENABLED" and upd["updateMask"] == "status"
    search = mock_http.post(f"{G}/customers/1234567890/googleAds:search").respond(json={"results": [
        {"metrics": {"costMicros": "12500000", "impressions": "1000", "clicks": "40"}},
        {"metrics": {"costMicros": "2500000", "impressions": "200", "clicks": "5"}}]})
    s = auth_client.post(f"/api/campaigns/{c['id']}/sync").json()
    assert (s["spend"], s["impressions"], s["clicks"]) == (15.0, 1200, 45)
    assert "campaign.id = 88" in json.loads(search.calls[0].request.content)["query"]


def test_google_needs_token_customer_and_budget(auth_client, db, mock_http, monkeypatch):
    connect(db, "owner@example.com", "google", {"access_token": "gtok"})
    c = new_campaign(auth_client, platform="google")
    assert "developer token" in auth_client.post(f"/api/campaigns/{c['id']}/publish").json()["detail"]
    monkeypatch.setattr(settings, "google_ads_developer_token", "DEVTOKEN")
    assert "customer ID" in auth_client.post(f"/api/campaigns/{c['id']}/publish").json()["detail"]
    auth_client.patch("/api/integrations/google/meta", json={"meta": {"ads_customer_id": "1234567890"}})
    zero = new_campaign(auth_client, platform="google", daily_budget=0)
    assert "budget" in auth_client.post(f"/api/campaigns/{zero['id']}/publish").json()["detail"]


def test_google_refusal_is_shown(auth_client, google, mock_http):
    mock_http.post(f"{G}/customers/1234567890/campaignBudgets:mutate").respond(
        403, json={"error": {"message": "The developer token is only approved for test accounts."}})
    c = new_campaign(auth_client, platform="google")
    r = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert r.status_code == 502 and "only approved for test accounts" in r.json()["detail"]
    assert auth_client.get("/api/campaigns").json()[0]["status"] == "draft"


def test_linkedin_publish_as_draft_then_sync(auth_client, linkedin, mock_http):
    group = mock_http.post(f"{LI}/adAccounts/5001/adCampaignGroups").respond(201, headers={"x-restli-id": "601"})
    camp = mock_http.post(f"{LI}/adAccounts/5001/adCampaigns").respond(201, headers={"x-restli-id": "701"})
    c = new_campaign(auth_client, platform="linkedin")
    p = auth_client.post(f"/api/campaigns/{c['id']}/publish").json()
    assert p["external_id"] == "701" and p["status"] == "paused"
    assert group.calls[0].request.headers["linkedin-version"] == ad_platforms.LINKEDIN_VERSION
    body = json.loads(camp.calls[0].request.content)
    assert body["status"] == "DRAFT" and body["campaignGroup"] == "urn:li:sponsoredCampaignGroup:601"
    assert body["dailyBudget"] == {"amount": "25.00", "currencyCode": "INR"} and body["objectiveType"] == "LEAD_GENERATION"
    assert body["targetingCriteria"]["include"]["and"][0]["or"]["urn:li:adTargetingFacet:locations"] == ["urn:li:geo:102713980"]

    stats = mock_http.get(url__startswith=f"{LI}/adAnalytics").respond(json={"elements": [
        {"impressions": 500, "clicks": 12, "costInLocalCurrency": "830.50"}]})
    s = auth_client.post(f"/api/campaigns/{c['id']}/sync").json()
    assert (s["spend"], s["impressions"], s["clicks"]) == (830.5, 500, 12)
    assert "urn%3Ali%3AsponsoredCampaign%3A701" in str(stats.calls[0].request.url)

    pause = mock_http.post(f"{LI}/adAccounts/5001/adCampaigns/701").respond(204)
    auth_client.patch(f"/api/campaigns/{c['id']}", json={"status": "active"})
    assert json.loads(pause.calls[0].request.content) == {"patch": {"$set": {"status": "ACTIVE"}}}
    assert pause.calls[0].request.headers["x-restli-method"] == "PARTIAL_UPDATE"


def test_linkedin_needs_account_and_location(auth_client, db):
    connect(db, "owner@example.com", "linkedin", {"access_token": "ltok"}, {"ad_account_id": "5001"})
    c = new_campaign(auth_client, platform="linkedin")
    assert "location" in auth_client.post(f"/api/campaigns/{c['id']}/publish").json()["detail"]
