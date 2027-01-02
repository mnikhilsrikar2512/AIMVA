"""A new ad comes filled in (app/ad_fill.py): what the owner typed wins, their past ads come next, then a start for the trade."""
import pytest
from sqlalchemy import select

from app import ad_fill
from app.models import User


def _biz(db, industry="services", company="Khan's Fitness Studio", **profile):
    me = db.scalar(select(User))
    me.company, me.industry = company, industry
    me.onboarding_answers = {"profile": {"name": company, **profile}}
    db.commit()


def _draft(auth_client, prompt, platform="meta"):
    r = auth_client.post("/api/campaigns/draft", json={"prompt": prompt, "platform": platform})
    assert r.status_code == 200, r.text
    return r.json()


def test_the_owners_screenshot_comes_filled_in(auth_client, db):
    """Owner, 2027-01-02: "auto fill these": Who was Anyone, Other headlines blank, two hashtags, Learn more."""
    _biz(db, area="Madhapur", city="Hyderabad")
    c = _draft(auth_client, "Run an ad for our kickboxing trial offer")
    cr, t = c["creative"], c["targeting"]
    assert t["interests"].split(", ")[:2] == ["Kickboxing", "Martial arts"] and (t["age_min"], t["age_max"]) == (18, 50)
    assert t["genders"] == [] and not t.get("widen") and not c["lead_form"].get("call_back")  # never guessed
    assert cr["headline"] == "Kickboxing trial offer" and cr["text"].startswith("Kickboxing trial offer at Khan's")
    assert len(cr["headlines"]) >= 3 and len({h.lower() for h in [cr["headline"], *cr["headlines"]]}) == len(cr["headlines"]) + 1
    assert all(len(h) <= 40 for h in cr["headlines"])
    assert cr["cta"] == "Sign up"
    assert "#Kickboxing" in cr["hashtags"] and "#MadhapurGym" in cr["hashtags"] and len(cr["hashtags"]) == 8


def test_what_the_owner_typed_wins(auth_client, db):
    _biz(db)
    t = _draft(auth_client, "Kickboxing ad for women 25 to 35 in Madhapur")["targeting"]
    assert (t["age_min"], t["age_max"], t["genders"]) == (25, 35, [2])
    c = _draft(auth_client, "WhatsApp ad for our kickboxing trial")
    assert c["creative"]["cta"] == "Send message"


def test_every_filled_line_can_be_changed(auth_client, db):
    _biz(db)
    c = _draft(auth_client, "Run an ad for our kickboxing trial offer")
    out = auth_client.patch(f"/api/campaigns/{c['id']}", json={
        "targeting": {**c["targeting"], "interests": ""}, "creative": {**c["creative"], "headlines": ["Mine"], "hashtags": ["#Mine"], "cta": "Call us"},
        "lead_form": {"fields": ["full_name", "phone_number", "email"]}}).json()
    assert out["targeting"]["interests"] == "" and out["creative"]["headlines"] == ["Mine"] and out["creative"]["hashtags"] == ["#Mine"]
    assert out["creative"]["cta"] == "Call us" and out["lead_form"]["fields"][-1] == "email"


@pytest.mark.parametrize("offer,business,industry,want", [
    ("2 BHK flats", "Green Homes", "real_estate", {}), ("home loan offer", "FinCo", "services", {}),  # Meta allows neither ages nor interests
    ("teeth whitening", "Smile Dental", "healthcare", {"age_min": 18, "age_max": 65, "interests": ""}),
    ("something new", "Acme", "", {"age_min": 18, "age_max": 65, "interests": ""}),
])
def test_no_guess_where_there_should_be_none(offer, business, industry, want):
    assert ad_fill.audience(ad_fill.trade(offer, business, industry), offer) == want


def test_an_offer_in_another_script_gets_no_english_headlines():
    assert ad_fill.headlines("కిక్‌బాక్సింగ్", [], "కిక్‌బాక్సింగ్ ట్రయల్", "Khan's", "Madhapur") == []


def test_google_ads_keep_their_open_audience(auth_client, db):
    from app.config import settings
    _biz(db)
    if not getattr(settings, "feature_google_ads", False):
        pytest.skip("Google ads are off")
    t = _draft(auth_client, "Run an ad for our kickboxing trial offer", "google")["targeting"]
    assert (t["age_min"], t["age_max"], t["interests"]) == (18, 65, "")
