"""Real Meta publishing (campaign, ad set, picture/video, lead form, ad) and lead outcomes sent back to Meta.
Every Meta call is mocked: the shapes follow the Marketing API docs, checked live only in the sandbox (docs/META_ADS.md)."""
import json
from datetime import timedelta
from urllib.parse import parse_qs

import httpx
import pytest
from sqlalchemy import select

from app import lead_quality, meta_ads
from app.models import Campaign, Integration, Lead, Site, User, utcnow

from .helpers import connect

GRAPH = "https://graph.facebook.com/v21.0"  # tests pin META_GRAPH_VERSION (conftest)
ACT = f"{GRAPH}/act_1"


@pytest.fixture(autouse=True)
def no_downloads(monkeypatch):
    monkeypatch.setattr(meta_ads, "load_media", lambda url, kind: b"\x89PNG fake" if kind == "image" else b"mp4")


def _owner(db):
    return db.scalar(select(User).where(User.email == "owner@example.com"))


def form(call) -> dict:
    """A form-encoded Graph POST body, with its JSON fields decoded."""
    out = {}
    for k, v in parse_qs(call.request.content.decode()).items():
        try:
            out[k] = json.loads(v[0])
        except ValueError:
            out[k] = v[0]
    return out


def setup_owner(db, page_id="PG1", **meta):
    connect(db, "owner@example.com", "meta", {"access_token": "EAA"}, {"ad_account_id": "act_1", **({"page_id": page_id} if page_id else {}), **meta})
    u = _owner(db)
    db.add(Site(user_id=u.id, name="Sri Dental", slug="sri-dental", brief={"business": "Sri Dental", "phone": "+91 98450 12345"},
                html="<h1>Sri Dental</h1>", published=True))
    db.commit()
    return u


