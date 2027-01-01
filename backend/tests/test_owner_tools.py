"""Review asks, offers to past customers, posts to Facebook/Instagram, and missed-call text back."""
import json
from datetime import timedelta

import httpx
from sqlalchemy import select

from app import reviews, social
from app.brand import UPLOADS
from app.models import Job, Lead, LeadEvent, SocialPost, User, WaMessage, WaScheduled, utcnow
from app.routers.voice import text_back
from app.routers.whatsapp import send_due

from .helpers import connect

GRAPH = "https://graph.facebook.com/v21.0"
LINK = "https://g.page/r/sri-salon/review"


def owner(db) -> User:
    return db.scalar(select(User).where(User.email == "owner@example.com"))


def add_lead(db, name="Priya Rao", phone="+919876543210", stage="new", source="website") -> Lead:
    l = Lead(user_id=owner(db).id, name=name, phone=phone, stage=stage, source=source)
    db.add(l)
    db.commit()
    return l


def inbound(db, phone="919876543210", ago=timedelta(hours=1)):
    db.add(WaMessage(user_id=owner(db).id, contact=phone, direction="in", body="Hi", created_at=utcnow() - ago))
    db.commit()


def events(db, lead) -> list:
    db.expire_all()
    return list(db.scalars(select(LeadEvent).where(LeadEvent.lead_id == lead.id)))


# ---- review asks -------------------------------------------------------------------------------------------
def test_review_link_is_checked(auth_client):
    assert auth_client.put("/api/agents/review_ask", json={"config": {"link": "not a link"}}).status_code == 422
    r = auth_client.put("/api/agents/review_ask", json={"config": {"link": LINK}})
    assert r.status_code == 200 and r.json()["config"]["link"] == LINK


def test_marking_won_lines_up_one_review_ask(auth_client, db):
    auth_client.put("/api/agents/review_ask", json={"config": {"link": LINK}})
    l = add_lead(db)
    assert auth_client.patch(f"/api/leads/{l.id}", json={"stage": "won"}).status_code == 200
    auth_client.patch(f"/api/leads/{l.id}", json={"stage": "contacted"})
    auth_client.patch(f"/api/leads/{l.id}", json={"stage": "won"})
    jobs = list(db.scalars(select(Job).where(Job.kind == "review_ask")))
    assert len(jobs) == 1 and jobs[0].run_at > utcnow() + timedelta(hours=1)


def test_no_review_ask_without_a_link(auth_client, db):
    l = add_lead(db)
    auth_client.patch(f"/api/leads/{l.id}", json={"stage": "won"})
    assert not db.scalar(select(Job).where(Job.kind == "review_ask"))


def test_review_ask_is_drafted_without_whatsapp(auth_client, db):
    auth_client.put("/api/agents/review_ask", json={"config": {"link": LINK}})
    l = add_lead(db, stage="won")
    reviews.ask(owner(db).id, l.id)
    ev = [e for e in events(db, l) if e.title == "Review request ready to send"]
    assert ev and LINK in ev[0].body and "Priya" in ev[0].body


def test_review_ask_sends_the_review_template(auth_client, db, mock_http):
    auth_client.put("/api/agents/review_ask", json={"config": {"link": LINK}})
    connect(db, "owner@example.com", "whatsapp", {"access_token": "t"}, {"phone_number_id": "PN1", "review_template": "review_ask"})
    sent = mock_http.post(f"{GRAPH}/PN1/messages").respond(json={"messages": [{"id": "wamid.1"}]})
    l = add_lead(db, stage="won")
    reviews.ask(owner(db).id, l.id)
    body = json.loads(sent.calls[0].request.content)
    assert body["template"]["name"] == "review_ask"
    assert [p["text"] for p in body["template"]["components"][0]["parameters"]] == ["Priya", LINK]
    assert any(e.title == "Asked for a Google review" for e in events(db, l))


def test_review_ask_skips_leads_no_longer_won(auth_client, db, mock_http):
    auth_client.put("/api/agents/review_ask", json={"config": {"link": LINK}})
    l = add_lead(db, stage="lost")
    reviews.ask(owner(db).id, l.id)
    assert not events(db, l)


