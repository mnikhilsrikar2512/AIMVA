"""Plans, trial, usage limits (off by default), admin plans and credits, Razorpay checkout and webhooks."""
import hashlib
import hmac
import json
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app import billing
from app.models import Subscription, User, utcnow


def me(db, email="owner@example.com"):
    return db.scalar(select(User).where(User.email == email))


@pytest.fixture
def admin(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "admin_emails", {"owner@example.com"})


@pytest.fixture
def razorpay(monkeypatch):
    for k, v in {"RAZORPAY_KEY_ID": "rzp_test_1", "RAZORPAY_KEY_SECRET": "sec", "RAZORPAY_WEBHOOK_SECRET": "whsec",
                 "RAZORPAY_PLAN_GROWTH": "plan_G"}.items():
        monkeypatch.setenv(k, v)


def signed(client, event: dict, secret="whsec"):
    raw = json.dumps(event).encode()
    sig = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    return client.post("/api/public/billing/razorpay/webhook", content=raw, headers={"X-Razorpay-Signature": sig})


def test_new_users_start_a_14_day_trial(auth_client):
    b = auth_client.get("/api/billing").json()
    assert b["plan"] == "trial" and b["status"] == "trialing" and b["trial_days_left"] in (13, 14)
    assert not b["enforced"] and not b["payments_enabled"]
    images = next(u for u in b["usage"] if u["meter"] == "images")
    assert images == {"meter": "images", "label": "AI images and image edits", "limit": 30, "used": 0, "remaining": 30}
    assert [p["id"] for p in auth_client.get("/api/billing/plans").json()] == ["starter", "growth", "agency", "payg", "enterprise"]


def test_usage_is_counted_but_not_blocked_by_default(auth_client, db):
    u = me(db)
    for _ in range(31):
        billing.charge(db, u, "images")
    images = billing.allowance(db, u.id, "images")
    assert images["used"] == 31 and images["remaining"] == 0


def test_limits_block_when_enforced(auth_client, db, monkeypatch):
    monkeypatch.setenv("BILLING_ENFORCE", "true")
    u = me(db)
    billing.charge(db, u, "videos", 2)
    with pytest.raises(Exception) as e:
        billing.charge(db, u, "videos")
    assert e.value.status_code == 402 and "bigger plan" in e.value.detail


def test_trial_ends_into_the_free_allowance(auth_client, db):
    u = me(db)
    billing.subscription(db, u.id)
    later = utcnow() + timedelta(days=15)
    s = billing.subscription(db, u.id, later)
    assert s.status == "expired" and billing.allowance(db, u.id, "images", later)["limit"] == 0


def test_admin_plans_and_credits(auth_client, other_client, db, admin):
    other = me(db, "intruder@example.com")
    assert other_client.post(f"/api/admin/billing/{other.id}/plan", json={"plan": "agency"}).status_code == 403
    b = auth_client.post(f"/api/admin/billing/{other.id}/plan", json={"plan": "growth", "note": "Invoice #12"}).json()
    assert b["plan"] == "growth" and b["status"] == "active" and b["processor"] == "manual"
    b = auth_client.post(f"/api/admin/billing/{other.id}/credits", json={"meter": "videos", "quantity": 25}).json()
    assert next(u for u in b["usage"] if u["meter"] == "videos")["limit"] == billing.PLANS["growth"]["limits"]["videos"] + 25
    agency = auth_client.post(f"/api/admin/billing/{other.id}/plan", json={"plan": "agency"}).json()
    assert next(u for u in agency["usage"] if u["meter"] == "projects")["limit"] == 10
    s = billing.subscription(db, other.id, utcnow() + timedelta(days=65))  # invoiced plans roll on
    assert s.status == "active" and s.period_end > utcnow() + timedelta(days=65)


def test_checkout_is_off_until_razorpay_is_set_up(auth_client):
    r = auth_client.post("/api/billing/checkout", json={"plan": "growth"})
    assert r.status_code == 503 and "aren't switched on" in r.json()["detail"]
    assert auth_client.post("/api/billing/checkout", json={"plan": "trial"}).status_code == 400


