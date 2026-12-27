"""The spending guard (app/usage.py): pictures, videos and call minutes are counted, and capped even before billing."""
from sqlalchemy import func, select

from app import usage
from app.models import Call, UsageEvent, User, VoiceAgent

from .test_google_pictures import IMAGEN_URL, imagen_answer


def _count(db, meter):
    return db.scalar(select(func.coalesce(func.sum(UsageEvent.quantity), 0)).where(UsageEvent.meter == meter))


def _google(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g-platform-key")
    monkeypatch.delenv("FAL_KEY", raising=False)
    monkeypatch.setenv("GOOGLE_PICTURE_MODEL", "imagen-4.0-fast-generate-001")


def test_pictures_are_counted_and_the_daily_cap_stops_more(auth_client, mock_http, db, monkeypatch):
    _google(monkeypatch)
    monkeypatch.setenv("USAGE_CAP_IMAGES_DAY", "2")
    mock_http.post(IMAGEN_URL).respond(json=imagen_answer())
    for _ in range(2):
        r = auth_client.post("/api/content/image", json={"prompt": "a cup of chai", "smart_prompt": False})
        assert r.status_code == 200, r.text
    assert _count(db, "images") == 2
    r = auth_client.post("/api/content/image", json={"prompt": "a cup of chai", "smart_prompt": False})
    assert r.status_code == 429 and "tomorrow" in r.json()["detail"]
    assert "gemini" not in r.text.lower() and "google" not in r.text.lower()  # suppliers stay invisible


def test_a_failed_picture_is_not_counted(auth_client, mock_http, db, monkeypatch):
    _google(monkeypatch)
    mock_http.post(IMAGEN_URL).respond(500)
    mock_http.get(url__startswith="https://image.pollinations.ai/").respond(500)
    auth_client.post("/api/content/image", json={"prompt": "a cup of chai", "smart_prompt": False})
    assert _count(db, "images") == 0


def test_plan_limit_applies_only_when_billing_is_enforced(auth_client, mock_http, db, monkeypatch):
    _google(monkeypatch)
    mock_http.post(IMAGEN_URL).respond(json=imagen_answer())
    from app import billing
    monkeypatch.setitem(billing.PLANS["trial"]["limits"], "images", 1)
    assert auth_client.post("/api/content/image", json={"prompt": "chai", "smart_prompt": False}).status_code == 200
    assert auth_client.post("/api/content/image", json={"prompt": "chai", "smart_prompt": False}).status_code == 200
    monkeypatch.setenv("BILLING_ENFORCE", "true")
    r = auth_client.post("/api/content/image", json={"prompt": "chai", "smart_prompt": False})
    assert r.status_code == 402


def test_call_minutes_are_counted_once_and_capped(auth_client, db, monkeypatch):
    agent = auth_client.post("/api/voice/agents", json={"name": "Asha", "questions": ["Your name?"]}).json()
    c = auth_client.post(f"/api/voice/agents/{agent['id']}/calls", json={}).json()["call"]
    call = db.get(Call, c["id"])
    from datetime import timedelta
    call.created_at -= timedelta(minutes=3, seconds=10)
    call.transcript = [*call.transcript, {"role": "user", "text": "hello"}]
    db.commit()
    auth_client.post(f"/api/voice/calls/{c['id']}/end")
    auth_client.post(f"/api/voice/calls/{c['id']}/end")  # ending twice counts once
    db.expire_all()
    assert _count(db, "voice_minutes") == 4
    monkeypatch.setenv("USAGE_CAP_VOICE_MINUTES_DAY", "4")
    r = auth_client.post(f"/api/voice/agents/{agent['id']}/calls", json={})
    assert r.status_code == 429 and "call minutes" in r.json()["detail"]


def test_a_call_that_never_connected_costs_nothing(db, auth_client):
    agent = auth_client.post("/api/voice/agents", json={"name": "Asha"}).json()
    user = db.scalar(select(User))
    call = Call(user_id=user.id, agent_id=agent["id"], channel="phone", to_number="+919812345678",
                transcript=[{"role": "agent", "text": "hi"}])
    db.add(call)
    db.commit()
    assert usage.record_call(db, call, 0) == 0 and usage.record_call(db, call, 300) == 0  # first answer wins
    assert _count(db, "voice_minutes") == 0


def test_projects_share_one_cap(auth_client, mock_http, db, monkeypatch):
    """Usage from every project an owner has counts together (one plan per owner)."""
    _google(monkeypatch)
    monkeypatch.setenv("USAGE_CAP_IMAGES_DAY", "1")
    mock_http.post(IMAGEN_URL).respond(json=imagen_answer())
    assert auth_client.post("/api/content/image", json={"prompt": "chai", "smart_prompt": False}).status_code == 200
    ws = auth_client.post("/api/workspaces", json={"name": "Second shop"})
    assert ws.status_code == 200, ws.text
    assert auth_client.post(f"/api/workspaces/{ws.json()['id']}/switch").status_code == 200
    assert auth_client.post("/api/content/image", json={"prompt": "chai", "smart_prompt": False}).status_code == 429


def test_usage_shows_each_meter_and_warns_before_the_cap(auth_client, mock_http, db, monkeypatch):
    _google(monkeypatch)
    monkeypatch.setenv("USAGE_CAP_IMAGES_DAY", "5")
    mock_http.post(IMAGEN_URL).respond(json=imagen_answer())
    r = auth_client.get("/api/usage")
    assert r.status_code == 200, r.text
    pics = {m["meter"]: m for m in r.json()["meters"]}["images"]
    assert pics["used"] == 0 and pics["limit"] == 5 and pics["level"] == "ok" and pics["window"] == "day"
    assert {m["meter"] for m in r.json()["meters"]} == {"images", "videos", "voice_minutes"}
    for _ in range(4):
        assert auth_client.post("/api/content/image", json={"prompt": "chai", "smart_prompt": False}).status_code == 200
    pics = {m["meter"]: m for m in auth_client.get("/api/usage").json()["meters"]}["images"]
    assert pics["left"] == 1 and pics["pct"] == 80 and pics["level"] == "low" and pics["resets_at"].endswith("Z")
    assert auth_client.post("/api/content/image", json={"prompt": "chai", "smart_prompt": False}).status_code == 200
    pics = {m["meter"]: m for m in auth_client.get("/api/usage").json()["meters"]}["images"]
    assert pics["level"] == "out" and pics["resets_at"]
    assert {o["window"] for o in pics["others"]} == {"month"}


def test_a_stopped_request_says_when_more_opens_up(auth_client, mock_http, db, monkeypatch):
    _google(monkeypatch)
    monkeypatch.setenv("USAGE_CAP_IMAGES_DAY", "1")
    mock_http.post(IMAGEN_URL).respond(json=imagen_answer())
    assert auth_client.post("/api/content/image", json={"prompt": "chai", "smart_prompt": False}).status_code == 200
    r = auth_client.post("/api/content/image", json={"prompt": "chai", "smart_prompt": False})
    assert r.status_code == 429
    limit = r.json()["limit"]
    assert limit["meter"] == "images" and limit["window"] == "day" and limit["level"] == "out" and limit["resets_at"]
    assert 0 < int(r.headers["Retry-After"]) <= 24 * 3600


def test_the_plan_limit_is_shown_once_enforced(auth_client, db, monkeypatch):
    from app import billing
    monkeypatch.setenv("BILLING_ENFORCE", "true")
    monkeypatch.setitem(billing.PLANS["trial"]["limits"], "videos", 2)
    vids = {m["meter"]: m for m in auth_client.get("/api/usage").json()["meters"]}["videos"]
    assert vids["window"] == "trial" and vids["limit"] == 2 and vids["resets_at"] is None
    assert auth_client.get("/api/usage").json()["trial_days_left"] is not None


def test_fair_use_never_stops_a_paid_plan_early(auth_client, db):
    from app import billing
    user = db.scalar(select(User))
    s = billing.subscription(db, user.id)
    assert usage.paid_caps(s, "images") == usage.caps("images")  # a trial keeps the normal caps
    s.status = "active"
    for name, plan in billing.PLANS.items():
        s.plan = name
        for meter in usage.DEFAULT_CAPS:
            day, month = usage.paid_caps(s, meter)
            assert month >= plan["limits"][meter] and day * 30 >= plan["limits"][meter], (name, meter)
    db.rollback()
