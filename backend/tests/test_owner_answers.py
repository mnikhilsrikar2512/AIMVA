"""Questions AIMVA can't answer go to the owner, and a customer nobody answers for 10 minutes is flagged to them."""
from datetime import timedelta

import pytest
from sqlalchemy import select

from app import alerts, jobs, lead_reply, owner_answers
from app.models import Lead, LeadEvent, WaMessage, utcnow
from app.routers.voice import business_facts

from .test_auto_reply import ai, inbound, outs, setup_wa

PARKING = "Hi Ravi! The team will confirm parking for you.\nASK_OWNER all: Is there car parking?"


@pytest.fixture
def told(monkeypatch):
    calls = []
    monkeypatch.setattr(alerts, "_push", lambda db, s, m: calls.append(m["title"]) or 1)
    monkeypatch.setattr(alerts, "send_email", lambda to, subject, *a, **k: calls.append("mail: " + subject) or True)
    return calls


def the_lead(db):
    db.expire_all()
    return db.scalar(select(Lead))


def waiting(db):
    l = the_lead(db)
    return lead_reply.activity(db, l.user_id, [l])[l.id]["needs_reply"]


def ask_parking(auth_client, client, db, mock_http, monkeypatch, told):
    setup_wa(auth_client, mock_http)
    prompts = ai(monkeypatch, PARKING)
    inbound(client, "Is there car parking?")
    return prompts, auth_client.get(f"/api/leads/{the_lead(db).id}").json()["questions"]


@pytest.mark.parametrize("raw,message,question", [
    (PARKING, "Hi Ravi! The team will confirm parking for you.", {"q": "Is there car parking?", "general": True}),
    ("We'll check.\n**ASK_OWNER one:** Is their order ready?", "We'll check.", {"q": "Is their order ready?", "general": False}),
    ("Open till 9. ASK_OWNER all: Do you open on Sunday?", "Open till 9.", {"q": "Do you open on Sunday?", "general": True}),
    ("Yes, we open at 10.\nASK_OWNER: none", "Yes, we open at 10.", None),
    ("Our team will confirm the price.", "Our team will confirm the price.", {"q": "what price", "general": False}),
    ("We open at 10.", "We open at 10.", None),
    (None, "", None),
])
def test_the_owner_line_never_reaches_the_customer(raw, message, question):
    assert owner_answers.split(raw, "what price") == (message, question)


def test_unknown_question_reaches_the_owner_and_keeps_the_lead_waiting(auth_client, client, db, mock_http, monkeypatch, told):
    prompts, q = ask_parking(auth_client, client, db, mock_http, monkeypatch, told)
    assert outs(db)[0].body == "Hi Ravi! The team will confirm parking for you."
    assert q["from_aimva"] and [(i["text"], i["general"]) for i in q["items"]] == [("Is there car parking?", True)]
    assert waiting(db) and auth_client.get("/api/today").json()["waiting"]["count"] == 1
    assert sum("only you can answer" in t for t in told) == 2  # phone and email
    inbound(client, "Hello? Parking?", wid="w2")  # the same question again: no second alert
    assert sum("only you can answer" in t for t in told) == 2 and "Already passed to the team" in prompts[-1]


def test_answer_goes_to_the_customer_and_is_remembered(auth_client, client, db, mock_http, monkeypatch, told):
    prompts, q = ask_parking(auth_client, client, db, mock_http, monkeypatch, told)
    lead = the_lead(db)
    path = f"/api/leads/{lead.id}/questions/{q['items'][0]['id']}"
    r = auth_client.post(path, json={"answer": "Yes, free parking behind the shop", "remember": True})
    assert r.status_code == 200 and r.json()["questions"]["items"] == []
    assert outs(db)[-1].body == "Yes, free parking behind the shop" and not waiting(db)
    assert auth_client.post(path, json={"answer": "again"}).status_code == 404
    assert "Is there car parking? A: Yes, free parking" in business_facts(db, lead.user_id)
    monkeypatch.setattr(lead_reply, "_write", lambda d, u, p, s: prompts.append(p) or "Sure Ravi.")
    inbound(client, "Great, and the price?", wid="w3")  # AIMVA goes on answering this chat, and knows it now
    assert outs(db)[-1].body == "Sure Ravi." and "free parking behind the shop" in prompts[-1]


def test_answer_is_sent_in_the_customers_language(auth_client, client, db, mock_http, monkeypatch, told):
    _, q = ask_parking(auth_client, client, db, mock_http, monkeypatch, told)
    lead = the_lead(db)
    lead.language = "hi-IN"
    db.commit()
    path = f"/api/leads/{lead.id}/questions/{q['items'][0]['id']}"
    monkeypatch.setattr(lead_reply, "_write", lambda *a: "हाँ, दुकान के पीछे पार्किंग है।")
    auth_client.post(path, json={"answer": "Yes, parking behind the shop"})
    assert outs(db)[-1].body == "हाँ, दुकान के पीछे पार्किंग है।"
    assert "parking" not in business_facts(db, lead.user_id).lower()  # not asked to remember it


def test_translation_that_adds_a_number_is_not_sent(auth_client, client, db, mock_http, monkeypatch, told):
    _, q = ask_parking(auth_client, client, db, mock_http, monkeypatch, told)
    lead = the_lead(db)
    lead.language = "hi-IN"
    db.commit()
    monkeypatch.setattr(lead_reply, "_write", lambda *a: "हाँ, पार्किंग ₹500 में है।")
    auth_client.post(f"/api/leads/{lead.id}/questions/{q['items'][0]['id']}", json={"answer": "Yes, there is parking"})
    assert outs(db)[-1].body == "Yes, there is parking"


