"""Do Not Disturb check before automated calls (app/dnd.py): dormant by default, and when on, a DND number is
only called when that lead said yes to a call."""
import pytest
from sqlalchemy import select

from app import consent, dnd
from app.models import DndCheck, Lead

PHONE = "+919876543210"
TWILIO = "https://api.twilio.com/2010-04-01/Accounts/AC1/Calls.json"
DND_URL = "https://dnd.example.com/check"


@pytest.fixture
def line(auth_client, mock_http):
    auth_client.post("/api/integrations/twilio/key", json={"values": {"account_sid": "AC1", "auth_token": "t", "from_number": "+15550001"}})
    agent = auth_client.post("/api/voice/agents", json={"name": "Asha"}).json()
    return agent, mock_http.post(TWILIO).respond(201, json={"sid": "CA1"})


@pytest.fixture
def dnd_on(monkeypatch):
    monkeypatch.setenv("DND_PROVIDER", "http")
    monkeypatch.setenv("DND_API_URL", DND_URL)
    monkeypatch.setenv("DND_API_KEY", "k")


def test_dormant_by_default(auth_client, line):
    agent, twilio = line
    assert not dnd.active()
    assert auth_client.post(f"/api/voice/agents/{agent['id']}/dial", json={"to": PHONE}).status_code == 200
    assert twilio.called


def test_dnd_number_without_consent_is_not_called(auth_client, line, dnd_on, mock_http, db):
    agent, twilio = line
    look = mock_http.get(url__startswith=DND_URL).respond(json={"dnd": True})
    r = auth_client.post(f"/api/voice/agents/{agent['id']}/dial", json={"to": PHONE})
    assert r.status_code == 409 and "Do Not Disturb" in r.json()["detail"] and not twilio.called
    assert look.calls[0].request.url.params["number"] == "9876543210"
    assert db.scalar(select(DndCheck)).on_list is True
    auth_client.post(f"/api/voice/agents/{agent['id']}/dial", json={"to": PHONE})
    assert look.call_count == 1  # cached


def test_number_not_on_the_list_is_called(auth_client, line, dnd_on, mock_http):
    agent, twilio = line
    mock_http.get(url__startswith=DND_URL).respond(json={"dnd": False})
    assert auth_client.post(f"/api/voice/agents/{agent['id']}/dial", json={"to": PHONE}).status_code == 200
    assert twilio.called


def test_lead_who_asked_for_a_call_is_called_without_a_lookup(auth_client, line, dnd_on, mock_http, db):
    agent, twilio = line
    look = mock_http.get(url__startswith=DND_URL).respond(json={"dnd": True})
    lead = auth_client.post("/api/leads", json={"name": "Ravi", "phone": PHONE}).json()
    row = db.get(Lead, lead["id"])
    consent.record(db, row, "call", True, "website", consent.CALL_CHECKBOX)
    db.commit()
    r = auth_client.post(f"/api/leads/{lead['id']}/call", json={})
    assert r.status_code == 200, r.text
    assert twilio.called and not look.called


def test_lookup_failure_refuses_a_call_without_consent(auth_client, line, dnd_on, mock_http):
    agent, twilio = line
    mock_http.get(url__startswith=DND_URL).respond(500)
    r = auth_client.post(f"/api/voice/agents/{agent['id']}/dial", json={"to": PHONE})
    assert r.status_code == 409 and not twilio.called


def test_non_indian_numbers_are_not_looked_up(db, dnd_on, mock_http):
    look = mock_http.get(url__startswith=DND_URL).respond(json={"dnd": True})
    assert dnd.on_list(db, "+15550001234") is None and not look.called
