"""Owner pilot rules of 2026-12-22 (design.md 12.1a, 13.8): Meta launch confirmation with the GST-inclusive charge,
and when each sign-up checklist part was reached."""
from sqlalchemy import select

from app import alerts
from app.models import Campaign, Job, User

from .test_meta_ads import GRAPH, new_campaign, setup_owner


def test_charged_line_adds_18_percent_gst():
    assert alerts.charged_line(500) == "₹500/day + 18% GST = ₹590/day charged by Meta. Pause anytime."
    assert alerts.charged_line(100000) == "₹1,00,000/day + 18% GST = ₹1,18,000/day charged by Meta. Pause anytime."
    assert alerts.charged_line(333) == "₹333/day + 18% GST = ₹393/day charged by Meta. Pause anytime."


def test_launching_a_meta_ad_confirms_the_real_charge(auth_client, db, mock_http, monkeypatch):
    setup_owner(db)
    c = new_campaign(auth_client)
    camp = db.get(Campaign, c["id"])
    camp.external_id, camp.status = "C77", "paused"  # published, waiting for the owner's Launch
    db.commit()
    mock_http.post(f"{GRAPH}/C77").respond(json={"success": True})
    sent = []
    monkeypatch.setattr(alerts, "send_email", lambda to, subject, text, html="": sent.append((to, subject, text)) or True)

    assert auth_client.patch(f"/api/campaigns/{c['id']}", json={"status": "active"}).status_code == 200
    db.expire_all()
    job = db.scalar(select(Job).where(Job.kind == "meta_launched"))
    assert job and job.payload == {"campaign_id": c["id"]}
    alerts.on_launch(c["id"])  # what the job runs
    assert sent and sent[-1][0] == "owner@example.com"
    assert "₹500/day + 18% GST = ₹590/day charged by Meta. Pause anytime." in sent[-1][2]