def test_razorpay_checkout_and_webhooks(auth_client, client, db, razorpay, mock_http):
    route = mock_http.post("https://api.razorpay.com/v1/subscriptions").respond(
        json={"id": "sub_1", "short_url": "https://rzp.io/i/abc"})
    r = auth_client.post("/api/billing/checkout", json={"plan": "growth"}).json()
    assert r == {"subscription_id": "sub_1", "short_url": "https://rzp.io/i/abc", "key_id": "rzp_test_1"}
    sent = json.loads(route.calls[0].request.content)
    assert sent["plan_id"] == "plan_G" and sent["notes"]["aimva_plan"] == "growth"

    assert signed(client, {"event": "subscription.activated"}, secret="wrong").status_code == 403
    now = int(utcnow().timestamp())
    ev = {"event": "subscription.activated", "payload": {"subscription": {"entity": {
        "id": "sub_1", "status": "active", "current_start": now, "current_end": now + 30 * 86400,
        "notes": {"aimva_plan": "growth"}}}}}
    assert signed(client, ev).status_code == 200
    b = auth_client.get("/api/billing").json()
    assert b["plan"] == "growth" and b["status"] == "active" and b["processor"] == "razorpay"
    assert next(u for u in b["usage"] if u["meter"] == "images")["limit"] == billing.PLANS["growth"]["limits"]["images"]

    signed(client, {"event": "subscription.halted", "payload": {"subscription": {"entity": {"id": "sub_1"}}}})
    b = auth_client.get("/api/billing").json()
    assert b["status"] == "past_due" and b["effective_plan"] == "expired"


def test_missed_renewal_falls_back_after_grace(auth_client, db):
    u = me(db)
    s = billing.subscription(db, u.id)
    s.plan, s.status, s.processor, s.period_end = "starter", "active", "razorpay", utcnow()
    db.commit()
    assert billing.subscription(db, u.id, utcnow() + timedelta(days=1)).status == "active"
    assert billing.subscription(db, u.id, utcnow() + timedelta(days=4)).status == "past_due"


def test_public_plans_have_every_meter_and_rise_with_price(client):
    plans = [p for p in client.get("/api/billing/plans").json() if p["price_inr"]]  # monthly plans
    assert [p["id"] for p in plans] == ["starter", "growth", "agency"]
    assert [p["name"] for p in plans] == ["Starter", "Growth", "Pro"]
    for lo, hi in zip(plans, plans[1:]):
        assert lo["price_inr"] < hi["price_inr"]
        for m in billing.METERS:
            assert m in lo["limits"] and m in hi["limits"]
            if m == "seats":  # every monthly plan is owner only (teams are Enterprise)
                continue
            assert hi["limits"][m] is None or (lo["limits"][m] is not None and lo["limits"][m] < hi["limits"][m]), m


def test_projects_and_seats_are_counted_not_recorded(auth_client, db):
    u = me(db)
    b = auth_client.get("/api/billing").json()
    usage = {x["meter"]: x for x in b["usage"]}
    assert usage["projects"]["used"] == 1 and usage["seats"]["used"] == 1
    billing.charge(db, u, "seats")
    assert db.query(billing.UsageEvent).filter_by(meter="seats").count() == 0


def test_addons_are_public_and_well_formed(client):
    addons = {a["id"]: a for a in client.get("/api/billing/addons").json()}
    assert set(addons) == set(billing.ADDONS)
    for a in addons.values():
        assert a["meter"] in billing.METERS and a["price_inr"] > 0 and a["quantity"] > 0
        assert (a["kind"], a["days"]) in (("pack", 60), ("monthly", 30))


def test_admin_addon_needs_a_paid_plan_and_adds_to_the_limit(auth_client, other_client, db, admin):
    other = me(db, "intruder@example.com")
    assert other_client.post(f"/api/admin/billing/{other.id}/addon", json={"addon": "videos_10"}).status_code == 403
    r = auth_client.post(f"/api/admin/billing/{other.id}/addon", json={"addon": "videos_10"})
    assert r.status_code == 400 and "paid plan" in r.json()["detail"]
    auth_client.post(f"/api/admin/billing/{other.id}/plan", json={"plan": "starter"})
    assert auth_client.post(f"/api/admin/billing/{other.id}/addon", json={"addon": "nope"}).status_code == 400
    b = auth_client.post(f"/api/admin/billing/{other.id}/addon", json={"addon": "business_1"}).json()
    usage = {u["meter"]: u for u in b["usage"]}
    assert usage["projects"]["limit"] == billing.PLANS["starter"]["limits"]["projects"] + 1


