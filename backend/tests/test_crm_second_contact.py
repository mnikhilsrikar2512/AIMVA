"""What happens after the first contact: people who come back, go quiet or miss a call, and the day a sale counts on."""
from datetime import timedelta

from sqlalchemy import select

from app import alerts, lead_quality, lead_reply
from app.agents import concierge
from app.models import Call, FollowUp, Job, Lead, LeadEvent, User, VoiceAgent, WaMessage, utcnow
from app.routers import leads as L
from app.routers.voice import missed

PHONE = "+919848022338"


def owner(db):
    return db.scalar(select(User).where(User.email == "owner@example.com"))


def lead(db, days=60, **k):
    l = Lead(**{"user_id": owner(db).id, "name": "Asha Rao", "phone": PHONE, "source": "website", "message": "Old question",
                "created_at": utcnow() - timedelta(days=days), **k})
    db.add(l)
    db.commit()
    return l


def chat(db, direction, days=0, body="hi"):
    db.add(WaMessage(user_id=owner(db).id, contact="919848022338", direction=direction, body=body, status="delivered",
                     created_at=utcnow() - timedelta(days=days)))
    db.commit()


def says(client, body):
    return client.post("/api/whatsapp/simulate-inbound", json={"from_": PHONE, "from": PHONE, "name": "Asha", "body": body})


def row(client):
    return client.get("/api/leads").json()[0]


# ---- someone who bought, or said no, asks again ------------------------------------------------------------------
def test_past_customer_who_fills_the_form_again_comes_back(auth_client, db, monkeypatch):
    sent = []
    monkeypatch.setattr(alerts, "send_email", lambda to, subject, text, html: sent.append((subject, text)) or True)
    l = lead(db, stage="won", value=9000)
    chat(db, "out", 50)
    auth_client.get("/api/leads")
    L.create_lead(db, l.user_id, None, name="Asha", phone="98480 22338", message="One more sofa please", source="website")
    r = row(auth_client)
    assert r["stage"] == "won" and r["value"] == 9000  # the first sale still counts
    assert r["needs_reply"] and r["asked_again"]["text"] == "One more sofa please"
    assert auth_client.get("/api/today").json()["waiting"]["count"] == 1
    concierge.on_new_lead(db, l.id, again=r["asked_again"]["at"])
    concierge.on_new_lead(db, l.id, again=r["asked_again"]["at"])  # a retried job says hello once
    assert [f.step for f in db.scalars(select(FollowUp))] == ["welcome"]  # the owner takes it from there
    assert alerts.on_new_lead(db, l.id, again="website")
    subject, text = sent[0]
    assert subject.startswith("Asked again: Asha Rao") and "One more sofa" in text and "Old question" not in text


def test_coming_back_queues_the_alert_and_welcome_once(auth_client, db):
    class BG:
        def add_task(self, *a, **k): pass
    l = lead(db, stage="lost")
    for _ in range(2):  # the button pressed twice
        L.create_lead(db, l.user_id, BG(), phone=PHONE, message="Is it still available?", source="website")
    db.refresh(l)
    assert l.stage == "new" and row(auth_client)["quality"] == {  # a lost lead is open again
        "grade": None, "colour": "yellow", "why": "Came back and asked again"}
    assert sorted(j.kind for j in db.scalars(select(Job))) == ["lead_alert", "lead_welcome"]


def test_whatsapp_brings_them_back_only_for_a_new_question(auth_client, db):
    l = lead(db, stage="lost")
    for words in ("Thanks!", "ok 👍", "👍", "not interested"):
        assert not lead_reply.came_back(db, l, "whatsapp", words), words
    assert lead_reply.came_back(db, l, "whatsapp", "Do you have it in blue?")
    chat(db, "out"), chat(db, "in")  # still in the middle of a chat
    assert not lead_reply.came_back(db, l, "whatsapp", "Do you have it in blue?")


def test_stopped_and_fake_people_are_not_brought_back(auth_client, db):
    l = lead(db, stage="lost", opted_out_at=utcnow())
    assert not lead_reply.came_back(db, l, "website", "Hello")
    l.opted_out_at, l.synced = None, {"owner_says": "fake"}
    assert not lead_reply.came_back(db, l, "website", "Hello")


