"""Something new for ads, pictures, videos and the call assistant (app/whats_new_uses.py): only what shows an old detail
is listed, looking changes nothing, and nothing is generated again."""
import pytest
from PIL import Image
from sqlalchemy import func, select

from app import whats_new, whats_new_uses as U
from app.models import Asset, Campaign, MadeVersion, UsageEvent, VoiceAgent
from app.routers import content, providers

from .test_whats_new import NEW, OLD, _known, _ws


@pytest.fixture(autouse=True)
def no_ai(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("no writer or engine may be used here")
    monkeypatch.setattr(providers, "writer", boom)
    monkeypatch.setattr("app.made._writer", boom)


def _finish(c, db, **facts):
    _known(db, phone=OLD)
    c.post("/api/new/start")
    r = c.post("/api/new/finish", json=facts)
    assert r.status_code == 200, r.text
    return r.json()


def _add(db, *rows):
    db.add_all(rows)
    db.commit()
    return [r.id for r in rows]


def _picture(db, text="Call 98765 43210", **params):
    from app import image_edit as IE
    uid = _ws(db).id
    url = "/api/files/" + content.save_media(uid, IE.png_bytes(Image.new("RGB", (400, 400), "#335577")), "image")
    layer = {**content.TextLayerIn(text=text).model_dump()}
    a = Asset(user_id=uid, kind="image", prompt="Villa at dusk", model="m", url=url,
              params={"text_layers": [layer], "text_plain_url": url, **params})
    return _add(db, a)[0]


def _ad(db, **over):
    creative = over.pop("creative", {"headline": "Get 10% OFF today", "text": f"Call {OLD}", "link": "https://x.example/p?aimva_c=1"})
    return _add(db, Campaign(user_id=_ws(db).id, platform="meta", name="Villas", creative=creative, daily_budget=300,
                             **{"lead_form": {"fields": ["full_name"]}, **over}))[0]


def test_only_things_showing_an_old_detail_are_listed(auth_client, db):
    ad, pic = _ad(db), _picture(db)
    _ad(db, creative={"headline": "Sea view villas", "text": "Come and see"})
    _picture(db, text="Sea view")
    painted = _add(db, Asset(user_id=_ws(db).id, kind="image", prompt="Poster saying 10% off", model="m", url="/api/files/x.png", params={}))[0]
    r = _finish(auth_client, db, phone=NEW, offer="Free visit")
    assert [a["id"] for a in r["ads"]] == [ad] and r["videos"] == [] and r["calls"] == []
    assert {p["id"]: p["by_hand"] for p in r["pictures"]} == {pic: False, painted: True}
    assert auth_client.post(f"/api/new/pictures/{painted}").status_code == 409


def test_nothing_is_listed_when_nothing_changed(auth_client, db):
    _ad(db)
    r = _finish(auth_client, db, phone=OLD)
    assert r["changes"] == [] and r["ads"] == []


def test_draft_ad_changes_only_on_yes_and_goes_back(auth_client, db):
    ad = _ad(db)
    _finish(auth_client, db, phone=NEW, offer="Free visit")
    seen = auth_client.post(f"/api/new/ads/{ad}").json()
    assert {x["what"]: x["new"] for x in seen["lines"]} == {"Headline": "Get FREE VISIT today", "Text": "Call +91 98480 22077"}
    db.expire_all()
    assert db.get(Campaign, ad).creative["headline"] == "Get 10% OFF today"
    used = auth_client.post(f"/api/new/ads/{ad}/use").json()
    db.expire_all()
    c = db.get(Campaign, ad)
    assert "9848022077" in whats_new._digits(c.creative["text"]) and "10%" not in c.creative["headline"]
    assert auth_client.post(f"/api/versions/{used['back']}/restore").status_code == 200
    db.expire_all()
    assert db.get(Campaign, ad).creative["headline"] == "Get 10% OFF today"


def test_what_needs_the_owners_hand_is_said(auth_client, db):
    _add(db, Asset(user_id=_ws(db).id, kind="image", prompt="Poster saying 10% off", model="m", url="/api/files/x.png", params={}))
    ad = _ad(db, creative={"headline": "Our villas", "text": "See them", "image_url": "/api/files/x.png"})
    ws = _ws(db)
    ws.onboarding_answers = {**ws.onboarding_answers, "profile": {"phone": OLD}, "confirmed_facts": {"offer": "10% off", "services": ["Villas"]}}
    db.commit()
    auth_client.post("/api/new/start")
    auth_client.post("/api/new/finish", json={"offer": "Free visit", "services": ["Plots"]})
    r = auth_client.post(f"/api/new/ads/{ad}").json()
    assert r["left"] == ["Villas"] and r["painted"] and r["same"]


def test_launched_ad_is_left_alone_and_gets_a_draft_that_cannot_touch_it(auth_client, db):
    ad = _ad(db, status="active", external_id="123", lead_form={"fields": ["full_name"], "form_id": "9", "meta": {"ad_id": "7"}})
    _finish(auth_client, db, phone=NEW)
    before = dict(db.get(Campaign, ad).creative)
    draft = auth_client.post(f"/api/new/ads/{ad}/use").json()["draft"]
    db.expire_all()
    old, new = db.get(Campaign, ad), db.get(Campaign, draft)
    assert old.creative == before and old.status == "active" and old.external_id == "123"
    assert new.status == "draft" and not new.external_id and new.lead_form == {"fields": ["full_name"]}
    assert new.creative["link"].endswith(f"aimva_c={draft}") and new.daily_budget == 300


def test_picture_gets_a_new_copy_once_and_the_ad_takes_it(auth_client, db):
    pic = _picture(db)
    url = db.get(Asset, pic).url
    ad = _ad(db, creative={"headline": "Villas", "text": "See them", "image_url": url})
    r = _finish(auth_client, db, phone=NEW)
    assert [a["id"] for a in r["ads"]] == [ad]  # only its picture shows the old number
    a, b = (auth_client.post(f"/api/new/pictures/{pic}").json() for _ in range(2))
    assert a["id"] == b["id"] != pic and a["media"]["old"] == url
    db.expire_all()
    fresh = db.get(Asset, a["id"])
    assert whats_new._digits(fresh.params["text_layers"][0]["text"]) == "9848022077" and db.get(Asset, pic).url == url
    assert auth_client.post(f"/api/new/ads/{ad}").json()["media"]["new"] == fresh.url
    auth_client.post(f"/api/new/ads/{ad}/use")
    db.expire_all()
    assert db.get(Campaign, ad).creative["image_url"] == fresh.url
    assert not db.scalar(select(func.count(UsageEvent.id)))  # setting words again uses nothing from the plan


def test_video_words_are_set_on_a_copy(auth_client, db, monkeypatch):
    uid = _ws(db).id
    vid = _add(db, Asset(user_id=uid, kind="video", prompt="Tour", model="m", url="/api/files/old.mp4", params={
        "words_plan": {"words": "Flat 10% off", "button": "Call now"}, "text_plain_url": "/api/files/plain.mp4", "request": "slower", "job": {}}))[0]
    asked = []
    monkeypatch.setattr(content, "_asset_bytes", lambda a: a.url.encode())
    monkeypatch.setattr(content, "save_media", lambda *a: "new.mp4")
    monkeypatch.setattr("app.video_text.typeset", lambda raw, words, button, *a: asked.append((raw, words, button)) or (b"mp4", [{"text": words}]))
    assert [v["id"] for v in _finish(auth_client, db, offer="Free visit")["videos"]] == [vid]
    r = auth_client.post(f"/api/new/videos/{vid}").json()
    assert asked == [(b"/api/files/plain.mp4", "Flat Free visit", "Call now")]
    db.expire_all()
    old, new = db.get(Asset, vid), db.get(Asset, r["id"])
    assert old.url == "/api/files/old.mp4" and new.url == "/api/files/new.mp4"
    assert new.params["parent"] == vid and "request" not in new.params and "job" not in new.params


def test_call_assistant_learns_the_details_on_yes_and_goes_back(auth_client, db):
    aid = _add(db, VoiceAgent(user_id=_ws(db).id, name="Asha", greeting="Hi! We have 10% off.", instructions="Be brief.",
                              questions=["Your name?"], handoff_number=OLD, call_types={"inbound": {"opener": "10% off, how can I help?"}}))[0]
    assert _finish(auth_client, db, phone=NEW, offer="Free visit")["calls"][0]["id"] == aid
    lines = {x["what"]: x["new"] for x in auth_client.post(f"/api/new/calls/{aid}").json()["lines"]}
    assert lines["First words"] == "Hi! We have Free visit." and lines["Tells callers your offer"] == "Free visit"
    assert "How it talks" not in lines
    db.expire_all()
    assert db.get(VoiceAgent, aid).greeting == "Hi! We have 10% off."
    back = auth_client.post(f"/api/new/calls/{aid}/use").json()["back"]
    db.expire_all()
    a = db.get(VoiceAgent, aid)
    assert whats_new._digits(a.handoff_number) == "9848022077" and a.call_types["inbound"]["opener"].startswith("Free visit")
    assert a.instructions.startswith("Be brief.") and "offer: Free visit" in a.instructions
    auth_client.post(f"/api/new/calls/{aid}/use")
    db.expire_all()
    assert db.get(VoiceAgent, aid).instructions.count(U.LATEST) == 1  # a second time replaces the line
    auth_client.post(f"/api/versions/{back}/restore")
    db.expire_all()
    assert db.get(VoiceAgent, aid).instructions == "Be brief." and db.get(VoiceAgent, aid).handoff_number == OLD


def test_another_project_and_unchanged_details_are_refused(auth_client, other_client, db):
    ad, pic = _ad(db), _picture(db)
    assert auth_client.post(f"/api/new/ads/{ad}").status_code == 400
    _finish(auth_client, db, phone=NEW)
    for path in (f"ads/{ad}", f"ads/{ad}/use", f"pictures/{pic}"):
        assert other_client.post(f"/api/new/{path}").status_code == 404
    assert auth_client.post(f"/api/new/videos/{pic}").status_code == 404
    assert not db.scalar(select(func.count(MadeVersion.id)))


def test_words_are_swapped_whole():
    ch = {"price_from": {"old": "Rs 500", "new": "Rs 600"}, "business": {"old": "Rose", "new": "Rose Homes"},
          "services": {"old": ["Villas", "Plots"], "new": ["Plots"]}}
    assert U.put_in("Rs 500 now, not Rs 5000 or Rs 500.50", ch)[0] == "Rs 600 now, not Rs 5000 or Rs 500.50"
    assert U.put_in(["ROSE", "Rose Homes", "Rosewood"], ch) == (["ROSE HOMES", "Rose Homes", "Rosewood"], True)
    assert U.put_in("Rose Homes", ch)[1] is False
    assert U.put_in("https://x.example/Rose", ch)[1] is False
    assert U.dropped({"a": ["Our villas"]}, ch) == ["Villas"]