def test_a_draft_or_budget_edit_sends_no_confirmation(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    auth_client.patch(f"/api/campaigns/{c['id']}", json={"daily_budget": 600})
    assert not db.scalar(select(Job).where(Job.kind == "meta_launched"))


def test_checklist_records_when_each_part_was_first_reached(auth_client, db):
    auth_client.post("/api/onboarding/answers", json={"answers": {"checklist": {"you": "done"}}})
    u = db.scalar(select(User).where(User.email == "owner@example.com"))
    first = dict(u.onboarding_answers["checklist_at"])
    assert set(first) == {"you"}
    auth_client.post("/api/onboarding/answers", json={"answers": {"checklist": {"you": "done", "brand": "skipped"}}})
    db.expire_all()
    u = db.get(User, u.id)
    at = u.onboarding_answers["checklist_at"]
    assert at["you"] == first["you"] and "brand" in at  # the first time stays; a new part is added
    assert u.onboarding_answers["checklist"] == {"you": "done", "brand": "skipped"}


# ---- test leads (design.md 12.1a) ---------------------------------------------------------------------------------
from datetime import datetime, timedelta  # noqa: E402

from app import lead_quality, test_leads  # noqa: E402
from app.models import Lead, Site  # noqa: E402
from app.routers.leads import create_lead  # noqa: E402


def _uid(db):
    return db.scalar(select(User.id).where(User.email == "owner@example.com"))


def test_meta_testing_tool_and_team_numbers_are_test_leads(auth_client, db, monkeypatch):
    monkeypatch.setattr(test_leads.settings, "test_lead_phones", "+91 90000 11111, 9888877777")
    uid = _uid(db)
    meta = create_lead(db, uid, name="<test lead: dummy data for full_name>", phone="<test lead: dummy data for phone_number>", source="meta")
    team = create_lead(db, uid, name="Ops", phone="+919000011111", source="website")
    real = create_lead(db, uid, name="Asha", phone="+919812345678", source="website")
    assert meta.is_test and team.is_test and not real.is_test


def test_owner_test_link_marks_the_page_lead_and_a_forged_token_does_not(auth_client, client, db):
    uid = _uid(db)
    db.add(Site(user_id=uid, name="Sri Dental", slug="sri-dental", brief={"business": "Sri Dental"}, html="<h1>x</h1>", published=True))
    db.commit()
    token = auth_client.get("/api/sites").json()[0]["test_token"]
    client.post("/api/public/sites/sri-dental/lead", data={"name": "Me", "phone": "+919811111111", "aimva_test": token})
    client.post("/api/public/sites/sri-dental/lead", data={"name": "Nope", "phone": "+919822222222", "aimva_test": "0" * 16})
    rows = {l.name: l.is_test for l in db.scalars(select(Lead).where(Lead.user_id == uid))}
    assert rows == {"Me": True, "Nope": False}


def test_test_leads_are_listed_but_never_counted(auth_client, db):
    uid = _uid(db)
    db.add_all([Lead(user_id=uid, name="Asha", phone="+919812345601", source="website"),
                Lead(user_id=uid, name="Probe", phone="+919800000009", source="meta", source_ref="123", is_test=True)])
    db.commit()
    listed = {l["name"]: l["is_test"] for l in auth_client.get("/api/leads").json()}
    assert listed == {"Asha": False, "Probe": True}  # shown, marked
    since = (datetime.utcnow() - timedelta(hours=2)).isoformat() + "Z"
    t = auth_client.get("/api/today", params={"since": since}).json()
    assert t["new"]["count"] == 1 and {l["name"] for l in t["waiting"]["leads"]} == {"Asha"}
    probe = db.scalar(select(Lead).where(Lead.name == "Probe"))
    assert lead_quality.wants_signals(db, probe) is False  # never sent back to Meta


def test_a_test_lead_is_not_the_first_lead_and_the_owner_can_flip_it(auth_client, db):
    uid = _uid(db)
    l = Lead(user_id=uid, name="Probe", phone="+919800000009", source="website", is_test=True)
    db.add(l)
    db.commit()
    step = lambda: {s["key"]: s["done"] for s in auth_client.get("/api/onboarding").json()["steps"]}["lead"]  # noqa: E731
    assert step() is False
    assert auth_client.patch(f"/api/leads/{l.id}", json={"is_test": False}).json()["is_test"] is False
    assert step() is True


# Connect and payment inside Launch (design.md 12.1)

def test_launch_asks_only_for_what_meta_still_needs(auth_client, db, mock_http):
    r = auth_client.get("/api/campaigns/meta/ready").json()
    assert r["connected"] is False and r["payment"] is None  # not connected: only "Connect Meta" shows

    setup_owner(db)
    route = mock_http.get(f"{GRAPH}/act_1").respond(json={"id": "act_1", "account_status": 1})
    mock_http.get(f"{GRAPH}/PG1").respond(json={"access_token": "PT", "leadgen_tos_accepted": True})
    r = auth_client.get("/api/campaigns/meta/ready").json()
    assert r["connected"] and r["ad_account"] == "act_1" and r["page"] == "PG1"
    assert r["lead_terms"] is True and r["setting_up"] is False  # terms accepted: no step shows
    assert r["payment"] is False and r["billing_url"].endswith("asset_id=1")

    route.respond(json={"id": "act_1", "account_status": 1, "funding_source": "123"})
    assert auth_client.get("/api/campaigns/meta/ready").json()["payment"] is True

    route.respond(status_code=500, json={"error": {"message": "down"}})
    assert auth_client.get("/api/campaigns/meta/ready").json()["payment"] is None  # Meta silent: Launch not blocked


def test_connect_meta_from_launch_comes_back_to_the_same_ad(auth_client, mock_http, monkeypatch):
    from urllib.parse import parse_qs, urlparse
    from app import page_setup
    from app.config import settings
    monkeypatch.setattr(settings, "meta_app_id", "mid")
    monkeypatch.setattr(settings, "meta_app_secret", "msecret")
    monkeypatch.setattr(page_setup, "queue", lambda *a, **k: None)
    back = "/app/campaigns/meta?c=4&launch=1"
    url = auth_client.get("/api/integrations/meta/connect", params={"back": back}).json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    g = settings.meta_graph
    mock_http.post(f"{g}/oauth/access_token").respond(json={"access_token": "short"})
    mock_http.get(f"{g}/oauth/access_token").respond(json={"access_token": "long"})
    mock_http.get(f"{g}/me/adaccounts").respond(json={"data": []})
    r = auth_client.get("/api/integrations/meta/callback", params={"code": "x", "state": state}, follow_redirects=False)
    assert r.headers["location"] == f"{settings.frontend_url}{back}&connected=meta"
