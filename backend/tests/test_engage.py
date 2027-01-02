"""Campaigns, WhatsApp, voice agent and analytics."""
import pytest
import hashlib
import hmac
import json


from app.models import Campaign

from .helpers import connect

GRAPH = "https://graph.facebook.com/v21.0"
META_SECRET = "test-meta-app-secret"  # set in conftest


def wa_post(client, payload, secret=META_SECRET, signature=None):
    """POST to the WhatsApp webhook the way Meta does: raw JSON body signed with the app secret."""
    raw = json.dumps(payload).encode()
    sig = signature if signature is not None else "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return client.post("/api/public/whatsapp/webhook", content=raw,
                       headers={"content-type": "application/json", "x-hub-signature-256": sig})


# ---- campaigns -------------------------------------------------------------
def new_campaign(c, platform="meta", **over):
    r = c.post("/api/campaigns", json={"platform": platform, "name": "Diwali leads", "daily_budget": 25, **over})
    assert r.status_code == 200, r.text
    return r.json()


def test_campaign_crud_and_validation(auth_client):
    assert auth_client.post("/api/campaigns", json={"platform": "tiktok", "name": "xx"}).status_code == 400
    assert auth_client.post("/api/campaigns", json={"platform": "meta", "name": "x", "daily_budget": -5}).status_code == 422
    c = new_campaign(auth_client, creative={"headline": "Hi"})
    assert c["status"] == "draft" and c["ctr"] == 0
    new_campaign(auth_client, platform="google")
    assert [x["platform"] for x in auth_client.get("/api/campaigns?platform=google").json()] == ["google"]
    r = auth_client.patch(f"/api/campaigns/{c['id']}", json={"daily_budget": 40})
    assert r.json()["daily_budget"] == 40
    auth_client.delete(f"/api/campaigns/{c['id']}")
    assert len(auth_client.get("/api/campaigns").json()) == 1


def test_invalid_campaign_status_rejected(auth_client):
    c = new_campaign(auth_client)
    assert auth_client.patch(f"/api/campaigns/{c['id']}", json={"status": "deleted"}).status_code == 422


def test_google_and_linkedin_publish_messages(auth_client, db):
    g = new_campaign(auth_client, platform="google")
    r = auth_client.post(f"/api/campaigns/{g['id']}/publish")
    assert r.status_code == 400 and "Connect" in r.json()["detail"]
    connect(db, "owner@example.com", "google", {"access_token": "t"})
    r = auth_client.post(f"/api/campaigns/{g['id']}/publish")
    assert r.status_code == 400 and "developer token" in r.json()["detail"]  # full flow: tests/test_ad_platforms.py


def test_meta_publish_requires_ad_account(auth_client, db):
    c = new_campaign(auth_client)
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 400
    connect(db, "owner@example.com", "meta", {"access_token": "EAA"})
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 400


def test_meta_publish_pause_and_sync(auth_client, db, mock_http):
    connect(db, "owner@example.com", "meta", {"access_token": "EAA"}, {"ad_account_id": "act_1"})
    c = new_campaign(auth_client, lead_form={"form_id": "F1"})
    row = db.get(Campaign, c["id"])  # published (the whole publish chain: tests/test_meta_ads.py)
    row.external_id, row.status = "C123", "paused"
    db.commit()

    status = mock_http.post(f"{GRAPH}/C123").respond(json={"success": True})
    auth_client.patch(f"/api/campaigns/{c['id']}", json={"status": "active"})
    assert b"status=ACTIVE" in status.calls[0].request.content

    mock_http.get(f"{GRAPH}/C123", params={"fields": "effective_status,issues_info"}).respond(json={"effective_status": "ACTIVE"})
    mock_http.get(f"{GRAPH}/C123/ads").respond(json={"data": [{"effective_status": "ACTIVE"}]})
    mock_http.get(f"{GRAPH}/act_1").respond(json={"account_status": 1})
    mock_http.get(f"{GRAPH}/C123/insights").respond(json={"data": [{"spend": "12.5", "impressions": "1000", "clicks": "40"}]})
    mock_http.get(f"{GRAPH}/F1/leads").respond(json={"data": [{"id": "L1", "field_data": [
        {"name": "full_name", "values": ["Meera"]}, {"name": "email", "values": ["meera@x.com"]},
        {"name": "phone_number", "values": ["+919000000002"]}]}]})
    s = auth_client.post(f"/api/campaigns/{c['id']}/sync").json()
    assert (s["spend"], s["impressions"], s["clicks"], s["ctr"], s["new_leads"]) == (12.5, 1000, 40, 4.0, 1)
    lead = auth_client.get("/api/leads").json()[0]
    assert lead["name"] == "Meera" and lead["source"] == "meta"
    # Syncing again doesn't duplicate the lead.
    auth_client.post(f"/api/campaigns/{c['id']}/sync")
    assert len(auth_client.get("/api/leads").json()) == 1


