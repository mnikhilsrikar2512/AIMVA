"""Reminder calls: the scheduler rings a lead once before their booked visit, inside the rules every call follows."""
from datetime import timedelta

from sqlalchemy import func, select

from app import booking as B
from app import opt_out
from app.agents import scheduler
from app.models import Booking, Call, Lead, LeadEvent, VoiceAgent

PHONE = "+919800000001"
TWILIO = {"values": {"account_sid": "AC1", "auth_token": "tok", "from_number": "+15550001"}}
URL = "https://api.twilio.com/2010-04-01/Accounts/AC1/Calls.json"


def _setup(c, db, hours=20, twilio=True, kind="visit"):
    a = c.post("/api/voice/agents", json={"name": "Sales"}).json()
    if twilio:
        assert c.post("/api/integrations/twilio/key", json=TWILIO).status_code == 200
    uid = db.get(VoiceAgent, a["id"]).user_id
    lead = Lead(user_id=uid, name="Priya Sharma", phone=PHONE)
    db.add(lead)
    db.commit()
    at = B.now() + timedelta(hours=hours)
    b = Booking(user_id=uid, lead_id=lead.id, kind=kind, starts_at=at, ends_at=at + timedelta(minutes=30), seat=0, phone=PHONE)
    db.add(b)
    db.commit()
    return a, lead, b


def _calls(db, lead):
    db.expire_all()
    return list(db.scalars(select(Call).where(Call.lead_id == lead.id)))


def test_one_reminder_call_per_visit(auth_client, db, mock_http):
    route = mock_http.post(URL).respond(201, json={"sid": "CA1"})
    _, lead, _ = _setup(auth_client, db)
    assert B.place_reminder_calls(db) == 1
    calls = _calls(db, lead)
    assert [c.kind for c in calls] == ["reminder"] and route.call_count == 1
    assert B.place_reminder_calls(db) == 0  # the marker stops a second call next minute
    assert len(_calls(db, lead)) == 1


def test_moved_visit_gets_its_own_reminder(auth_client, db, mock_http):
    mock_http.post(URL).respond(201, json={"sid": "CA1"})
    _, lead, b = _setup(auth_client, db)
    B.place_reminder_calls(db)
    b.starts_at += timedelta(hours=3)
    b.ends_at += timedelta(hours=3)
    db.commit()
    assert B.place_reminder_calls(db) == 1


def test_outside_the_window_or_not_a_visit_no_call(auth_client, db, mock_http):
    route = mock_http.post(URL).respond(201, json={"sid": "CA1"})
    _, lead, b = _setup(auth_client, db, hours=40)
    assert B.place_reminder_calls(db) == 0
    b.starts_at = B.now() + timedelta(hours=1)  # too close: the WhatsApp "soon" reminder covers it
    db.commit()
    assert B.place_reminder_calls(db) == 0
    b.starts_at, b.kind = B.now() + timedelta(hours=20), "callback"  # a call back is the call itself
    db.commit()
    assert B.place_reminder_calls(db) == 0
    b.kind, b.status = "visit", "cancelled"
    db.commit()
    assert B.place_reminder_calls(db) == 0 and route.call_count == 0


def test_no_twilio_skips_quietly_and_calls_once_connected(auth_client, db, mock_http):
    route = mock_http.post(URL).respond(201, json={"sid": "CA1"})
    _, lead, _ = _setup(auth_client, db, twilio=False)
    assert B.place_reminder_calls(db) == 0
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(LeadEvent).where(LeadEvent.kind == "reminder_call")) == 0
    auth_client.post("/api/integrations/twilio/key", json=TWILIO)
    assert B.place_reminder_calls(db) == 1 and route.call_count == 1


def test_agent_off_or_reminders_off_no_call(auth_client, db, mock_http):
    route = mock_http.post(URL).respond(201, json={"sid": "CA1"})
    a, lead, _ = _setup(auth_client, db)
    auth_client.put(f"/api/voice/agents/{a['id']}", json={**a, "call_types": {"reminder": {"on": False}}})
    assert B.place_reminder_calls(db) == 0
    db.get(VoiceAgent, a["id"]).call_types = None
    db.get(VoiceAgent, a["id"]).enabled = False
    db.commit()
    assert B.place_reminder_calls(db) == 0 and route.call_count == 0


def test_never_calls_someone_who_opted_out(auth_client, db, mock_http):
    route = mock_http.post(URL).respond(201, json={"sid": "CA1"})
    _, lead, _ = _setup(auth_client, db)
    opt_out.opt_out(db, lead.user_id, PHONE, "whatsapp")
    db.commit()
    assert B.place_reminder_calls(db) == 0 and route.call_count == 0 and _calls(db, lead) == []
    assert B.place_reminder_calls(db) == 0  # marked, not re-checked every minute


def test_plan_limit_is_said_once(auth_client, db, mock_http, monkeypatch):
    from fastapi import HTTPException
    from app import usage
    route = mock_http.post(URL).respond(201, json={"sid": "CA1"})
    _, lead, _ = _setup(auth_client, db)

    def full(*a, **k):
        raise HTTPException(402, "Your plan's call minutes are used up.")
    monkeypatch.setattr(usage, "check_call", full)
    assert B.place_reminder_calls(db) == 0 and route.call_count == 0
    db.expire_all()
    ev = db.scalars(select(LeadEvent).where(LeadEvent.lead_id == lead.id, LeadEvent.kind == "reminder_call")).all()
    assert len(ev) == 1 and "minutes" in ev[0].body
    B.place_reminder_calls(db)
    db.expire_all()
    assert db.scalar(select(func.count()).select_from(LeadEvent).where(LeadEvent.kind == "reminder_call")) == 1


def test_scheduler_tick_runs_it(auth_client, db, mock_http, monkeypatch):
    mock_http.post(URL).respond(201, json={"sid": "CA1"})
    _setup(auth_client, db)
    assert scheduler.tick()["reminder_calls"] == 1