def new_campaign(client, **over):
    body = {"platform": "meta", "name": "Sri Dental · Kukatpally", "daily_budget": 500,
            "creative": {"headline": "Painless root canal", "text": "Same-day appointments.", "cta": "Book an appointment",
                         "image_url": "/api/files/1/ad.png", "link": "https://aimva.example.com/s/sri-dental?aimva_c=1"},
            "targeting": {"locations": "Kukatpally, Hyderabad", "radius_km": 8, "age_min": 25, "age_max": 55,
                          "interests": "Dentistry, made-up hobby"},
            "lead_form": {"fields": ["full_name", "phone_number"]}, **over}
    r = client.post("/api/campaigns", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def mock_chain(m, place=None):
    """Meta answering every step of a publish. Returns the routes by step."""
    place = place if place is not None else {"key": "1035921", "name": "Hyderabad", "type": "city"}
    return {
        "page": m.get(f"{GRAPH}/PG1").respond(json={"id": "PG1", "name": "Sri Dental", "access_token": "PAGE-TOK"}),
        "subscribe": m.post(f"{GRAPH}/PG1/subscribed_apps").respond(json={"success": True}),
        "image": m.post(f"{ACT}/adimages").respond(json={"images": {"bytes": {"hash": "HASH1"}}}),
        "form": m.post(f"{GRAPH}/PG1/leadgen_forms").respond(json={"id": "FORM9"}),
        "campaign": m.post(f"{ACT}/campaigns").respond(json={"id": "C77"}),
        "geo": m.get(f"{GRAPH}/search", params={"type": "adgeolocation"}).respond(json={"data": [place] if place else []}),
        "interest": m.get(f"{GRAPH}/search", params={"type": "adinterest", "q": "Dentistry"}).respond(
            json={"data": [{"id": "6003", "name": "Dentistry"}]}),
        "no_interest": m.get(f"{GRAPH}/search", params={"type": "adinterest", "q": "made-up hobby"}).respond(json={"data": []}),
        "adset": m.post(f"{ACT}/adsets").respond(json={"id": "AS5"}),
        "creative": m.post(f"{ACT}/adcreatives").respond(json={"id": "CR3"}),
        "ad": m.post(f"{ACT}/ads").respond(json={"id": "AD1"}),
    }


def test_publish_builds_the_whole_lead_ad(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    r = mock_chain(mock_http)
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 200, out.text
    p = out.json()
    assert p["external_id"] == "C77" and p["status"] == "paused"
    assert p["lead_form"]["form_id"] == "FORM9"  # switches on the lead webhook and the poll (app/meta_leads.py)
    assert p["lead_form"]["meta"]["ad_id"] == "AD1"
    assert any("made-up hobby" in n for n in p["notes"])

    camp = form(r["campaign"].calls[0])
    assert camp["objective"] == "OUTCOME_LEADS" and camp["status"] == "PAUSED" and camp["special_ad_categories"] == []
    assert camp["access_token"] == "EAA"

    lf = form(r["form"].calls[0])
    assert lf["access_token"] == "PAGE-TOK"  # lead forms are made with the page's own token
    assert [q["type"] for q in lf["questions"]] == ["FULL_NAME", "PHONE"]
    assert lf["privacy_policy"]["url"].endswith("/s/sri-dental/privacy")
    assert form(r["subscribe"].calls[0])["subscribed_fields"] == "leadgen"

    adset = form(r["adset"].calls[0])
    assert adset["daily_budget"] == 50000  # ₹500 in paise
    assert adset["status"] == "ACTIVE" and adset["optimization_goal"] == "LEAD_GENERATION" and adset["destination_type"] == "ON_AD"
    assert adset["promoted_object"] == {"page_id": "PG1"}
    t = adset["targeting"]
    assert t["geo_locations"] == {"cities": [{"key": "1035921", "radius": 17, "distance_unit": "kilometer"}]}
    assert (t["age_min"], t["age_max"]) == (25, 55)
    assert t["flexible_spec"] == [{"interests": [{"id": "6003", "name": "Dentistry"}]}]
    assert t["targeting_automation"] == {"advantage_audience": 0}

    spec = form(r["creative"].calls[0])["object_story_spec"]
    assert spec["page_id"] == "PG1"
    ld = spec["link_data"]
    assert ld["image_hash"] == "HASH1" and ld["name"] == "Painless root canal" and ld["message"] == "Same-day appointments."
    assert ld["call_to_action"] == {"type": "BOOK_NOW", "value": {"lead_gen_form_id": "FORM9"}}

    ad = form(r["ad"].calls[0])
    assert ad["adset_id"] == "AS5" and ad["creative"] == {"creative_id": "CR3"} and ad["status"] == "ACTIVE"

    # Launch switches the campaign on: the ad set and ad are already active under it.
    status = mock_http.post(f"{GRAPH}/C77").respond(json={"success": True})
    auth_client.patch(f"/api/campaigns/{c['id']}", json={"status": "active"})
    assert form(status.calls[0])["status"] == "ACTIVE"
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 400  # already published


def test_a_failed_publish_carries_on_without_duplicates(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    r = mock_chain(mock_http)
    r["adset"].respond(400, json={"error": {"message": "Invalid", "error_user_msg": "Budget is too low for this audience."}})
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 502 and "Budget is too low" in out.json()["detail"]
    row = db.get(Campaign, c["id"])
    db.refresh(row)
    assert row.external_id == "" and row.lead_form["meta"]["campaign_id"] == "C77"  # kept for the retry

    r["adset"].respond(json={"id": "AS5"})
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 200
    assert r["campaign"].call_count == 1 and r["form"].call_count == 1 and r["image"].call_count == 1
    assert r["adset"].call_count == 2


def test_changed_picture_is_uploaded_again(auth_client, db, mock_http):
    """A new picture makes a new image and creative, never a second campaign."""
    setup_owner(db)
    c = new_campaign(auth_client)
    r = mock_chain(mock_http)
    r["ad"].respond(500, json={"error": {"message": "Temporary"}})
    auth_client.post(f"/api/campaigns/{c['id']}/publish")
    auth_client.patch(f"/api/campaigns/{c['id']}", json={"creative": {**c["creative"], "image_url": "/api/files/1/new.png"}})
    r["ad"].respond(json={"id": "AD1"})
    r["image"].respond(json={"images": {"bytes": {"hash": "HASH2"}}})
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 200
    assert r["image"].call_count == 2 and r["creative"].call_count == 2 and r["campaign"].call_count == 1


def test_the_only_page_is_picked_and_remembered(auth_client, db, mock_http):
    setup_owner(db, page_id=None)
    c = new_campaign(auth_client)
    mock_chain(mock_http)
    pages = mock_http.get(f"{GRAPH}/me/accounts").respond(json={"data": [{"id": "PG1", "name": "Sri Dental", "tasks": ["ADVERTISE"]}]})
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 200
    integ = db.scalar(select(Integration).where(Integration.provider == "meta"))
    db.refresh(integ)
    assert integ.meta["page_id"] == "PG1" and pages.call_count == 1


def test_several_pages_ask_the_owner_to_choose(auth_client, db, mock_http):
    setup_owner(db, page_id=None)
    c = new_campaign(auth_client)
    mock_http.get(f"{GRAPH}/me/accounts").respond(json={"data": [{"id": "PG1", "name": "A"}, {"id": "PG2", "name": "B", "access_token": "x"}]})
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 400 and "Choose which Facebook page" in out.json()["detail"]
    listed = auth_client.get("/api/campaigns/meta/pages").json()
    assert listed == [{"id": "PG1", "name": "A"}, {"id": "PG2", "name": "B"}]  # never the page tokens


def test_no_page_says_what_to_do(auth_client, db, mock_http):
    setup_owner(db, page_id=None)
    c = new_campaign(auth_client)
    mock_http.get(f"{GRAPH}/me/accounts").respond(json={"data": []})
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 400 and "Facebook page" in out.json()["detail"]


def test_unknown_place_is_refused_before_spending_anything(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    r = mock_chain(mock_http, place={})
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 400 and "Kukatpally" in out.json()["detail"]
    assert not r["adset"].called and not r["ad"].called


def test_click_to_whatsapp_ad(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client, creative={"headline": "Ask us", "text": "Chat now", "cta": "Send message",
                                            "destination": "whatsapp", "image_url": "/api/files/1/a.png"},
                     targeting={"locations": ""})
    r = mock_chain(mock_http)
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 200
    assert form(r["campaign"].calls[0])["objective"] == "OUTCOME_ENGAGEMENT"
    adset = form(r["adset"].calls[0])
    assert adset["destination_type"] == "WHATSAPP" and adset["optimization_goal"] == "CONVERSATIONS"
    assert adset["targeting"]["geo_locations"] == {"countries": ["IN"]}
    cta = form(r["creative"].calls[0])["object_story_spec"]["link_data"]["call_to_action"]
    assert cta == {"type": "WHATSAPP_MESSAGE", "value": {"app_destination": "WHATSAPP"}}
    assert not r["form"].called and not r["subscribe"].called


def test_traffic_ad_needs_a_live_page(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client, objective="traffic", creative={"headline": "Hi", "image_url": "/api/files/1/a.png"})
    mock_chain(mock_http)
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 400 and "page" in out.json()["detail"]


def test_video_ad_waits_for_meta_then_carries_on(auth_client, db, mock_http, monkeypatch):
    monkeypatch.setattr(meta_ads, "VIDEO_WAIT_S", 0)
    setup_owner(db)
    c = new_campaign(auth_client, creative={"headline": "Tour", "text": "See the clinic", "cta": "Book",
                                            "video_url": "https://cdn.example.com/v.mp4"})
    r = mock_chain(mock_http)
    upload = mock_http.post(f"{ACT}/advideos").respond(json={"id": "V1"})
    status = mock_http.get(f"{GRAPH}/V1").respond(json={"status": {"video_status": "processing"}})
    mock_http.get(f"{GRAPH}/V1/thumbnails").respond(json={"data": [{"uri": "https://t/1.jpg"}, {"uri": "https://t/2.jpg", "is_preferred": True}]})
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 409 and "Launch again" in out.json()["detail"]
    assert form(upload.calls[0])["file_url"] == "https://cdn.example.com/v.mp4"

    status.respond(json={"status": {"video_status": "ready"}})
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 200
    assert upload.call_count == 1  # the same video, not uploaded twice
    video = form(r["creative"].calls[0])["object_story_spec"]["video_data"]
    assert video["video_id"] == "V1" and video["image_url"] == "https://t/2.jpg"
    assert video["call_to_action"]["value"] == {"lead_gen_form_id": "FORM9"}


def test_budget_change_after_launch_reaches_meta(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    mock_chain(mock_http)
    auth_client.post(f"/api/campaigns/{c['id']}/publish")
    route = mock_http.post(f"{GRAPH}/AS5").respond(json={"success": True})
    assert auth_client.patch(f"/api/campaigns/{c['id']}", json={"daily_budget": 800}).json()["daily_budget"] == 800
    assert form(route.calls[0])["daily_budget"] == 80000

    route.respond(400, json={"error": {"message": "Budget too low"}})
    out = auth_client.patch(f"/api/campaigns/{c['id']}", json={"daily_budget": 10})
    assert out.status_code == 502
    assert db.get(Campaign, c["id"]).daily_budget == 800


def test_needs_budget_and_media(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client, daily_budget=0)
    mock_chain(mock_http)
    assert "budget" in auth_client.post(f"/api/campaigns/{c['id']}/publish").json()["detail"]
    c = new_campaign(auth_client, creative={"headline": "No picture"})
    assert "picture or video" in auth_client.post(f"/api/campaigns/{c['id']}/publish").json()["detail"]


@pytest.mark.parametrize("cta,dest,kind", [("Book an appointment", "form", "BOOK_NOW"), ("Get a free quote", "form", "GET_QUOTE"),
                                           ("Book a free demo", "form", "BOOK_NOW"), ("Shop now", "form", "LEARN_MORE"),
                                           ("Shop now", "page", "SHOP_NOW"), ("", "page", "LEARN_MORE"),
                                           ("Claim my offer", "form", "GET_OFFER"), ("Send message", "whatsapp", "WHATSAPP_MESSAGE")])
def test_button_words_become_meta_buttons(cta, dest, kind):
    assert meta_ads.cta_type(cta, dest) == kind


def test_privacy_notice_page(client, auth_client, db):
    setup_owner(db)
    r = client.get("/s/sri-dental/privacy")
    assert r.status_code == 200 and "Sri Dental" in r.text and "STOP" in r.text and "+91 98450 12345" in r.text
    assert client.get("/s/nope/privacy").status_code == 404


def test_meta_login_is_swapped_for_the_long_lived_token(mock_http):
    from app.routers.integrations import _meta_long_lived
    mock_http.get(f"{GRAPH}/oauth/access_token").respond(json={"access_token": "LONG", "expires_in": 5184000})
    assert _meta_long_lived({"access_token": "SHORT"})["access_token"] == "LONG"
    mock_http.get(f"{GRAPH}/oauth/access_token").respond(400, json={})
    assert _meta_long_lived({"access_token": "SHORT"}) == {"access_token": "SHORT"}


# ---- lead outcomes back to Meta (Conversions API) ------------------------------------------------------------
def _lead(db, user, **kw):
    l = Lead(user_id=user.id, name="Ravi", phone=kw.pop("phone", "+919845011111"), source="meta", source_ref=kw.pop("ref", "7001"), **kw)
    db.add(l)
    db.commit()
    return l


def test_won_lead_reaches_meta_within_seconds_with_its_value(auth_client, db, mock_http):
    connect(db, "owner@example.com", "meta", {"access_token": "meta-tok"}, meta={"dataset_id": "555000111"})
    l = _lead(db, _owner(db), value=4500)
    route = mock_http.post(f"{GRAPH}/555000111/events").mock(return_value=httpx.Response(200, json={"events_received": 1}))
    assert auth_client.patch(f"/api/leads/{l.id}", json={"stage": "won"}).status_code == 200
    ev = json.loads(route.calls[0].request.content)["data"][0]
    assert ev["event_name"] == "Won" and ev["user_data"] == {"lead_id": 7001}
    assert ev["custom_data"] == {"event_source": "crm", "lead_event_source": "AIMVA", "value": 4500.0, "currency": "INR"}
    db.refresh(l)
    assert "Won" in l.synced["meta_events"]
    # Marked won again later, or the nightly run: Meta isn't told twice.
    auth_client.patch(f"/api/leads/{l.id}", json={"stage": "contacted"})
    auth_client.patch(f"/api/leads/{l.id}", json={"stage": "won"})
    lead_quality.send_quality(db, _owner(db))
    sent = [e["event_name"] for call in route.calls for e in json.loads(call.request.content)["data"]]
    assert sent.count("Won") == 1


def test_won_without_a_dataset_sends_nothing(auth_client, db, mock_http):
    connect(db, "owner@example.com", "meta", {"access_token": "meta-tok"})
    l = _lead(db, _owner(db))
    route = mock_http.post(url__regex=r".*/events").mock(return_value=httpx.Response(200, json={}))
    assert auth_client.patch(f"/api/leads/{l.id}", json={"stage": "won"}).status_code == 200
    assert not route.called


def test_won_is_retried_when_meta_fails(auth_client, db, mock_http):
    from app.models import Job
    connect(db, "owner@example.com", "meta", {"access_token": "meta-tok"}, meta={"dataset_id": "555000111"})
    l = _lead(db, _owner(db))
    mock_http.post(f"{GRAPH}/555000111/events").mock(return_value=httpx.Response(500, json={}))
    auth_client.patch(f"/api/leads/{l.id}", json={"stage": "won"})
    job = db.scalar(select(Job).where(Job.kind == "meta_won"))
    db.refresh(job)
    assert job.status == "pending" and job.attempts == 1


def test_junk_goes_to_meta_only_after_a_day(auth_client, db, mock_http):
    connect(db, "owner@example.com", "meta", {"access_token": "meta-tok"}, meta={"dataset_id": "555000111"})
    u = _owner(db)
    fresh = _lead(db, u, phone="9999999999", ref="7101")
    old = _lead(db, u, phone="1234567890", ref="7102", created_at=utcnow() - timedelta(hours=30))
    route = mock_http.post(f"{GRAPH}/555000111/events").mock(return_value=httpx.Response(200, json={}))
    assert lead_quality.send_quality(db, u) == 1
    data = json.loads(route.calls[0].request.content)["data"]
    assert [(e["event_name"], e["user_data"]["lead_id"]) for e in data] == [("Junk", 7102)]
    assert lead_quality.send_quality(db, u) == 0
    db.refresh(fresh)
    assert not (fresh.synced or {}).get("meta_events")


def test_sandbox_script_runs_the_same_publish(mock_http, monkeypatch, tmp_path, capsys):
    import sys
    from app.config import settings
    from scripts import meta_sandbox
    monkeypatch.setattr(settings, "meta_sandbox_token", "SANDBOX")
    monkeypatch.setattr(settings, "meta_sandbox_ad_account", "act_1")
    monkeypatch.setattr(settings, "meta_sandbox_page", "PG1")
    pic = tmp_path / "ad.png"
    pic.write_bytes(b"\x89PNG")
    r = mock_chain(mock_http, place={"key": "1035921", "name": "Hyderabad", "type": "city"})
    monkeypatch.setattr(sys, "argv", ["meta_sandbox.py", "--image", str(pic)])
    assert meta_sandbox.main() == 0
    out = capsys.readouterr().out
    assert "campaign_id  C77" in out and "form_id      FORM9" in out
    assert form(r["campaign"].calls[0])["access_token"] == "SANDBOX"
    assert form(r["form"].calls[0])["privacy_policy"]["url"] == "https://example.com/privacy"


def test_editing_or_restoring_the_form_keeps_the_live_ids(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    auth_client.patch(f"/api/campaigns/{c['id']}", json={"name": "Sri Dental · before launch"})  # a version without ids
    mock_chain(mock_http)
    auth_client.post(f"/api/campaigns/{c['id']}/publish")
    p = auth_client.patch(f"/api/campaigns/{c['id']}", json={"lead_form": {"fields": ["full_name"]}}).json()
    assert p["lead_form"]["form_id"] == "FORM9" and p["lead_form"]["meta"]["campaign_id"] == "C77"
    versions = auth_client.get(f"/api/versions/campaign/{c['id']}").json()
    before = next(v for v in versions if "form_id" not in ((v.get("data") or {}).get("lead_form") or auth_client.get(f"/api/versions/{v['id']}").json()["data"]["lead_form"]))
    r = auth_client.post(f"/api/versions/{before['id']}/restore").json()
    assert r["lead_form"]["form_id"] == "FORM9" and r["lead_form"]["meta"]["ad_id"] == "AD1"
