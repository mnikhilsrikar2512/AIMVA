"""One-tap WhatsApp connect (Meta Embedded Signup): dormant until configured, then code -> working number."""
import httpx
import pytest
from sqlalchemy import select

from app.config import settings
from app.models import Integration
from app.security import decrypt_json

from .helpers import connect

G = settings.meta_graph
PN, WABA = "1100223344", "5566778899"


@pytest.fixture
def one_tap(monkeypatch):
    monkeypatch.setattr(settings, "meta_app_id", "app1")
    monkeypatch.setattr(settings, "meta_app_secret", "appsecret")
    monkeypatch.setattr(settings, "meta_wa_config_id", "cfg1")


def _meta(mock_http, register_status=200):
    mock_http.get(f"{G}/oauth/access_token").respond(200, json={"access_token": "BIZ-TOKEN"})
    mock_http.get(f"{G}/{PN}").respond(200, json={"display_phone_number": "+91 98765 43210", "verified_name": "Asha Salon"})
    subs = mock_http.post(f"{G}/{WABA}/subscribed_apps").respond(200, json={"success": True})
    reg = mock_http.post(f"{G}/{PN}/register").respond(register_status, json={"success": register_status < 400})
    return subs, reg


def _finish(client, **kw):
    return client.post("/api/integrations/whatsapp/one-tap",
                       json={"code": "CODE123", "phone_number_id": PN, "waba_id": WABA, **kw})


def test_dormant_until_configured(auth_client):
    assert auth_client.get("/api/integrations/whatsapp/one-tap").json() == {"available": False}
    row = next(i for i in auth_client.get("/api/integrations").json() if i["provider"] == "whatsapp")
    assert row["one_tap"] is False
    r = _finish(auth_client)
    assert r.status_code == 400 and "isn't switched on yet" in r.json()["detail"]


def test_config_has_nothing_secret(auth_client, one_tap):
    c = auth_client.get("/api/integrations/whatsapp/one-tap").json()
    assert c["available"] and c["app_id"] == "app1" and c["config_id"] == "cfg1"
    assert "appsecret" not in str(c)


def test_finish_connects_number(auth_client, one_tap, mock_http, db):
    subs, reg = _meta(mock_http)
    r = _finish(auth_client)
    assert r.status_code == 200 and r.json() == {"ok": True, "number": "+91 98765 43210", "name": "Asha Salon"}
    assert subs.called and reg.called
    assert mock_http.calls[0].request.url.params["client_secret"] == "appsecret"
    pin = reg.calls[0].request.read()
    integ = db.scalar(select(Integration).where(Integration.provider == "whatsapp"))
    sec = decrypt_json(integ.secret)
    assert sec["access_token"] == "BIZ-TOKEN" and len(sec["pin"]) == 6 and sec["pin"].encode() in pin
    assert integ.meta["phone_number_id"] == PN and integ.meta["waba_id"] == WABA and integ.meta["via"] == "embedded_signup"
    # Nothing secret reaches the browser.
    listed = str(auth_client.get("/api/integrations").json())
    assert "BIZ-TOKEN" not in listed and sec["pin"] not in listed


def test_reconnect_keeps_pin(auth_client, one_tap, mock_http, db):
    _meta(mock_http)
    _finish(auth_client)
    first = decrypt_json(db.scalar(select(Integration)).secret)["pin"]
    _finish(auth_client)
    db.expire_all()
    rows = db.scalars(select(Integration)).all()
    assert len(rows) == 1 and decrypt_json(rows[0].secret)["pin"] == first


def test_number_kept_in_business_app_is_not_registered(auth_client, one_tap, mock_http, db):
    _, reg = _meta(mock_http)
    assert _finish(auth_client, event="FINISH_WHATSAPP_BUSINESS_APP_ONBOARDING").status_code == 200
    assert not reg.called
    integ = db.scalar(select(Integration))
    assert integ.meta["shared_with_app"] is True and "pin" not in decrypt_json(integ.secret)


def test_already_registered_number_still_connects(auth_client, one_tap, mock_http):
    _meta(mock_http, register_status=400)
    assert _finish(auth_client).status_code == 200


def test_unfinished_popup_refused(auth_client, one_tap, mock_http):
    r = _finish(auth_client, event="CANCEL")
    assert r.status_code == 400 and not mock_http.calls


def test_bad_code_is_plain_words(auth_client, one_tap, mock_http):
    mock_http.get(f"{G}/oauth/access_token").respond(400, json={"error": {"message": "Invalid verification code format."}})
    r = _finish(auth_client)
    assert r.status_code == 502 and "Facebook" in r.json()["detail"] and "verification code" not in r.json()["detail"]


def test_ids_from_browser_must_match_token(auth_client, one_tap, mock_http, db):
    mock_http.get(f"{G}/oauth/access_token").respond(200, json={"access_token": "BIZ-TOKEN"})
    mock_http.get(f"{G}/{PN}").respond(403, json={"error": {"message": "no permission"}})
    assert _finish(auth_client).status_code == 502
    assert db.scalar(select(Integration)) is None


def test_number_of_another_account_refused(auth_client, other_client, one_tap, mock_http, db):
    connect(db, "intruder@example.com", "whatsapp", {"access_token": "x"}, {"phone_number_id": PN})
    r = _finish(auth_client)
    assert r.status_code == 409 and not mock_http.calls
    r = auth_client.post("/api/integrations/whatsapp/key", json={"values": {"access_token": "t", "phone_number_id": PN}})
    assert r.status_code == 409


def test_number_cannot_be_swapped_by_patch(auth_client, one_tap, mock_http):
    _meta(mock_http)
    _finish(auth_client)
    r = auth_client.patch("/api/integrations/whatsapp/meta", json={"meta": {"phone_number_id": "999999"}})
    assert r.status_code == 400
    assert auth_client.patch("/api/integrations/whatsapp/meta", json={"meta": {"templates": []}}).status_code == 200


def test_disconnect_unsubscribes(auth_client, one_tap, mock_http, db):
    _meta(mock_http)
    _finish(auth_client)
    gone = mock_http.delete(f"{G}/{WABA}/subscribed_apps").respond(200, json={"success": True})
    r = auth_client.delete("/api/integrations/whatsapp")
    assert r.json() == {"ok": True, "revoked": True} and gone.called
    assert db.scalar(select(Integration)) is None


def test_sends_with_connected_number(auth_client, one_tap, mock_http):
    _meta(mock_http)
    _finish(auth_client)
    sent = mock_http.post(f"{G}/{PN}/messages").respond(200, json={"messages": [{"id": "wamid.1"}]})
    from app.models import WaMessage  # noqa: F401  (the inbox stores the sent message)
    import app.routers.whatsapp as wa
    from app.db import SessionLocal
    from app.models import User
    s = SessionLocal()
    try:
        uid = s.scalar(select(User.id).where(User.email == "owner@example.com"))
        m = wa.send_whatsapp(s, uid, "+919876543210", "Hello")
        assert m.wa_id == "wamid.1"
    finally:
        s.close()
    assert sent.calls[0].request.headers["authorization"] == "Bearer BIZ-TOKEN"