def test_outside_the_window_the_owner_sends_it_themselves(auth_client, client, db, mock_http, monkeypatch, told):
    _, q = ask_parking(auth_client, client, db, mock_http, monkeypatch, told)
    m = db.scalar(select(WaMessage).where(WaMessage.direction == "in"))
    m.created_at = utcnow() - timedelta(hours=30)
    db.commit()
    lead = the_lead(db)
    path = f"/api/leads/{lead.id}/questions/{q['items'][0]['id']}"
    assert not auth_client.get(f"/api/leads/{lead.id}").json()["questions"]["from_aimva"]
    assert auth_client.post(path, json={"answer": "Yes"}).status_code == 409 and waiting(db)
    assert auth_client.post(path, json={"answer": "Yes", "own_app": True}).status_code == 200
    assert outs(db)[-1].status == "own_app" and not waiting(db)


def test_writing_in_the_chat_or_dropping_it_closes_the_question(auth_client, client, db, mock_http, monkeypatch, told):
    _, q = ask_parking(auth_client, client, db, mock_http, monkeypatch, told)
    lead = the_lead(db)
    r = auth_client.delete(f"/api/leads/{lead.id}/questions/{q['items'][0]['id']}")
    assert r.json()["questions"]["items"] == [] and not waiting(db)
    ai(monkeypatch, "The team will confirm.\nASK_OWNER all: Do you take cards?")
    inbound(client, "Do you take cards?", wid="w2")
    assert waiting(db)
    auth_client.post(f"/api/leads/{lead.id}/reply", json={"text": "Yes we do"})
    assert not waiting(db) and auth_client.get(f"/api/leads/{lead.id}").json()["questions"]["items"] == []


def test_another_account_cannot_answer(auth_client, client, db, mock_http, monkeypatch, told):
    _, q = ask_parking(auth_client, client, db, mock_http, monkeypatch, told)
    e = db.get(LeadEvent, q["items"][0]["id"])
    other = Lead(user_id=the_lead(db).user_id, name="Asha", phone="+919800000001")
    db.add(other)
    db.commit()
    assert auth_client.post(f"/api/leads/{other.id}/questions/{e.id}", json={"answer": "x"}).status_code == 404


def test_saved_answers_can_be_changed_without_losing_the_instructions(auth_client, db):
    auth_client.put("/api/agents/concierge", json={"config": {"brief": "Be warm", "answers": [{"q": "Parking?", "a": "Yes"}, {"q": "", "a": "x"}]}})
    cfg = auth_client.put("/api/agents/concierge", json={"config": {"answers": [{"q": "Parking?", "a": "No"}]}}).json()["config"]
    assert cfg["brief"] == "Be warm" and cfg["answers"] == [{"q": "Parking?", "a": "No"}]
    assert auth_client.put("/api/agents/concierge", json={"config": {"answers": "x"}}).status_code == 422


# ---- nobody answers ---------------------------------------------------------------------------------------------
def quiet_chat(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    ai(monkeypatch, "Sure Ravi.")
    inbound(client, "Hello")
    db.add(WaMessage(user_id=the_lead(db).user_id, contact="919876543210", direction="out", body="Hi, owner here", sent_by=""))
    db.commit()


def late(minutes):
    jobs.run_due(utcnow() + timedelta(minutes=minutes))


def flagged(told):
    return [t for t in told if "waiting for your reply" in t and not t.startswith("mail")]


def test_owner_is_told_once_when_aimva_stays_quiet(auth_client, client, db, mock_http, monkeypatch, told):
    quiet_chat(auth_client, client, db, mock_http, monkeypatch)
    inbound(client, "What is the price?", wid="w2")
    inbound(client, "Are you there?", wid="w3")
    late(5)
    assert flagged(told) == []
    late(11)
    late(30)
    assert flagged(told) == ["Ravi is waiting for your reply"]


def test_no_alert_when_answered_or_only_thanks(auth_client, client, db, mock_http, monkeypatch, told):
    quiet_chat(auth_client, client, db, mock_http, monkeypatch)
    inbound(client, "ok thanks 👍", wid="w2")
    late(11)
    db.add(WaMessage(user_id=the_lead(db).user_id, contact="919876543210", direction="out", body="Welcome", sent_by=""))
    db.commit()
    inbound(client, "What is the price?", wid="w3")
    db.add(WaMessage(user_id=the_lead(db).user_id, contact="919876543210", direction="out", body="500", sent_by=""))
    db.commit()
    late(25)
    assert flagged(told) == []


def test_daily_limit_tells_the_owner(auth_client, client, db, mock_http, monkeypatch, told):
    setup_wa(auth_client, mock_http)
    ai(monkeypatch, "Sure Ravi, tell me more.")
    for i in range(10):
        inbound(client, f"question {'abcdefghij'[i]} about timing", wid=f"w{i}")
    assert len(outs(db)) == 8
    late(11)
    assert flagged(told) == ["Ravi is waiting for your reply"]


def test_no_alert_after_stop(auth_client, client, db, mock_http, monkeypatch, told):
    quiet_chat(auth_client, client, db, mock_http, monkeypatch)
    inbound(client, "What is the price?", wid="w2")
    inbound(client, "STOP", wid="w3")
    late(11)
    assert flagged(told) == []
