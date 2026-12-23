"""The call assistant remembers returning leads, rings only leads who agreed, turns every real caller into a lead,
and answers the business number even with missed-call text on (owner, 2026-12-20)."""
from datetime import timedelta

from sqlalchemy import select

from app import agents, call_memory, consent
from app.models import Booking, Call, Lead, LeadEvent, User, WaMessage, utcnow

from .test_engage import new_agent, tw_post

TWILIO = {"values": {"account_sid": "AC1", "auth_token": "tok", "from_number": "+15550001"}}
INBOUND_QS = {"inbound": {"questions": ["How can I help you today?", "May I have your name?",
                                        "What's the best number to reach you on?"]}}


def owner(db, email="owner@example.com") -> User:
    return db.scalar(select(User).where(User.email == email))


def add_lead(db, name="Ravi Kumar", phone="+919876543210", email="owner@example.com", **kw) -> Lead:
    l = Lead(user_id=owner(db, email).id, name=name, phone=phone, source=kw.pop("source", "meta"), **kw)
    db.add(l)
    db.commit()
    return l


def incoming_path(auth_client) -> str:
    url = auth_client.get("/api/voice/incoming").json()["url"]
    return url[url.index("/api/"):]


def last_call(db) -> Call:
    db.expire_all()
    return db.scalar(select(Call).order_by(Call.id.desc()))


def missed_text_on(db, on=True):
    agents.setting(db, owner(db).id, "missed_call_text").enabled = on
    db.commit()


# ---- memory ---------------------------------------------------------------------------------------------------------
def test_memory_brings_chats_calls_bookings_and_notes(auth_client, db):
    lead = add_lead(db, message="Need a 2BHK near Kondapur", stage="contacted")
    uid = lead.user_id
    db.add(WaMessage(user_id=uid, contact="919876543210", direction="in", body="Is parking included?"))
    db.add(WaMessage(user_id=uid, contact="919876543210", direction="out", body="Yes, one covered slot."))
    db.add(Call(user_id=uid, agent_id=new_agent(auth_client)["id"], channel="phone", lead_id=lead.id, kind="new_lead",
                status="completed", transcript=[{"role": "agent", "text": "Hi", "notes": {"wanted": "Wants a site visit"}}]))
    start = utcnow() + timedelta(days=2)
    db.add(Booking(user_id=uid, lead_id=lead.id, kind="visit", starts_at=start, ends_at=start + timedelta(minutes=30), seat=0))
    db.add(LeadEvent(user_id=uid, lead_id=lead.id, kind="note", title="Note added", body="Prefers evenings"))
    db.add(LeadEvent(user_id=uid, lead_id=lead.id, kind="note", title="Message ready to send", body="DRAFT TEXT"))
    db.commit()
    brief = call_memory.remember(db, uid, lead)
    for bit in ("Ravi Kumar", "we've been in touch", "2BHK near Kondapur", "Is parking included?", "one covered slot",
                "We called them", "Wants a site visit", "Has a visit booked", "Prefers evenings"):
        assert bit in brief, bit
    assert "DRAFT TEXT" not in brief  # drafts aren't what was said
    assert call_memory.remember(db, uid, None) == ""


def test_memory_stays_in_its_project(auth_client, other_client, db):
    lead = add_lead(db)
    other = owner(db, "intruder@example.com")
    db.add(WaMessage(user_id=other.id, contact="919876543210", direction="in", body="SECRET from the other business"))
    db.commit()
    assert "SECRET" not in call_memory.remember(db, lead.user_id, lead)
    assert call_memory.remember(db, other.id, lead) == ""  # someone else's lead: nothing


def test_known_answers_skip_name_and_number():
    lead = Lead(name="Ravi", phone="+919876543210")
    qs = ["How can I help?", "May I have your name?", "What's the best number to reach you on?"]
    assert call_memory.known_answers(qs, lead) == {qs[1]: "Ravi", qs[2]: "+919876543210"}
    assert call_memory.known_answers(qs, None, "+919811111111") == {qs[2]: "+919811111111"}
    assert call_memory.known_answers(qs, None, "anonymous") == {}


