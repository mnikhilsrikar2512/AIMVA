"""European ads from Meta's Ad Library as a reference before AIMVA has its own results, adapted to the business's country."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app import ad_insights, ad_library
from app.config import settings
from app.models import Campaign, User

GRAPH = "https://graph.facebook.com/v21.0"


@pytest.fixture(autouse=True)
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(ad_library, "CACHE", tmp_path / "ad_library.json")


def _ad(title, body, days, running=True, now=datetime(2026, 12, 20, tzinfo=timezone.utc)):
    start = (now - timedelta(days=days)).date().isoformat()
    ad = {"ad_creative_link_titles": [title], "ad_creative_bodies": [body], "ad_delivery_start_time": start}
    if not running:
        ad["ad_delivery_stop_time"] = (now - timedelta(days=1)).date().isoformat()
    return ad


def _owner(db):
    return db.scalar(select(User).where(User.email == "owner@example.com"))


def test_off_without_a_token(monkeypatch):
    monkeypatch.setattr(settings, "meta_ad_library_token", "")
    assert ad_library.refresh(["Dental clinic"]) == 0


def test_long_running_european_ads_become_patterns(monkeypatch, mock_http):
    monkeypatch.setattr(settings, "meta_ad_library_token", "LIB")
    long = [_ad("Whitening", "20% off whitening this month. Book today.", 90) for _ in range(14)]
    short = [_ad("Smile", "We are a friendly clinic", 5, running=False) for _ in range(10)]
    route = mock_http.get(f"{GRAPH}/ads_archive").respond(json={"data": long + short})
    assert ad_library.refresh(["Dental clinic"], datetime(2026, 12, 20, tzinfo=timezone.utc)) == 1
    q = route.calls[0].request.url.params
    assert q["search_terms"] == "dentist" and "GB" in q["ad_reached_countries"] and q["ad_type"] == "ALL"
    keys = [k for k, _ in ad_library.patterns("Dentist")]
    assert "offer" in keys and "urgency" in keys
    assert ad_library.refresh(["Dental clinic"]) == 0  # once a week per trade


def test_too_few_ads_teach_nothing():
    assert ad_library.patterns_of([("H", "20% off", 90, True)] * 3) == []


def test_reference_is_adapted_to_the_business_country(auth_client, db, monkeypatch):
    monkeypatch.setattr(ad_library, "patterns", lambda industry: [("offer", 0.8)])
    u = _owner(db)
    u.industry = "Dentist"
    db.add(Campaign(user_id=u.id, platform="meta", name="x", targeting={"country": "IN"}))
    db.commit()
    h = ad_insights.hint(db, "Dentist", user=u)
    assert "concrete offer" in h and "India" in h and "rupee" in h
    db.query(Campaign).delete()
    db.add(Campaign(user_id=u.id, platform="meta", name="x", targeting={"country": "US"}))
    db.commit()
    assert "United States" in ad_insights.hint(db, "Dentist", user=u)
    db.query(Campaign).delete()
    db.add(Campaign(user_id=u.id, platform="meta", name="x", targeting={"country": "GB"}))
    db.commit()
    h = ad_insights.hint(db, "Dentist", user=u)
    assert "concrete offer" in h and "write for" not in h  # UK/EU: no change


def test_picture_hint_feels_local(auth_client, db, monkeypatch):
    monkeypatch.setattr(ad_library, "patterns", lambda industry: [("price", 0.6)])
    u = _owner(db)
    u.industry = "Salon"
    db.commit()
    h = ad_insights.picture_hint(db, u)
    assert "India" in h and "price" in h  # no campaign yet: the install's time zone (IST) says India
