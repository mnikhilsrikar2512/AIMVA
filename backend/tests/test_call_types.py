"""Call types: one assistant, four kinds of call (new lead, someone calls you, reminder, old lead check-in)."""
from datetime import timedelta

from app import booking as B
from app.models import Booking, Lead, VoiceAgent
from app.models import utcnow
from app.routers import voice


def new_agent(c, **over):
    return c.post("/api/voice/agents", json={"name": "Sales", **over}).json()


def talk(c, cid, text):
    r = c.post(f"/api/voice/calls/{cid}/turn", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()


def start(c, aid, kind):
    return c.post(f"/api/voice/agents/{aid}/calls", json={"kind": kind}).json()


def _lead(db, uid, **kw):
    lead = Lead(user_id=uid, name="Priya Sharma", phone="+919800000001", **kw)
    db.add(lead)
    db.commit()
    return lead


def test_pick_kind(auth_client, db):
    a = new_agent(auth_client)
    agent = db.get(VoiceAgent, a["id"])
    uid = agent.user_id
    fresh = _lead(db, uid)
    assert voice.pick_kind(db, agent, None, inbound=True) == "inbound"
    assert voice.pick_kind(db, agent, None) == "new_lead"
    assert voice.pick_kind(db, agent, fresh) == "new_lead"
    old = _lead(db, uid, created_at=utcnow() - timedelta(days=45))
    old.phone = "+919800000002"
    lost = _lead(db, uid, stage="lost")
    lost.phone = "+919800000003"
    db.commit()
    assert voice.pick_kind(db, agent, old) == "winback"
    assert voice.pick_kind(db, agent, lost) == "winback"
    at = B.now() + timedelta(hours=20)
    db.add(Booking(user_id=uid, lead_id=fresh.id, kind="visit", starts_at=at, ends_at=at + timedelta(minutes=30), seat=0,
                   phone=fresh.phone))
    db.commit()
    assert voice.pick_kind(db, agent, fresh) == "reminder"
    # a type switched off falls back to the new lead callback
    auth_client.put(f"/api/voice/agents/{a['id']}", json={**a, "call_types": {"reminder": {"on": False}}})
    db.expire_all()
    assert voice.pick_kind(db, agent, fresh) == "new_lead"


def test_each_kind_opens_with_its_own_words(auth_client):
    a = new_agent(auth_client)
    assert "good time" in start(auth_client, a["id"], "new_lead")["reply"]
    inbound = start(auth_client, a["id"], "inbound")
    assert "thank you for calling" in inbound["reply"].lower() and "How can I help you today?" in inbound["reply"]
    assert inbound["call"]["kind"] == "inbound" and inbound["call"]["incoming"]
    assert "Can you still make it?" in start(auth_client, a["id"], "reminder")["reply"]
    assert "checking in" in start(auth_client, a["id"], "winback")["reply"]
    # the owner's own first words for a type are used
    r = auth_client.put(f"/api/voice/agents/{a['id']}", json={**a, "call_types": {"winback": {"opener": "Hey {name}, long time!"}}}).json()
    assert r["call_types"]["winback"]["opener"] == "Hey {name}, long time!" and r["call_types"]["winback"]["label"]
    assert start(auth_client, a["id"], "winback")["reply"].startswith("Hey, long time!")


def test_reminder_yes_ends_and_no_asks_for_another_time(auth_client):
    a = new_agent(auth_client)
    cid = start(auth_client, a["id"], "reminder")["call"]["id"]
    r = talk(auth_client, cid, "Yes, I'll be there")
    assert r["status"] == "completed" and "see you" in r["reply"]
    cid = start(auth_client, a["id"], "reminder")["call"]["id"]
    r = talk(auth_client, cid, "No, I can't make it")
    assert r["status"] == "active" and "What day and time would suit you better?" in r["reply"]


def test_winback_no_ends_gracefully(auth_client):
    a = new_agent(auth_client)
    cid = start(auth_client, a["id"], "winback")["call"]["id"]
    talk(auth_client, cid, "Sure, go ahead")
    r = talk(auth_client, cid, "No, I already bought one")
    assert r["status"] == "declined" and "Goodbye" in r["reply"]


def test_legacy_agent_without_call_types_talks_as_before(auth_client, db):
    a = new_agent(auth_client, questions=["Your name?", "Your email?"], greeting="Hello from Acme.")
    agent = db.get(VoiceAgent, a["id"])
    assert agent.call_types is None
    s = auth_client.post(f"/api/voice/agents/{a['id']}/calls").json()
    assert s["reply"].startswith("Hello from Acme.") and s["call"]["kind"] == "new_lead"
    cid = s["call"]["id"]
    assert "Your name?" in talk(auth_client, cid, "Yes")["reply"]
    assert "Your email?" in talk(auth_client, cid, "Kiran")["reply"]
    assert talk(auth_client, cid, "kiran@x.com")["status"] == "completed"
    # echoing the agent back unchanged stores nothing for the call types
    auth_client.put(f"/api/voice/agents/{a['id']}", json=auth_client.get("/api/voice/agents").json()[0])
    db.expire_all()
    assert db.get(VoiceAgent, a["id"]).call_types is None
