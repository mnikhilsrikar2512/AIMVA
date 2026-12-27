"""Call notes: the owner reads what a call was about in plain English, whatever language the caller spoke."""
import json

from sqlalchemy import select

from app import call_notes
from app.models import Call, Lead

PHONE = "+919876543210"
NOTES = {"wanted": "Ravi wants a teeth cleaning this Saturday.",
         "details": [{"label": "Name", "value": "Ravi Kumar"}, {"label": "Service", "value": "Teeth cleaning"},
                     {"label": "Budget", "value": "Rs 1,500"}],
         "next": "Call Ravi to confirm Saturday."}


def ai_notes(monkeypatch, reply):
    """Only the call notes get an AI writer; the call itself runs on its built-in rules."""
    seen = []

    def agent_writer(db, user_id, agent="general", ref="auto"):
        if agent != "call_notes":
            return None
        return lambda prompt, system="", max_tokens=0: (seen.append((prompt, system)), reply)[1]
    monkeypatch.setattr("app.ai_engine.agent_writer", agent_writer)
    return seen


def telugu_call(auth_client, db, channel="phone"):
    a = auth_client.post("/api/voice/agents", json={"name": "Desk", "language": "te-IN", "greeting": "నమస్కారం.",
                                                   "questions": ["May I have your name?", "What's your phone number?"]}).json()
    cid = auth_client.post(f"/api/voice/agents/{a['id']}/calls").json()["call"]["id"]
    db.get(Call, cid).channel = channel  # a real call makes a lead; a practice call doesn't
    db.commit()
    for text in ["అవును", "నా పేరు రవి కుమార్", PHONE]:
        r = auth_client.post(f"/api/voice/calls/{cid}/turn", json={"text": text})
        assert r.status_code == 200, r.text
    assert r.json()["status"] == "completed"
    return cid


def call_view(auth_client, cid):
    return next(c for c in auth_client.get("/api/voice/calls").json() if c["id"] == cid)


def test_a_telugu_call_is_summed_up_in_english(auth_client, db, monkeypatch):
    seen = ai_notes(monkeypatch, json.dumps(NOTES))
    cid = telugu_call(auth_client, db)
    c = call_view(auth_client, cid)
    assert c["notes"]["wanted"] == NOTES["wanted"] and c["notes"]["details"] == NOTES["details"]
    assert c["notes"]["next"] == NOTES["next"] and c["notes"]["outcome"] == "Answered all the questions."
    assert any("రవి" in t["text"] for t in c["transcript"])  # the words as said are still there
    prompt, system = seen[-1]
    assert "రవి" in prompt and "English" in system and "never say which language" in system

    lead = db.scalar(select(Lead).where(Lead.source == "voice"))
    db.refresh(lead)
    assert lead.message.startswith(NOTES["wanted"]) and "Next: Call Ravi" in lead.message
    assert lead.language == "te-IN"  # WhatsApp replies to them still follow the language they spoke


def test_the_lead_timeline_shows_the_notes_first(auth_client, db, monkeypatch):
    ai_notes(monkeypatch, json.dumps(NOTES))
    cid = telugu_call(auth_client, db)
    lead_id = db.get(Call, cid).lead_id
    item = next(i for i in auth_client.get(f"/api/leads/{lead_id}").json()["timeline"] if i["kind"] == "call")
    assert item["body"].startswith(NOTES["wanted"]) and "Budget: Rs 1,500" in item["body"]
    assert item["meta"]["notes"]["wanted"] == NOTES["wanted"] and item["meta"]["transcript"]


def test_without_ai_the_notes_come_from_the_call(auth_client, db, monkeypatch):
    monkeypatch.setattr("app.ai_engine.agent_writer", lambda *a, **k: None)
    cid = telugu_call(auth_client, db)
    n = call_view(auth_client, cid)["notes"]
    assert n["outcome"] == "Answered all the questions." and n["next"]
    assert {"label": "Name", "value": "నా పేరు రవి కుమార్"} in n["details"]
    assert {"label": "Phone number", "value": PHONE} in n["details"]
    assert "Telugu" not in json.dumps(n)


def test_notes_not_in_english_are_not_used(auth_client, db, monkeypatch):
    ai_notes(monkeypatch, json.dumps({**NOTES, "wanted": "రవి శనివారం క్లీనింగ్ కావాలి."}))
    cid = telugu_call(auth_client, db)
    assert call_view(auth_client, cid)["notes"]["by"] == "call"


def test_a_practice_call_gets_notes_too(auth_client, db, monkeypatch):
    ai_notes(monkeypatch, "Here you go: " + json.dumps(NOTES))
    cid = telugu_call(auth_client, db, channel="browser")
    assert call_view(auth_client, cid)["notes"]["wanted"] == NOTES["wanted"]
    assert db.scalar(select(Lead).where(Lead.source == "voice")) is None


def test_outcome_follows_the_call():
    c = Call(status="handoff", transcript=[{"role": "agent", "text": "Hi"}, {"role": "user", "text": "Mujhe insaan se baat karni hai"}],
             answers={})
    n = call_notes.notes(c)
    assert n["outcome"] == "Asked to talk to a person." and n["next"] == "Call them back yourself."
    c = Call(status="completed", transcript=[{"role": "agent", "text": "Hi", "agreed": {"at": "2026-12-05T05:30:00", "kind": "visit"}},
                                             {"role": "user", "text": "శనివారం 11 గంటలకు"}],
             answers={"When would you like to visit?": "శనివారం 11 గంటలకు"})
    n = call_notes.notes(c)
    assert n["outcome"] == "Agreed a visit for Sat 5 Dec, 11:00 am." and "Sat 5 Dec" in n["next"]
    assert n["details"][0]["label"] == "When would you like to visit"


def test_odd_notes_from_the_ai_do_not_lose_the_call():
    got = call_notes._parse(json.dumps({**NOTES, "details": 5, "lead": "Ready"}), "en")
    assert got["wanted"] == NOTES["wanted"] and got["lead"] == "ready"
