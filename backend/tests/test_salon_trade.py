"""Salons have their own words (owner, 2026-11-29): an appointment, not a meeting; "Book now", not "Get a free quote";
a service menu and stylists. Salon, spa, parlour and barber sentences all get them on the page, in the WhatsApp
welcome and on the calendar."""
import pytest
from sqlalchemy import select

from app import booking
from app.agents import concierge
from app.idea_sense import read_idea, read_kind
from app.models import BookingSettings, Lead, User
from app.quality import PLAYBOOKS, match_playbook

SALONS = [
    "Glow Up Unisex Salon in Kondapur, Hyderabad. Haircuts, hair colour, facials and bridal makeup.",
    "Day spa in Indiranagar, massages and facials",
    "Beauty parlour in Dilsukhnagar for threading, waxing and bridal mehendi",
    "Barber shop in Andheri, haircuts and beard trims",
    "Ladies beauty parlor near Ameerpet",
    "Hair studio in Koramangala, cuts and colour",
    "सैलून कुकटपल्ली में, हेयरकट और फेशियल",
    "కుకట్‌పల్లిలో బ్యూటీ పార్లర్",
]


@pytest.mark.parametrize("idea", SALONS)
def test_salon_spa_parlour_barber_are_the_beauty_trade(idea):
    assert read_kind(idea) == ("local_service", "beauty")
    assert read_idea(idea)["profile"]["industry"] == "beauty"


@pytest.mark.parametrize("idea", ["Gym in Madhapur", "Plumbing and electrician services in Gachibowli",
                                  "Pet grooming in HSR Layout", "Dental clinic in Kukatpally"])
def test_other_trades_stay_out_of_beauty(idea):
    assert read_kind(idea)[1] != "beauty"


def test_beauty_playbook_words():
    assert match_playbook("", "beauty") == "beauty"
    assert match_playbook("Unisex salon") == "beauty" and match_playbook("barber shop") == "beauty"
    p = PLAYBOOKS["beauty"]
    assert p["cta"] == "Book now" and p["form_title"] == "Book an appointment"
    words = " ".join([p["guidance"], *p["safe_features"]]).lower()
    assert "service menu" in words and "stylist" in words and "appointment" in words
    assert "quote" not in p["cta"].lower() and "meeting" not in p["form_title"].lower()
    # spa words don't steal other trades
    assert match_playbook("office space for rent") != "beauty"


def _salon_owner(db, auth_client, monkeypatch, idea=SALONS[0]):
    monkeypatch.setattr("app.routers.agents._run_launch", lambda job_id: None)
    r = auth_client.post("/api/start", json={"idea": idea})
    assert r.status_code == 200, r.text
    assert r.json()["profile"]["industry"] == "beauty"
    me = db.scalar(select(User).where(User.email == "owner@example.com"))
    db.refresh(me)
    return me


def test_salon_whatsapp_welcome_offers_an_appointment(auth_client, db, monkeypatch):
    me = _salon_owner(db, auth_client, monkeypatch)
    assert me.industry == "beauty"
    text = concierge._english(db, me, Lead(user_id=me.id, name="Priya S"), "welcome", None)
    assert "appointment" in text and "meeting" not in text and "quote" not in text.lower()


def test_salon_calendar_says_appointment(auth_client, db, monkeypatch):
    me = _salon_owner(db, auth_client, monkeypatch, SALONS[3])
    assert booking.label_for(me, BookingSettings(user_id=me.id, label="")) == "appointment"


def test_salon_page_says_book_now(auth_client):
    # the page /api/start makes by itself (the test client runs the background job before returning)
    out = auth_client.post("/api/start", json={"idea": SALONS[0]}).json()
    assert out["profile"]["industry"] == "beauty"
    job_id = out["job_id"] or auth_client.post("/api/start/name", json={"name": "Glow Studio"}).json()["job_id"]  # no name: asked first
    job = auth_client.get(f"/api/agents/jobs/{job_id}").json()
    assert job["status"] == "done", job
    site = auth_client.get(f"/api/sites/{job['result']['site_id']}").json()
    assert site["brief"]["cta"] == "Book now" and site["brief"]["form_title"] == "Book an appointment"
    assert "Book now" in site["html"] and "Get a free quote" not in site["html"]
