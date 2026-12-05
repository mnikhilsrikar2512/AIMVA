"""Plan limits on the paid work (pictures, ad sets, live pages, call minutes), and their production default."""
import io

from PIL import Image
from sqlalchemy import func, select

from app import billing
from app.config import settings
from app.models import UsageEvent


def _count(db, meter):
    return db.scalar(select(func.coalesce(func.sum(UsageEvent.quantity), 0)).where(UsageEvent.meter == meter))


def test_enforcement_defaults_on_in_production_only(monkeypatch):
    monkeypatch.delenv("BILLING_ENFORCE", raising=False)
    monkeypatch.setattr(settings, "environment", "production")
    assert billing.enforce() is True
    monkeypatch.setattr(settings, "environment", "development")
    assert billing.enforce() is False
    monkeypatch.setenv("BILLING_ENFORCE", "true")
    assert billing.enforce() is True
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setenv("BILLING_ENFORCE", "false")
    assert billing.enforce() is False


def _picture(auth_client):
    buf = io.BytesIO()
    Image.new("RGB", (600, 600), "teal").save(buf, "PNG")
    r = auth_client.post("/api/content/image/upload", files={"file": ("a.png", buf.getvalue(), "image/png")})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def test_ad_set_counts_one_picture_per_size_and_stops_at_the_limit(auth_client, db, monkeypatch):
    aid = _picture(auth_client)
    assert _count(db, "images") == 0  # the owner's own upload is free
    body = {"headline": "Fresh chai", "cta": "Order now", "sizes": ["1:1", "9:16", "16:9"]}
    r = auth_client.post(f"/api/content/image/{aid}/adset", json=body)
    assert r.status_code == 200, r.text
    assert _count(db, "images") == 3
    monkeypatch.setitem(billing.PLANS["trial"]["limits"], "images", 4)
    monkeypatch.setenv("BILLING_ENFORCE", "true")
    r = auth_client.post(f"/api/content/image/{aid}/adset", json=body)
    assert r.status_code == 402
    assert _count(db, "images") == 3


def _site(auth_client, name):
    return auth_client.post("/api/sites", json={"business": name, "use_ai": False}).json()


def test_a_new_live_page_needs_room_on_the_plan(auth_client, db, monkeypatch):
    monkeypatch.setitem(billing.PLANS["trial"]["limits"], "sites", 1)
    monkeypatch.setenv("BILLING_ENFORCE", "true")
    a, b = _site(auth_client, "First"), _site(auth_client, "Second")
    r = auth_client.post(f"/api/sites/{a['id']}/publish", json={"name": "First", "slug": "first-x"})
    assert r.status_code == 200, r.text
    r = auth_client.post(f"/api/sites/{a['id']}/publish", json={"name": "First", "slug": "first-x"})
    assert r.status_code == 200  # republishing a live page is free
    r = auth_client.post(f"/api/sites/{b['id']}/publish", json={"name": "Second", "slug": "second-x"})
    assert r.status_code == 402
    r = auth_client.get(f"/api/sites/{b['id']}").json()
    assert r["slug"] != "second-x"  # refused before anything changed
    assert _count(db, "sites") == 0  # a standing count, never a usage row


def test_calls_are_refused_when_minutes_are_used_up(auth_client, monkeypatch):
    agent = auth_client.post("/api/voice/agents", json={"name": "Asha", "questions": ["Your name?"]}).json()
    monkeypatch.setitem(billing.PLANS["trial"]["limits"], "voice_minutes", 0)
    assert auth_client.post(f"/api/voice/agents/{agent['id']}/calls", json={}).status_code == 200  # not enforced
    monkeypatch.setenv("BILLING_ENFORCE", "true")
    assert auth_client.post(f"/api/voice/agents/{agent['id']}/calls", json={}).status_code == 402
