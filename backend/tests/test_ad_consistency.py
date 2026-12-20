"""What AIMVA shows about an ad or a post matches what Meta really has (ad-posting consistency pass, 2026-12-20)."""
import io
import json
from datetime import timedelta

import httpx
from PIL import Image
from sqlalchemy import select

from app import meta_health, social
from app.models import Campaign, SocialPost, utcnow

from .helpers import connect
from .test_meta_ads import ACT, GRAPH, _health_mocks, _owner, _published, form, mock_chain, new_campaign, setup_owner
from .test_owner_tools import meta_ready, picture
from .test_meta_ads import no_downloads  # noqa: F401  (autouse: ad pictures load without files)


# ---- Meta ads ---------------------------------------------------------------------------------------------------
def test_language_copy_never_reuses_the_live_campaign(auth_client, db, mock_http, monkeypatch):
    from app import translate as T
    setup_owner(db)
    c = new_campaign(auth_client)
    mock_chain(mock_http)
    auth_client.post(f"/api/campaigns/{c['id']}/publish")
    monkeypatch.setattr(T, "translate_texts", lambda write, texts, lang: [f"te:{t}" for t in texts])
    copy = auth_client.post(f"/api/campaigns/{c['id']}/translate", json={"language": "te-IN"}).json()
    assert copy["external_id"] in ("", None)
    assert "meta" not in copy["lead_form"] and "form_id" not in copy["lead_form"]
    assert copy["lead_form"]["fields"] == ["full_name", "phone_number"]


