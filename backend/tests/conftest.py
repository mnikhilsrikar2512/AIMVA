"""Test harness: throwaway SQLite DB, no SMTP/AI keys, fresh tables and rate limits per test.

External HTTP (Meta, Google, fal.ai, Netlify, Twilio...) is mocked with respx, so the suite never
touches the network.
"""
import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="aimva-test-")
os.environ.update({
    # TEST_DATABASE_URL=postgresql+psycopg://... runs the whole suite on Postgres (what production uses).
    "DATABASE_URL": os.getenv("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/test.db",
    "UPLOADS_DIR": f"{_tmp}/uploads",
    "ALLOW_PRIVATE_PROVIDERS": "true",
    "SECRET_KEY": "test-secret-key-that-is-long-enough-123", "TOKEN_ENCRYPTION_KEYS": "",
    "SMTP_USER": "", "SMTP_PASSWORD": "",
    "GEMINI_API_KEY": "", "FAL_KEY": "", "GOOGLE_MEDIA_API_KEY": "", "GOOGLE_MEDIA_FALLBACK": "",
    "GOOGLE_IMAGE_MODEL": "", "GOOGLE_VIDEO_MODEL": "", "GOOGLE_PICTURE_MODEL": "", "PICTURE_ENGINE": "", "FREE_AI": "false", "AGENTS_SCHEDULER": "false", "WA_REPLY_WAIT_S": "0", "POLLINATIONS_TOKEN": "",
    "META_APP_ID": "", "META_GRAPH_VERSION": "v21.0", "META_APP_SECRET": "test-meta-app-secret", "GOOGLE_CLIENT_ID": "", "LINKEDIN_CLIENT_ID": "", "MICROSOFT_CLIENT_ID": "",
    "CLAMAV_HOST": "",  # no malware scanning in tests (tests/test_malware.py uses a fake clamd)
    "TWILIO_ACCOUNT_SID": "", "TWILIO_AUTH_TOKEN": "", "TWILIO_FROM_NUMBER": "",
    "PUBLIC_URL": "http://testserver", "FRONTEND_URL": "http://frontend.test",
    # Launch switches a developer's backend/.env may set: tests start from the shipped defaults.
    "TURNSTILE_SITE_KEY": "", "TURNSTILE_SECRET_KEY": "", "DND_PROVIDER": "none", "BILLING_ENFORCE": "false",
    "FEATURE_GOOGLE_ADS": "false", "FEATURE_LINKEDIN_ADS": "false", "FEATURE_PAYMENTS": "false",
    **{f"USAGE_CAP_{m}_{p}": "" for m in ("IMAGES", "VIDEOS", "VOICE_MINUTES") for p in ("DAY", "MONTH")},
    # Platform AI keys (app/ai_registry.py): none by default; tests set what they need.
    **{k: "" for k in ("AI_PROVIDER", "AI_API_KEY", "SARVAM_API_KEY", "TTS_VOICE") + tuple(
        f"{p}_{x}" for p in ("TEXT", "IMAGE", "IMAGE_EDIT", "VIDEO", "TTS", "STT", "VOICE_CALL") for x in ("PROVIDER", "API_KEY", "MODEL"))},
    # The older suites exercise bring-your-own-key flows, kept behind this flag (off in production for this version).
    "ALLOW_USER_AI_KEYS": "true",
})

import pytest  # noqa: E402
import respx  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import security  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402

PASSWORD = "Sup3r-secret!"


# Suites that save their own AI keys act as the platform owner (only the owner may manage AI engines now).
BYOK_SUITES = {"test_content", "test_gemini", "test_image_edit", "test_providers", "test_ai_engine", "test_brand", "test_flow",
               "test_quality", "test_page_score", "test_page_ideas", "test_showcase", "test_templates", "test_onboarding", "test_integrations"}


NON_OWNER_TESTS = {"test_owner_metrics", "test_platform_review_publishes_for_everyone"}


@pytest.fixture(autouse=True)
def byok_owner(request, monkeypatch):
    # Tests that prove non-owners are blocked keep the ordinary (non-owner) user.
    if request.module.__name__.rsplit(".", 1)[-1] in BYOK_SUITES and request.node.name not in NON_OWNER_TESTS:
        from app.config import settings
        monkeypatch.setattr(settings, "admin_emails", {"owner@example.com"})


@pytest.fixture(autouse=True)
def classic_designs(request, monkeypatch):
    # Most site tests cover the free-form layouts and the AI full-page writer; Studio pages have their own tests.
    if request.module.__name__.rsplit(".", 1)[-1] not in ("test_site_studio", "test_trade_sites"):
        monkeypatch.setenv("SITE_DEFAULT_DESIGN", "classic")


@pytest.fixture(autouse=True)
def untested_modules_on(request, monkeypatch):
    """Google Ads, LinkedIn and Razorpay are off in a real install until tested live (settings.feature_*). The suite
    keeps testing their code with them on; test_feature_flags.py checks that they really are off by default."""
    if request.module.__name__.rsplit(".", 1)[-1] != "test_feature_flags":
        from app.config import settings
        for flag in ("feature_google_ads", "feature_linkedin_ads", "feature_payments"):
            monkeypatch.setattr(settings, flag, True)


@pytest.fixture(autouse=True)
def fresh_state():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    security._last_prune = 0.0
    yield


@pytest.fixture(autouse=True)
def calls_any_hour(monkeypatch, request):
    """Calling hours (9 am to 9 pm) depend on the wall clock, so the suite opens them all day.
    test_call_hours.py pins the clock and the real window itself."""
    if request.module.__name__.rsplit(".", 1)[-1] != "test_call_hours":
        from app import call_hours
        monkeypatch.setattr(call_hours, "START_HOUR", 0)
        monkeypatch.setattr(call_hours, "END_HOUR", 24)


@pytest.fixture(autouse=True)
def hermetic_dns(monkeypatch):
    """No real DNS in tests: the SSRF guard (providers.safe_url) resolves names, which fails offline or behind a proxy.
    Public names resolve to a public documentation IP; files that need private ranges override this fixture."""
    import socket

    def getaddrinfo(host, port, *a, **k):
        if str(host).endswith(".invalid"):
            raise socket.gaierror("not found")
        ip = "127.0.0.1" if host in ("localhost", "127.0.0.1", "testserver") else "93.184.216.34"
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port or 443))]
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)


