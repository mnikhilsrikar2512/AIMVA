"""Real, cold and fake leads, and the colour the owner sees, from what WhatsApp, calls and bookings say;  Meta told which leads were real,
and the owner's nightly summary."""
import json
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from app import lead_quality
from app.agents import nightly
from app.models import AgentSetting, Booking, Call, Campaign, CampaignStat, FollowUp, Lead, User, VoiceAgent, WaMessage, utcnow

from .helpers import connect
from .test_engage import wa_post

GRAPH = "https://graph.facebook.com/v21.0"


@pytest.mark.parametrize("phone", ["9999999999", "+91 99999 99999", "1234567890", "9876543210", "0000000000",
                                   "12345", "5123456789", "9999900000", "98111111111"])
def test_made_up_numbers_are_junk(phone):
    assert lead_quality.fake_number(phone), phone


@pytest.mark.parametrize("phone", ["9876501234", "+91 98450 12345", "919845012345", "07012345678", "", "+14155550123",
                                   "+44 20 7946 0958", "8008008001"])
def test_real_looking_numbers_are_not_junk(phone):
    assert not lead_quality.fake_number(phone), phone


def _owner(db):
    return db.scalar(select(User).where(User.email == "owner@example.com"))


def _lead(db, user, phone, **kw):
    l = Lead(user_id=user.id, name=kw.pop("name", "Ravi"), phone=phone, source=kw.pop("source", "meta"), **kw)
    db.add(l)
    db.commit()
    return l


def _msg(db, user, contact, direction, status, at=None):
    db.add(WaMessage(user_id=user.id, contact=contact, direction=direction, body="hi", status=status,
                     created_at=at or utcnow()))
    db.commit()


def test_grades_follow_what_whatsapp_did(auth_client, db):
    u = _owner(db)
    old = utcnow() - timedelta(hours=30)
    replied = _lead(db, u, "+919845011111")
    _msg(db, u, "919845011111", "out", "read", old)
    _msg(db, u, "919845011111", "in", "received")
    cold = _lead(db, u, "9845022222")
    _msg(db, u, "919845022222", "out", "delivered", old)
    fresh = _lead(db, u, "9845033333")
    _msg(db, u, "919845033333", "out", "delivered")
    gone = _lead(db, u, "9845044444")
    _msg(db, u, "919845044444", "out", "undeliverable")
    fake = _lead(db, u, "9999999999")
    broken_token = _lead(db, u, "9845055555")  # our send failed: says nothing about the lead
    _msg(db, u, "919845055555", "out", "failed")
    walked = _lead(db, u, "9845066666", stage="won")
    g = lead_quality.grades(db, u.id, [replied, cold, fresh, gone, fake, broken_token, walked])
    assert {k: v["grade"] for k, v in g.items()} == {
        replied.id: "real", cold.id: "cold", fresh.id: None, gone.id: "cold", fake.id: "junk",
        broken_token.id: None, walked.id: "real"}
    assert {k: v["colour"] for k, v in g.items()} == {
        replied.id: "yellow", cold.id: "orange", fresh.id: "orange", gone.id: "orange", fake.id: "red",
        broken_token.id: "orange", walked.id: "green"}
    assert g[gone.id]["why"] == "Not on WhatsApp. Call them"  # a real person without WhatsApp is not a fake lead
    assert g[replied.id]["why"] == "They replied on WhatsApp"


def test_colour_follows_calls_bookings_and_their_own_words(auth_client, db):
    u = _owner(db)
    agent = VoiceAgent(user_id=u.id, name="A")
    db.add(agent)
    db.commit()
    visit, person, talked = (_lead(db, u, f"984501111{i}") for i in range(3))
    asked = _lead(db, u, "9845011114", source="website", message="What is the price of a 2BHK?")
    ad_utm = _lead(db, u, "9845011115", source="website", message="Hello\nCame from: utm_campaign=price-drop")
    quiet = _lead(db, u, "9845011116", created_at=utcnow() - timedelta(days=3))
    lost = _lead(db, u, "9845011117", stage="lost")
    db.add_all([Booking(user_id=u.id, lead_id=visit.id, starts_at=utcnow(), ends_at=utcnow(), seat=0),
                Call(user_id=u.id, agent_id=agent.id, lead_id=person.id, status="handoff"),
                Call(user_id=u.id, agent_id=agent.id, lead_id=talked.id, status="completed")])
    db.commit()
    g = lead_quality.grades(db, u.id, [visit, person, talked, asked, ad_utm, quiet, lost])
    assert {k: (v["colour"], v["why"]) for k, v in g.items()} == {
        visit.id: ("green", "Booked a visit"), person.id: ("green", "Asked to speak to a person"),
        talked.id: ("yellow", "They talked to your assistant"), asked.id: ("yellow", "Asked about price or a visit"),
        ad_utm.id: ("orange", "Just arrived"), quiet.id: ("orange", "No answer from them yet"),
        lost.id: (None, "Just arrived")}
    assert g[asked.id]["grade"] is None  # words on a form don't prove a real person to Meta


