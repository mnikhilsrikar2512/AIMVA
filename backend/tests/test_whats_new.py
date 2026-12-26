"""Something new after sign-up (app/whats_new.py): compare, choose, and nothing live changes until the owner says so."""
from sqlalchemy import select

from app import presence, whats_new
from app.models import Site, User
from app.routers import providers

from .test_sites_leads import make_site

OLD, NEW = "+91 98765 43210", "+919848022077"


def _ws(db):
    db.expire_all()
    return db.scalar(select(User).where(User.email == "owner@example.com"))


def _new_site_read(db, **facts):
    """What POST /api/start/scan leaves behind after reading the new website."""
    ws = _ws(db)
    ws.onboarding_answers = {**(ws.onboarding_answers or {}), presence.SITE_KEY: {"facts": facts, "url": "https://new.example"}}
    db.commit()


def _known(db, **profile):
    ws = _ws(db)
    ws.onboarding_answers = {**(ws.onboarding_answers or {}), "profile": profile, "confirmed_facts": {"offer": "10% off"}}
    db.commit()


def test_giving_up_a_scan_leaves_everything_as_it_was(auth_client, db):
    _known(db, phone=OLD)
    before = dict(_ws(db).onboarding_answers)
    assert auth_client.post("/api/new/start").json()["facts"]["phone"] == OLD
    _new_site_read(db, phone=NEW, offer="Free check-up")
    auth_client.post("/api/new/start")  # changed what they gave: the first read is dropped
    assert presence.SITE_KEY not in _ws(db).onboarding_answers
    _new_site_read(db, phone=NEW)
    auth_client.post("/api/new/cancel")
    assert _ws(db).onboarding_answers == before


def test_only_what_changed_is_listed(auth_client, db):
    _known(db, phone=OLD)
    auth_client.post("/api/new/start")
    _new_site_read(db, phone=NEW, offer="Free check-up")
    r = auth_client.post("/api/new/finish", json={"phone": NEW, "offer": "10% off"}).json()  # they kept their old offer
    assert [(c["key"], c["old"], c["new"]) for c in r["changes"]] == [("phone", OLD, NEW)]
    facts = whats_new.known(_ws(db))
    assert facts["phone"] == NEW and facts["offer"] == "10% off"
    assert auth_client.post("/api/new/finish", json={"phone": NEW}).status_code == 409  # nothing was started


def test_page_gets_a_waiting_version_and_changes_only_on_yes(auth_client, client, db, monkeypatch):
    monkeypatch.setattr(providers, "writer", lambda *a, **k: None)  # a new number alone needs no writer
    s = make_site(auth_client)
    auth_client.post(f"/api/sites/{s['id']}/deploy", json={"target": "aimva"})
    _known(db, phone=OLD)
    auth_client.post("/api/new/start")
    out = auth_client.post("/api/new/finish", json={"phone": NEW}).json()
    assert out["pages"] == [{"id": s["id"], "name": s["name"], "live": True}]
    w = auth_client.post(f"/api/new/pages/{s['id']}").json()
    live = client.get(f"/s/{s['slug']}").text
    assert "9876543210" in live and "9848022077" not in live  # still the old page
    fresh = auth_client.get(f"/api/sites/{s['id']}/preview", params={"version": w["fresh"]}).text
    assert "wa.me/919848022077" in fresh and "9876543210" not in fresh and "data-aimva-lead" in fresh
    auth_client.post(f"/api/sites/{s['id']}/versions/{w['fresh']}/restore")
    assert "9848022077" in client.get(f"/s/{s['slug']}").text
    db.expire_all()
    assert whats_new._digits(db.get(Site, s["id"]).brief["phone"]) == "9848022077"
    auth_client.post(f"/api/sites/{s['id']}/versions/{w['now']}/restore")  # and back again
    assert "9876543210" in client.get(f"/s/{s['slug']}").text


def test_other_changes_go_to_the_writer_and_a_failed_one_saves_nothing(auth_client, db, monkeypatch):
    s = make_site(auth_client)
    _known(db, phone=OLD)
    auth_client.post("/api/new/start")
    auth_client.post("/api/new/finish", json={"services": ["Villas", "Plots"]})
    count = len(auth_client.get(f"/api/sites/{s['id']}/versions").json())
    monkeypatch.setattr(providers, "writer", lambda *a, **k: None)
    assert auth_client.post(f"/api/new/pages/{s['id']}").status_code == 503
    asked = []
    monkeypatch.setattr(providers, "writer", lambda *a, **k: lambda p, **kw: asked.append(p) or "sorry")
    assert auth_client.post(f"/api/new/pages/{s['id']}").status_code == 502
    assert "services: Villas, Plots" in asked[0]
    assert len(auth_client.get(f"/api/sites/{s['id']}/versions").json()) == count


def test_a_new_number_still_goes_in_when_the_writer_fails(auth_client, db, monkeypatch):
    s = make_site(auth_client)
    _known(db, phone=OLD)
    auth_client.post("/api/new/start")
    auth_client.post("/api/new/finish", json={"phone": NEW, "price_from": "Rs 500"})
    monkeypatch.setattr(providers, "writer", lambda *a, **k: lambda p, **kw: None)
    w = auth_client.post(f"/api/new/pages/{s['id']}").json()
    assert w["left"] == ["price_from"]
    assert "9848022077" in auth_client.get(f"/api/sites/{s['id']}/versions/{w['fresh']}").json()["html"]


def test_another_project_cannot_see_or_renew_the_page(auth_client, other_client, db):
    s = make_site(auth_client)
    w = auth_client.get(f"/api/sites/{s['id']}/versions").json()[0]["id"]
    assert other_client.post(f"/api/new/pages/{s['id']}").status_code == 404
    mine = make_site(other_client)
    assert other_client.get(f"/api/sites/{mine['id']}/preview", params={"version": w}).status_code == 404


def test_phone_swap_keeps_spacing_and_leaves_longer_numbers_alone():
    page = '<a href="tel:+919876543210">98765 43210</a> GST 1234598765432109'
    assert whats_new.swap(page, "phone", [OLD], NEW) == ('<a href="tel:+919848022077">98480 22077</a> GST 1234598765432109', True)
    assert whats_new.swap("<p>A &amp; B</p>", "business", ["A & B"], "C & D") == ("<p>C &amp; D</p>", True)