@pytest.fixture(autouse=True)
def no_live_key_checks(monkeypatch, request):
    if "real_verify" not in request.keywords:
        from app.routers import integrations
        monkeypatch.setattr(integrations, "verify_key", lambda provider, values: None)


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture
def mock_http():
    with respx.mock(assert_all_called=False) as router:
        yield router


def make_client() -> TestClient:
    return TestClient(app)


def signup_and_verify(client: TestClient, email="owner@example.com", name="Owner", password=PASSWORD) -> dict:
    r = client.post("/api/auth/signup", json={"accept_terms": True, "name": name, "email": email, "password": password})
    assert r.status_code == 200, r.text
    r = client.post("/api/auth/verify-email", json={"email": email, "code": r.json()["dev_code"]})
    assert r.status_code == 200, r.text
    return r.json()["user"]


@pytest.fixture
def client():
    return make_client()


@pytest.fixture
def auth_client():
    c = make_client()
    signup_and_verify(c)
    return c


@pytest.fixture
def other_client():
    """A second, unrelated verified user, for data-isolation checks."""
    c = make_client()
    signup_and_verify(c, email="intruder@example.com", name="Intruder")
    return c


@pytest.fixture(autouse=True)
def fresh_model_cooldowns():
    """A model one test made slow or overloaded must not be skipped in the next test."""
    from app import services
    services._cooling.clear()
    yield
    services._cooling.clear()