def test_a_retried_launch_removes_the_old_ad_set_before_making_a_new_one(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    r = mock_chain(mock_http)
    r["creative"].respond(400, json={"error": {"message": "Image too small"}})
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 502
    auth_client.patch(f"/api/campaigns/{c['id']}", json={"daily_budget": 800})  # changes the ad set
    r["creative"].respond(json={"id": "CR3"})
    r["adset"].respond(json={"id": "AS6"})
    gone = mock_http.post(f"{GRAPH}/AS5").respond(json={"success": True})
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 200, out.text
    assert gone.called and form(gone.calls[0])["status"] == "DELETED"  # the first ad set can't spend alongside
    assert out.json()["lead_form"]["meta"]["adset_id"] == "AS6"
    assert form(r["adset"].calls[-1])["daily_budget"] == 80000


def test_old_ad_set_that_wont_go_stops_the_launch(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    r = mock_chain(mock_http)
    r["creative"].respond(400, json={"error": {"message": "Image too small"}})
    auth_client.post(f"/api/campaigns/{c['id']}/publish")
    auth_client.patch(f"/api/campaigns/{c['id']}", json={"daily_budget": 800})
    mock_http.post(f"{GRAPH}/AS5").respond(500, json={"error": {"message": "Service temporarily unavailable", "code": 2}})
    n = len(r["adset"].calls)
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code >= 400 and "both would spend" in out.json()["detail"]
    assert len(r["adset"].calls) == n  # no second ad set


def test_ad_account_in_another_currency_is_refused(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    r = mock_chain(mock_http)
    r["account"].respond(json={"currency": "USD"})
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 400 and "USD" in out.json()["detail"]
    assert not r["campaign"].called


def test_live_ad_takes_budget_but_not_words(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    mock_chain(mock_http)
    auth_client.post(f"/api/campaigns/{c['id']}/publish")
    r = auth_client.patch(f"/api/campaigns/{c['id']}", json={"creative": {**c["creative"], "headline": "New words"}})
    assert r.status_code == 409 and "budget can still change" in r.json()["detail"]
    budget = mock_http.post(f"{GRAPH}/AS5").respond(json={"success": True})
    assert auth_client.patch(f"/api/campaigns/{c['id']}", json={"daily_budget": 700}).status_code == 200
    assert form(budget.calls[0])["daily_budget"] == 70000
    assert auth_client.patch(f"/api/campaigns/{c['id']}", json={"daily_budget": 0}).status_code == 400
    assert auth_client.patch(f"/api/campaigns/{c['id']}", json={"name": "Renamed"}).status_code == 200


def test_chat_change_on_a_live_ad_sends_the_budget_and_keeps_the_words(auth_client, db, mock_http, monkeypatch):
    from app import made
    setup_owner(db)
    c = new_campaign(auth_client)
    mock_chain(mock_http)
    auth_client.post(f"/api/campaigns/{c['id']}/publish")

    def change(db_, user, camp, request):
        camp.daily_budget = 900
        camp.creative = {**camp.creative, "headline": "Chat words"}
        return []
    monkeypatch.setattr(made, "change_campaign", change)
    budget = mock_http.post(f"{GRAPH}/AS5").respond(json={"success": True})
    out = auth_client.post(f"/api/campaigns/{c['id']}/change", json={"request": "₹900 a day and a new headline"}).json()
    assert out["daily_budget"] == 900 and form(budget.calls[0])["daily_budget"] == 90000
    assert out["creative"]["headline"] == "Painless root canal" and out["not_done"]


def test_preview_shows_the_button_and_hashtags_meta_gets(auth_client, db):
    setup_owner(db)
    c = new_campaign(auth_client, creative={"headline": "H", "text": "Same day.", "cta": "Book an appointment",
                                             "hashtags": ["#Dentist"], "image_url": "/api/files/1/ad.png"})
    shown = auth_client.get("/api/campaigns").json()[0]["shown"]
    assert shown["button"] == "Sign up"  # Meta refuses Book now with a lead form
    assert shown["text"].endswith("#Dentist")


def test_what_meta_changed_stays_on_the_campaign(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    mock_chain(mock_http)
    auth_client.post(f"/api/campaigns/{c['id']}/publish")
    notes = auth_client.get("/api/campaigns").json()[0]["meta_notes"]
    assert any("made-up hobby" in n for n in notes) and any("17 km" in n for n in notes)


def test_status_after_pause_and_resume_in_aimva(auth_client, db, mock_http):
    connect(db, "owner@example.com", "meta", {"access_token": "EAA"}, {"ad_account_id": "act_1"})
    c = _published(db, _owner(db), status="paused")
    _health_mocks(mock_http, camp={"effective_status": "PAUSED"})
    h = meta_health.sync_status(db, c, "EAA")
    assert h["state"] == "paused"  # paused from AIMVA isn't "paused in Ads Manager"
    db.commit()
    mock_http.post(f"{GRAPH}/C9").respond(json={"success": True})
    out = auth_client.patch(f"/api/campaigns/{c.id}", json={"status": "active"}).json()
    assert out["status"] == "active" and out["meta_health"] is None  # the old answer is cleared until the next check


def test_switched_on_in_ads_manager_shows_active(auth_client, db, mock_http):
    connect(db, "owner@example.com", "meta", {"access_token": "EAA"}, {"ad_account_id": "act_1"})
    c = _published(db, _owner(db), status="paused")
    _health_mocks(mock_http)
    meta_health.sync_status(db, c, "EAA")
    assert c.status == "active"


def test_deleted_in_ads_manager_stops_showing_active(auth_client, db, mock_http, monkeypatch):
    from app import mailer
    monkeypatch.setattr(mailer, "send_email", lambda *a, **k: True)
    connect(db, "owner@example.com", "meta", {"access_token": "EAA"}, {"ad_account_id": "act_1"})
    c = _published(db, _owner(db))
    _health_mocks(mock_http, camp={"effective_status": "DELETED"})
    h = meta_health.sync_status(db, c, "EAA")
    assert h["state"] == "deleted_on_meta" and c.status == "paused"


def test_status_change_survives_a_network_error(auth_client, db, mock_http):
    connect(db, "owner@example.com", "meta", {"access_token": "EAA"}, {"ad_account_id": "act_1"})
    c = _published(db, _owner(db))
    mock_http.post(f"{GRAPH}/C9").mock(side_effect=httpx.ConnectTimeout("slow"))
    r = auth_client.patch(f"/api/campaigns/{c.id}", json={"status": "paused"})
    assert r.status_code == 502
    db.expire_all()
    assert db.get(Campaign, c.id).status == "active"


# ---- Facebook / Instagram posts ---------------------------------------------------------------------------------
def test_cancel_between_retries_after_facebook_is_partly_not_cancelled(auth_client, db):
    when = (utcnow() + timedelta(hours=2)).isoformat() + "+00:00"
    pid = auth_client.post("/api/social/posts", json={"media_url": picture(db), "targets": ["facebook", "instagram"],
                                                      "post_at": when}).json()["id"]
    p = db.get(SocialPost, pid)
    p.results = {"facebook": {"id": "PG1_9"}, "instagram": {"error": "Instagram is still processing"}}
    db.commit()
    out = auth_client.delete(f"/api/social/posts/{pid}").json()
    assert out["status"] == "partly" and out["done"] == ["facebook"]


def test_owner_is_emailed_when_a_post_fails(auth_client, db, mock_http, monkeypatch):
    from app import mailer
    mails = []
    monkeypatch.setattr(mailer, "send_email", lambda to, subject, text, html="": mails.append(text) or True)
    meta_ready(db, mock_http)
    mock_http.post(f"{GRAPH}/PG1/photos").respond(400, json={"error": {"message": "(#200) Requires pages_manage_posts permission"}})
    auth_client.post("/api/social/posts", json={"media_url": picture(db), "targets": ["facebook"]})
    assert mails and "Reconnect" in mails[0]


def test_facebook_post_without_an_id_is_not_counted_as_posted(auth_client, db, mock_http):
    meta_ready(db, mock_http)
    mock_http.post(f"{GRAPH}/PG1/photos").respond(json={})
    pid = auth_client.post("/api/social/posts", json={"media_url": picture(db), "targets": ["facebook"]}).json()["id"]
    db.expire_all()
    assert db.get(SocialPost, pid).status == "failed"


def test_too_many_hashtags_for_instagram(auth_client, db):
    cap = " ".join(f"#t{i}" for i in range(31))
    r = auth_client.post("/api/social/posts", json={"media_url": picture(db), "targets": ["instagram"], "caption": cap})
    assert r.status_code == 400 and "30" in r.json()["detail"]


def test_tall_picture_is_padded_for_instagram_only(auth_client, db):
    from app.brand import UPLOADS
    url = picture(db, "tall.png")
    buf = io.BytesIO()
    Image.new("RGB", (900, 1600), (200, 30, 30)).save(buf, "PNG")
    (UPLOADS / url[len("/api/files/"):]).write_bytes(buf.getvalue())
    uid = _owner(db).id
    ig = auth_client.get(f"/api/public/media/{social.media_token(uid, url[len('/api/files/'):], fit=True)}")
    w, h = Image.open(io.BytesIO(ig.content)).size
    assert abs(w / h - 0.8) < 0.01 and h == 1600
    fb = auth_client.get(f"/api/public/media/{social.media_token(uid, url[len('/api/files/'):])}")
    assert Image.open(io.BytesIO(fb.content)).size == (900, 1600)


def test_disabled_ad_account_is_refused_before_anything_is_made(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    r = mock_chain(mock_http)
    r["account_check"].respond(json={"account_status": 2})
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 400 and "disabled" in out.json()["detail"] and "billing_hub" in out.json()["detail"]
    assert not r["campaign"].called


def test_budget_under_metas_minimum_is_refused_with_the_number(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client, daily_budget=50)
    r = mock_chain(mock_http)
    r["account_check"].respond(json={"account_status": 1, "min_daily_budget": 8900})
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 400 and "₹89" in out.json()["detail"]
    assert not r["campaign"].called


def test_account_check_meta_wont_answer_never_blocks(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    r = mock_chain(mock_http)
    r["account_check"].respond(400, json={"error": {"message": "Tried accessing nonexisting field (min_daily_budget)"}})
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 200
