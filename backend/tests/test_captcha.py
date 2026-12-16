"""The bot check (app/captcha.py): off by default, enforced on sign-up, password reset and booking once keys are set."""
import pytest

from app import captcha

from .conftest import PASSWORD


@pytest.fixture
def captcha_on(monkeypatch):
    monkeypatch.setenv("TURNSTILE_SITE_KEY", "site-key")
    monkeypatch.setenv("TURNSTILE_SECRET_KEY", "secret-key")


def _signup(client, **extra):
    return client.post("/api/auth/signup", json={"accept_terms": True, "name": "A", "email": "a@example.com", "password": PASSWORD, **extra})


def test_off_by_default(client):
    assert client.get("/api/auth/captcha").json() == {"site_key": ""}
    assert _signup(client).status_code == 200


def test_signup_needs_a_valid_answer(client, captcha_on, mock_http):
    assert client.get("/api/auth/captcha").json() == {"site_key": "site-key"}
    assert _signup(client).status_code == 400
    route = mock_http.post(captcha.VERIFY_URL).respond(json={"success": False})
    assert _signup(client, captcha="bad").status_code == 400
    route.respond(json={"success": True})
    assert _signup(client, captcha="good").status_code == 200
    assert b"secret=secret-key" in route.calls[-1].request.content


def test_password_reset_is_checked(client, captcha_on, mock_http):
    assert client.post("/api/auth/forgot-password", json={"email": "a@example.com"}).status_code == 400
    mock_http.post(captcha.VERIFY_URL).respond(json={"success": True})
    assert client.post("/api/auth/forgot-password", json={"email": "a@example.com", "captcha": "t"}).status_code == 200


def test_cloudflare_down_lets_people_through(client, captcha_on, mock_http):
    mock_http.post(captcha.VERIFY_URL).respond(503)
    assert _signup(client, captcha="t").status_code == 400  # a non-200 answer is a no
    import httpx
    mock_http.post(captcha.VERIFY_URL).mock(side_effect=httpx.ConnectError("down"))
    assert _signup(client, captcha="t").status_code == 200
