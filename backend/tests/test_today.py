from datetime import datetime, timedelta

from app.models import Lead, LeadEvent, User


def _lead(db, uid, **kw):
    l = Lead(user_id=uid, **{"name": "Asha", "phone": "+919800000001", "source": "website", "stage": "new", **kw})
    db.add(l)
    db.commit()
    return l


def test_today_counts_what_came_in_since_the_last_visit_and_who_is_waiting(auth_client, db):
    uid = db.query(User).filter_by(email="owner@example.com").one().id
    old = _lead(db, uid, name="Old", phone="+919800000002", created_at=datetime.utcnow() - timedelta(days=3))
    _lead(db, uid, name="Fresh")
    won = _lead(db, uid, name="Buyer", phone="+919800000003", stage="won", value=5000,
                created_at=datetime.utcnow() - timedelta(days=5))
    db.add(LeadEvent(user_id=uid, lead_id=won.id, kind="stage", title="Stage: qualified → won"))
    db.commit()
    since = (datetime.utcnow() - timedelta(hours=2)).isoformat() + "Z"
    t = auth_client.get("/api/today", params={"since": since}).json()
    assert t["new"]["count"] == 1 and t["new"]["leads"][0]["name"] == "Fresh"
    assert {l["name"] for l in t["waiting"]["leads"]} == {"Fresh", "Old"}  # new and never answered
    assert t["won"] == {"count": 1, "value": 5000}
    assert old.id in [l["id"] for l in t["waiting"]["leads"]]


def test_today_without_since_looks_back_a_day_and_bad_since_is_ignored(auth_client, db):
    uid = db.query(User).filter_by(email="owner@example.com").one().id
    _lead(db, uid, created_at=datetime.utcnow() - timedelta(hours=20))
    assert auth_client.get("/api/today").json()["new"]["count"] == 1
    assert auth_client.get("/api/today", params={"since": "nonsense"}).json()["new"]["count"] == 1


def test_a_lead_whose_welcome_is_only_a_draft_is_still_waiting(auth_client, db):
    """WhatsApp not connected: the welcome stays a draft. Booking the lead moves them on, but nobody has written to
    them, so Home must not say "Nobody is waiting" (layman walkthrough 2026-11-29)."""
    from app.models import FollowUp
    uid = db.query(User).filter_by(email="owner@example.com").one().id
    l = _lead(db, uid, name="Sravani", stage="contacted")
    db.add(FollowUp(user_id=uid, lead_id=l.id, step="welcome", status="drafted", note="WhatsApp isn't connected",
                    due_at=datetime.utcnow()))
    db.commit()
    t = auth_client.get("/api/today").json()
    assert [w["name"] for w in t["waiting"]["leads"]] == ["Sravani"] and t["waiting"]["count"] == 1


def test_today_speed_to_lead_counts_minutes_to_the_first_message_out(auth_client, db):
    from app.models import WaMessage
    uid = db.query(User).filter_by(email="owner@example.com").one().id
    t0 = datetime.utcnow() - timedelta(days=2)
    fast = _lead(db, uid, name="Fast", phone="+919800000011", created_at=t0)
    _lead(db, uid, name="Slow", phone="+919800000012", created_at=t0)
    _lead(db, uid, name="Never", phone="+919800000013", created_at=t0)
    _lead(db, uid, name="Last week", phone="+919800000014", created_at=datetime.utcnow() - timedelta(days=10))
    db.add_all([WaMessage(user_id=uid, contact="919800000011", direction="out", body="Hi", created_at=t0 + timedelta(minutes=2)),
                WaMessage(user_id=uid, contact="919800000012", direction="out", body="Hi", created_at=t0 + timedelta(minutes=40)),
                WaMessage(user_id=uid, contact="919800000011", direction="out", body="Hi", created_at=t0 - timedelta(days=1))])
    db.commit()
    s = auth_client.get("/api/today").json()["speed"]
    assert s["this_week"] == {"leads": 3, "answered": 2, "median_min": 21.0, "within_5_pct": 33}
    assert s["last_week"]["leads"] == 1 and s["last_week"]["answered"] == 0 and s["last_week"]["median_min"] is None
    assert fast.id