def test_the_owner_can_mark_a_lead_fake_and_undo_it(auth_client, db):
    u = _owner(db)
    l = _lead(db, u, "9845012345", source="website")
    later, past = utcnow() + timedelta(days=2), utcnow() - timedelta(hours=1)
    db.add_all([FollowUp(user_id=u.id, lead_id=l.id, step="day2", due_at=past), FollowUp(user_id=u.id, lead_id=l.id, step="day7", due_at=later)])
    db.commit()
    steps = lambda: {f.step: f.status for f in db.scalars(select(FollowUp).where(FollowUp.lead_id == l.id))}  # noqa: E731
    assert auth_client.get("/api/today").json()["waiting"]["count"] == 1

    r = auth_client.patch(f"/api/leads/{l.id}", json={"fake": True}).json()
    assert r["quality"] == {"grade": "junk", "colour": "red", "why": "You marked them as fake"} and not r["needs_reply"]
    assert auth_client.get("/api/today").json()["waiting"]["count"] == 0
    db.expire_all()
    assert steps() == {"day2": "skipped", "day7": "skipped"}

    r = auth_client.patch(f"/api/leads/{l.id}", json={"fake": False}).json()
    assert r["quality"]["colour"] == "orange" and r["needs_reply"]
    db.expire_all()
    assert steps() == {"day2": "skipped", "day7": "pending"}  # nothing overdue goes out in a burst


def test_not_fake_wins_over_the_number_check(auth_client, db):
    l = _lead(db, _owner(db), "9999999999")
    assert auth_client.get("/api/story").json()["leads"]["leads"] == 0
    assert not auth_client.get("/api/leads").json()[0]["needs_reply"]  # nobody waits behind a made-up number
    r = auth_client.patch(f"/api/leads/{l.id}", json={"fake": False}).json()
    assert r["quality"]["colour"] == "orange" and r["quality"]["grade"] is None and r["needs_reply"]


def test_another_account_cannot_mark_my_lead(auth_client, db):
    other = User(email="x@example.com", password_hash="x", name="X")
    db.add(other)
    db.commit()
    l = _lead(db, other, "9845012345")
    assert auth_client.patch(f"/api/leads/{l.id}", json={"fake": True}).status_code == 404


def test_leads_list_carries_the_grade(auth_client, db):
    r = auth_client.post("/api/leads", json={"name": "Fake", "phone": "9999999999"})
    assert r.status_code == 200, r.text
    rows = auth_client.get("/api/leads").json()
    assert rows[0]["quality"] == {"grade": "junk", "colour": "red", "why": "This number can't be real"}


def _status_payload(wa_id, status, errors=None):
    st = {"id": wa_id, "status": status, **({"errors": errors} if errors else {})}
    return {"entry": [{"changes": [{"value": {"metadata": {"phone_number_id": "PN1"}, "statuses": [st]}}]}]}


def test_not_on_whatsapp_is_kept_apart_from_other_failures(auth_client, client, db):
    connect(db, "owner@example.com", "whatsapp", {"access_token": "t"}, meta={"phone_number_id": "PN1"})
    u = _owner(db)
    for wid in ("w1", "w2"):
        db.add(WaMessage(user_id=u.id, contact="919845077777", direction="out", body="hi", status="sent", wa_id=wid))
    db.commit()
    assert wa_post(client, _status_payload("w1", "failed", [{"code": 131026, "title": "Message undeliverable"}])).status_code == 200
    assert wa_post(client, _status_payload("w2", "failed", [{"code": 131047, "title": "Re-engagement message"}])).status_code == 200
    db.expire_all()
    by_id = {m.wa_id: m.status for m in db.scalars(select(WaMessage))}
    assert by_id == {"w1": "undeliverable", "w2": "failed"}


