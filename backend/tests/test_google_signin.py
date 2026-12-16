"""Continue with Google: server-side OAuth, linking by a Google-verified email, and the takeover guards."""
import time
from urllib.parse import parse_qs, urlparse

import httpx
import jwt
import pytest
from sqlalchemy import select

from app.config import settings
from app.models import User
from app.routers.auth import GOOGLE_TOKEN_URL
from app.security import COOKIE_NAME

from .conftest import PASSWORD, make_client, signup_and_verify

CID = "test-client.apps.googleusercontent.com"


@pytest.fixture(autouse=True)
def google_on(monkeypatch):
    monkeypatch.setattr(settings, "google_signin_client_id", CID, raising=False)
    monkeypatch.setattr(settings, "google_signin_client_secret", "test-secret", raising=False)


def start(client):
    r = client.get("/api/auth/google/start", follow_redirects=False)
    assert r.status_code == 303, r.text
    q = parse_qs(urlparse(r.headers["location"]).query)
    return q["state"][0], q["nonce"][0], q


def id_token(nonce, email="pat@gmail.com", verified=True, aud=CID, iss="https://accounts.google.com", **extra):
    return jwt.encode({"iss": iss, "aud": aud, "sub": "1234", "email": email, "email_verified": verified,
                       "name": "Pat Kumar", "nonce": nonce, "exp": int(time.time()) + 300, **extra}, "k" * 32, "HS256")


def finish(client, mock_http, state, token, status=200):
    mock_http.post(GOOGLE_TOKEN_URL).mock(return_value=httpx.Response(status, json={"id_token": token}))
    return client.get("/api/auth/google/callback", params={"code": "abc", "state": state}, follow_redirects=False)


def where(r):
    u = urlparse(r.headers["location"])
    return u.path + (f"?{u.query}" if u.query else "")


def test_status_hides_the_button_when_not_set_up(client, monkeypatch):
    assert client.get("/api/auth/google").json() == {"enabled": True}
    monkeypatch.setattr(settings, "google_signin_client_id", "")
    assert client.get("/api/auth/google").json() == {"enabled": False}
    r = client.get("/api/auth/google/start", follow_redirects=False)
    assert where(r) == "/login?google_error=off"


def test_start_sends_to_google_without_the_secret(client):
    r = client.get("/api/auth/google/start", follow_redirects=False)
    assert r.headers["location"].startswith("https://accounts.google.com/")
    assert "test-secret" not in r.headers["location"]
    q = parse_qs(urlparse(r.headers["location"]).query)
    assert q["client_id"] == [CID] and q["scope"] == ["openid email profile"]
    assert q["redirect_uri"][0].endswith("/api/auth/google/callback")


def test_new_person_gets_a_verified_account_and_starts_with_their_idea(client, mock_http, db):
    state, nonce, _ = start(client)
    r = finish(client, mock_http, state, id_token(nonce))
    assert r.status_code == 303 and where(r) == "/start"
    assert COOKIE_NAME in r.cookies
    me = client.get("/api/auth/me").json()["user"]
    assert me["email"] == "pat@gmail.com" and me["name"] == "Pat Kumar"
    user = db.scalar(select(User).where(User.email == "pat@gmail.com"))
    assert user.is_verified and user.password_hash == "!google"  # no password until they set one


def test_existing_account_signs_in_and_keeps_its_password(client, mock_http):
    signup_and_verify(make_client(), email="pat@gmail.com")
    state, nonce, _ = start(client)
    r = finish(client, mock_http, state, id_token(nonce, email="Pat@Gmail.com"))
    assert where(r) == "/app"
    assert client.get("/api/auth/me").json()["user"]["email"] == "pat@gmail.com"
    assert make_client().post("/api/auth/login", json={"email": "pat@gmail.com", "password": PASSWORD}).status_code == 200


def test_unverified_signup_is_taken_over_by_the_inbox_owner(client, mock_http):
    squatter = make_client()
    assert squatter.post("/api/auth/signup", json={"accept_terms": True, "name": "X", "email": "pat@gmail.com", "password": PASSWORD}).status_code == 200
    state, nonce, _ = start(client)
    r = finish(client, mock_http, state, id_token(nonce))
    assert where(r) == "/start"
    # The password the squatter chose no longer opens the account.
    assert squatter.post("/api/auth/login", json={"email": "pat@gmail.com", "password": PASSWORD}).status_code == 401


def test_workspace_domain_account_may_link(client, mock_http):
    signup_and_verify(make_client(), email="dr@clinic.in")
    state, nonce, _ = start(client)
    assert where(finish(client, mock_http, state, id_token(nonce, email="dr@clinic.in", hd="clinic.in"))) == "/app"


def test_other_domain_cannot_open_an_existing_account(client, mock_http):
    signup_and_verify(make_client(), email="pat@yahoo.com")
    state, nonce, _ = start(client)
    r = finish(client, mock_http, state, id_token(nonce, email="pat@yahoo.com"))
    assert where(r) == "/login?google_error=use_password"
    assert client.get("/api/auth/me").status_code == 401


def test_other_domain_can_still_make_a_new_account(client, mock_http):
    state, nonce, _ = start(client)
    assert where(finish(client, mock_http, state, id_token(nonce, email="new@yahoo.com"))) == "/start"


@pytest.mark.parametrize("kw", [{"verified": False}, {"aud": "someone-else"}, {"iss": "https://evil.example"}])
def test_bad_tokens_are_refused(client, mock_http, kw):
    state, nonce, _ = start(client)
    r = finish(client, mock_http, state, id_token(nonce, **kw))
    assert where(r).startswith("/login?google_error=")
    assert client.get("/api/auth/me").status_code == 401


def test_token_for_another_request_is_refused(client, mock_http):
    state, _nonce, _ = start(client)
    assert where(finish(client, mock_http, state, id_token("other-nonce"))) == "/login?google_error=failed"


def test_callback_started_in_another_browser_is_refused(client, mock_http):
    attacker = make_client()
    state, nonce, _ = start(attacker)
    r = finish(client, mock_http, state, id_token(nonce))  # victim's browser has no nonce cookie
    assert where(r) == "/login?google_error=expired"


def test_failed_exchange_and_cancel(client, mock_http):
    state, nonce, _ = start(client)
    assert where(finish(client, mock_http, state, id_token(nonce), status=400)) == "/login?google_error=failed"
    r = client.get("/api/auth/google/callback", params={"error": "access_denied"}, follow_redirects=False)
    assert where(r) == "/login?google_error=cancelled"