def test_returning_caller_is_greeted_by_name_and_not_asked_again(auth_client, client, db):
    auth_client.post("/api/integrations/twilio/key", json=TWILIO)
    new_agent(auth_client, call_types=INBOUND_QS)
    lead = add_lead(db)
    db.add(WaMessage(user_id=lead.user_id, contact="919876543210", direction="in", body="Do you have 3BHK too?"))
    db.commit()
    r = tw_post(client, incoming_path(auth_client), data={"From": "+919876543210", "CallSid": "CA1"})
    assert r.status_code == 200 and "Good to hear from you again, Ravi" in r.text and "How can I help" in r.text
    c = last_call(db)
    assert c.lead_id == lead.id and c.answers == {"May I have your name?": "Ravi Kumar",
                                                   "What's the best number to reach you on?": "+919876543210"}
    seen = {}

    def fake_writer(*a, **k):
        def write(prompt, **kw):
            seen["prompt"] = prompt
            return "Sure, I can help with the 3BHK."
        return write
    import app.routers.voice as V
    orig, V.writer = V.writer, fake_writer
    try:
        r = tw_post(client, f"/api/public/voice/twilio/{c.id}/turn", data={"SpeechResult": "I asked about the 3BHK"})
    finally:
        V.writer = orig
    assert "Do you have 3BHK too?" in seen["prompt"] and "What you already know about this person" in seen["prompt"]
    c = last_call(db)
    assert c.status == "completed"  # name and number were known, so one answer finished the questions


# ---- consent --------------------------------------------------------------------------------------------------------
def test_ai_call_needs_their_yes(auth_client, db):
    auth_client.post("/api/integrations/twilio/key", json=TWILIO)
    new_agent(auth_client)
    lead = add_lead(db)
    r = auth_client.post(f"/api/leads/{lead.id}/call", json={})
    assert r.status_code == 409 and "agreed to an automated call" in r.json()["detail"]
    r = auth_client.post("/api/voice/agents/%d/dial" % last_agent(db), json={"to": "+919876543210"})
    assert r.status_code == 409  # typing their number by hand doesn't get round it


def last_agent(db) -> int:
    from app.models import VoiceAgent
    db.expire_all()
    return db.scalar(select(VoiceAgent.id).order_by(VoiceAgent.id.desc()))


def test_yes_booking_or_their_own_call_lets_the_assistant_ring(db, auth_client):
    a, b, c, d = (add_lead(db, phone=f"+91987654321{i}") for i in range(4))
    assert consent.may_ring(db, add_lead(db, phone="+919800000099", source="manual"))  # added by hand: the business vouches
    consent.record(db, a, "call", True, "meta")
    start = utcnow() + timedelta(days=1)
    db.add(Booking(user_id=b.user_id, lead_id=b.id, kind="callback", starts_at=start, ends_at=start, seat=0))
    db.add(LeadEvent(user_id=c.user_id, lead_id=c.id, kind="call", title="Called you and nobody answered"))
    db.commit()
    assert consent.may_ring(db, a) and consent.may_ring(db, b) and consent.may_ring(db, c)
    assert not consent.may_ring(db, d)
    consent.withdraw(db, a, "voice")
    db.commit()
    assert not consent.may_ring(db, a)  # "don't call me" wins over the earlier yes


# ---- inbound callers become leads -----------------------------------------------------------------------------------
def test_new_caller_becomes_a_lead_by_caller_id(auth_client, client, db):
    auth_client.post("/api/integrations/twilio/key", json=TWILIO)
    new_agent(auth_client, call_types=INBOUND_QS)
    tw_post(client, incoming_path(auth_client), data={"From": "+919822222222", "CallSid": "CA2"})
    c = last_call(db)
    assert c.lead_id is None and "What's the best number to reach you on?" in c.answers
    for said in ("I want a facial at home", "Meena"):
        tw_post(client, f"/api/public/voice/twilio/{c.id}/turn", data={"SpeechResult": said})
    c = last_call(db)
    lead = db.get(Lead, c.lead_id)
    assert c.status == "completed" and lead.phone == "+919822222222" and lead.name == "Meena" and lead.source == "voice"


def test_caller_who_hangs_up_part_way_is_still_a_lead(auth_client, client, db):
    auth_client.post("/api/integrations/twilio/key", json=TWILIO)
    new_agent(auth_client, call_types=INBOUND_QS)
    path = incoming_path(auth_client)
    tw_post(client, path, data={"From": "+919833333333", "CallSid": "CA3"})
    c = last_call(db)
    tw_post(client, f"/api/public/voice/twilio/{c.id}/turn", data={"SpeechResult": "Price for a facial?"})
    r = tw_post(client, path + "/status", data={"From": "+919833333333", "CallSid": "CA3", "CallStatus": "completed",
                                               "CallDuration": "40"})
    assert r.status_code == 204
    c = last_call(db)
    assert c.status == "ended" and db.get(Lead, c.lead_id).phone == "+919833333333"
    assert tw_post(client, path + "/status", data={"From": "+919833333333", "CallSid": "CA3",
                                                   "CallStatus": "completed"}).status_code == 204  # retried: once only