def test_real_meta_leads_are_sent_to_meta_once(auth_client, db, mock_http):
    connect(db, "owner@example.com", "meta", {"access_token": "meta-tok"}, meta={"dataset_id": "555000111"})
    u = _owner(db)
    real = _lead(db, u, "+919845011111", source_ref="7001")
    _msg(db, u, "919845011111", "in", "received")
    _lead(db, u, "9999999999", source_ref="7002")  # junk: not sent
    route = mock_http.post(f"{GRAPH}/555000111/events").mock(return_value=httpx.Response(200, json={"events_received": 1}))
    assert lead_quality.send_quality(db, u) == 1
    body = json.loads(route.calls[0].request.content)
    assert body["access_token"] == "meta-tok"
    assert body["data"] == [{"event_name": "QualifiedLead", "event_time": body["data"][0]["event_time"],
                             "action_source": "system_generated", "user_data": {"lead_id": 7001},
                             "custom_data": {"event_source": "crm", "lead_event_source": "AIMVA"}}]
    db.refresh(real)
    assert real.synced["meta_quality"] == "QualifiedLead"
    assert lead_quality.send_quality(db, u) == 0  # already told
    assert route.call_count == 1


def test_no_dataset_means_nothing_is_sent(auth_client, db, mock_http):
    connect(db, "owner@example.com", "meta", {"access_token": "meta-tok"})
    u = _owner(db)
    _lead(db, u, "+919845011111", source="whatsapp", source_ref="7001")
    _lead(db, u, "+919845022222", source_ref="7003", stage="qualified")
    route = mock_http.post(url__regex=r".*/events").mock(return_value=httpx.Response(200, json={}))
    assert lead_quality.send_quality(db, u) == 0
    assert not route.called


@pytest.mark.parametrize("bad", ["act_1/ads?", "../../me", "555000111?x=1", "555000111#", "12 34", "abc"])
def test_only_a_digits_dataset_id_reaches_meta(auth_client, db, mock_http, bad):
    connect(db, "owner@example.com", "meta", {"access_token": "meta-tok"}, meta={"dataset_id": bad})
    u = _owner(db)
    _lead(db, u, "+919845022222", source_ref="7003", stage="qualified")
    route = mock_http.post(url__regex=r".*").mock(return_value=httpx.Response(200, json={}))
    assert lead_quality.dataset_id(db, u.id) == ""
    assert lead_quality.send_quality(db, u) == 0
    assert not route.called


@pytest.fixture
def no_trend(monkeypatch):
    """The festival tip depends on today's real date; keep it out of the exact-text checks."""
    monkeypatch.setattr("app.ad_insights.trend_line", lambda *a, **k: "")


def test_nightly_summary_runs_after_nine_pm_and_reads_back(auth_client, db, no_trend):
    u = _owner(db)
    now = utcnow().replace(hour=16, minute=0, second=0, microsecond=0)  # 21:30 IST
    c = Campaign(user_id=u.id, platform="meta", name="Diwali")
    db.add(c)
    db.commit()
    today = (now + timedelta(minutes=330)).date()
    db.add_all([CampaignStat(campaign_id=c.id, day=(today - timedelta(days=1)).isoformat(), spend=1000),
                CampaignStat(campaign_id=c.id, day=today.isoformat(), spend=1400)])
    db.commit()
    start = lead_quality.local_day_start(now)
    _lead(db, u, "+919845011111", source="whatsapp", created_at=start + timedelta(hours=10))
    _lead(db, u, "9999999999", created_at=start + timedelta(hours=11))
    _lead(db, u, "9845012345", created_at=start + timedelta(hours=12))
    _lead(db, u, "9845099999", created_at=start - timedelta(hours=2))  # yesterday: not today's count

    s = db.scalar(select(AgentSetting).where(AgentSetting.user_id == u.id, AgentSetting.kind == "nightly_summary"))
    from app.agents import setting
    s = s or setting(db, u.id, "nightly_summary")
    assert not nightly.due(s, now.replace(hour=14))  # 19:30 IST: too early
    assert nightly.due(s, now)
    r = nightly.run(db, u, now)
    assert r["english"] == "Today ₹400 spent, 3 new leads: 2 real, 1 fake."
    assert (r["leads"], r["real"], r["junk"], r["spend"]) == (3, 2, 1, 400)
    assert not nightly.due(s, now + timedelta(hours=1))  # once a day

    got = auth_client.get("/api/leads/summary").json()["summary"]
    assert got["text"] == r["text"] and got["audio_url"] is None


