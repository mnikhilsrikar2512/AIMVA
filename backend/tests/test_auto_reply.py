"""WhatsApp auto-reply, durable jobs, and Meta lead-form leads arriving without anyone pressing Sync."""
import hashlib
import hmac
import json
from datetime import timedelta

from sqlalchemy import select

from app import auto_reply, jobs, lead_reply
from app.models import Campaign, Job, Lead, LeadEvent, User, WaMessage, utcnow

from .helpers import connect

GRAPH = "https://graph.facebook.com/v21.0"
SECRET = "test-meta-app-secret"


def signed(client, path, payload):
    raw = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(SECRET.encode(), raw, hashlib.sha256).hexdigest()
    return client.post(path, content=raw, headers={"content-type": "application/json", "x-hub-signature-256": sig})


def inbound(client, body, wid="wamid.in1", contact="919876543210", name="Ravi", **msg):
    m = {"from": contact, "id": wid, "type": "text", "text": {"body": body}, **msg}
    payload = {"entry": [{"changes": [{"value": {"metadata": {"phone_number_id": "PN1"},
                                                 "contacts": [{"wa_id": contact, "profile": {"name": name}}],
                                                 "messages": [m]}}]}]}
    return signed(client, "/api/public/whatsapp/webhook", payload)


def setup_wa(auth_client, mock_http):
    auth_client.post("/api/integrations/whatsapp/key", json={"values": {"access_token": "EAAG", "phone_number_id": "PN1"}})
    return mock_http.post(f"{GRAPH}/PN1/messages").respond(json={"messages": [{"id": "wamid.out"}]})


def ai(monkeypatch, text="Hi Ravi! The team will confirm the price for you. When can you visit?"):
    seen = []

    def fake(db, user, prompt, system):
        seen.append(prompt)
        return text
    monkeypatch.setattr(lead_reply, "_write", fake)
    return seen


def outs(db):
    return list(db.scalars(select(WaMessage).where(WaMessage.direction == "out").order_by(WaMessage.id)))


def test_lead_who_messages_gets_an_ai_reply(auth_client, client, db, mock_http, monkeypatch):
    route = setup_wa(auth_client, mock_http)
    prompts = ai(monkeypatch)
    assert inbound(client, "What is the price of a 2BHK?").json() == {"ok": True}
    sent = outs(db)
    assert len(sent) == 1 and sent[0].sent_by == "agent" and sent[0].body.startswith("Hi Ravi")
    assert route.called and json.loads(route.calls[0].request.content)["to"] == "919876543210"
    assert "2BHK" in prompts[0]
    assert db.scalar(select(Job.status).where(Job.kind == "wa_reply")) == "done"