def test_a_finished_visit_lines_up_the_review_ask_but_a_no_show_does_not(auth_client, db):
    from app.models import Booking
    auth_client.put("/api/agents/review_ask", json={"config": {"link": LINK}})
    at = utcnow() - timedelta(hours=3)
    came, missed = add_lead(db), add_lead(db, name="Bala", phone="+919876500000")
    for n, (lead, status) in enumerate(((came, "done"), (missed, "no_show"))):
        b = Booking(user_id=owner(db).id, lead_id=lead.id, starts_at=at, ends_at=at + timedelta(minutes=30), seat=n)
        db.add(b)
        db.commit()
        assert auth_client.patch(f"/api/bookings/{b.id}", json={"status": status}).status_code == 200
    assert [j.payload["lead_id"] for j in db.scalars(select(Job).where(Job.kind == "review_ask"))] == [came.id]
    reviews.ask(owner(db).id, came.id)
    reviews.ask(owner(db).id, came.id)  # once per customer, even if they come again
    assert len([e for e in events(db, came) if (e.meta or {}).get("agent") == "reviews"]) == 1
    reviews.ask(owner(db).id, missed.id)
    assert not [e for e in events(db, missed) if (e.meta or {}).get("agent") == "reviews"]


def test_review_wording_is_the_same_for_everyone():
    """Google bars asking only happy customers, so no language may make the ask depend on a good visit."""
    for lang, text in reviews.TEXT.items():
        assert "{link}" in text and "\n" in text, lang  # the public link and the private reply, both for everyone
        assert not any(w in text.lower() for w in ("if you were happy", "achhi lagi", "अच्छी लगी", "nachithe", "pidichirundha")), lang


def test_a_reply_to_the_review_ask_goes_to_a_person(auth_client, db, mock_http, monkeypatch):
    from app import alerts, auto_reply
    connect(db, "owner@example.com", "whatsapp", {"access_token": "t"}, {"phone_number_id": "PN1"})
    sent = mock_http.post(f"{GRAPH}/PN1/messages").respond(json={"messages": [{"id": "wamid.1"}]})
    told = []
    monkeypatch.setattr(alerts, "on_handoff", lambda db, lead, said, **k: told.append(said))
    auth_client.put("/api/agents/review_ask", json={"config": {"link": LINK}})
    l = add_lead(db, stage="won")
    inbound(db)
    reviews.ask(owner(db).id, l.id)
    assert len(sent.calls) == 1
    for words in ("The stylist was 40 minutes late", "and the floor was dirty"):
        m = WaMessage(user_id=owner(db).id, contact="919876543210", direction="in", body=words)
        db.add(m)
        db.commit()
        assert auto_reply.reply(db, owner(db).id, m.id) == "feedback"
    assert told == ["The stylist was 40 minutes late"] and len(sent.calls) == 1  # one alert, and no automatic answer


# ---- offers ------------------------------------------------------------------------------------------------
def offer_ready(db, template="festive_offer"):
    connect(db, "owner@example.com", "whatsapp", {"access_token": "t"}, {"phone_number_id": "PN1", "offer_template": template})


def test_offer_needs_whatsapp_a_template_and_agreement(auth_client, db):
    body = {"text": "Diwali offer: 20% off facials till Sunday", "agreed": True}
    assert auth_client.post("/api/offers", json={**body, "agreed": False}).status_code == 400
    r = auth_client.post("/api/offers", json=body)
    assert r.status_code == 409 and "Connect your WhatsApp" in r.json()["detail"]
    offer_ready(db, template="")
    r = auth_client.post("/api/offers", json=body)
    assert r.status_code == 409 and "template" in r.json()["detail"]


def test_offer_goes_only_to_people_who_talked(auth_client, db, mock_http):
    offer_ready(db)
    add_lead(db, name="Asha", phone="+919811111111", stage="won")
    add_lead(db, name="Ravi", phone="+919822222222", source="whatsapp")
    add_lead(db, name="Cold", phone="+919833333333")  # never replied
    add_lead(db, name="Gone", phone="+919844444444", stage="lost")
    assert auth_client.get("/api/offers/audience").json() == {"count": 2, "problem": ""}
    assert auth_client.get("/api/offers/audience?who=customers").json()["count"] == 1
    r = auth_client.post("/api/offers", json={"text": "Diwali offer: 20% off facials", "agreed": True})
    assert r.status_code == 200 and r.json()["people"] == 2
    rows = list(db.scalars(select(WaScheduled)))
    assert {tuple(x.params) for x in rows} == {("Asha", "Diwali offer: 20% off facials"), ("Ravi", "Diwali offer: 20% off facials")}
    sent = mock_http.post(f"{GRAPH}/PN1/messages").respond(json={"messages": [{"id": "wamid.1"}]})
    assert send_due(db) == 2
    body = json.loads(sent.calls[0].request.content)
    assert body["template"]["name"] == "festive_offer" and body["template"]["components"][0]["parameters"][1]["text"].startswith("Diwali")