def test_summary_is_empty_before_the_first_night(auth_client):
    assert auth_client.get("/api/leads/summary").json() == {"summary": None}


def test_run_now_and_switch_off(auth_client, db, no_trend):
    r = auth_client.post("/api/agents/nightly_summary/run")
    assert r.status_code == 200, r.text
    assert r.json()["result"]["english"] == "No new leads today."
    kinds = {a["kind"]: a for a in auth_client.get("/api/agents").json()}
    assert kinds["nightly_summary"]["enabled"] is True
    assert auth_client.put("/api/agents/nightly_summary", json={"enabled": False}).status_code == 200
    assert nightly.run(db, _owner(db)) == {"skipped": "The nightly summary is off."}


def test_summary_is_spoken_in_the_customers_language(auth_client, db, monkeypatch):
    u = _owner(db)
    u.onboarding_answers = {"customer_languages": ["te-IN", "en"]}
    db.commit()
    monkeypatch.setattr("app.lead_reply.translate", lambda db, user, text, lang: "ఈరోజు కొత్త లీడ్స్ లేవు." if lang == "te-IN" else None)
    r = nightly.build(db, u)
    assert (r["language"], r["text"]) == ("te-IN", "ఈరోజు కొత్త లీడ్స్ లేవు.")
    monkeypatch.setattr("app.lead_reply.translate", lambda *a: None)  # no AI: English rather than nothing
    assert nightly.build(db, u)["language"] == "en"


# ---- leads from AIMVA pages (website events) -------------------------------------------------------------------
def test_page_lead_and_its_win_go_to_meta_as_website_events(auth_client, db, mock_http):
    import hashlib
    connect(db, "owner@example.com", "meta", {"access_token": "meta-tok"}, meta={"dataset_id": "555000111"})
    u = _owner(db)
    l = _lead(db, u, "+91 98450 11111", source="website", source_ref="smile", email="Ravi@Example.com")
    lead_quality.remember_web(l, "lab12", "fb.1.1.abc", "fb.1.2.click", "1.2.3.4", "Mozilla", "https://x.in/s/smile")
    db.commit()
    assert lead_quality.wants_signals(db, l)
    route = mock_http.post(f"{GRAPH}/555000111/events").mock(return_value=httpx.Response(200, json={"events_received": 1}))
    lead_quality.send_web_lead(u.id, l.id)
    ev = json.loads(route.calls[0].request.content)["data"][0]
    assert ev["event_name"] == "Lead" and ev["action_source"] == "website" and ev["event_id"] == "lab12"
    assert ev["user_data"]["em"] == [hashlib.sha256(b"ravi@example.com").hexdigest()]
    assert ev["user_data"]["ph"] == [hashlib.sha256(b"919845011111").hexdigest()]
    assert ev["user_data"]["fbc"] == "fb.1.2.click" and ev["user_data"]["client_ip_address"] == "1.2.3.4"
    lead_quality.send_web_lead(u.id, l.id)
    assert route.call_count == 1  # once per form fill
    db.refresh(l)
    l.stage, l.value = "won", 4500
    db.commit()
    lead_quality.send_won(u.id, l.id)
    won = json.loads(route.calls[1].request.content)["data"][0]
    assert won["event_name"] == "Purchase" and won["custom_data"] == {"value": 4500.0, "currency": "INR"}


def test_page_lead_without_a_dataset_stays_quiet(auth_client, db, mock_http):
    connect(db, "owner@example.com", "meta", {"access_token": "meta-tok"})
    u = _owner(db)
    l = _lead(db, u, "+919845011111", source="website", source_ref="smile")
    lead_quality.remember_web(l, "lab12")
    db.commit()
    route = mock_http.post(url__regex=r".*/events").mock(return_value=httpx.Response(200, json={}))
    assert not lead_quality.wants_signals(db, l)
    lead_quality.send_web_lead(u.id, l.id)
    assert not route.called


def test_page_form_sends_the_pixel_event_id(auth_client):
    from .test_sites_leads import make_site
    s = make_site(auth_client, meta_pixel_id="1234567890")
    assert "fbq('track','Lead'" in s["html"] and "aimva_eid" in s["html"]


