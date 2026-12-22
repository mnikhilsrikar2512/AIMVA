from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx
from sqlalchemy import select

from app.config import settings
from app.models import Integration, utcnow
from app.routers.integrations import oauth_access_token
from app.security import decrypt_json

from .helpers import connect


def test_lists_every_provider_disconnected(auth_client):
    rows = {r["provider"]: r for r in auth_client.get("/api/integrations").json()}
    assert {"meta", "google", "linkedin", "microsoft", "fal", "whatsapp", "twilio", "netlify", "vercel"} <= set(rows)
    assert not any(r["connected"] for r in rows.values())
    assert rows["meta"]["app_configured"] is False  # no META_APP_ID in test env
    assert rows["fal"]["type"] == "api_key" and rows["fal"]["fields"] == ["api_key"]


def test_save_api_key_encrypts_and_never_returns_secret(auth_client, db):
    r = auth_client.post("/api/integrations/whatsapp/key", json={"values": {"access_token": "EAAG-secret", "phone_number_id": "PN1"}})
    assert r.status_code == 200
    row = next(i for i in auth_client.get("/api/integrations").json() if i["provider"] == "whatsapp")
    assert row["connected"] and row["meta"] == {"phone_number_id": "PN1"}
    assert "EAAG-secret" not in str(auth_client.get("/api/integrations").json())
    stored = db.scalar(select(Integration))
    assert "EAAG-secret" not in stored.secret
    assert decrypt_json(stored.secret) == {"access_token": "EAAG-secret"}


def test_save_key_validates_fields_and_provider(auth_client):
    assert auth_client.post("/api/integrations/twilio/key", json={"values": {"account_sid": "AC1"}}).status_code == 400
    assert auth_client.post("/api/integrations/nope/key", json={"values": {}}).status_code == 404


def test_reconnect_replaces_instead_of_duplicating(auth_client, db):
    for k in ("one", "two"):
        auth_client.post("/api/integrations/fal/key", json={"values": {"api_key": k}})
    rows = db.scalars(select(Integration)).all()
    assert len(rows) == 1 and decrypt_json(rows[0].secret) == {"api_key": "two"}


def test_oauth_refuses_when_app_not_configured(auth_client):
    r = auth_client.get("/api/integrations/meta/connect")
    assert r.status_code == 400 and "isn't switched on yet" in r.json()["detail"] and ".env" not in r.json()["detail"]


