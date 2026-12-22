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