def test_how_a_call_went_sets_the_colour(auth_client, db):
    """Every way a call can end, what the AI read from it, and messages after it (owner's step 5, 2026-12-27)."""
    from datetime import timedelta
    from app.models import Call, Lead, VoiceAgent, WaMessage, utcnow
    uid = db.get(Lead, auth_client.post("/api/leads", json={"phone": "+919812345699", "name": "First"}).json()["id"]).user_id
    agent = VoiceAgent(user_id=uid, name="Asha", greeting="Hi", questions=[])
    db.add(agent); db.flush()
    want = {}

    def lead(i, colour, why, status, says=None, kind="new_lead", **kw):
        l = Lead(user_id=uid, name=f"L{i}", phone=f"+9198123456{i:02d}", source="meta", **kw)
        db.add(l); db.flush()
        notes = {"notes": {"wanted": "x", "details": [], "next": "", **({"lead": says} if says else {})}}
        db.add(Call(user_id=uid, agent_id=agent.id, lead_id=l.id, channel="phone", to_number=l.phone, status=status, kind=kind,
                    transcript=[{"role": "agent", "text": "Hi", **notes}, {"role": "user", "text": "Hello"}]))
        want[l.id] = (colour, why)
        return l
    lead(1, "green", "Asked to go ahead on the call", "completed", "ready")
    lead(2, "yellow", "They talked to your assistant", "completed", "interested")
    lead(3, "orange", "Talked on the call, hasn't decided", "completed", "unsure")
    lead(4, "orange", "Not interested for now, from the call", "completed", "no")
    lead(5, "orange", "Not interested for now, from the call", "declined", "ready")  # how it ended wins over the AI
    lead(6, "orange", "Was busy when we called", "busy")
    lead(7, "orange", "Didn't pick up our call", "voicemail")
    lead(8, "orange", "Hung up part-way through the call", "ended")
    lead(9, "yellow", "They talked to your assistant", "completed", "maybe?")  # an answer we don't know is ignored
    lead(10, "orange", "Just arrived", "failed")
    lead(11, "orange", "Just arrived", "declined", kind="reminder")
    back = lead(12, "yellow", "They replied on WhatsApp", "declined")
    db.add(WaMessage(user_id=uid, contact=back.phone[1:], direction="in", body="Actually, tell me more", created_at=utcnow() + timedelta(minutes=5)))
    db.commit()
    rows = {r["id"]: r["quality"] for r in auth_client.get("/api/leads").json()}
    assert {i: (rows[i]["colour"], rows[i]["why"]) for i in want} == want
    calls = auth_client.get("/api/leads/calls").json()
    assert len(calls) == 12 and calls[-1]["mark"] == {"colour": "green", "why": "Asked to go ahead on the call"}
    assert next(c for c in calls if c["name"] == "L10")["mark"] is None


def test_a_call_shows_as_live_only_while_it_can_be(auth_client, db):
    from datetime import timedelta
    from app.models import Call, Lead, VoiceAgent, utcnow
    uid = db.get(Lead, auth_client.post("/api/leads", json={"phone": "+919812345699", "name": "First"}).json()["id"]).user_id
    agent = VoiceAgent(user_id=uid, name="Asha", greeting="Hi", questions=[])
    a, b = (Lead(user_id=uid, name=n, phone=p) for n, p in (("Now", "+919812345601"), ("Stuck", "+919812345602")))
    db.add_all([agent, a, b]); db.flush()
    db.add_all([Call(user_id=uid, agent_id=agent.id, lead_id=a.id, status="active"),
                Call(user_id=uid, agent_id=agent.id, lead_id=b.id, status="active", created_at=utcnow() - timedelta(hours=1))])
    db.commit()
    assert [(c["name"], c["live"]) for c in auth_client.get("/api/leads/calls").json()] == [("Now", True)]


@pytest.mark.parametrize("message,selling", [
    ("We offer SEO services at the best price. Visit https://rankfast.example to get more customers", True),
    ("Instant loan, budget friendly. Click http://loan.example/x", True),
    ("What is the price of braces? I can provide my old reports", False)])
def test_a_sales_pitch_is_not_an_interested_customer(auth_client, message, selling):
    auth_client.post("/api/leads", json={"name": "Asha", "phone": "9848022338", "message": message})
    q = auth_client.get("/api/leads").json()[0]["quality"]
    assert q["colour"] == "orange" if selling else q["colour"] != "red"
    assert ("selling" in q["why"]) == selling