def test_meta_ad_accounts(auth_client, db, mock_http):
    assert auth_client.get("/api/campaigns/meta/ad-accounts").status_code == 400
    connect(db, "owner@example.com", "meta", {"access_token": "EAA"})
    mock_http.get(f"{GRAPH}/me/adaccounts").respond(json={"data": [{"id": "act_1", "name": "Main"}]})
    assert auth_client.get("/api/campaigns/meta/ad-accounts").json() == [{"id": "act_1", "name": "Main"}]


def test_campaigns_are_private(auth_client, other_client):
    c = new_campaign(auth_client)
    assert other_client.get("/api/campaigns").json() == []
    assert other_client.patch(f"/api/campaigns/{c['id']}", json={"name": "x"}).status_code == 404
    assert other_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 404


# ---- WhatsApp -----------------------------------------------------------------
def test_sandbox_send_and_conversations(auth_client):
    m = auth_client.post("/api/whatsapp/send", json={"to": "+91 98765-43210", "body": "Hello", "name": "Ravi"}).json()
    assert m["contact"] == "919876543210" and m["status"] == "simulated"
    auth_client.post("/api/whatsapp/send", json={"to": "919876543210", "body": "Second"})
    auth_client.post("/api/whatsapp/send", json={"to": "911111111111", "body": "Other"})
    convos = auth_client.get("/api/whatsapp/conversations").json()
    assert [c["body"] for c in convos] == ["Other", "Second"]
    assert [m["body"] for m in auth_client.get("/api/whatsapp/messages/919876543210").json()] == ["Hello", "Second"]


def test_simulated_inbound_creates_lead(auth_client):
    auth_client.post("/api/whatsapp/simulate-inbound", json={"from": "919876543210", "body": "Price please", "name": "Ravi"})
    lead = auth_client.get("/api/leads").json()[0]
    assert lead["source"] == "whatsapp" and lead["phone"] == "+919876543210"


def customer_wrote(db, contact="919876543210", body="Hello?"):
    """The customer messaged within the last day, so WhatsApp's 24-hour window is open for free text."""
    from sqlalchemy import select as _select
    from app.models import User, WaMessage
    uid = db.scalar(_select(User.id).where(User.email == "owner@example.com"))
    db.add(WaMessage(user_id=uid, contact=contact, direction="in", body=body, status="received"))
    db.commit()


def test_real_send_via_cloud_api(auth_client, db, mock_http):
    auth_client.post("/api/integrations/whatsapp/key", json={"values": {"access_token": "EAAG", "phone_number_id": "PN1"}})
    customer_wrote(db)
    route = mock_http.post(f"{GRAPH}/PN1/messages").respond(json={"messages": [{"id": "wamid.1"}]})
    m = auth_client.post("/api/whatsapp/send", json={"to": "919876543210", "body": "Hi"}).json()
    assert m["status"] == "sent" and route.calls[0].request.headers["authorization"] == "Bearer EAAG"


def test_failed_send_is_recorded(auth_client, db, mock_http):
    auth_client.post("/api/integrations/whatsapp/key", json={"values": {"access_token": "EAAG", "phone_number_id": "PN1"}})
    customer_wrote(db)
    mock_http.post(f"{GRAPH}/PN1/messages").respond(400, json={"error": "bad"})
    assert auth_client.post("/api/whatsapp/send", json={"to": "919876543210", "body": "Hi"}).status_code == 502
    assert auth_client.get("/api/whatsapp/messages/919876543210").json()[-1]["status"] == "failed"


def test_free_text_outside_the_24_hour_window_is_refused_before_sending(auth_client, mock_http):
    auth_client.post("/api/integrations/whatsapp/key", json={"values": {"access_token": "EAAG", "phone_number_id": "PN1"}})
    route = mock_http.post(f"{GRAPH}/PN1/messages").respond(json={"messages": [{"id": "wamid.1"}]})
    r = auth_client.post("/api/whatsapp/send", json={"to": "919876543210", "body": "Hi"})
    assert r.status_code == 409 and "approved template" in r.json()["detail"] and not route.called