def test_solo_plans_get_one_helper_enterprise_gets_a_team(auth_client, other_client, db, monkeypatch):
    monkeypatch.setenv("BILLING_ENFORCE", "true")
    u = me(db)
    s = billing.subscription(db, u.id)
    s.plan, s.status, s.processor = "growth", "active", "manual"
    db.commit()
    p = auth_client.post("/api/projects", json={"name": "Clinic"}).json()
    invite = lambda email, role: auth_client.post(f"/api/workspaces/{p['id']}/invites", json={"email": email, "role": role})
    assert invite("intruder@example.com", "admin").status_code == 402  # admins are Enterprise only
    assert invite("intruder@example.com", "editor").status_code == 402  # owner only until a helper seat is added
    db.add(billing.CreditGrant(user_id=u.id, meter="seats", quantity=5, expires_at=utcnow() + timedelta(days=30)))
    db.commit()
    assert billing.allowance(db, u.id, "seats")["limit"] == 2  # one helper at most, however many seats are bought
    assert invite("intruder@example.com", "editor").status_code == 200
    helper = me(db, "intruder@example.com")
    assert billing.member_role(db, p["id"], helper.id, "editor") == "editor"
    s.plan = "payg"  # downgrade: owner only, the helper keeps the membership but loses access
    db.commit()
    assert billing.member_role(db, p["id"], helper.id, "editor") is None
    assert other_client.get("/api/workspaces").status_code == 200
    s.plan = "enterprise"
    db.commit()
    assert billing.member_role(db, p["id"], helper.id, "editor") == "editor"
    assert invite("doc@example.com", "admin").status_code == 200
    assert invite("client@example.com", "client").status_code == 200


def test_pay_as_you_go_switches_without_payment(auth_client, db):
    assert auth_client.post("/api/billing/checkout", json={"plan": "payg"}).json() == {"plan": "payg", "status": "active"}
    assert billing.subscription(db, me(db).id).plan == "payg"
    assert auth_client.post("/api/billing/checkout", json={"plan": "enterprise"}).status_code == 409


def test_yearly_costs_ten_months_and_limits_still_reset_monthly(client, auth_client, db):
    starter = next(p for p in client.get("/api/billing/plans").json() if p["id"] == "starter")
    assert starter["price_yearly_inr"] == starter["price_inr"] * 10
    u = me(db)
    s = billing.subscription(db, u.id)
    s.plan, s.status, s.processor = "starter", "active", "razorpay"
    s.period_start, s.period_end = utcnow() - timedelta(days=45), utcnow() + timedelta(days=320)
    db.commit()
    db.add(billing.UsageEvent(user_id=u.id, meter="images", quantity=40, created_at=utcnow() - timedelta(days=40)))
    db.commit()
    assert billing.allowance(db, u.id, "images")["used"] == 0  # last month's pictures don't count this month


def test_writing_is_unlimited_on_every_plan(client):
    assert all(p["limits"]["ai_actions"] is None for p in client.get("/api/billing/plans").json())
    assert "ai_actions" not in billing.METERS and all(a["meter"] != "ai_actions" for a in billing.ADDONS.values())


@pytest.mark.parametrize("path", ["/api/projects", "/api/workspaces"])
def test_a_new_business_needs_room_on_the_plan(auth_client, db, monkeypatch, path):
    new = lambda name: auth_client.post(path, json={"name": name})
    assert new("Before limits").status_code == 200  # not enforced: free to add
    monkeypatch.setenv("BILLING_ENFORCE", "true")
    s = billing.subscription(db, me(db).id)
    s.plan, s.status, s.processor = "growth", "active", "manual"  # three businesses, the owner's own one included
    db.commit()
    assert new("Third").status_code == 200
    r = new("Fourth")
    assert r.status_code == 402 and "covers 3 businesses" in r.json()["detail"]
    db.add(billing.CreditGrant(user_id=me(db).id, meter="projects", quantity=1, expires_at=utcnow() + timedelta(days=30)))
    db.commit()
    assert new("Fourth").status_code == 200
    s.plan = "starter"  # a smaller plan keeps what exists and only stops new ones
    db.commit()
    assert len(auth_client.get("/api/projects").json()) == 4 and new("Fifth").status_code == 402