def test_one_offer_a_week_per_person(auth_client, db):
    offer_ready(db)
    add_lead(db, stage="won")
    assert auth_client.post("/api/offers", json={"text": "First offer for you", "agreed": True}).status_code == 200
    assert auth_client.get("/api/offers/audience").json()["count"] == 0
    assert auth_client.post("/api/offers", json={"text": "Second offer for you", "agreed": True}).status_code == 400


def test_planned_offer_can_be_cancelled(auth_client, db):
    offer_ready(db)
    add_lead(db, stage="won")
    when = (utcnow() + timedelta(days=2)).isoformat() + "+00:00"
    oid = auth_client.post("/api/offers", json={"text": "Weekend offer", "agreed": True, "send_at": when}).json()["id"]
    assert auth_client.get("/api/offers").json()[0]["counts"] == {"scheduled": 1}
    assert auth_client.delete(f"/api/offers/{oid}").json()["counts"] == {"cancelled": 1}


def test_offers_stay_in_their_project(auth_client, other_client, db):
    offer_ready(db)
    add_lead(db, stage="won")
    oid = auth_client.post("/api/offers", json={"text": "Weekend offer", "agreed": True}).json()["id"]
    assert other_client.get("/api/offers").json() == []
    assert other_client.delete(f"/api/offers/{oid}").status_code == 404


# ---- posts to Facebook and Instagram ------------------------------------------------------------------------
def picture(db, name="post.jpg") -> str:
    rel = f"{owner(db).id}/generated/{name}"
    (UPLOADS / rel).parent.mkdir(parents=True, exist_ok=True)
    (UPLOADS / rel).write_bytes(b"\xff\xd8\xff fake jpg")
    return f"/api/files/{rel}"


def test_post_must_be_a_file_of_this_project(auth_client, db):
    r = auth_client.post("/api/social/posts", json={"media_url": "/api/files/999/generated/x.jpg", "targets": ["facebook"]})
    assert r.status_code == 400
    r = auth_client.post("/api/social/posts", json={"media_url": "/api/files/../../etc/passwd", "targets": ["facebook"]})
    assert r.status_code == 400


def test_planned_post_waits_and_can_be_cancelled(auth_client, db):
    when = (utcnow() + timedelta(days=1)).isoformat() + "+00:00"
    r = auth_client.post("/api/social/posts", json={"media_url": picture(db), "targets": ["instagram"], "post_at": when, "caption": "Hi"})
    assert r.status_code == 200 and r.json()["status"] == "scheduled"
    job = db.scalar(select(Job).where(Job.kind == "social_post"))
    assert job.run_at > utcnow() + timedelta(hours=20)
    assert auth_client.delete(f"/api/social/posts/{r.json()['id']}").json()["status"] == "cancelled"
    social.run(r.json()["id"])  # the job still fires: nothing is posted
    db.expire_all()
    assert db.get(SocialPost, r.json()["id"]).status == "cancelled"


def meta_ready(db, mock_http):
    connect(db, "owner@example.com", "meta", {"access_token": "tok"}, {"page_id": "PG1"})
    mock_http.get(f"{GRAPH}/PG1", params={"fields": "access_token"}).respond(json={"access_token": "PAGE"})
    mock_http.get(f"{GRAPH}/PG1", params={"fields": "instagram_business_account"}).respond(json={"instagram_business_account": {"id": "IG1"}})


def test_post_goes_to_facebook_and_instagram(auth_client, db, mock_http):
    meta_ready(db, mock_http)
    fb = mock_http.post(f"{GRAPH}/PG1/photos").respond(json={"id": "P1", "post_id": "PG1_9"})
    container = mock_http.post(f"{GRAPH}/IG1/media").respond(json={"id": "C1"})
    mock_http.get(f"{GRAPH}/C1").respond(json={"status_code": "FINISHED"})
    pub = mock_http.post(f"{GRAPH}/IG1/media_publish").respond(json={"id": "M1"})
    r = auth_client.post("/api/social/posts", json={"media_url": picture(db), "targets": ["facebook", "instagram"], "caption": "New look"})
    db.expire_all()
    p = db.get(SocialPost, r.json()["id"])
    assert p.status == "posted", p.results
    assert fb.called and pub.called
    link = dict(httpx.QueryParams(container.calls[0].request.content.decode()))["image_url"]
    token = link.rsplit("/", 1)[1]
    got = auth_client.get(f"/api/public/media/{token}")
    assert got.status_code == 200 and got.content.startswith(b"\xff\xd8")
    assert auth_client.get("/api/public/media/not-a-token").status_code == 404


