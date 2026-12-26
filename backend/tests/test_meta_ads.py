"""Real Meta publishing (campaign, ad set, picture/video, lead form, ad) and lead outcomes sent back to Meta.
Every Meta call is mocked: the shapes follow the Marketing API docs, checked live only in the sandbox (docs/META_ADS.md)."""
import json
from types import SimpleNamespace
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
        "account": m.get(ACT, params={"fields": "currency"}).respond(json={"id": "act_1", "currency": "INR"}),
        "account_check": m.get(ACT, params={"fields": "account_status,min_daily_budget"}).respond(
            json={"account_status": 1, "min_daily_budget": 10000}),
        "page": m.get(f"{GRAPH}/PG1").respond(json={"id": "PG1", "name": "Sri Dental", "access_token": "PAGE-TOK",
                                                    "instagram_business_account": {"id": "IG1"}}),
        "page_backed": m.get(f"{GRAPH}/PG1/page_backed_instagram_accounts").respond(json={"data": [{"id": "PBIA1"}]}),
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
    assert t["publisher_platforms"] == ["facebook", "instagram"]  # nothing picked: both, and nowhere else

    spec = form(r["creative"].calls[0])["object_story_spec"]
    assert spec["page_id"] == "PG1"
    assert spec["instagram_user_id"] == "IG1"  # the page's linked Instagram account
    ld = spec["link_data"]
    assert ld["image_hash"] == "HASH1" and ld["name"] == "Painless root canal" and ld["message"].startswith("Same-day appointments.\n\n#SriDental")
    assert ld["call_to_action"] == {"type": "SIGN_UP", "value": {"lead_gen_form_id": "FORM9"}}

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