def test_webhook_verification(client):
    ok = client.get("/api/public/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "aimva-verify", "hub.challenge": "42"})
    assert ok.status_code == 200 and ok.text == "42"
    bad = client.get("/api/public/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "42"})
    assert bad.status_code == 403


def test_webhook_inbound_and_status_updates(auth_client, other_client, client, db, mock_http):
    auth_client.post("/api/integrations/whatsapp/key", json={"values": {"access_token": "EAAG", "phone_number_id": "PN1"}})
    customer_wrote(db)
    mock_http.post(f"{GRAPH}/PN1/messages").respond(json={"messages": [{"id": "wamid.out"}]})
    auth_client.post("/api/whatsapp/send", json={"to": "919876543210", "body": "Hi"})
    payload = {"entry": [{"changes": [{"value": {
        "metadata": {"phone_number_id": "PN1"},
        "contacts": [{"wa_id": "919876543210", "profile": {"name": "Ravi"}}],
        "messages": [{"from": "919876543210", "id": "wamid.in", "type": "text", "text": {"body": "Book a visit"}}],
        "statuses": [{"id": "wamid.out", "status": "read"}],
    }}]}]}
    assert wa_post(client, payload).json() == {"ok": True}
    msgs = auth_client.get("/api/whatsapp/messages/919876543210").json()
    assert [(m["direction"], m["status"]) for m in msgs] == [("in", "received"), ("out", "read"), ("in", "received")]
    assert auth_client.get("/api/leads").json()[0]["name"] == "Ravi"
    assert other_client.get("/api/whatsapp/conversations").json() == []


def test_webhook_for_unknown_number_is_ignored(client):
    payload = {"entry": [{"changes": [{"value": {"metadata": {"phone_number_id": "UNKNOWN"},
                                                 "messages": [{"from": "1", "id": "x", "text": {"body": "hi"}}]}}]}]}
    assert wa_post(client, payload).json() == {"ok": True}


def test_malformed_webhook_does_not_500(client):
    raw = b"not json"
    sig = "sha256=" + hmac.new(META_SECRET.encode(), raw, hashlib.sha256).hexdigest()
    assert client.post("/api/public/whatsapp/webhook", content=raw,
                       headers={"content-type": "application/json", "x-hub-signature-256": sig}).status_code == 400


def test_forged_whatsapp_webhooks_are_rejected(auth_client, client, monkeypatch):
    auth_client.post("/api/integrations/whatsapp/key", json={"values": {"access_token": "EAAG", "phone_number_id": "PN1"}})
    payload = {"entry": [{"changes": [{"value": {"metadata": {"phone_number_id": "PN1"},
                                                 "messages": [{"from": "919999999999", "id": "x", "text": {"body": "fake"}}]}}]}]}
    assert client.post("/api/public/whatsapp/webhook", json=payload).status_code == 403  # unsigned
    assert wa_post(client, payload, secret="wrong-secret").status_code == 403  # signed with the wrong secret
    assert wa_post(client, payload, signature="sha256=deadbeef").status_code == 403
    assert auth_client.get("/api/leads").json() == [] and auth_client.get("/api/whatsapp/conversations").json() == []
    # A public server without META_APP_SECRET refuses every webhook instead of trusting them.
    from app.config import settings
    monkeypatch.setattr(settings, "meta_app_secret", "")
    assert wa_post(client, payload).status_code == 403
    # Local development without the secret still works, so the inbox can be tried end to end.
    monkeypatch.setattr(settings, "public_url", "http://localhost:8000")
    assert wa_post(client, payload).json() == {"ok": True}


# ---- voice agent -----------------------------------------------------------------
def new_agent(c, **over):
    return c.post("/api/voice/agents", json={"name": "Sales", **over}).json()


def talk(c, call_id, text):
    r = c.post(f"/api/voice/calls/{call_id}/turn", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()


def test_agent_crud(auth_client):
    a = new_agent(auth_client, language="hi-IN")
    assert len(a["questions"]) == 4 and a["language"] == "hi-IN"
    r = auth_client.put(f"/api/voice/agents/{a['id']}", json={**a, "questions": ["Name?", "Phone?"]})
    assert r.json()["questions"] == ["Name?", "Phone?"]
    assert "te-IN" in auth_client.get("/api/voice/languages").json()
    auth_client.delete(f"/api/voice/agents/{a['id']}")
    assert auth_client.get("/api/voice/agents").json() == []


def test_practice_call_runs_the_whole_script_but_never_makes_a_lead(auth_client):
    a = new_agent(auth_client)
    start = auth_client.post(f"/api/voice/agents/{a['id']}/calls").json()
    assert "AI assistant" in start["reply"] and "good time" in start["reply"]  # who, from where, and may we talk
    cid = start["call"]["id"]
    assert a["questions"][0] in talk(auth_client, cid, "Yes, go ahead")["reply"]
    talk(auth_client, cid, "My name is Priya Sharma")
    talk(auth_client, cid, "priya@acme.io or +91 99000 11122")
    talk(auth_client, cid, "A 2BHK, budget 50 lakhs")
    last = talk(auth_client, cid, "Saturday morning works great, thanks!")
    assert last["status"] == "completed" and not last["call"]["lead_id"]
    assert last["call"]["sentiment"] > 0
    assert auth_client.get("/api/leads").json() == []  # owner, 2026-11-29: practice calls are for testing, not leads
    assert auth_client.post(f"/api/voice/calls/{cid}/turn", json={"text": "hello?"}).status_code == 400


def test_handoff_on_request_or_anger(auth_client):
    a = new_agent(auth_client, handoff_number="+911234567890")
    cid = auth_client.post(f"/api/voice/agents/{a['id']}/calls").json()["call"]["id"]
    r = talk(auth_client, cid, "Can I speak to a real person")
    assert r["status"] == "handoff" and "connect you" in r["reply"]

    cid2 = auth_client.post(f"/api/voice/agents/{a['id']}/calls").json()["call"]["id"]
    r = talk(auth_client, cid2, "This is absolutely horrible, worst service, I hate it")
    assert r["status"] == "handoff" and r["sentiment"] < -0.6


def test_end_call_early(auth_client):
    a = new_agent(auth_client)
    cid = auth_client.post(f"/api/voice/agents/{a['id']}/calls").json()["call"]["id"]
    talk(auth_client, cid, "I'm Arjun, reach me at arjun@x.com")
    c = auth_client.post(f"/api/voice/calls/{cid}/end").json()
    assert c["status"] == "completed"
    assert auth_client.get("/api/voice/calls").json()[0]["id"] == cid


def test_dial_needs_twilio_then_places_call(auth_client, mock_http):
    a = new_agent(auth_client)
    assert auth_client.post(f"/api/voice/agents/{a['id']}/dial", json={"to": "+919876543210"}).status_code == 400
    auth_client.post("/api/integrations/twilio/key", json={"values": {"account_sid": "AC1", "auth_token": "tok", "from_number": "+15550001"}})
    route = mock_http.post("https://api.twilio.com/2010-04-01/Accounts/AC1/Calls.json").respond(201, json={"sid": "CA1"})
    c = auth_client.post(f"/api/voice/agents/{a['id']}/dial", json={"to": "+919876543210"}).json()
    body = route.calls[0].request.content.decode()
    assert "From=%2B15550001" in body and f"twilio%2F{c['id']}%2Fstart" in body
    assert c["channel"] == "phone"


def tw_post(client, path, data=None, token="tok"):
    """POST the way Twilio does: form params signed with the account's auth token over the public URL."""
    from app.webhooks import twilio_signature
    data = data or {}
    sig = twilio_signature(token, "http://testserver" + path, data)
    return client.post(path, data=data, headers={"x-twilio-signature": sig})


def test_twilio_webhooks_drive_the_dialogue(auth_client, client):
    auth_client.post("/api/integrations/twilio/key", json={"values": {"account_sid": "AC1", "auth_token": "tok", "from_number": "+15550001"}})
    a = new_agent(auth_client, questions=["Your name?", "Your email?"], handoff_number="+911234567890")
    cid = auth_client.post(f"/api/voice/agents/{a['id']}/calls").json()["call"]["id"]
    base = f"/api/public/voice/twilio/{cid}"
    r = tw_post(client, f"{base}/start")
    assert r.headers["content-type"].startswith("application/xml") and "<Gather" in r.text
    r = tw_post(client, f"{base}/turn", {"SpeechResult": ""})
    assert "didn't catch" in r.text
    tw_post(client, f"{base}/turn", {"SpeechResult": "Sure"})
    r = tw_post(client, f"{base}/turn", {"SpeechResult": "Kiran & <Co>"})
    assert "Your email?" in r.text and "<Co>" not in r.text  # user speech never breaks the XML
    r = tw_post(client, f"{base}/turn", {"SpeechResult": "I want a human"})
    assert "<Dial>+911234567890</Dial>" in r.text


def test_forged_twilio_webhooks_are_rejected(auth_client, client):
    a = new_agent(auth_client, questions=["Your name?"])
    cid = auth_client.post(f"/api/voice/agents/{a['id']}/calls").json()["call"]["id"]
    base = f"/api/public/voice/twilio/{cid}"
    assert tw_post(client, f"{base}/start").status_code == 403  # no Twilio connected: nothing to verify against
    auth_client.post("/api/integrations/twilio/key", json={"values": {"account_sid": "AC1", "auth_token": "tok", "from_number": "+15550001"}})
    assert client.post(f"{base}/start").status_code == 403  # unsigned
    assert tw_post(client, f"{base}/turn", {"SpeechResult": "Fake Name"}, token="wrong").status_code == 403
    # A valid signature over different params doesn't carry over (the speech text is signed too).
    from app.webhooks import twilio_signature
    sig = twilio_signature("tok", f"http://testserver{base}/turn", {"SpeechResult": "Real"})
    assert client.post(f"{base}/turn", data={"SpeechResult": "Forged"}, headers={"x-twilio-signature": sig}).status_code == 403
    assert tw_post(client, f"{base}/start").status_code == 200


def test_voice_is_private(auth_client, other_client):
    a = new_agent(auth_client)
    cid = auth_client.post(f"/api/voice/agents/{a['id']}/calls").json()["call"]["id"]
    assert other_client.get("/api/voice/agents").json() == []
    assert other_client.post(f"/api/voice/agents/{a['id']}/calls").status_code == 404
    assert other_client.post(f"/api/voice/calls/{cid}/turn", json={"text": "hi"}).status_code == 404
    assert other_client.get("/api/voice/calls").json() == []


# ---- analytics ---------------------------------------------------------------------
def test_empty_analytics(auth_client):
    o = auth_client.get("/api/analytics/overview").json()
    assert o["kpis"]["leads"] == 0 and o["kpis"]["roi"] is None and len(o["series"]) == 30
    assert "No leads yet" in auth_client.get("/api/analytics/insights").json()["items"][0]


def test_analytics_numbers(auth_client, db):
    a = auth_client.post("/api/leads", json={"email": "a@x.com", "source": "website"}).json()
    auth_client.post("/api/leads", json={"email": "b@x.com", "source": "website"})
    auth_client.post("/api/leads", json={"phone": "+919999999999", "source": "voice"})
    auth_client.patch(f"/api/leads/{a['id']}", json={"stage": "won", "value": 300})
    c = new_campaign(auth_client)
    row = db.get(Campaign, c["id"])
    row.spend = 100
    db.commit()
    o = auth_client.get("/api/analytics/overview?days=7").json()
    k = o["kpis"]
    assert k["leads"] == 3 and k["spend"] == 100 and k["cpl"] == 33.33 and k["roi"] == 200 and k["won_value"] == 300
    assert o["by_source"][0] == {"source": "website", "count": 2}
    assert {f["stage"]: f["count"] for f in o["funnel"]}["won"] == 1
    assert len(o["series"]) == 7 and sum(p["leads"] for p in o["series"]) == 3
    assert o["prev_series"] == [0] * 7  # the period before, day by day, for the dashed line
    assert "'website'" in auth_client.get("/api/analytics/insights").json()["items"][0]


def test_analytics_days_bounded(auth_client):
    assert auth_client.get("/api/analytics/overview?days=0").status_code == 422
    assert auth_client.get("/api/analytics/overview?days=100000").status_code == 422


def test_analytics_are_private(auth_client, other_client):
    auth_client.post("/api/leads", json={"email": "a@x.com"})
    assert other_client.get("/api/analytics/overview").json()["kpis"]["leads"] == 0


def test_conversation_keeps_contact_name_after_our_reply(auth_client):
    auth_client.post("/api/whatsapp/simulate-inbound", json={"from": "919876543210", "body": "Hi", "name": "Ravi"})
    auth_client.post("/api/whatsapp/send", json={"to": "919876543210", "body": "Hello Ravi"})
    [convo] = auth_client.get("/api/whatsapp/conversations").json()
    assert convo["body"] == "Hello Ravi" and convo["contact_name"] == "Ravi"


def test_site_conversion_never_exceeds_100(auth_client, client):
    site = auth_client.post("/api/sites", json={"business": "Acme", "use_ai": False}).json()
    auth_client.post(f"/api/sites/{site['id']}/deploy", json={"target": "aimva"})
    for i in range(3):
        client.post(f"/api/public/sites/{site['slug']}/lead", data={"phone": f"+91999999990{i}"})
    assert auth_client.get("/api/analytics/overview").json()["kpis"]["conversion"] == 100.0


def test_insights_rank_channels_by_buyers_not_by_count(auth_client):
    from app.db import SessionLocal
    from app.models import Lead, User
    db = SessionLocal()
    uid = db.query(User).filter_by(email="owner@example.com").one().id
    for i in range(20):  # WhatsApp sends most leads, but website leads buy
        db.add(Lead(user_id=uid, name=f"W{i}", source="whatsapp", stage="lost" if i else "won", value=1000 if not i else 0))
    for i in range(8):
        db.add(Lead(user_id=uid, name=f"S{i}", source="website", stage="won" if i < 4 else "new", value=1000 if i < 4 else 0))
    db.commit()
    db.close()
    first = auth_client.get("/api/analytics/insights").json()["items"][0]
    assert "4 of 8 'website' leads bought" in first and "'whatsapp'" in first


def test_incoming_call_is_answered_by_the_assistant(auth_client, client, db):
    from app.models import Call, Lead, User
    auth_client.post("/api/integrations/twilio/key", json={"values": {"account_sid": "AC1", "auth_token": "tok", "from_number": "+15550001"}})
    new_agent(auth_client, questions=["Your name?", "Your email?"])
    owner = db.query(User).filter(User.email == "owner@example.com").one()
    db.add(Lead(user_id=owner.id, name="Ravi", phone="+919876543210", source="website", message="నాకు వివరాలు కావాలి"))
    db.commit()
    url = auth_client.get("/api/voice/incoming").json()["url"]
    path = url[url.index("/api/"):]
    r = tw_post(client, path, data={"From": "+919876543210", "To": "+15550001"})
    assert r.status_code == 200 and "thank you for calling" in r.text.lower() and "<Gather" in r.text
    c = db.query(Call).order_by(Call.id.desc()).first()
    assert c.lead_id and c.transcript[0]["incoming"] and c.to_number == "+919876543210"
    assert client.post(path, data={"From": "+911"}).status_code == 403  # no Twilio signature, no call
    assert tw_post(client, path.replace("incoming/", "incoming/x"), data={"From": "+911"}).status_code == 404


def test_a_real_phone_call_makes_the_lead(auth_client, db):
    from app.models import Call
    a = new_agent(auth_client)
    cid = auth_client.post(f"/api/voice/agents/{a['id']}/calls").json()["call"]["id"]
    db.get(Call, cid).channel = "phone"
    db.commit()
    for text in ["Yes", "My name is Priya Sharma", "priya@acme.io or +91 99000 11122", "A 2BHK, budget 50 lakhs", "Saturday morning"]:
        last = talk(auth_client, cid, text)
    assert last["status"] == "completed" and last["call"]["lead_id"]
    lead = auth_client.get("/api/leads").json()[0]
    assert lead["name"] == "Priya Sharma" and lead["source"] == "voice"


def test_owner_picks_one_of_six_voices(auth_client):
    a = new_agent(auth_client)
    assert a["voice"] == "priya"
    assert [v["key"] for v in auth_client.get("/api/voice/voices").json()] == ["priya", "kavya", "shreya", "ishita", "rohan", "aditya"]
    assert auth_client.put(f"/api/voice/agents/{a['id']}/voice", json={"voice": "rohan"}).json()["voice"] == "rohan"
    assert auth_client.put(f"/api/voice/agents/{a['id']}/voice", json={"voice": "bob"}).status_code == 400
    # editing the script by hand keeps the chosen voice
    body = {k: a[k] for k in ("name", "language", "greeting", "instructions", "questions", "handoff_number")}
    assert auth_client.put(f"/api/voice/agents/{a['id']}", json={**body, "greeting": "Hello there."}).json()["voice"] == "rohan"


# ---- the basic rules every call follows ----------------------------------------------------------------------------
def _phone_call(auth_client, db, number="+919845012345"):
    from app.models import Call
    a = new_agent(auth_client)
    start = auth_client.post(f"/api/voice/agents/{a['id']}/calls").json()
    c = db.get(Call, start["call"]["id"])
    c.channel, c.to_number = "phone", number
    db.commit()
    return start, c.id


@pytest.mark.parametrize("said,status", [("I'm driving right now, call me later", "busy"),
                                         ("Not interested, thanks", "declined")])
def test_busy_or_not_interested_ends_the_call_politely(auth_client, db, said, status):
    start, cid = _phone_call(auth_client, db)
    r = talk(auth_client, cid, said)
    assert r["status"] == status and "Goodbye" in r["reply"] and r["call"]["answers"] == {}


def test_dont_call_me_takes_the_number_off_the_list(auth_client, db):
    from app import opt_out
    from app.models import User
    start, cid = _phone_call(auth_client, db)
    talk(auth_client, cid, "Yes")
    r = talk(auth_client, cid, "Please don't call me again")
    owner = db.query(User).filter(User.email == "owner@example.com").one()
    assert r["status"] == "opted_out" and "won't call" in r["reply"]
    assert opt_out.is_out(db, owner.id, "+919845012345")


def test_the_assistant_is_told_never_to_claim_to_be_human(auth_client, db, monkeypatch):
    from app.routers import voice
    seen = {}
    monkeypatch.setattr(voice, "writer", lambda *a, **k: (lambda p, system="", max_tokens=0: seen.update(system=system) or "Sure."))
    start, cid = _phone_call(auth_client, db)
    talk(auth_client, cid, "Yes")
    talk(auth_client, cid, "Are you a real person?")
    assert "never claim to be human" in seen["system"]


def test_voicemail_is_not_talked_to(auth_client, client, db):
    from app.models import Call
    auth_client.post("/api/integrations/twilio/key", json={"values": {"account_sid": "AC1", "auth_token": "tok", "from_number": "+15550001"}})
    start, cid = _phone_call(auth_client, db)
    r = tw_post(client, f"/api/public/voice/twilio/{cid}/start", {"AnsweredBy": "machine_start"})
    assert "<Hangup/>" in r.text and "<Say" not in r.text and "<Play" not in r.text
    db.expire_all()
    assert db.get(Call, cid).status == "voicemail"


def test_silence_closes_the_call_instead_of_looping(auth_client, client, db):
    from app.models import Call
    auth_client.post("/api/integrations/twilio/key", json={"values": {"account_sid": "AC1", "auth_token": "tok", "from_number": "+15550001"}})
    start, cid = _phone_call(auth_client, db)
    base = f"/api/public/voice/twilio/{cid}"
    for _ in range(2):
        assert "<Gather" in tw_post(client, f"{base}/turn", {"SpeechResult": ""}).text
    r = tw_post(client, f"{base}/turn", {"SpeechResult": ""})
    assert "<Gather" not in r.text and "Goodbye" in r.text
    db.expire_all()
    assert db.get(Call, cid).status == "no_answer"


# ---- a lead who couldn't pick up ---------------------------------------------------------------------------------
def _callback_call(auth_client, db):
    from app.models import Call, Lead, User
    auth_client.post("/api/integrations/twilio/key", json={"values": {"account_sid": "AC1", "auth_token": "tok", "from_number": "+15550001"}})
    a = new_agent(auth_client)
    owner = db.query(User).filter(User.email == "owner@example.com").one()
    lead = Lead(user_id=owner.id, name="Ravi Kumar", phone="+919845012345", source="website")
    db.add(lead)
    db.commit()
    c = Call(user_id=owner.id, agent_id=a["id"], channel="phone", to_number="+919845012345", lead_id=lead.id, status="active",
             transcript=[{"role": "agent", "text": "Hi", "permission": "asked"}])
    db.add(c)
    db.commit()
    return c.id, lead.id


def test_an_unanswered_call_is_followed_up_and_tried_again(auth_client, client, db, monkeypatch):
    from app.models import Call, Job, LeadEvent
    from app.routers import voice
    cid, lid = _callback_call(auth_client, db)
    r = tw_post(client, f"/api/public/voice/twilio/{cid}/status", {"CallStatus": "no-answer"})
    assert r.status_code == 204
    db.expire_all()
    assert db.get(Call, cid).status == "missed"
    titles = [e.title for e in db.query(LeadEvent).filter(LeadEvent.lead_id == lid)]
    assert "Didn't pick up (try 1 of 3)" in titles and "Message ready to send" in titles  # no WhatsApp connected: drafted
    def shown():  # the owner reads what really happened, on "Calls this week" and on the lead
        row = next(r for r in auth_client.get("/api/leads/calls").json() if r["lead_id"] == lid)
        note = next(i for i in auth_client.get(f"/api/leads/{lid}").json()["timeline"] if i["id"] == f"c{cid}")["meta"]["notes"]
        assert (row["whatsapp"], row["whatsapp_ready"], row["next"]) == (note["whatsapp"], note["whatsapp_ready"], note["next"])
        return row["whatsapp"], row["whatsapp_ready"], row["next"]
    assert shown() == ("A WhatsApp message is ready for you to send.", True, "The assistant will call again.")
    d = auth_client.post(f"/api/leads/{lid}/reply-draft", json={}).json()
    assert d["by"] == "missed_call" and "missed you" in d["text"]  # the button opens that message, not a new one
    auth_client.post(f"/api/leads/{lid}/reply", json={"text": d["text"], "own_app": True})
    assert shown() == ("", False, "The assistant will call again.")  # sent by the owner: nothing is waiting any more
    job = db.query(Job).filter(Job.kind == "call_retry").one()
    assert job.payload["tries"] == 1
    placed = []
    monkeypatch.setattr(voice, "place_phone_call", lambda db, user, agent, to, lead_id=None: placed.append(to) or db.get(Call, cid))
    voice.retry_call(**job.payload)
    assert placed == ["+919845012345"]


def test_no_retry_once_they_have_replied(auth_client, client, db, monkeypatch):
    from app.models import Job, WaMessage, Lead
    from app.routers import voice
    cid, lid = _callback_call(auth_client, db)
    tw_post(client, f"/api/public/voice/twilio/{cid}/status", {"CallStatus": "busy"})
    db.expire_all()
    lead = db.get(Lead, lid)
    db.add(WaMessage(user_id=lead.user_id, contact="+919845012345", direction="in", body="call me at 6"))
    db.commit()
    placed = []
    monkeypatch.setattr(voice, "place_phone_call", lambda *a, **k: placed.append(1))
    voice.retry_call(**db.query(Job).filter(Job.kind == "call_retry").one().payload)
    assert placed == []


def test_third_miss_stops_trying(auth_client, client, db):
    from app.models import Call, Job
    cid, lid = _callback_call(auth_client, db)
    c = db.get(Call, cid)
    c.transcript = [{**c.transcript[0], "try": 3}]
    db.commit()
    tw_post(client, f"/api/public/voice/twilio/{cid}/status", {"CallStatus": "no-answer"})
    assert db.query(Job).filter(Job.kind == "call_retry").count() == 0
    row = auth_client.get("/api/leads/calls").json()[0]
    assert row["next"].startswith("No more automatic calls") and not row["whatsapp"]


def test_a_missed_call_says_sent_only_when_it_was(auth_client, client, db, monkeypatch):
    from app.routers import voice
    cid, lid = _callback_call(auth_client, db)
    monkeypatch.setattr(voice, "_missed_message", lambda *a: ("sent", "Sorry we missed you"))
    tw_post(client, f"/api/public/voice/twilio/{cid}/status", {"CallStatus": "no-answer"})
    row = auth_client.get("/api/leads/calls").json()[0]
    assert row["whatsapp"] == "We sent them a WhatsApp message." and not row["whatsapp_ready"]


def test_an_answered_call_is_not_followed_up(auth_client, client, db):
    from app.models import Call, Job
    cid, lid = _callback_call(auth_client, db)
    c = db.get(Call, cid)
    c.status = "completed"
    db.commit()
    tw_post(client, f"/api/public/voice/twilio/{cid}/status", {"CallStatus": "completed"})
    db.expire_all()
    assert db.get(Call, cid).status == "completed" and db.query(Job).filter(Job.kind == "call_retry").count() == 0


def test_busy_on_the_call_is_tried_again_later_without_a_missed_you_message(auth_client, client, db):
    from app.models import Job, LeadEvent
    cid, lid = _callback_call(auth_client, db)
    r = talk(auth_client, cid, "I'm driving, call me later")
    assert r["status"] == "busy"
    tw_post(client, f"/api/public/voice/twilio/{cid}/status", {"CallStatus": "completed"})
    tw_post(client, f"/api/public/voice/twilio/{cid}/status", {"CallStatus": "completed"})  # Twilio retrying the callback
    titles = [e.title for e in db.query(LeadEvent).filter(LeadEvent.lead_id == lid)]
    assert titles.count("Busy, asked us to call later (try 1 of 3)") == 1 and "Message ready to send" not in titles
    assert db.query(Job).filter(Job.kind == "call_retry").count() == 1


def test_live_listening_needs_the_speech_engine_and_the_callers_own_call(auth_client, other_client):
    a = new_agent(auth_client)
    d = auth_client.post(f"/api/voice/agents/{a['id']}/calls").json()
    assert d["live"] is False  # no streaming speech engine in tests: the browser records each answer instead
    cid = d["call"]["id"]
    assert auth_client.post(f"/api/voice/calls/{cid}/live-token").status_code == 409
    assert other_client.post(f"/api/voice/calls/{cid}/live-token").status_code == 404