def plan_of(*urls):
    when = utcnow() + timedelta(days=1)
    return {"posts": [{"media_url": u, "targets": ["instagram"], "caption": "Hi", "post_at": (when + timedelta(days=i)).isoformat() + "+00:00"}
                      for i, u in enumerate(urls)]}


def test_first_posts_are_approved_together_and_only_once(auth_client, db, mock_http):
    from app import page_kit
    from app.models import User
    meta_ready(db, mock_http)
    me = db.scalar(select(User).where(User.email == "owner@example.com"))
    page_kit.make(db, me)
    d = auth_client.get("/api/social/drafts").json()
    urls = [p["url"] for p in d["posts"]]
    assert d["connected"] and urls
    r = auth_client.post("/api/social/plan", json=plan_of(*urls))
    assert r.status_code == 200 and {p["status"] for p in r.json()} == {"scheduled"}, r.text
    assert auth_client.get("/api/social/drafts").json()["posts"] == []
    assert auth_client.post("/api/social/plan", json=plan_of(*urls)).status_code == 409
    assert len(db.scalars(select(Job).where(Job.kind == "social_post")).all()) == len(urls)
    auth_client.delete(f"/api/social/posts/{r.json()[0]['id']}")
    assert [p["url"] for p in auth_client.get("/api/social/drafts").json()["posts"]] == urls[:1]


def test_plan_needs_an_instagram_account_and_saves_nothing_without_it(auth_client, db, mock_http):
    connect(db, "owner@example.com", "meta", {"access_token": "tok"}, {"page_id": "PG1"})
    mock_http.get(f"{GRAPH}/PG1").respond(json={"access_token": "PAGE"})
    r = auth_client.post("/api/social/plan", json=plan_of(picture(db)))
    assert r.status_code == 400 and "professional account" in r.json()["detail"]
    assert not db.scalars(select(SocialPost)).all()


def test_instagram_post_with_a_lost_answer_is_not_posted_twice(auth_client, db, mock_http):
    meta_ready(db, mock_http)
    mock_http.get(f"{GRAPH}/C1").respond(json={"status_code": "PUBLISHED"})
    pub = mock_http.post(f"{GRAPH}/IG1/media_publish").respond(json={"id": "M1"})
    r = auth_client.post("/api/social/plan", json=plan_of(picture(db)))
    p = db.get(SocialPost, r.json()[0]["id"])
    p.results = {"instagram": {"container": "C1"}}
    db.commit()
    social.run(p.id)
    db.expire_all()
    assert db.get(SocialPost, p.id).status == "posted" and not pub.called


def test_missing_posting_permission_asks_to_reconnect(auth_client, db, mock_http):
    meta_ready(db, mock_http)
    mock_http.post(f"{GRAPH}/PG1/photos").respond(400, json={"error": {"message": "(#200) Requires pages_manage_posts permission"}})
    r = auth_client.post("/api/social/posts", json={"media_url": picture(db), "targets": ["facebook"]})
    db.expire_all()
    p = db.get(SocialPost, r.json()["id"])
    assert p.status == "failed" and "Reconnect" in p.error


def test_post_without_meta_says_connect(auth_client, db):
    r = auth_client.post("/api/social/posts", json={"media_url": picture(db), "targets": ["facebook"]})
    db.expire_all()
    p = db.get(SocialPost, r.json()["id"])
    assert p.status == "failed" and "Connect Meta" in p.error


# ---- missed-call text back -------------------------------------------------------------------------------------
def test_missed_call_is_off_until_switched_on(auth_client):
    assert auth_client.get("/api/voice/missed-call").json()["on"] is False


def test_missed_call_becomes_a_lead_with_a_draft(auth_client, db):
    text_back(owner(db).id, "+919855555555")
    l = db.scalar(select(Lead).where(Lead.phone == "+919855555555"))
    assert l and l.source == "voice"
    titles = [e.title for e in events(db, l)]
    assert "Called you and nobody answered" in titles and "Missed-call message ready to send" in titles
    assert db.scalar(select(Job).where(Job.kind == "lead_alert", Job.payload["lead_id"].as_integer() == l.id)) is not None