def test_meta_resend_is_not_saved_or_answered_twice(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    ai(monkeypatch)
    inbound(client, "Hello")
    inbound(client, "Hello")  # Meta retries the same webhook
    assert db.scalar(select(WaMessage.id).where(WaMessage.direction == "in").offset(1)) is None
    assert len(outs(db)) == 1


def test_burst_of_messages_gets_one_reply(auth_client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    ai(monkeypatch)
    uid = db.scalar(select(User.id))
    lead = Lead(user_id=uid, name="Ravi", phone="+919876543210", source="whatsapp")
    db.add(lead)
    m1 = WaMessage(user_id=uid, contact="919876543210", direction="in", body="Hi", status="received")
    m2 = WaMessage(user_id=uid, contact="919876543210", direction="in", body="Price?", status="received")
    db.add_all([m1, m2])
    db.commit()
    assert auto_reply.reply(db, uid, m1.id) == "newer message"
    assert auto_reply.reply(db, uid, m2.id) == "sent"
    assert auto_reply.reply(db, uid, m2.id) == "already answered"  # a retry after it went out


def test_quiet_when_the_owner_is_chatting(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    ai(monkeypatch)
    inbound(client, "Hi", wid="w1")
    assert auth_client.post("/api/whatsapp/send", json={"to": "919876543210", "body": "Ravi, it's Priya here"}).status_code == 200
    inbound(client, "Great, when can I come?", wid="w2")
    assert [m.sent_by for m in outs(db)] == ["agent", ""]  # no second auto-reply after the owner wrote


def test_asking_for_a_person_hands_off_and_pauses(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    ai(monkeypatch)
    mails = []
    monkeypatch.setattr("app.alerts.send_email", lambda to, subject, text, html: mails.append(subject) or True)
    inbound(client, "Can I talk to a real person please", wid="w1")
    sent = outs(db)
    assert len(sent) == 1 and "team" in sent[0].body
    assert db.scalar(select(LeadEvent.kind).where(LeadEvent.kind == "handoff")) == "handoff"
    assert "Ravi wants to talk to you" in mails
    inbound(client, "Hello?", wid="w2")
    assert len(outs(db)) == 1  # paused for 24 hours


def test_hinglish_handoff_in_their_language(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    ai(monkeypatch)
    monkeypatch.setattr("app.alerts.send_email", lambda *a: True)
    inbound(client, "mujhe kisi se baat karni hai, insaan se", wid="w1")
    assert outs(db)[0].body.startswith("Zaroor")


def test_wants_person_is_narrow():
    assert auto_reply.wants_person("I want to speak to the owner")
    assert auto_reply.wants_person("are you a bot?")
    assert not auto_reply.wants_person("Can you call me at 5?")


def test_stop_and_closed_leads_get_nothing(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    ai(monkeypatch)
    inbound(client, "STOP", wid="w1")
    assert outs(db) == []
    inbound(client, "Hi", wid="w2", contact="919800000001", name="Asha")
    lead = db.scalar(select(Lead).where(Lead.phone == "+919800000001"))
    lead.stage = "won"
    db.commit()
    n = len(outs(db))
    inbound(client, "Thanks!", wid="w3", contact="919800000001")
    assert len(outs(db)) == n


def test_owner_can_turn_auto_reply_off(auth_client, client, db, mock_http, monkeypatch):
    from app.agents import setting
    setup_wa(auth_client, mock_http)
    ai(monkeypatch)
    s = setting(db, db.scalar(select(User.id)), "concierge")
    s.config = {**(s.config or {}), "auto_reply": False}
    db.commit()
    inbound(client, "Hi")
    assert outs(db) == []


def test_without_ai_only_the_first_message_gets_a_ready_made_reply(auth_client, client, db, mock_http):
    setup_wa(auth_client, mock_http)
    inbound(client, "Namaste, flat ka rate kya hai?", wid="w1")
    first = outs(db)
    assert len(first) == 1 and first[0].body.startswith("Namaste")  # Hinglish ready-made welcome
    inbound(client, "2BHK ka?", wid="w2")
    assert len(outs(db)) == 1  # a canned answer to a real question would read like a bot: drafted instead
    assert db.scalar(select(LeadEvent.title).where(LeadEvent.title == "Reply ready to send"))


def test_daily_cap(auth_client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    ai(monkeypatch)
    uid = db.scalar(select(User.id))
    db.add(Lead(user_id=uid, name="Ravi", phone="+919876543210", source="whatsapp"))
    for _ in range(auto_reply.MAX_PER_DAY):
        db.add(WaMessage(user_id=uid, contact="919876543210", direction="out", body="x", sent_by="agent"))
    m = WaMessage(user_id=uid, contact="919876543210", direction="in", body="Hi", status="received")
    db.add(m)
    db.commit()
    assert auto_reply.reply(db, uid, m.id) == "daily limit"


def test_whatsapp_refusal_leaves_a_draft(auth_client, client, db, mock_http, monkeypatch):
    auth_client.post("/api/integrations/whatsapp/key", json={"values": {"access_token": "EAAG", "phone_number_id": "PN1"}})
    mock_http.post(f"{GRAPH}/PN1/messages").respond(400, json={"error": {"message": "nope"}})
    ai(monkeypatch)
    inbound(client, "Hi")
    assert db.scalar(select(LeadEvent.title).where(LeadEvent.title == "Auto-reply not sent"))
    assert db.scalar(select(Job.status).where(Job.kind == "wa_reply")) == "done"  # not retried: WhatsApp said no


def test_simulated_inbound_shows_the_auto_reply(auth_client, db, monkeypatch):
    ai(monkeypatch)
    auth_client.post("/api/whatsapp/simulate-inbound", json={"from": "919876543210", "body": "Price?", "name": "Ravi"})
    assert [(m.status, m.sent_by) for m in outs(db)] == [("simulated", "agent")]


# ---- durable jobs -------------------------------------------------------------------------------------------
def test_failed_job_is_retried_then_given_up(db, monkeypatch):
    calls = []

    def boom(**kw):
        calls.append(kw)
        raise RuntimeError("network")
    monkeypatch.setitem(jobs.HANDLERS, "lead_alert", "tests.test_auto_reply:_boom")
    monkeypatch.setattr("tests.test_auto_reply._boom", boom, raising=False)
    j = jobs.enqueue(db, "lead_alert", {"lead_id": 1}, max_attempts=2)
    assert jobs.run(j.id) and len(calls) == 1
    db.refresh(j)
    assert j.status == "pending" and "network" in j.last_error and j.run_at > utcnow()
    assert jobs.run_due() == 0  # not due yet (backoff)
    assert jobs.run_due(utcnow() + timedelta(minutes=1)) == 1
    db.refresh(j)
    assert j.status == "failed" and len(calls) == 2


def test_job_left_running_by_a_dead_process_is_taken_over(db, monkeypatch):
    ran = []
    monkeypatch.setitem(jobs.HANDLERS, "lead_alert", "tests.test_auto_reply:_ok")
    monkeypatch.setattr("tests.test_auto_reply._ok", lambda **kw: ran.append(kw), raising=False)
    j = jobs.enqueue(db, "lead_alert", {"lead_id": 7})
    j.status, j.locked_until = "running", utcnow() + timedelta(minutes=5)
    db.commit()
    assert jobs.run_due() == 0  # someone holds it
    assert jobs.run_due(utcnow() + timedelta(minutes=6)) == 1 and ran == [{"lead_id": 7}]


def test_same_key_is_queued_once(db):
    assert jobs.enqueue(db, "lead_alert", {"lead_id": 1}, key="k1")
    assert jobs.enqueue(db, "lead_alert", {"lead_id": 1}, key="k1") is None


def test_lost_welcome_is_sent_by_the_scheduler(auth_client, db, monkeypatch):
    """The server restarted after saving a form lead but before welcoming them: the next tick does it."""
    from app.agents import scheduler
    from app.routers import leads as leads_router
    ran = []
    monkeypatch.setattr(jobs, "run_soon", lambda *a: None)  # the in-request attempt never happens
    monkeypatch.setattr(leads_router, "_concierge", lambda lead_id: ran.append(lead_id))
    auth_client.post("/api/leads", json={"name": "Priya", "phone": "9876543210"})
    assert ran == []
    out = scheduler.tick()
    assert out["jobs"] >= 1 and len(ran) == 1


def test_welcome_retry_does_not_welcome_twice(auth_client, db, mock_http, monkeypatch):
    from app.agents.concierge import on_new_lead
    from app.models import FollowUp
    auth_client.post("/api/leads", json={"name": "Priya", "phone": "9876543210"})
    lead = db.scalar(select(Lead))
    n = len(list(db.scalars(select(FollowUp))))
    on_new_lead(db, lead.id)
    assert len(list(db.scalars(select(FollowUp)))) == n


# ---- Meta lead forms ----------------------------------------------------------------------------------------
def meta_campaign(db, form_id="F1", status="active"):
    uid = db.scalar(select(User.id))
    c = Campaign(user_id=uid, platform="meta", name="Diwali", external_id="C1", status=status, lead_form={"form_id": form_id})
    db.add(c)
    db.commit()
    return c


LEAD = {"id": "L1", "field_data": [{"name": "full_name", "values": ["Asha Rao"]},
                                    {"name": "phone_number", "values": ["+919811111111"]},
                                    {"name": "city", "values": ["Pune"]}]}


def test_meta_leadgen_webhook_creates_the_lead(auth_client, client, db, mock_http):
    connect(db, "owner@example.com", "meta", {"access_token": "tok"})
    c = meta_campaign(db)
    mock_http.get(f"{GRAPH}/L1").respond(json=LEAD)
    payload = {"object": "page", "entry": [{"id": "P1", "changes": [{"field": "leadgen", "value": {
        "leadgen_id": "L1", "form_id": "F1", "page_id": "P1"}}]}]}
    assert signed(client, "/api/public/meta/webhook", payload).json() == {"ok": True}
    lead = db.scalar(select(Lead))
    assert (lead.name, lead.source, lead.source_ref, lead.campaign_id) == ("Asha Rao", "meta", "L1", c.id)
    assert "City: Pune" in lead.message
    signed(client, "/api/public/meta/webhook", payload)  # resent
    assert len(list(db.scalars(select(Lead)))) == 1
    assert db.scalar(select(Job.id).where(Job.kind == "lead_welcome"))  # welcome queued like any lead


def test_meta_webhook_rejects_unsigned_and_unknown_forms(client, db):
    payload = {"object": "page", "entry": [{"changes": [{"field": "leadgen", "value": {"leadgen_id": "L9", "form_id": "nope"}}]}]}
    assert client.post("/api/public/meta/webhook", json=payload).status_code == 403
    assert signed(client, "/api/public/meta/webhook", payload).json() == {"ok": True}
    assert db.scalar(select(Job.id)) is None


def test_meta_webhook_verification(client):
    ok = client.get("/api/public/meta/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "aimva-verify", "hub.challenge": "7"})
    assert ok.text == "7"


def test_poll_backs_up_missed_webhooks_and_sync_counts_only_new(auth_client, db, mock_http):
    from app import meta_leads
    connect(db, "owner@example.com", "meta", {"access_token": "tok"})
    c = meta_campaign(db)
    mock_http.get(f"{GRAPH}/F1/leads").respond(json={"data": [LEAD]})
    meta_leads._last_poll = None
    assert meta_leads.poll_forms() == 1
    assert meta_leads.poll_forms() == 0  # within 5 minutes: not polled again
    mock_http.get(f"{GRAPH}/C1", params={"fields": "effective_status,issues_info"}).respond(json={"effective_status": "ACTIVE"})
    mock_http.get(f"{GRAPH}/C1/ads").respond(json={"data": []})
    mock_http.get(f"{GRAPH}/C1/insights").respond(json={"data": []})
    r = auth_client.post(f"/api/campaigns/{c.id}/sync")
    assert r.status_code == 200 and r.json()["new_leads"] == 0


def test_a_seller_on_whatsapp_is_not_an_interested_customer(auth_client, client, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    ai(monkeypatch)
    inbound(client, "Hello, we offer SEO services at the best price")
    inbound(client, "I offer 20 lakhs for the flat", wid="wamid.in2", contact="919876500011", name="Asha")
    colours = {x["name"]: x["quality"]["colour"] for x in auth_client.get("/api/leads").json()}
    assert colours == {"Ravi": "orange", "Asha": "yellow"}