def test_call_backs_turned_on_after_a_half_finished_launch_reach_the_form(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    r = mock_chain(mock_http)
    r["adset"].respond(400, json={"error": {"message": "Invalid"}})
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 502
    lf = auth_client.get("/api/campaigns").json()[0]["lead_form"]
    assert auth_client.patch(f"/api/campaigns/{c['id']}", json={"lead_form": {**lf, "call_back": True}}).status_code == 200

    r["adset"].respond(json={"id": "AS5"})
    r["form"].respond(json={"id": "FORM10"})
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 200, out.text
    # without the question on the form nobody can say yes, so nobody would ever be called
    assert "call_me" in [q.get("key") for q in form(r["form"].calls[-1])["questions"]]
    assert out.json()["lead_form"]["form_id"] == "FORM10"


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
    r["page"].respond(json={"id": "PG1", "access_token": "PAGE-TOK", "whatsapp_number": "+919845012345"})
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


@pytest.mark.parametrize("cta,dest,kind", [("Book an appointment", "form", "SIGN_UP"), ("Get a free quote", "form", "GET_QUOTE"),
                                           ("Book a free demo", "form", "SIGN_UP"), ("Book a visit", "page", "BOOK_NOW"), ("Shop now", "form", "LEARN_MORE"),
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
    # a launched ad's questions can't change (Meta wouldn't get them), but an edit that sends the form without ids keeps them
    assert auth_client.patch(f"/api/campaigns/{c['id']}", json={"lead_form": {"fields": ["full_name"]}}).status_code == 409
    p = auth_client.patch(f"/api/campaigns/{c['id']}", json={"lead_form": {"fields": ["full_name", "phone_number"]}}).json()
    assert p["lead_form"]["form_id"] == "FORM9" and p["lead_form"]["meta"]["campaign_id"] == "C77"
    versions = auth_client.get(f"/api/versions/campaign/{c['id']}").json()
    before = next(v for v in versions if "form_id" not in ((v.get("data") or {}).get("lead_form") or auth_client.get(f"/api/versions/{v['id']}").json()["data"]["lead_form"]))
    r = auth_client.post(f"/api/versions/{before['id']}/restore").json()
    assert r["lead_form"]["form_id"] == "FORM9" and r["lead_form"]["meta"]["ad_id"] == "AD1"


# ---- edge cases before live launch --------------------------------------------------------------------------
def _published(db, user, status="active", **lead_form):
    c = Campaign(user_id=user.id, platform="meta", name="Diwali", external_id="C9", status=status,
                 lead_form={"form_id": "F9", "meta": {"campaign_id": "C9"}, **lead_form})
    db.add(c)
    db.commit()
    return c


def test_form_language_comes_from_the_answers_not_the_english_labels(auth_client, db):
    from app import meta_leads
    u = _owner(db)
    item = {"id": "8801", "field_data": [
        {"name": "full_name", "values": ["Ravi"]}, {"name": "phone_number", "values": ["+919845011111"]},
        {"name": "what_would_you_like_to_know", "values": ["Enta"]}, {"name": "which_city_are_you_in", "values": ["Hyderabad"]},
        {"name": "preferred_time_to_call", "values": ["Evening"]}]}
    lead = meta_leads.import_lead(db, u.id, item, None)
    db.commit()
    assert lead.language == "te-Latn"
    assert "What would you like to know: Enta" in lead.message  # the owner still sees labelled answers


def test_poll_reads_past_a_page_the_webhook_already_started(auth_client, db, mock_http):
    from app import meta_leads
    u = _owner(db)
    c = _published(db, u)
    known = meta_leads.import_lead(db, u.id, {"id": "L3", "field_data": [{"name": "phone_number", "values": ["+919845000003"]}]}, c)
    db.commit()
    lead = lambda i: {"id": f"L{i}", "field_data": [{"name": "phone_number", "values": [f"+91984500000{i}"]}]}
    mock_http.get(f"{GRAPH}/F9/leads", params={"limit": "25"}).respond(json={"data": [lead(3), lead(2)], "paging": {"next": "https://graph.facebook.com/v21.0/F9/leads?after=X"}})
    mock_http.get("https://graph.facebook.com/v21.0/F9/leads?after=X").respond(json={"data": [lead(1)], "paging": {"next": "https://graph.facebook.com/v21.0/F9/leads?after=Y"}})
    last = mock_http.get("https://graph.facebook.com/v21.0/F9/leads?after=Y").respond(json={"data": [lead(1)]})
    assert meta_leads.import_form(db, c, "EAA") == 2  # L2 on page 1, L1 on page 2 (missed by the webhook)
    assert known.id and last.called  # page 2 had new leads, so page 3 was read; it was all known, so reading stopped


def test_recently_paused_forms_are_still_polled(auth_client, db, mock_http):
    from app import meta_leads
    u = _owner(db)
    connect(db, "owner@example.com", "meta", {"access_token": "EAA"})
    fresh = _published(db, u, status="paused")
    meta_leads.mark_paused(fresh)
    stale = Campaign(user_id=u.id, platform="meta", name="Old", external_id="C8", status="paused",
                     lead_form={"form_id": "F8", "meta": {"paused_at": (utcnow() - timedelta(hours=50)).isoformat()}})
    db.add(stale)
    db.commit()
    recent = mock_http.get(f"{GRAPH}/F9/leads").respond(json={"data": []})
    old = mock_http.get(f"{GRAPH}/F8/leads").respond(json={"data": []})
    meta_leads._last_poll = None
    meta_leads.poll_forms()
    assert recent.called and not old.called


def test_pausing_in_aimva_remembers_when(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    mock_chain(mock_http)
    auth_client.post(f"/api/campaigns/{c['id']}/publish")
    mock_http.post(f"{GRAPH}/C77").respond(json={"success": True})
    p = auth_client.patch(f"/api/campaigns/{c['id']}", json={"status": "paused"}).json()
    assert p["lead_form"]["meta"]["paused_at"]


def test_webhook_owner_is_found_in_the_database(auth_client, db):
    from app import meta_leads
    u = _owner(db)
    connect(db, "owner@example.com", "meta", {"access_token": "EAA"}, {"page_id": "PG7"})
    c = _published(db, u)
    assert meta_leads._owner_of(db, "F9", "") == (u.id, c.id)
    assert meta_leads._owner_of(db, "nope", "PG7") == (u.id, None)
    assert meta_leads._owner_of(db, "nope", "nope") == (None, None)


def test_whatsapp_ad_stops_before_anything_is_made_when_the_page_has_no_number(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client, creative={"headline": "Ask us", "cta": "Send message", "destination": "whatsapp",
                                            "image_url": "/api/files/1/a.png"}, targeting={"locations": ""})
    r = mock_chain(mock_http)  # the page answers without a whatsapp_number
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 400 and "Linked accounts" in out.json()["detail"]
    assert not r["image"].called and not r["campaign"].called


def test_whatsapp_refusal_from_meta_gives_the_same_steps(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client, creative={"headline": "Ask us", "cta": "Send message", "destination": "whatsapp",
                                            "image_url": "/api/files/1/a.png"}, targeting={"locations": ""})
    r = mock_chain(mock_http)
    r["page"].respond(json={"id": "PG1", "access_token": "PAGE-TOK", "whatsapp_number": "+919845012345"})
    r["adset"].respond(400, json={"error": {"message": "Invalid parameter", "error_user_msg": "The WhatsApp number isn't connected to this Page."}})
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 400 and "Linked accounts" in out.json()["detail"]


def test_real_estate_ads_are_a_housing_special_category(auth_client, db, mock_http):
    u = setup_owner(db)
    u.industry = "Real estate"
    db.commit()
    c = new_campaign(auth_client)  # 8 km, ages 25-55, interests
    r = mock_chain(mock_http)
    p = auth_client.post(f"/api/campaigns/{c['id']}/publish").json()
    camp = form(r["campaign"].calls[0])
    assert camp["special_ad_categories"] == ["HOUSING"] and camp["special_ad_category_country"] == ["IN"]
    t = form(r["adset"].calls[0])["targeting"]
    assert (t["age_min"], t["age_max"]) == (18, 65) and "flexible_spec" not in t
    assert t["geo_locations"]["cities"][0]["radius"] == 25
    assert not r["interest"].called
    assert any("18 to 65" in n for n in p["notes"]) and any("interest" in n for n in p["notes"])


@pytest.mark.parametrize("industry,chosen,want", [("Home loans and insurance", "", "FINANCIAL_PRODUCTS_SERVICES"),
                                                  ("Staffing and recruitment", "", "EMPLOYMENT"), ("Dental clinic", "", ""),
                                                  ("Real estate", "none", ""), ("Dental clinic", "housing", "HOUSING")])
def test_special_category_from_industry_or_choice(industry, chosen, want):
    c = Campaign(targeting={"special_category": chosen} if chosen else {})
    assert meta_ads.special_category(c, industry) == want


def test_special_category_refusal_says_what_to_do(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    r = mock_chain(mock_http)
    r["campaign"].respond(400, json={"error": {"message": "(#100) special_ad_categories: This ad must declare a Special Ad Category"}})
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 400 and "special category" in out.json()["detail"]


def _health_mocks(m, camp=None, ads=None, account=None):
    m.get(f"{GRAPH}/C9", params={"fields": "effective_status,issues_info"}).respond(json=camp or {"effective_status": "ACTIVE"})
    m.get(f"{GRAPH}/C9/ads").respond(json={"data": ads if ads is not None else [{"effective_status": "ACTIVE"}]})
    m.get(f"{GRAPH}/act_1").respond(json=account or {"account_status": 1})


@pytest.mark.parametrize("camp,ads,account,state", [
    (None, None, None, "ok"),
    (None, [{"effective_status": "PENDING_REVIEW"}], None, "in_review"),
    (None, [{"effective_status": "DISAPPROVED", "ad_review_feedback": {"global": {"Personal attributes": "Don't imply health conditions."}}}], None, "rejected"),
    (None, None, {"account_status": 3}, "payment"),
    (None, [{"effective_status": "PENDING_BILLING_INFO"}], None, "payment"),
    (None, None, {"account_status": 2}, "account_disabled"),
    ({"effective_status": "WITH_ISSUES", "issues_info": [{"error_summary": "Ad account has no funds"}]}, None, None, "issues"),
])
def test_status_sync_reads_meta(auth_client, db, mock_http, monkeypatch, camp, ads, account, state):
    from app import mailer, meta_health
    mails = []
    monkeypatch.setattr(mailer, "send_email", lambda to, subject, text, html="": mails.append((subject, text)) or True)
    connect(db, "owner@example.com", "meta", {"access_token": "EAA"}, {"ad_account_id": "act_1"})
    c = _published(db, _owner(db))
    _health_mocks(mock_http, camp, ads, account)
    h = meta_health.sync_status(db, c, "EAA")
    assert h["state"] == state
    assert bool(mails) == (state in meta_health.ALERT_STATES)
    if state == "rejected":
        assert "health conditions" in h["why"]
    meta_health.sync_status(db, c, "EAA")
    assert len(mails) <= 1  # told once, not every 30 minutes


def test_paused_in_ads_manager_shows_as_paused(auth_client, db, mock_http):
    from app import meta_health
    connect(db, "owner@example.com", "meta", {"access_token": "EAA"}, {"ad_account_id": "act_1"})
    c = _published(db, _owner(db))
    _health_mocks(mock_http, camp={"effective_status": "PAUSED"})
    meta_health.sync_status(db, c, "EAA")
    db.commit()
    assert c.status == "paused" and c.lead_form["meta"]["paused_at"]
    out = auth_client.get("/api/campaigns").json()[0]
    assert out["meta_health"]["state"] == "paused_on_meta"


def test_old_leads_outcomes_are_not_sent(auth_client, db, mock_http):
    connect(db, "owner@example.com", "meta", {"access_token": "meta-tok"}, meta={"dataset_id": "555000111"})
    l = _lead(db, _owner(db), created_at=utcnow() - timedelta(days=40))
    route = mock_http.post(url__regex=r".*/events").mock(return_value=httpx.Response(200, json={}))
    auth_client.patch(f"/api/leads/{l.id}", json={"stage": "won"})
    assert not route.called


def test_reconnect_reminder_ten_days_before_meta_expires(auth_client, db, monkeypatch):
    from app import mailer, meta_health
    mails = []
    monkeypatch.setattr(mailer, "send_email", lambda to, subject, text, html="": mails.append(subject) or True)
    integ = connect(db, "owner@example.com", "meta", {"access_token": "EAA", "expires_in": 60 * 86400})
    integ.connected_at = utcnow() - timedelta(days=52)  # 8 days left
    db.commit()
    meta_health._last_remind = None
    assert meta_health.remind_tokens() == 1 and "Reconnect Meta" in mails[0]
    meta_health._last_remind = None
    assert meta_health.remind_tokens() == 0  # once per connection

    integ = db.get(Integration, integ.id)
    db.refresh(integ)
    integ.connected_at = utcnow() - timedelta(days=5)  # reconnected: plenty of time, no reminder
    db.commit()
    meta_health._last_remind = None
    assert meta_health.remind_tokens() == 0


def test_sandbox_script_lists_pages_when_the_page_id_is_wrong(mock_http, monkeypatch, tmp_path, capsys):
    import sys
    from app.config import settings
    from scripts import meta_sandbox
    monkeypatch.setattr(settings, "meta_sandbox_token", "SANDBOX")
    monkeypatch.setattr(settings, "meta_sandbox_ad_account", "act_1")
    monkeypatch.setattr(settings, "meta_sandbox_page", "61596889985890")  # the address-bar profile id
    pic = tmp_path / "ad.png"
    pic.write_bytes(b"\x89PNG")
    mock_http.get(ACT, params={"fields": "currency"}).respond(json={"currency": "INR"})
    mock_http.get(ACT, params={"fields": "account_status,min_daily_budget"}).respond(json={"account_status": 1})
    mock_http.get(f"{GRAPH}/61596889985890").respond(400, json={"error": {"message": "Unsupported get request.", "code": 100}})
    mock_http.get(f"{GRAPH}/me/accounts").respond(json={"data": [{"id": "1421928364345978", "name": "AIMVA Demo"}]})
    monkeypatch.setattr(sys, "argv", ["meta_sandbox.py", "--image", str(pic)])
    assert meta_sandbox.main() == 1
    assert "1421928364345978  AIMVA Demo" in capsys.readouterr().out


def test_leadgen_terms_not_accepted_gives_link():
    r = httpx.Response(400, json={"error": {"message": "Invalid parameter", "code": 100, "error_subcode": 1815089,
                                             "error_user_title": "Terms of service not accepted",
                                             "error_user_msg": "You can't run lead ads until your Facebook Page accepts "
                                                               "Facebook's Lead Generation Terms of Service."}})
    e = meta_ads._fail(r, "audience and budget")
    assert "facebook.com/ads/leadgen/tos" in str(e) and e.status == 400


def test_no_payment_method_says_where_to_add_one():
    r = httpx.Response(400, json={"error": {"message": "Invalid parameter", "code": 100, "error_subcode": 1359188,
                                             "error_user_title": "No Payment Method",
                                             "error_user_msg": "Update payment method: Visit the Billing and payment "
                                                               "center to add a valid payment method."}})
    e = meta_ads._fail(r, "ad")
    assert "billing" in str(e).lower() and "Nothing has been spent" in str(e) and e.status == 400


# ---- ad leads are only rung with the person's own yes (TRAI) ----------------------------------------------------------
@pytest.mark.parametrize("call_back,answer,phone,rings", [
    (False, "Yes, call me", "+919845012345", False),  # owner hasn't turned call backs on
    (True, "", "+919845012345", False),               # the person didn't ask for a call
    (True, "No, WhatsApp is fine", "+919845012345", False),
    (True, "Yes, call me", "+919999999999", False),   # a number that can't be real
    (True, "Yes, call me", "+919845012345", True),
])
def test_ad_leads_are_called_only_when_they_said_yes(auth_client, db, monkeypatch, call_back, answer, phone, rings):
    from app import meta_leads
    called = []
    monkeypatch.setattr(meta_leads, "_call_back", lambda db, uid, lead, bg=None: called.append(lead.id))
    u = _owner(db)
    c = _published(db, u, call_back=call_back)
    fields = [{"name": "full_name", "values": ["Ravi"]}, {"name": "phone_number", "values": [phone]}]
    if answer:
        fields.append({"name": "call_me", "values": [answer]})
    meta_leads.import_lead(db, u.id, {"id": f"C{call_back}{answer}{phone}", "field_data": fields}, c)
    assert bool(called) is rings


def test_form_asks_for_the_call_only_when_call_backs_are_on():
    from types import SimpleNamespace
    from app import meta_ads
    sent = []
    acct = SimpleNamespace(page_id="P1", page_token="T", token="T", privacy_url="https://x.test/privacy")
    orig = meta_ads._call
    meta_ads._call = lambda method, path, token, what, data=None, **k: sent.append(data) or {"id": "F1"}
    try:
        for on in (False, True):
            c = SimpleNamespace(id=1, name="Diwali", lead_form={"call_back": on})
            meta_ads._form(c, acct, "https://x.test/s/clinic")
    finally:
        meta_ads._call = orig
    keys = [[q.get("key") for q in body["questions"]] for body in sent]
    assert "call_me" not in keys[0] and "call_me" in keys[1]


def test_widen_audience_is_opt_in_and_never_for_special():
    acct = SimpleNamespace(special="", notes=[], token="t")
    c = SimpleNamespace(targeting={"age_min": 25, "age_max": 40, "widen": True})
    t = meta_ads.targeting(c, acct)
    assert t["targeting_automation"] == {"advantage_audience": 1} and (t["age_min"], t["age_max"]) == (25, 65)
    acct.special = "housing"
    assert meta_ads.targeting(c, acct)["targeting_automation"] == {"advantage_audience": 0}


def test_several_pictures_and_headlines_make_one_dynamic_ad(auth_client, db, mock_http):
    setup_owner(db)
    base = new_campaign(auth_client)["creative"]
    c = new_campaign(auth_client, creative={**base, "images": ["/api/files/1/b.png"], "headlines": ["Root canal in one visit", "Painless root canal"]})
    r = mock_chain(mock_http)
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 200
    assert r["image"].call_count == 2  # the main picture and one more
    assert form(r["adset"].calls[0])["is_dynamic_creative"] is True
    body = form(r["creative"].calls[0])
    assert body["object_story_spec"] == {"page_id": "PG1", "instagram_user_id": "IG1"}
    feed = body["asset_feed_spec"]
    assert len(feed["images"]) == 2 and [t["text"] for t in feed["titles"]] == ["Painless root canal", "Root canal in one visit"]
    assert feed["call_to_actions"] == [{"type": "SIGN_UP", "value": {"lead_gen_form_id": "FORM9"}}]


def test_one_picture_and_headline_stays_a_plain_ad(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    r = mock_chain(mock_http)
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 200
    assert "asset_feed_spec" not in form(r["creative"].calls[0]) and "is_dynamic_creative" not in form(r["adset"].calls[0])


def test_results_per_headline_and_picture(mock_http):
    from app.routers.campaigns import variant_results
    mock_http.get(f"{GRAPH}/C9/insights", params={"breakdowns": "title_asset"}).respond(json={"data": [
        {"title_asset": {"text": "Painless root canal"}, "spend": "100", "impressions": "900", "clicks": "20",
         "actions": [{"action_type": "lead", "value": "1"}]},
        {"title_asset": {"text": "Root canal in one visit"}, "spend": "100", "impressions": "900", "clicks": "15",
         "actions": [{"action_type": "lead", "value": "4"}]}]})
    mock_http.get(f"{GRAPH}/C9/insights", params={"breakdowns": "image_asset"}).respond(json={"data": [
        {"image_asset": {"url": "https://x/a.png"}, "spend": "200", "impressions": "1800", "clicks": "35"}]})
    c = SimpleNamespace(external_id="C9", lead_form={"form_id": "F1"})
    variant_results(c, "tok")
    r = c.lead_form["variant_results"]
    assert c.lead_form["form_id"] == "F1"
    assert [h["text"] for h in r["headlines"]] == ["Root canal in one visit", "Painless root canal"] and r["headlines"][0]["leads"] == 4
    assert r["images"] == [{"url": "https://x/a.png", "spend": 200.0, "impressions": 1800, "clicks": 35, "leads": 0}]


def test_hashtags_go_on_the_ad_text(auth_client, db, mock_http):
    setup_owner(db)
    base = new_campaign(auth_client)["creative"]
    c = new_campaign(auth_client, creative={**base, "hashtags": ["#SriDental", "#KukatpallyDentist"]})
    r = mock_chain(mock_http)
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 200
    spec = form(r["creative"].calls[0])["object_story_spec"]
    assert spec["link_data"]["message"] == "Same-day appointments.\n\n#SriDental #KukatpallyDentist"


def test_genders_reach_meta_but_never_for_special_categories():
    c = SimpleNamespace(targeting={"genders": [2]})
    out = meta_ads.targeting(c, meta_ads.Account(token="t", ad_account="act_1", page_id="p"))
    assert out["genders"] == [2]
    special = meta_ads.Account(token="t", ad_account="act_1", page_id="p", special="HOUSING")
    assert "genders" not in meta_ads.targeting(c, special) and any("men or women" in n for n in special.notes)
    assert "genders" not in meta_ads.targeting(SimpleNamespace(targeting={}), meta_ads.Account(token="t", ad_account="act_1", page_id="p"))


# ---- where the ad shows (owner, 2026-12-21: "they should see it in their Ads Manager and on the social they wanted") ----
def test_instagram_only_reaches_meta_placements(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client, targeting={"locations": "Kukatpally, Hyderabad", "placements": ["instagram"]})
    r = mock_chain(mock_http)
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 200
    assert form(r["adset"].calls[0])["targeting"]["publisher_platforms"] == ["instagram"]
    assert form(r["creative"].calls[0])["object_story_spec"]["instagram_user_id"] == "IG1"
    assert form(r["campaign"].calls[0])["access_token"] == "EAA"  # made with the owner's own login...
    assert r["campaign"].calls[0].request.url.path.endswith("/act_1/campaigns")  # ...in their own ad account


def test_facebook_only_has_no_instagram_account(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client, targeting={"locations": "Kukatpally, Hyderabad", "placements": ["facebook", "tiktok"]})
    r = mock_chain(mock_http)
    assert auth_client.post(f"/api/campaigns/{c['id']}/publish").status_code == 200
    assert form(r["adset"].calls[0])["targeting"]["publisher_platforms"] == ["facebook"]
    assert "instagram_user_id" not in form(r["creative"].calls[0])["object_story_spec"]


def test_page_without_instagram_uses_its_page_backed_account(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    r = mock_chain(mock_http)
    r["page"].respond(json={"id": "PG1", "name": "Sri Dental", "access_token": "PAGE-TOK"})
    r["page_backed"].respond(json={"data": []})
    made = mock_http.post(f"{GRAPH}/PG1/page_backed_instagram_accounts").respond(json={"id": "PBIA7"})
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 200, out.text
    assert made.called and form(r["creative"].calls[0])["object_story_spec"]["instagram_user_id"] == "PBIA7"
    assert any("no Instagram account linked" in n for n in out.json()["notes"])


def test_instagram_account_refused_falls_back_to_the_page(auth_client, db, mock_http):
    setup_owner(db)
    c = new_campaign(auth_client)
    r = mock_chain(mock_http)
    r["creative"].side_effect = [
        httpx.Response(400, json={"error": {"message": "Invalid parameter", "error_user_msg": "The Instagram account isn't authorised for this ad account."}}),
        httpx.Response(200, json={"id": "CR3"})]
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 200, out.text
    assert "instagram_user_id" in form(r["creative"].calls[0])["object_story_spec"]
    assert "instagram_user_id" not in form(r["creative"].calls[1])["object_story_spec"]


def test_one_ad_account_is_used_without_asking(auth_client, db, mock_http):
    connect(db, "owner@example.com", "meta", {"access_token": "EAA"}, {"page_id": "PG1"})
    u = _owner(db)
    db.add(Site(user_id=u.id, name="Sri Dental", slug="sri-dental", brief={"business": "Sri Dental"}, html="<h1>x</h1>", published=True))
    db.commit()
    c = new_campaign(auth_client)
    accounts = mock_http.get(f"{GRAPH}/me/adaccounts").respond(json={"data": [
        {"id": "act_1", "name": "Sri Dental", "currency": "INR", "account_status": 1},
        {"id": "act_2", "name": "Old", "currency": "INR", "account_status": 101}]})
    mock_chain(mock_http)
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 200, out.text
    assert accounts.called
    integ = db.scalar(select(Integration).where(Integration.user_id == u.id, Integration.provider == "meta"))
    db.refresh(integ)
    assert integ.meta["ad_account_id"] == "act_1"


def test_several_ad_accounts_ask_the_owner(auth_client, db, mock_http):
    connect(db, "owner@example.com", "meta", {"access_token": "EAA"}, {"page_id": "PG1"})
    c = new_campaign(auth_client)
    mock_http.get(f"{GRAPH}/me/adaccounts").respond(json={"data": [
        {"id": "act_1", "currency": "INR", "account_status": 1}, {"id": "act_2", "currency": "INR", "account_status": 1}]})
    out = auth_client.post(f"/api/campaigns/{c['id']}/publish")
    assert out.status_code == 400 and "Choose the ad account" in out.json()["detail"]


@pytest.mark.parametrize("text,want", [
    ("Run an Instagram ad for our Diwali offer", ["instagram"]),
    ("₹300 a day, only on Facebook", ["facebook"]),
    ("Facebook and Instagram ad in Kukatpally", ["facebook", "instagram"]),
    ("run ads for my gym", []),
])
def test_placements_in_owner_words(text, want):
    from app.made import placements_in
    assert placements_in(text) == want


def test_change_where_the_ad_shows(auth_client, db):
    from app.made import change_campaign
    u = setup_owner(db)
    c = Campaign(user_id=u.id, platform="meta", name="Sri Dental", daily_budget=300, creative={"headline": "Hi", "text": "x"},
                 targeting={"placements": ["facebook", "instagram"]})
    db.add(c)
    db.flush()
    change_campaign(db, u, c, "only Instagram")
    assert c.targeting["placements"] == ["instagram"]
    change_campaign(db, u, c, "show it on Facebook too")
    assert c.targeting["placements"] == ["facebook", "instagram"]