def test_missed_call_texts_back_inside_the_window(auth_client, db, mock_http):
    connect(db, "owner@example.com", "whatsapp", {"access_token": "t"}, {"phone_number_id": "PN1"})
    sent = mock_http.post(f"{GRAPH}/PN1/messages").respond(json={"messages": [{"id": "wamid.1"}]})
    inbound(db, "919866666666")
    text_back(owner(db).id, "+919866666666")
    body = json.loads(sent.calls[0].request.content)
    assert body["type"] == "text" and "missed your call" in body["text"]["body"]


def test_hidden_numbers_are_not_texted(auth_client, db):
    text_back(owner(db).id, "anonymous")
    assert not db.scalar(select(Lead))


# ---- hardening (2026-12-19) ---------------------------------------------------------------------------------
def test_offer_is_not_marked_sent_after_whatsapp_disconnects(auth_client, db):
    from app.models import Integration
    offer_ready(db)
    add_lead(db, stage="won")
    assert auth_client.post("/api/offers", json={"text": "Weekend offer", "agreed": True}).status_code == 200
    db.query(Integration).filter(Integration.provider == "whatsapp").delete()
    db.commit()
    assert send_due(db) == 0
    db.expire_all()
    row = db.scalar(select(WaScheduled))
    assert row.status == "failed" and "isn't connected" in row.error


def test_instagram_gets_png_pictures_as_jpeg(auth_client, db):
    import io
    from PIL import Image
    rel = f"{owner(db).id}/generated/post.png"
    (UPLOADS / rel).parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    Image.new("RGBA", (40, 40), (200, 30, 30, 128)).save(buf, "PNG")
    (UPLOADS / rel).write_bytes(buf.getvalue())
    got = auth_client.get(f"/api/public/media/{social.media_token(owner(db).id, rel)}")
    assert got.status_code == 200 and got.headers["content-type"] == "image/jpeg" and got.content.startswith(b"\xff\xd8")


def test_webm_video_is_not_sent_to_instagram(auth_client, db):
    r = auth_client.post("/api/social/posts", json={"media_url": picture(db, "clip.webm"), "targets": ["instagram"]})
    assert r.status_code == 400 and "MP4" in r.json()["detail"]


def test_post_retries_when_meta_cant_be_reached_then_says_so(auth_client, db, mock_http):
    meta_ready(db, mock_http)
    mock_http.post(f"{GRAPH}/PG1/photos").mock(side_effect=httpx.ConnectTimeout("slow"))
    r = auth_client.post("/api/social/posts", json={"media_url": picture(db), "targets": ["facebook"]})
    db.expire_all()
    p = db.get(SocialPost, r.json()["id"])
    job = db.scalar(select(Job).where(Job.kind == "social_post"))
    assert p.status == "scheduled" and job.status == "pending"  # tried again later, not failed for good
    job.attempts = job.max_attempts - 1
    job.run_at = utcnow()
    db.commit()
    from app import jobs
    jobs.run(job.id)
    db.expire_all()
    p = db.get(SocialPost, r.json()["id"])
    assert p.status == "failed" and "reach Meta" in p.error  # never left looking planned


def test_missed_call_from_0_prefixed_number(auth_client, db):
    text_back(owner(db).id, "09855555555")
    assert db.scalar(select(Lead).where(Lead.phone == "+919855555555"))


def test_repeat_missed_calls_get_one_message(auth_client, db, mock_http):
    connect(db, "owner@example.com", "whatsapp", {"access_token": "t"}, {"phone_number_id": "PN1"})
    sent = mock_http.post(f"{GRAPH}/PN1/messages").respond(json={"messages": [{"id": "wamid.1"}]})
    inbound(db, "919866666666")
    for _ in range(3):
        text_back(owner(db).id, "+919866666666")
    assert sent.call_count == 1
    l = db.scalar(select(Lead).where(Lead.phone.like("%9866666666")))
    titles = [e.title for e in events(db, l)]
    assert titles.count("Called you and nobody answered") == 3 and titles.count("Texted them back on WhatsApp") == 1


def test_review_ask_survives_whatsapp_timeout(auth_client, db, mock_http):
    auth_client.put("/api/agents/review_ask", json={"config": {"link": LINK}})
    connect(db, "owner@example.com", "whatsapp", {"access_token": "t"}, {"phone_number_id": "PN1"})
    l = add_lead(db, stage="won")
    inbound(db)
    mock_http.post(f"{GRAPH}/PN1/messages").mock(side_effect=httpx.ReadTimeout("slow"))
    reviews.ask(owner(db).id, l.id)  # no exception: the job won't resend something that may have gone out
    assert "Review request not sent" in [e.title for e in events(db, l)]


