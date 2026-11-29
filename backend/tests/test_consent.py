"""The consent record: what each lead agreed to, when and where (app/consent.py)."""
from sqlalchemy import select

from app import consent
from app.models import LeadConsent

from .test_sites_leads import make_site

PHONE = "+919812345678"


def _published(auth_client):
    s = make_site(auth_client)
    auth_client.post(f"/api/sites/{s['id']}/deploy", json={"target": "aimva"})
    return s


def test_form_lead_records_what_they_agreed_to(auth_client, client, db):
    s = _published(auth_client)
    r = client.post(f"/api/public/sites/{s['slug']}/lead", data={"name": "Ravi", "phone": PHONE, "callback": "yes"},
                    headers={"user-agent": "Mozilla/5.0 test"})
    assert r.json() == {"ok": True}
    lead = auth_client.get("/api/leads").json()[0]
    rows = auth_client.get(f"/api/leads/{lead['id']}").json()["consents"]
    assert [(r["purpose"], r["granted"], r["source"]) for r in rows] == [("contact", True, "website"), ("call", True, "website")]
    assert rows[0]["notice"] == consent.FORM_NOTICE and s["slug"] in rows[0]["ref"]
    assert rows[1]["notice"] == consent.CALL_CHECKBOX
    stored = db.scalar(select(LeadConsent).order_by(LeadConsent.id))
    assert stored.ip_hash and stored.ip_hash != "testclient" and stored.user_agent == "Mozilla/5.0 test"
    assert "ip_hash" not in rows[0]  # the owner never sees the hash or the visitor's address


def test_no_call_box_means_no_call_consent(auth_client, client):
    s = _published(auth_client)
    client.post(f"/api/public/sites/{s['slug']}/lead", data={"name": "Ravi", "phone": PHONE})
    lead = auth_client.get("/api/leads").json()[0]
    assert [r["purpose"] for r in auth_client.get(f"/api/leads/{lead['id']}").json()["consents"]] == ["contact"]


def test_opt_out_is_a_withdrawal_and_start_restores(auth_client, db):
    lead = auth_client.post("/api/leads", json={"name": "Ravi", "phone": PHONE}).json()
    auth_client.post(f"/api/leads/{lead['id']}/opt-out", json={"note": "Asked on the phone"})
    auth_client.delete(f"/api/leads/{lead['id']}/opt-out")
    rows = auth_client.get(f"/api/leads/{lead['id']}").json()["consents"]
    assert [(r["purpose"], r["granted"], r["source"]) for r in rows] == [
        ("contact", True, "manual"), ("all", False, "manual"), ("contact", True, "manual")]
    assert "Asked on the phone" in rows[1]["notice"]


def test_served_page_shows_the_notice_and_privacy_link(auth_client, client):
    s = _published(auth_client)
    html = client.get(f"/s/{s['slug']}").text
    assert "aimva-notice" in html and f"/s/{s['slug']}/privacy" in html


def test_instant_submission_is_dropped(auth_client, client):
    s = _published(auth_client)
    assert client.post(f"/api/public/sites/{s['slug']}/lead",
                       data={"name": "Bot", "phone": PHONE, "aimva_t": "40"}).json() == {"ok": True}
    assert auth_client.get("/api/leads").json() == []


def test_other_business_cannot_read_consents(auth_client, other_client):
    lead = auth_client.post("/api/leads", json={"name": "Ravi", "phone": PHONE}).json()
    assert other_client.get(f"/api/leads/{lead['id']}").status_code == 404