def test_oauth_full_flow(auth_client, mock_http, monkeypatch, db):
    monkeypatch.setattr(settings, "google_client_id", "gid")
    monkeypatch.setattr(settings, "google_client_secret", "gsecret")
    url = auth_client.get("/api/integrations/google/connect", params={"want": "sheets"}).json()["url"]
    q = parse_qs(urlparse(url).query)
    assert url.startswith("https://accounts.google.com/") and q["client_id"] == ["gid"]
    assert q["redirect_uri"] == ["http://testserver/api/integrations/google/callback"]
    assert q["access_type"] == ["offline"]
    assert q["scope"] == ["openid email https://www.googleapis.com/auth/drive.file"]  # narrow: only files AIMVA made

    token_route = mock_http.post("https://oauth2.googleapis.com/token").respond(
        json={"access_token": "ya29", "refresh_token": "1//r", "expires_in": 3600,
              "scope": "openid https://www.googleapis.com/auth/drive.file https://www.googleapis.com/auth/userinfo.email"})
    r = auth_client.get("/api/integrations/google/callback", params={"code": "abc", "state": q["state"][0]},
                        follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"].endswith("connected=google_sheets")
    assert token_route.called
    assert b"client_secret=gsecret" in token_route.calls[0].request.content
    assert decrypt_json(db.scalar(select(Integration)).secret)["access_token"] == "ya29"


def test_oauth_callback_rejects_bad_state(client):
    r = client.get("/api/integrations/google/callback", params={"code": "x", "state": "forged"}, follow_redirects=False)
    assert "error=invalid_state" in r.headers["location"]
    r = client.get("/api/integrations/google/callback", params={"error": "access_denied"}, follow_redirects=False)
    assert "error=access_denied" in r.headers["location"]


def test_oauth_state_for_one_provider_cannot_complete_another(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "gid")
    state = parse_qs(urlparse(auth_client.get("/api/integrations/google/connect").json()["url"]).query)["state"][0]
    r = auth_client.get("/api/integrations/meta/callback", params={"code": "x", "state": state}, follow_redirects=False)
    assert "error=invalid_state" in r.headers["location"]


def test_expired_oauth_token_is_refreshed(auth_client, db, mock_http, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "gid")
    integ = connect(db, "owner@example.com", "google", {"access_token": "old", "refresh_token": "r1", "expires_in": 3600})
    integ.connected_at = utcnow() - timedelta(hours=2)
    db.commit()
    mock_http.post("https://oauth2.googleapis.com/token").respond(json={"access_token": "fresh", "expires_in": 3600})
    assert oauth_access_token(db, integ.user_id, "google") == "fresh"
    db.refresh(integ)
    assert decrypt_json(integ.secret)["refresh_token"] == "r1"  # kept across refresh


def test_update_meta_and_disconnect(auth_client, db):
    assert auth_client.patch("/api/integrations/google/meta", json={"meta": {"sheet_id": "S"}}).status_code == 400
    connect(db, "owner@example.com", "google", {"access_token": "t"})
    r = auth_client.patch("/api/integrations/google/meta", json={"meta": {"sheet_id": "S", "auto_sync": True}})
    assert r.json()["meta"] == {"sheet_id": "S", "auto_sync": True}
    assert auth_client.delete("/api/integrations/google").status_code == 200
    assert db.scalar(select(Integration)) is None


def test_integrations_are_per_user(auth_client, other_client):
    auth_client.post("/api/integrations/fal/key", json={"values": {"api_key": "k"}})
    assert "fal" not in {i["provider"] for i in other_client.get("/api/integrations").json()}  # platform engines: owner only
    other_client.delete("/api/integrations/fal")
    assert next(i for i in auth_client.get("/api/integrations").json() if i["provider"] == "fal")["connected"]


import pytest


@pytest.mark.real_verify
def test_fal_key_is_verified_before_saving(auth_client, mock_http):
    route = mock_http.get(url__startswith="https://queue.fal.run/").mock(side_effect=[
        httpx.Response(401, json={"detail": "Authentication is required"}),
        httpx.Response(404, json={"status": "NOT_FOUND"}),
    ])
    bad = auth_client.post("/api/integrations/fal/key", json={"values": {"api_key": "only-part-of-a-key"}})
    assert bad.status_code == 400 and "contain a colon" in bad.json()["detail"]
    assert not next(i for i in auth_client.get("/api/integrations").json() if i["provider"] == "fal")["connected"]
    good = auth_client.post("/api/integrations/fal/key", json={"values": {"api_key": "abc-123:secret456"}})
    assert good.status_code == 200 and route.calls[1].request.headers["authorization"] == "Key abc-123:secret456"


@pytest.mark.real_verify
def test_key_saved_when_provider_unreachable(auth_client, mock_http):
    mock_http.get(url__startswith="https://queue.fal.run/").mock(side_effect=httpx.ConnectError("offline"))
    assert auth_client.post("/api/integrations/fal/key", json={"values": {"api_key": "a:b"}}).status_code == 200


def test_fal_hint_exposed(auth_client):
    fal = next(i for i in auth_client.get("/api/integrations").json() if i["provider"] == "fal")
    assert "colon" in fal["hints"]["api_key"]


def test_oauth_callback_must_finish_in_the_browser_that_started_it(auth_client, other_client, mock_http, monkeypatch, db):
    """Regression: the state carried the starter's user id and the callback trusted it from any browser, so a victim
    opening someone else's connect link linked their ad account into the other person's AIMVA login."""
    monkeypatch.setattr(settings, "google_client_id", "gid")
    monkeypatch.setattr(settings, "google_client_secret", "gsecret")
    state = parse_qs(urlparse(auth_client.get("/api/integrations/google/connect", params={"want": "sheets"}).json()["url"]).query)["state"][0]
    token_route = mock_http.post("https://oauth2.googleapis.com/token").respond(json={"access_token": "victim", "scope": "openid https://www.googleapis.com/auth/drive.file"})
    r = other_client.get("/api/integrations/google/callback", params={"code": "abc", "state": state}, follow_redirects=False)
    assert "error=invalid_state" in r.headers["location"]
    assert not token_route.called and db.scalar(select(Integration)) is None
    # The browser that started it still finishes, and the nonce can't be replayed afterwards.
    r = auth_client.get("/api/integrations/google/callback", params={"code": "abc", "state": state}, follow_redirects=False)
    assert r.headers["location"].endswith("connected=google_sheets")
    r = auth_client.get("/api/integrations/google/callback", params={"code": "abc", "state": state}, follow_redirects=False)
    assert "error=invalid_state" in r.headers["location"]


def test_meta_connect_picks_the_one_usable_ad_account(auth_client, db, mock_http, monkeypatch):
    monkeypatch.setattr(settings, "meta_app_id", "mid")
    monkeypatch.setattr(settings, "meta_app_secret", "msecret")
    from app import page_setup
    monkeypatch.setattr(page_setup, "queue", lambda *a, **k: None)
    state = parse_qs(urlparse(auth_client.get("/api/integrations/meta/connect").json()["url"]).query)["state"][0]
    g = settings.meta_graph
    mock_http.post(f"{g}/oauth/access_token").respond(json={"access_token": "short"})
    mock_http.get(f"{g}/oauth/access_token").respond(json={"access_token": "long"})
    mock_http.get(f"{g}/me/adaccounts").respond(json={"data": [
        {"id": "act_9", "name": "Shop", "currency": "INR", "account_status": 1},
        {"id": "act_8", "name": "Old dollars", "currency": "USD", "account_status": 1}]})
    r = auth_client.get("/api/integrations/meta/callback", params={"code": "x", "state": state}, follow_redirects=False)
    assert r.headers["location"].endswith("connected=meta")
    integ = db.scalar(select(Integration).where(Integration.provider == "meta"))
    db.refresh(integ)
    assert integ.meta["ad_account_id"] == "act_9" and integ.meta["currency"] == "INR"


# ---- one pop-up Meta setup (Facebook Login for Business) ------------------------------------------------------
def _flfb(monkeypatch):
    monkeypatch.setattr(settings, "meta_app_id", "mid")
    monkeypatch.setattr(settings, "meta_app_secret", "msecret")
    monkeypatch.setattr(settings, "meta_login_config_id", "CFG1")


def test_meta_connect_uses_login_for_business_when_config_is_set(auth_client, monkeypatch):
    _flfb(monkeypatch)
    q = parse_qs(urlparse(auth_client.get("/api/integrations/meta/connect").json()["url"]).query)
    assert q["config_id"] == ["CFG1"] and q["override_default_response_type"] == ["true"]
    assert "scope" not in q  # the configuration holds the permissions
    row = next(r for r in auth_client.get("/api/integrations").json() if r["provider"] == "meta")
    assert row["one_popup"] is True


def test_meta_connect_falls_back_to_ordinary_login_without_config(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "meta_app_id", "mid")
    monkeypatch.setattr(settings, "meta_app_secret", "msecret")
    monkeypatch.setattr(settings, "meta_login_config_id", "")
    q = parse_qs(urlparse(auth_client.get("/api/integrations/meta/connect").json()["url"]).query)
    assert "config_id" not in q and "ads_management" in q["scope"][0]


def _callback(auth_client, mock_http, token="BISU"):
    state = parse_qs(urlparse(auth_client.get("/api/integrations/meta/connect").json()["url"]).query)["state"][0]
    g = settings.meta_graph
    mock_http.post(f"{g}/oauth/access_token").respond(json={"access_token": token, "token_type": "bearer"})
    swap = mock_http.get(f"{g}/oauth/access_token").respond(json={"access_token": "long", "expires_in": 5184000})
    return state, swap


def test_one_popup_makes_inr_ad_account_and_pixel_with_a_key_that_doesnt_expire(auth_client, db, mock_http, monkeypatch):
    _flfb(monkeypatch)
    from app import meta_setup, page_setup
    pages_queued = []
    monkeypatch.setattr(page_setup, "queue", lambda db, uid, pid, bg=None: pages_queued.append(pid))
    state, swap = _callback(auth_client, mock_http)
    g = settings.meta_graph
    mock_http.get(f"{g}/me", params={"fields": "id,name,client_business_id"}).respond(
        json={"id": "SU1", "name": "AIMVA system user", "client_business_id": "B77"})
    mock_http.get(f"{g}/B77").respond(json={"id": "B77", "name": "Sri Dental"})
    new = {"id": "act_55", "currency": "INR", "account_status": 1}
    mock_http.get(f"{g}/me/adaccounts").mock(side_effect=[httpx.Response(200, json={"data": []})] +
                                            [httpx.Response(200, json={"data": [new]})] * 5)
    made = mock_http.post(f"{g}/B77/adaccount").respond(json={"id": "act_55", "account_id": "55"})
    assigned = mock_http.post(f"{g}/act_55/assigned_users").respond(json={"success": True})
    mock_http.get(f"{g}/act_55").respond(json={"timezone_name": "Asia/Kolkata", "currency": "INR"})
    mock_http.get(f"{g}/act_55/adspixels").respond(json={"data": []})
    pixel = mock_http.post(f"{g}/act_55/adspixels").respond(json={"id": "9988776655"})
    r = auth_client.get("/api/integrations/meta/callback", params={"code": "x", "state": state}, follow_redirects=False)
    assert r.headers["location"].endswith("connected=meta")
    assert not swap.called  # a business key isn't swapped for a 60-day one
    integ = db.scalar(select(Integration).where(Integration.provider == "meta"))
    db.refresh(integ)
    meta_setup.setup(db, integ.user_id)  # the job already ran after the callback; running it again changes nothing
    db.refresh(integ)
    assert made.call_count == 1 and pixel.call_count == 1
    body = dict(parse_qs(made.calls[0].request.content.decode()))
    assert body["currency"] == ["INR"] and body["timezone_id"] == ["71"] and body["end_advertiser"] == ["B77"]
    assert assigned.called and pixel.called
    m = integ.meta
    assert m["business_id"] == "B77" and m["token_kind"] == "system_user" and m["system_user_id"] == "SU1"
    assert m["ad_account_id"] == "act_55" and m["ad_account_created"] and m["dataset_id"] == "9988776655"
    assert m["setup_done_at"] and "setup_problem" not in m
    assert set(pages_queued) == {"auto"}
    from app.meta_health import expires_at
    assert expires_at(integ) is None  # no reconnect reminder for a key that doesn't expire
    # The browser can't overwrite what AIMVA set from Meta.
    assert auth_client.patch("/api/integrations/meta/meta", json={"meta": {"business_id": "1"}}).status_code == 400


def test_one_popup_picks_existing_rupee_account_and_pixel(db, auth_client, mock_http, monkeypatch):
    _flfb(monkeypatch)
    from app import meta_setup, page_setup
    monkeypatch.setattr(page_setup, "queue", lambda *a, **k: None)
    state, _ = _callback(auth_client, mock_http)
    g = settings.meta_graph
    mock_http.get(f"{g}/me", params={"fields": "id,name,client_business_id"}).respond(json={"id": "SU1", "client_business_id": "B1"})
    mock_http.get(f"{g}/B1").respond(json={"id": "B1", "name": "Cafe"})
    mock_http.get(f"{g}/me/adaccounts").respond(json={"data": [
        {"id": "act_1", "currency": "INR", "account_status": 1}, {"id": "act_2", "currency": "USD", "account_status": 1}]})
    made = mock_http.post(f"{g}/B1/adaccount")
    mock_http.get(f"{g}/act_1/adspixels").respond(json={"data": [{"id": "1234567", "name": "Cafe pixel"}]})
    newpix = mock_http.post(f"{g}/act_1/adspixels")
    auth_client.get("/api/integrations/meta/callback", params={"code": "x", "state": state}, follow_redirects=False)
    integ = db.scalar(select(Integration).where(Integration.provider == "meta"))
    meta_setup.setup(db, integ.user_id)
    db.refresh(integ)
    assert integ.meta["ad_account_id"] == "act_1" and integ.meta["dataset_id"] == "1234567"
    assert not made.called and not newpix.called and not integ.meta.get("ad_account_created")


def test_one_popup_never_touches_a_blocked_business(db, auth_client, mock_http, monkeypatch):
    _flfb(monkeypatch)
    from app import meta_setup, page_setup
    monkeypatch.setattr(page_setup, "queue", lambda *a, **k: None)
    state, _ = _callback(auth_client, mock_http)
    g = settings.meta_graph
    mock_http.get(f"{g}/me", params={"fields": "id,name,client_business_id"}).respond(json={"id": "SU1", "client_business_id": "B9"})
    mock_http.get(f"{g}/B9").respond(json={"id": "B9", "name": "PlanoraHub Pvt Ltd"})
    listed = mock_http.get(f"{g}/me/adaccounts")
    made = mock_http.post(f"{g}/B9/adaccount")
    auth_client.get("/api/integrations/meta/callback", params={"code": "x", "state": state}, follow_redirects=False)
    integ = db.scalar(select(Integration).where(Integration.provider == "meta"))  # the job ran after the callback
    db.refresh(integ)
    assert meta_setup.setup(db, integ.user_id) == {"skipped": "not connected"}  # the key is gone
    assert not listed.called and not made.called
    assert integ.secret == "" and "business_id" not in integ.meta and integ.meta["blocked_business"]
    ready = auth_client.get("/api/campaigns/meta/ready").json()
    assert ready["connected"] is False and "different business" in ready["problem"]
    row = next(r for r in auth_client.get("/api/integrations").json() if r["provider"] == "meta")
    assert row["connected"] is False


def test_planorahub_is_always_blocked(monkeypatch):
    from app import meta_setup
    assert "planorahub" in settings.meta_blocked_businesses
    assert meta_setup.blocked("", "Planorahub") and meta_setup.blocked("", "planorahub studio")
    assert not meta_setup.blocked("B1", "Sri Dental")


def test_ready_shows_lead_terms_and_payment_links(db, auth_client, mock_http, monkeypatch):
    _flfb(monkeypatch)
    from app.security import encrypt_json
    integ = db.scalar(select(Integration).where(Integration.provider == "meta"))
    from app.models import User
    user = db.scalar(select(User))
    db.add(Integration(user_id=user.id, provider="meta", secret=encrypt_json({"access_token": "BISU"}), connected_at=utcnow(),
                       meta={"ad_account_id": "act_5", "page_id": "P1", "page_name": "Sri Dental", "business_id": "777",
                             "token_kind": "system_user", "setup_done_at": "x"}))
    db.commit()
    g = settings.meta_graph
    mock_http.get(f"{g}/act_5").respond(json={})
    mock_http.get(f"{g}/P1", params={"fields": "access_token"}).respond(json={"access_token": "PT"})
    mock_http.get(f"{g}/P1", params={"fields": "leadgen_tos_accepted"}).respond(json={"leadgen_tos_accepted": False})
    r = auth_client.get("/api/campaigns/meta/ready").json()
    assert r["lead_terms"] is False and r["lead_terms_url"].endswith("page_id=P1")
    assert r["payment"] is False and r["billing_url"].endswith("asset_id=5&business_id=777")
    assert r["setting_up"] is False
