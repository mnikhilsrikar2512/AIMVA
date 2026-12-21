"""Autopilot phase 0: the action log with Undo, junk leads left out of cost per lead, stale-number guard, spend guard."""
from datetime import timedelta

from sqlalchemy import select

from app.agents import watch
from app.models import AutopilotAction, Campaign, Lead, utcnow


def leaky(c, name="Leaky"):
    camp = c.post("/api/campaigns", json={"platform": "linkedin", "name": name, "daily_budget": 500}).json()
    c.patch(f"/api/campaigns/{camp['id']}", json={"status": "active"})
    c.post(f"/api/campaigns/{camp['id']}/results", json={"spend": 6000, "impressions": 14000, "clicks": 120})
    return camp


def test_suggest_mode_logs_the_proposal_once_a_day(auth_client):
    leaky(auth_client)
    auth_client.post("/api/agents/autopilot/run")
    auth_client.post("/api/agents/autopilot/run")
    log = auth_client.get("/api/agents/autopilot/actions").json()
    assert [a["status"] for a in log] == ["proposed"] and log[0]["rule"] == "pause_campaign" and not log[0]["can_undo"]


def test_auto_pause_is_logged_with_before_and_after_and_can_be_undone(auth_client):
    leaky(auth_client)
    auth_client.put("/api/agents/autopilot", json={"mode": "auto"})
    auth_client.post("/api/agents/autopilot/run")
    a = auth_client.get("/api/agents/autopilot/actions").json()[0]
    assert a["status"] == "done" and a["via"] == "auto" and a["can_undo"]
    assert auth_client.get("/api/campaigns").json()[0]["status"] == "paused"
    r = auth_client.post(f"/api/agents/autopilot/actions/{a['id']}/undo").json()
    assert r["status"] == "undone" and auth_client.get("/api/campaigns").json()[0]["status"] == "active"
    assert auth_client.post(f"/api/agents/autopilot/actions/{a['id']}/undo").status_code == 400


def test_undo_asks_first_when_the_campaign_changed_since(auth_client):
    camp = leaky(auth_client)
    auth_client.put("/api/agents/autopilot", json={"mode": "auto"})
    auth_client.post("/api/agents/autopilot/run")
    a = auth_client.get("/api/agents/autopilot/actions").json()[0]
    auth_client.patch(f"/api/campaigns/{camp['id']}", json={"daily_budget": 900})
    r = auth_client.post(f"/api/agents/autopilot/actions/{a['id']}/undo")
    assert r.status_code == 409 and "Leaky" in r.json()["detail"]
    assert auth_client.post(f"/api/agents/autopilot/actions/{a['id']}/undo", json={"force": True}).json()["status"] == "undone"
    c = auth_client.get("/api/campaigns").json()[0]
    assert c["status"] == "active" and c["daily_budget"] == 500


def test_owner_tap_in_results_is_logged_too(auth_client):
    camp = leaky(auth_client)
    auth_client.post(f"/api/command/recommendations/pause:{camp['id']}/decide", json={"decision": "accepted"})
    a = auth_client.get("/api/agents/autopilot/actions").json()[0]
    assert a["status"] == "done" and a["via"] == "app" and a["can_undo"]


def test_other_projects_cannot_see_or_undo(auth_client, other_client):
    leaky(auth_client)
    auth_client.put("/api/agents/autopilot", json={"mode": "auto"})
    auth_client.post("/api/agents/autopilot/run")
    a = auth_client.get("/api/agents/autopilot/actions").json()[0]
    assert other_client.get("/api/agents/autopilot/actions").json() == []
    assert other_client.post(f"/api/agents/autopilot/actions/{a['id']}/undo").status_code == 404


def test_junk_leads_dont_count_towards_cost_per_lead(auth_client, db):
    camp = auth_client.post("/api/campaigns", json={"platform": "linkedin", "name": "Junky", "daily_budget": 500}).json()
    auth_client.patch(f"/api/campaigns/{camp['id']}", json={"status": "active"})
    auth_client.post(f"/api/campaigns/{camp['id']}/results", json={"spend": 1000, "impressions": 5000, "clicks": 50})
    uid = db.get(Campaign, camp["id"]).user_id
    for phone in ("+919812345678", "9999999999", "1234567890"):
        db.add(Lead(user_id=uid, name="X", phone=phone, source="linkedin", campaign_id=camp["id"]))
    db.commit()
    x = auth_client.get("/api/command/overview").json()
    c = next(c for c in x["unassigned"]["campaigns"] if c["id"] == camp["id"])
    assert c["leads"] == 1 and c["junk"] == 2 and c["cpl"] == 1000


