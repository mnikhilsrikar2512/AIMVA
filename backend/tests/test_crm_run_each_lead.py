"""Running one lead: colours instead of a score, a day to follow up, correcting contact details, why a lead was lost."""
import csv
import io
from datetime import date, timedelta

from sqlalchemy import select

from app import alerts, lead_quality, opt_out
from app.agents import concierge
from app.models import Booking, Call, FollowUp, Lead, LeadEvent, User, VoiceAgent, WaMessage, WaScheduled, utcnow

OLD, NEW = "+919848022338", "+919848011111"


def owner(db):
    return db.scalar(select(User).where(User.email == "owner@example.com"))


def lead(db, **k):
    l = Lead(**{"user_id": owner(db).id, "name": "Asha Rao", "phone": OLD, "source": "website", "message": "What is the price?",
                "created_at": utcnow() - timedelta(days=1), **k})
    db.add(l)
    db.commit()
    return l


def day(n):
    return (date.fromisoformat(lead_quality.local_today()) + timedelta(days=n)).isoformat()


def patch(client, l, code=200, **body):
    r = client.patch(f"/api/leads/{l.id}", json=body)
    assert r.status_code == code, r.text
    return r.json()


def make_due(db, l):
    f = db.scalar(select(FollowUp).where(FollowUp.lead_id == l.id, FollowUp.step == "owner"))
    f.due_at = utcnow() - timedelta(minutes=5)
    db.commit()
    return f


# ---- colours instead of the score --------------------------------------------------------------------------------
def test_the_colour_replaces_the_score_everywhere(auth_client, db):
    lead(db, name="Unsure", phone="+919848022001", message="", source="meta", created_at=utcnow() - timedelta(days=3))
    lead(db, name="Ready", phone="+919848022002", message="Please call me, I want to buy today")
    rows = auth_client.get("/api/leads?sort=needs").json()
    assert [r["name"] for r in rows] == ["Ready", "Unsure"]  # readier first, though Unsure has waited longer
    assert all("score" not in r for r in rows)
    sheet = {r["name"]: r for r in csv.DictReader(io.StringIO(auth_client.get("/api/leads/export.csv").text.lstrip("\ufeff")))}
    words = {r["name"]: lead_quality.WORD_OF[r["quality"]["colour"]] for r in rows}
    assert {n: r["readiness"] for n, r in sheet.items()} == words and words["Ready"] != words["Unsure"]
    assert auth_client.get("/api/command/overview").json()["kpis"]["keen_waiting"] == 1
    kpis = auth_client.get("/api/analytics/overview").json()["kpis"]
    assert kpis["ready_leads"] + kpis["interested_leads"] == 1 and "avg_score" not in kpis


# ---- a day to follow up ------------------------------------------------------------------------------------------
def test_follow_up_day_tells_the_owner_once_and_brings_the_lead_up(auth_client, db, monkeypatch):
    sent = []
    monkeypatch.setattr(alerts, "send_email", lambda to, subject, text, html: sent.append(subject) or True)
    l = lead(db, stage="lost")
    lead(db, name="Newer", phone=NEW, created_at=utcnow())
    url = f"/api/leads/{l.id}/reminder"
    assert auth_client.put(url, json={"day": day(0)}).status_code == 400
    assert auth_client.put(url, json={"day": day(400)}).status_code == 400
    r = auth_client.put(url, json={"day": day(3)}).json()
    assert r["reminder"]["due"] is False and not r["needs_reply"]
    auth_client.put(url, json={"day": day(5)})  # changing the day keeps one reminder
    assert len(list(db.scalars(select(FollowUp).where(FollowUp.step == "owner")))) == 1
    concierge.cancel(db, l.id, "replied")  # AIMVA's own messages stop; the owner's day stays
    concierge.run_due(db)
    assert sent == []
    make_due(db, l)
    concierge.run_due(db)
    concierge.run_due(db)
    assert sent == ["Follow up with Asha Rao today"]
    assert not db.scalars(select(WaMessage)).all()  # nothing goes to the customer
    first = auth_client.get("/api/leads?sort=needs").json()[0]
    assert first["id"] == l.id and first["reminder"]["due"] and first["needs_reply"]
    assert auth_client.get("/api/today").json()["waiting"]["count"] == 2
    db.add(WaMessage(user_id=l.user_id, contact="919848022338", direction="out", body="Hello again", status="sent", created_at=utcnow()))
    db.commit()
    done = auth_client.get(f"/api/leads/{l.id}").json()
    assert done["reminder"] is None and not done["needs_reply"]  # contacted: done by itself