# ---- missed-call text and the assistant together --------------------------------------------------------------------
def test_assistant_answers_even_with_missed_call_text_on(auth_client, client, db):
    auth_client.post("/api/integrations/twilio/key", json=TWILIO)
    new_agent(auth_client, call_types=INBOUND_QS)
    missed_text_on(db)
    path = incoming_path(auth_client)
    r = tw_post(client, path, data={"From": "+919844444444", "CallSid": "CA4"})
    assert "<Gather" in r.text and "missed your call" not in r.text
    tw_post(client, path + "/status", data={"From": "+919844444444", "CallSid": "CA4", "CallStatus": "completed"})
    db.expire_all()
    lead = db.scalar(select(Lead).where(Lead.phone == "+919844444444"))
    titles = [e.title for e in db.scalars(select(LeadEvent).where(LeadEvent.lead_id == lead.id))]
    assert "Called you and nobody answered" in titles  # said nothing: they get the text back


def test_caller_who_talked_gets_no_sorry_text(auth_client, client, db):
    auth_client.post("/api/integrations/twilio/key", json=TWILIO)
    new_agent(auth_client, call_types=INBOUND_QS)
    missed_text_on(db)
    path = incoming_path(auth_client)
    tw_post(client, path, data={"From": "+919855555555", "CallSid": "CA5"})
    c = last_call(db)
    tw_post(client, f"/api/public/voice/twilio/{c.id}/turn", data={"SpeechResult": "Are you open Sunday?"})
    tw_post(client, path + "/status", data={"From": "+919855555555", "CallSid": "CA5", "CallStatus": "completed"})
    c = last_call(db)
    titles = [e.title for e in db.scalars(select(LeadEvent).where(LeadEvent.lead_id == c.lead_id))]
    assert "Called you and nobody answered" not in titles


def test_no_assistant_still_texts_back_straight_away(auth_client, client, db):
    auth_client.post("/api/integrations/twilio/key", json=TWILIO)
    missed_text_on(db)
    r = tw_post(client, incoming_path(auth_client), data={"From": "+919866666666"})
    assert "missed your call" in r.text and "<Hangup/>" in r.text


# ---- a caller who wants a person: the owner hears about it straight away ---------------------------------------------
def handed_over(auth_client, client, monkeypatch, sender, sid, **agent):
    mails = []
    monkeypatch.setattr("app.alerts.send_email", lambda to, subject, text, html: mails.append((subject, text)) or True)
    auth_client.post("/api/integrations/twilio/key", json=TWILIO)
    new_agent(auth_client, **agent)
    tw_post(client, incoming_path(auth_client), data={"From": sender, "CallSid": sid})
    return mails


def test_asking_for_a_person_on_a_call_alerts_the_owner_once(auth_client, client, db, monkeypatch):
    lead = add_lead(db)
    mails = handed_over(auth_client, client, monkeypatch, lead.phone, "CA20")
    c = last_call(db)
    tw_post(client, f"/api/public/voice/twilio/{c.id}/turn", data={"SpeechResult": "Can I talk to a real person please"})
    tw_post(client, incoming_path(auth_client) + "/status", data={"From": lead.phone, "CallSid": "CA20", "CallStatus": "completed",
                                                                  "CallDuration": "20"})
    assert last_call(db).status == "handoff"
    [(subject, text)] = [m for m in mails if "wants to talk to you" in m[0]]
    assert subject.startswith("Ravi Kumar") and "real person please" in text
    assert "on a call" in text and "ring them back" in text and "auto-replying" not in text


def test_an_unknown_caller_who_wants_a_person_is_kept_as_a_lead(auth_client, client, db, monkeypatch):
    mails = handed_over(auth_client, client, monkeypatch, "+919844444444", "CA21", handoff_number="+919800000001",
                        call_types={"inbound": {"questions": ["How can I help you today?"]}})
    c = last_call(db)
    assert not c.answers
    tw_post(client, f"/api/public/voice/twilio/{c.id}/turn", data={"SpeechResult": "Can I talk to a real person please"})
    lead = db.get(Lead, last_call(db).lead_id)
    assert lead.phone == "+919844444444" and lead.source == "voice"
    assert any("wants to talk to you" in s and "+919800000001" in t for s, t in mails)