def test_returning_customer_older_than_the_newest_500_is_listed(auth_client, db):
    l = lead(db, days=400, stage="won")
    db.add_all([Lead(user_id=l.user_id, name=f"N{i}", phone=f"+9198111{i:05d}") for i in range(500)])
    db.commit()
    assert l.id not in {r["id"] for r in auth_client.get("/api/leads").json()}
    L.create_lead(db, l.user_id, None, phone=PHONE, message="Again please", source="website")
    assert l.id in {r["id"] for r in auth_client.get("/api/leads").json()}


# ---- someone who talked, then went quiet -------------------------------------------------------------------------
def quiet_row(db):
    db.expire_all()
    return db.scalar(select(FollowUp).where(FollowUp.step == "quiet"))


def test_quiet_lead_gets_one_check_in(auth_client, db):
    says(auth_client, "What is the price?")
    assert quiet_row(db).status == "pending"
    db.query(WaMessage).filter_by(direction="out").delete()
    db.commit()
    now = utcnow()
    assert concierge.run_due(db, now + timedelta(days=3, hours=1)) == 0  # our turn to answer: no nudge
    assert quiet_row(db).status == "pending"
    chat(db, "out")
    assert concierge.run_due(db, now + timedelta(days=5)) == 1
    notes = [e.body for e in db.scalars(select(LeadEvent).where(LeadEvent.title == "Check-in ready to send"))]
    assert len(notes) == 1 and "Reply STOP" in notes[0]
    assert concierge.run_due(db, now + timedelta(days=20)) == 0  # once per silence


def test_no_check_in_after_a_no_a_sale_or_a_booking(auth_client, db, monkeypatch):
    says(auth_client, "What is the price?")
    says(auth_client, "No thanks, not interested")
    assert quiet_row(db).status == "skipped"
    says(auth_client, "Actually, tell me the price")
    chat(db, "out")
    real = lead_quality.grade
    monkeypatch.setattr(lead_quality, "grade", lambda *a: {**real(*a), "why": lead_quality.WHY["booked"]})
    later = utcnow() + timedelta(days=4)
    assert concierge.run_due(db, later) == 0 and quiet_row(db).note == "Booked a visit"
    monkeypatch.undo()
    says(auth_client, "And the size?")
    db.scalar(select(Lead)).stage = "won"
    db.commit()
    assert concierge.run_due(db, later) == 0 and quiet_row(db).note == "Lead is won"


# ---- a call nobody picked up -------------------------------------------------------------------------------------
def test_missed_call_keeps_the_lead_waiting(auth_client, db):
    l = lead(db, days=1, stage="contacted")  # moved on by our own dialling, with no stage event
    a = VoiceAgent(user_id=l.user_id, name="V")
    db.add(a)
    db.commit()
    c = Call(user_id=l.user_id, agent_id=a.id, lead_id=l.id, to_number=PHONE, channel="phone", transcript=[{"role": "agent", "text": "Hi"}])
    db.add(c)
    db.commit()
    missed(db, c)
    assert row(auth_client)["needs_reply"] and row(auth_client)["stage"] == "new"
    c.status = "completed"
    db.commit()
    assert not row(auth_client)["needs_reply"]


# ---- the day a sale counts on ------------------------------------------------------------------------------------
def test_a_sale_counts_on_the_day_it_was_won(auth_client, db):
    l = lead(db, days=40, stage="qualified")
    auth_client.patch(f"/api/leads/{l.id}", json={"stage": "won", "value": 50000})
    f = auth_client.get("/api/command/overview?days=30").json()["funnel"]
    assert (f["leads"], f["won"], f["won_earlier"], f["revenue"], f["prev"]["won"]) == (0, 1, 1, 50000, 0)
    db.expire_all()
    assert lead_quality.day_numbers(db, owner(db))["won_this_week"] == 1
    ev = db.scalar(select(LeadEvent).where(LeadEvent.kind == "stage"))
    ev.created_at = utcnow() - timedelta(days=35)
    db.commit()
    f = auth_client.get("/api/command/overview?days=30").json()["funnel"]
    assert (f["won"], f["revenue"], f["prev"]["won"]) == (0, 0, 1)
    assert lead_quality.day_numbers(db, owner(db))["won_this_week"] == 0