def test_long_offer_is_sent_whole(auth_client, db, mock_http):
    offer_ready(db)
    add_lead(db, stage="won")
    text = "Diwali offer: " + "20% off every facial and hair spa this week only, " * 5 + "book now"
    assert len(text) > 200
    auth_client.post("/api/offers", json={"text": text, "agreed": True})
    sent = mock_http.post(f"{GRAPH}/PN1/messages").respond(json={"messages": [{"id": "wamid.1"}]})
    assert send_due(db) == 1
    got = json.loads(sent.calls[0].request.content)["template"]["components"][0]["parameters"][1]["text"]
    assert got == " ".join(text.split())


def test_signed_links_are_not_sign_ins(auth_client, client, db):
    from app.routers.voice import INCOMING_PURPOSE
    import jwt
    from app.config import settings
    for token in (social.media_token(owner(db).id, "x.jpg"),
                  jwt.encode({"u": owner(db).id, "p": INCOMING_PURPOSE}, settings.secret_key, "HS256")):
        r = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 401


def test_review_ask_waits_for_daytime(auth_client, db, monkeypatch):
    from datetime import datetime
    import app.models as M
    auth_client.put("/api/agents/review_ask", json={"config": {"link": LINK}})
    l = add_lead(db)
    late = datetime(2026, 12, 19, 15, 0)  # 8:30 pm IST: two hours later would be 10:30 pm
    import app.jobs as J
    from app import call_hours
    monkeypatch.setattr(call_hours, "START_HOUR", 9)  # the suite opens the window all day; this test needs the real one
    monkeypatch.setattr(call_hours, "END_HOUR", 21)
    monkeypatch.setattr(M, "utcnow", lambda: late)
    monkeypatch.setattr(J, "utcnow", lambda: late)
    reviews.queue(None, db, owner(db).id, l)
    job = db.scalar(select(Job).where(Job.kind == "review_ask"))
    assert job.run_at == datetime(2026, 12, 20, 3, 30)  # 9 am IST next day


def test_translated_review_ask_keeps_the_link(auth_client, db, monkeypatch):
    from app import lead_reply
    l = add_lead(db)
    l.language = "kn-IN"
    db.commit()
    monkeypatch.setattr(lead_reply, "translate", lambda *a, **k: "ನಮಸ್ಕಾರ ರಿವ್ಯೂ https://g.page/r/other")
    assert LINK in reviews.message(db, owner(db), l, LINK)


def test_missed_call_text_back_in_the_callers_language(auth_client, db, mock_http):
    connect(db, "owner@example.com", "whatsapp", {"access_token": "t"}, {"phone_number_id": "PN1"})
    sent = mock_http.post(f"{GRAPH}/PN1/messages").respond(json={"messages": [{"id": "wamid.1"}]})
    l = add_lead(db, phone="+919877777777")
    l.language = "te-Latn"
    db.commit()
    inbound(db, "919877777777")
    text_back(owner(db).id, "+919877777777")
    assert "Namaskaram" in json.loads(sent.calls[0].request.content)["text"]["body"]


def test_missed_call_new_caller_gets_english(auth_client, db):
    text_back(owner(db).id, "+919888888888")
    l = db.scalar(select(Lead).where(Lead.phone == "+919888888888"))
    assert any("Sorry we missed your call" in e.body for e in events(db, l))


def test_booking_reminder_template_in_the_leads_language(auth_client, db, mock_http):
    from app import booking
    from app.models import Booking
    connect(db, "owner@example.com", "whatsapp", {"access_token": "t"},
            {"phone_number_id": "PN1", "reminder_template": "visit_reminder", "template_languages": ["en", "hi"]})
    sent = mock_http.post(f"{GRAPH}/PN1/messages").respond(json={"messages": [{"id": "wamid.1"}]})
    l = add_lead(db)
    l.language = "hi-IN"
    b = Booking(user_id=owner(db).id, lead_id=l.id, starts_at=utcnow() + timedelta(days=1), ends_at=utcnow() + timedelta(days=1, hours=1))
    db.add(b)
    db.commit()
    booking._remind_lead(db, owner(db), b, "day")
    assert json.loads(sent.calls[0].request.content)["template"]["language"]["code"] == "hi"