def test_stale_meta_numbers_block_auto_moves(db):
    c = Campaign(user_id=1, platform="meta", name="M", external_id="123", status="active")
    assert not watch.fresh(c)
    watch._mark_pulled(c, utcnow())
    assert watch.fresh(c) and not watch.fresh(c, utcnow() + timedelta(hours=7))
    assert watch.fresh(Campaign(user_id=1, platform="linkedin", name="L"))  # results by hand: nothing to pull


def test_spend_guard_only_logs_and_only_once_a_day(auth_client, db):
    camp = leaky(auth_client)  # ₹6,000 spent today against a ₹500 daily budget
    uid = db.get(Campaign, camp["id"]).user_id
    row = watch.guard(db, uid)
    assert row and row.status == "would_pause" and row.numbers["ceiling"] == 750
    assert watch.guard(db, uid) is None
    assert auth_client.get("/api/campaigns").json()[0]["status"] == "active"  # nothing paused in this phase
    auth_client.put("/api/agents/autopilot", json={"config": {"daily_ceiling": 10000}})
    db.expire_all()
    assert watch.ceiling(db, uid) == 10000
    assert db.scalars(select(AutopilotAction).where(AutopilotAction.user_id == uid)).all()[0].rule == "spend_ceiling"


def test_spend_guard_counts_spend_logged_just_after_local_midnight(auth_client, db, monkeypatch):
    # 00:15 in India is 18:45 UTC the day before: the snapshot must land on the business's local day,
    # or spend logged between midnight and 5:30 am is invisible to "spent today" (CI failed at this hour).
    from datetime import datetime
    late = datetime(2026, 12, 13, 18, 45)
    monkeypatch.setattr("app.lead_quality.utcnow", lambda: late)
    camp = leaky(auth_client)
    uid = db.get(Campaign, camp["id"]).user_id
    row = watch.guard(db, uid, now=late)
    assert row and row.numbers["spent_today"] == 6000
    # and the owner can still type numbers for their own today (the 14th in India, the 13th in UTC)
    r = auth_client.post(f"/api/campaigns/{camp['id']}/results", json={"spend": 6100, "day": "2026-12-14"})
    assert r.status_code == 200, r.text


def test_cost_per_lead_counts_only_real_leads_from_ads(auth_client, db):
    """Walk-ins and junk numbers cost no ad money: counting them made every rupee look cheaper than it was."""
    camp = auth_client.post("/api/campaigns", json={"platform": "linkedin", "name": "Paid", "daily_budget": 500}).json()
    auth_client.patch(f"/api/campaigns/{camp['id']}", json={"status": "active"})
    auth_client.post(f"/api/campaigns/{camp['id']}/results", json={"spend": 1200, "impressions": 5000, "clicks": 50})
    uid = db.get(Campaign, camp["id"]).user_id
    for i, phone in enumerate(("+919812345601", "+919812345602", "+919812345603", "9999999999")):
        db.add(Lead(user_id=uid, name="Ad", phone=phone, source="linkedin", campaign_id=camp["id"], stage="won" if i == 0 else "new", value=5000 if i == 0 else 0))
    for phone in ("+919812345611", "+919812345612", "+919812345613"):  # came on their own: the page, WhatsApp
        db.add(Lead(user_id=uid, name="Own", phone=phone, source="website"))
    db.commit()
    o = auth_client.get("/api/command/overview?days=7").json()
    k, f = o["kpis"], o["funnel"]
    assert k["leads"] == 6 and k["ad_leads"] == 3 and k["junk"] == 1
    assert k["cpl"] == 400 and k["cpw"] == 1200 and k["roas"] == round(5000 / 1200, 2)
    assert f["per_lead"] == 400 and f["per_booking"] == 1200
    c = next(c for c in o["unassigned"]["campaigns"] if c["id"] == camp["id"])
    assert c["cpw"] == 1200 and o["ads_manager"] is None  # no Meta campaign: no link out
    assert "₹400 for each real lead from your ads" in o["summary"]


def test_paused_ads_are_pulled_for_a_day_then_left_alone(monkeypatch, db, auth_client):
    camp = leaky(auth_client)
    c = db.get(Campaign, camp["id"])
    c.platform, c.external_id = "meta", "999"
    watch._mark_pulled(c, utcnow())  # seen running
    c.status = "paused"
    db.commit()
    pulled = []
    monkeypatch.setattr("app.routers.campaigns.pull_insights", lambda db, c, token: pulled.append(c.id) or True)
    monkeypatch.setattr("app.routers.integrations.oauth_access_token", lambda db, uid, p: "t")
    watch.pull_all(utcnow(), force=True)
    assert pulled == [c.id]
    pulled.clear()
    watch.pull_all(utcnow() + timedelta(hours=25), force=True)
    assert pulled == []  # paused over a day: nothing more to come