def test_a_reminder_can_be_removed_and_stop_wins(auth_client, db, monkeypatch):
    sent = []
    monkeypatch.setattr(alerts, "send_email", lambda to, subject, text, html: sent.append(subject) or True)
    l = lead(db)
    url = f"/api/leads/{l.id}/reminder"
    auth_client.put(url, json={"day": day(1)})
    assert auth_client.delete(url).json()["reminder"] is None
    auth_client.put(url, json={"day": day(1)})
    make_due(db, l)
    l.opted_out_at = utcnow()
    db.commit()
    concierge.run_due(db)
    assert sent == [] and auth_client.get(f"/api/leads/{l.id}").json()["reminder"] is None
    assert auth_client.put(url, json={"day": day(1)}).status_code == 409


def test_another_account_cannot_touch_the_lead(auth_client, db):
    other = User(email="other@example.com", name="Other", password_hash="x")
    db.add(other)
    db.commit()
    l = lead(db, user_id=other.id)
    assert auth_client.put(f"/api/leads/{l.id}/reminder", json={"day": day(1)}).status_code == 404
    assert auth_client.delete(f"/api/leads/{l.id}/reminder").status_code == 404
    patch(auth_client, l, 404, phone=NEW)


# ---- correcting contact details ----------------------------------------------------------------------------------
def test_correcting_the_number_stops_what_was_planned_for_the_old_one(auth_client, db):
    l = lead(db)
    uid = l.user_id
    agent = VoiceAgent(user_id=uid, name="Asha")
    db.add(agent)
    db.flush()
    db.add_all([Call(user_id=uid, agent_id=agent.id, lead_id=l.id, channel="phone", status="scheduled", to_number=OLD),
                WaScheduled(user_id=uid, contact="919848022338", body="See you", status="scheduled", send_at=utcnow() + timedelta(days=1)),
                Booking(user_id=uid, lead_id=l.id, name="Asha", phone=OLD, starts_at=utcnow() + timedelta(days=2), ends_at=utcnow() + timedelta(days=2, hours=1), status="booked")])
    db.commit()
    r = patch(auth_client, l, phone="98480 11111", email="Asha@Example.com", name="Asha R")
    assert "9848011111" in r["phone"].replace(" ", "") and r["email"] == "asha@example.com" and r["name"] == "Asha R"
    db.expire_all()
    assert db.scalar(select(Call)).status == "cancelled" and db.scalar(select(WaScheduled)).status == "cancelled"
    assert "9848011111" in db.scalar(select(Booking)).phone.replace(" ", "")
    assert "Corrected the phone and email" in [e.title for e in db.scalars(select(LeadEvent).where(LeadEvent.lead_id == l.id))]


def test_contact_details_are_checked(auth_client, db):
    l = lead(db)
    lead(db, name="Ravi", phone=NEW, email="ravi@example.com")
    patch(auth_client, l, 400, phone="123")
    patch(auth_client, l, 400, email="not an email")
    patch(auth_client, l, 400, phone="")  # nothing left to reach them on
    assert "Ravi" in patch(auth_client, l, 409, phone="98480 11111")["detail"]
    patch(auth_client, l, 409, email="RAVI@example.com")
    db.expire_all()
    assert l.phone == OLD and l.email == ""


def test_a_number_that_said_stop_stays_stopped(auth_client, db):
    gone = lead(db, name="Gone", phone=NEW)
    opt_out.opt_out(db, gone.user_id, NEW, "whatsapp")
    db.delete(gone)
    db.commit()
    l = lead(db)
    assert patch(auth_client, l, phone=NEW)["opted_out"]


# ---- won and lost ------------------------------------------------------------------------------------------------
def test_sale_amount_and_lost_reason(auth_client, db):
    l = lead(db)
    assert patch(auth_client, l, stage="lost", lost_reason="price")["lost_reason"] == "price"
    assert auth_client.get("/api/command/overview").json()["funnel"]["lost_why"] == {"price": 1}
    patch(auth_client, l, 422, stage="lost", lost_reason="made up")
    r = patch(auth_client, l, stage="won", value=4500)
    assert r["value"] == 4500 and r["lost_reason"] == ""  # no longer lost, so no reason
    assert patch(auth_client, l, lost_reason="price")["lost_reason"] == ""
