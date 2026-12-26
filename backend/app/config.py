"""Settings loaded from backend/.env (see .env.example)."""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


def _secret_key() -> str:
    """Use SECRET_KEY from .env, else generate one once and persist it in data/."""
    key = _env("SECRET_KEY")
    if key:
        if len(key) < 32:
            raise RuntimeError("SECRET_KEY must be at least 32 characters (or leave it empty to auto-generate).")
        return key
    path = BASE_DIR / "data" / ".secret_key"
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(secrets.token_urlsafe(48))
        path.chmod(0o600)
    return path.read_text().strip()


def _database_url() -> str:
    """DATABASE_URL, with the postgres:// form most hosts hand out mapped to the psycopg 3 driver."""
    url = _env("DATABASE_URL", f"sqlite:///{BASE_DIR / 'data' / 'aimva.db'}")
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url



def hide_untested_default(environment: str) -> bool:
    """PILOT_HIDE_UNTESTED: hide modules never run against the live service. Default on in production only."""
    return _env("PILOT_HIDE_UNTESTED", "true" if environment == "production" else "false").lower() == "true"

class Settings:
    app_name = "AIMVA"
    # development (default) or production. Production refuses to start with unsafe settings (see problems()).
    environment = _env("ENVIRONMENT", "development").lower()
    secret_key = _secret_key()
    # Keys that encrypt stored third-party tokens (OAuth, WhatsApp, user AI keys), separate from SECRET_KEY.
    # Comma-separated Fernet keys: the first encrypts, the rest only decrypt (for rotation). Empty = derive one from
    # SECRET_KEY (the old behaviour, fine on a laptop). See docs/DEPLOY.md "Rotating keys".
    token_encryption_keys = [k.strip() for k in _env("TOKEN_ENCRYPTION_KEYS").split(",") if k.strip()]
    database_url = _database_url()
    db_pool_size = int(_env("DB_POOL_SIZE", "10"))
    db_max_overflow = int(_env("DB_MAX_OVERFLOW", "10"))
    # Error tracking (https://sentry.io or any Sentry-compatible service such as GlitchTip). Empty = off.
    sentry_dsn = _env("SENTRY_DSN")
    release = _env("RELEASE") or _env("GIT_SHA")
    # Logs: "text" for reading in a terminal, "json" for a log service. LOG_LEVEL is DEBUG / INFO / WARNING.
    log_format = _env("LOG_FORMAT", "text").lower()
    log_level = _env("LOG_LEVEL", "INFO").upper()
    public_url = _env("PUBLIC_URL", "http://localhost:8000")
    # User-added AI providers may point at local/private addresses (Ollama, ComfyUI on your LAN).
    # Safe on a personal machine; keep it false on a shared/public server to prevent SSRF.
    allow_private_providers = _env(
        "ALLOW_PRIVATE_PROVIDERS", "true" if "localhost" in _env("PUBLIC_URL", "http://localhost:8000") else "false"
    ).lower() == "true"
    frontend_url = _env("FRONTEND_URL", "http://localhost:5173")
    # The AIMVA team app (internal console) on its own address, e.g. https://team.aimva.in. When set, the console
    # and admin APIs answer only there, and the customer address serves no team pages. Empty = development:
    # the team app runs on its own Vite port and the APIs answer on any host.
    team_url = _env("TEAM_URL").rstrip("/")
    cookie_secure = _env("COOKIE_SECURE", "false").lower() == "true"
    session_days = int(_env("SESSION_DAYS", "7"))
    # Agency features (client role, client approvals). Off for release 1: AIMVA is for business owners only
    # (owner decision 2026-11-15). The code and tables stay so the decision can be reversed without a migration.
    agency_features = _env("AGENCY_FEATURES", "false").lower() == "true"
    # Modules built but never tested against the real service stay hidden until switched on here (2026-11-29):
    # Google Ads and LinkedIn ads (drafting, publishing, syncing) and Razorpay payments. Google sign-in and Google
    # Sheets sync are not affected. Turn one on only after a live test.
    # One switch for all three (2026-12-05): PILOT_HIDE_UNTESTED, on by default in production, off in development.
    # Each FEATURE_* still overrides it. While hidden, the app shows them disabled with "Coming soon".
    pilot_hide_untested = hide_untested_default(environment)
    _untested = "false" if pilot_hide_untested else "true"
    feature_google_ads = _env("FEATURE_GOOGLE_ADS", _untested).lower() == "true"
    feature_linkedin_ads = _env("FEATURE_LINKEDIN_ADS", _untested).lower() == "true"
    feature_payments = _env("FEATURE_PAYMENTS", _untested).lower() == "true"
    # Bookings copied into the owner's Google Calendar. Off until Google has verified AIMVA's calendar access
    # (the consent screen warns "unverified app" before that), whatever PILOT_HIDE_UNTESTED says.
    feature_google_calendar = _env("FEATURE_GOOGLE_CALENDAR", "false").lower() == "true"
    # Learn from the owner's own past Meta ads once Facebook is connected (app/ad_history.py). Read-only on Meta.
    feature_meta_history = _env("FEATURE_META_HISTORY", "true").lower() == "true"

    def ad_platforms(self) -> tuple:
        """Ad platforms a customer can use right now ("other" = results entered by hand)."""
        return tuple(p for p, on in (("meta", True), ("google", self.feature_google_ads),
                                     ("linkedin", self.feature_linkedin_ads), ("other", True)) if on)

    def features(self) -> dict:
        return {"google_ads": self.feature_google_ads, "linkedin_ads": self.feature_linkedin_ads,
                "payments": self.feature_payments, "google_calendar": self.feature_google_calendar}

    # Owners who can see platform-wide quality and usage metrics (comma-separated emails).
    admin_emails = {e.strip().lower() for e in _env("ADMIN_EMAILS").split(",") if e.strip()}

    # Email (Gmail SMTP with an App Password)
    smtp_host = _env("SMTP_HOST", "smtp.gmail.com")
    smtp_port = int(_env("SMTP_PORT", "587"))
    smtp_user = _env("SMTP_USER")
    smtp_password = _env("SMTP_PASSWORD")
    mail_from = _env("MAIL_FROM") or _env("SMTP_USER")

    # AI providers
    gemini_api_key = _env("GEMINI_API_KEY")
    gemini_model = _env("GEMINI_MODEL", "gemini-3.5-flash")
    # Writes websites/landing pages first (Gemini 4 Carbon, live-tested 2026-12-01); falls back to GEMINI_MODEL's chain.
    page_model = _env("PAGE_MODEL", "gemini-4-carbon")
    page_model_timeout = int(_env("PAGE_MODEL_TIMEOUT", "60") or 60)
    fal_key = _env("FAL_KEY")
    # Optional Pollinations key: the keyless free tier allows ~1 image / 45 s per server IP, shared by every user.
    pollinations_token = _env("POLLINATIONS_TOKEN")
    # AIMVA free AI: keyless text generation (Pollinations, open source) used when no key is set up. Shared by the
    # whole server (about 1 reply / 30 s without POLLINATIONS_TOKEN), so agents also remember answers and fall back to rules.
    # Off by default in production; a production server refuses to start with it on (see problems()).
    free_ai = _env("FREE_AI", "false" if environment == "production" else "true").lower() == "true"
    # Work agents (app/agents): the background scheduler for follow-ups, Autopilot and weekly reports
    agents_scheduler = _env("AGENTS_SCHEDULER", "true").lower() == "true"
    # Seconds an incoming WhatsApp message waits before AIMVA answers, so a few messages typed in a row get one reply.
    wa_reply_wait_s = float(_env("WA_REPLY_WAIT_S", "5") or 0)
    tz_offset_minutes = int(_env("TZ_OFFSET_MINUTES", "330") or 0)  # business time zone for "9 am" / "Monday" (default IST)
    # Country code added to local 10-digit numbers before WhatsApp (leads often type 98765 43210 without +91)
    default_country_code = "".join(ch for ch in _env("DEFAULT_COUNTRY_CODE", "91") if ch.isdigit()) or "91"

    # OAuth apps (connect later)
    meta_app_id = _env("META_APP_ID")
    meta_app_secret = _env("META_APP_SECRET")
    # One-tap WhatsApp connect (Meta Embedded Signup, app/wa_connect.py): the "Facebook Login for Business"
    # configuration id made for WhatsApp Embedded Signup in the Meta app. Empty = owners connect the manual way.
    meta_wa_config_id = _env("META_WA_CONFIG_ID")
    # One pop-up Meta setup (app/meta_setup.py): the "Facebook Login for Business" configuration id for ads, made in
    # the Meta app with token type "System-user access token". Set = owners pick their business, Page and Instagram
    # in one Meta pop-up, AIMVA gets a business key that doesn't expire, and makes the ad account and pixel when
    # missing. Empty = the ordinary Facebook login (60-day token), unchanged.
    meta_login_config_id = _env("META_LOGIN_CONFIG_ID")
    # Meta's numeric time zone for ad accounts AIMVA makes (71 = Asia/Kolkata in Meta's time zone list; the new
    # account's timezone_name is read back and logged if it differs).
    meta_timezone_id = int(_env("META_TIMEZONE_ID", "71") or 71)
    # Business portfolios AIMVA must never change, by name or id, comma-separated (case doesn't matter).
    # "planorahub" is always on the list, whatever the setting says (owner rule 2026-12-21).
    meta_blocked_businesses = sorted({"planorahub", *(b.strip().lower() for b in _env("META_BLOCKED_BUSINESSES").split(",") if b.strip())})
    # "" = the standard flow (a number not on WhatsApp yet). "whatsapp_business_app_onboarding" = also let owners keep
    # the number they already use in the WhatsApp Business app on their phone (Meta "coexistence"; check it's offered
    # for your app first, docs/WHATSAPP_CONNECT.md).
    meta_wa_feature_type = _env("META_WA_FEATURE_TYPE")
    # One Graph API version for every Meta call (ads, lead forms, WhatsApp, Conversions API). Meta retires a version
    # about two years after release, so bump this when Meta's changelog says the current one is going away.
    meta_graph_version = _env("META_GRAPH_VERSION", "v24.0")
    meta_graph = f"https://graph.facebook.com/{meta_graph_version}"
    # Meta's sandbox ad account, for trying real publishing without spending (docs/META_ADS.md). Developer use only:
    # scripts/meta_sandbox.py reads these; the app itself always uses each owner's own connected Meta account.
    meta_sandbox_token = _env("META_SANDBOX_ACCESS_TOKEN")
    # Meta Ad Library API (app/ad_library.py): a user token from an identity-confirmed Meta account. Empty = off.
    meta_ad_library_token = _env("META_AD_LIBRARY_TOKEN")
    meta_sandbox_ad_account = _env("META_SANDBOX_AD_ACCOUNT_ID")
    meta_sandbox_page = _env("META_SANDBOX_PAGE_ID")
    # The AIMVA team's own phone numbers for test leads (comma separated): leads from them are marked "Test".
    test_lead_phones = _env("TEST_LEAD_PHONES")
    # Developer-only: scripts/google_ads_sandbox.py reads these to publish on a Google Ads test account. The app itself
    # always uses each owner's own connected Google account.
    google_ads_sandbox_developer_token = _env("GOOGLE_ADS_SANDBOX_DEVELOPER_TOKEN")
    google_ads_sandbox_refresh_token = _env("GOOGLE_ADS_SANDBOX_REFRESH_TOKEN")
    google_ads_sandbox_login_customer_id = _env("GOOGLE_ADS_SANDBOX_LOGIN_CUSTOMER_ID")
    google_ads_sandbox_customer_id = _env("GOOGLE_ADS_SANDBOX_CUSTOMER_ID")
    google_ads_sandbox_client_id = _env("GOOGLE_ADS_SANDBOX_CLIENT_ID")
    google_ads_sandbox_client_secret = _env("GOOGLE_ADS_SANDBOX_CLIENT_SECRET")
    google_client_id = _env("GOOGLE_CLIENT_ID")
    google_client_secret = _env("GOOGLE_CLIENT_SECRET")
    # "Use a sheet I already have": Google's file picker runs in the owner's browser, so it needs a browser key
    # (restricted to this site and the Picker API) and the Cloud project number. Both are public by design.
    google_picker_api_key = _env("GOOGLE_PICKER_API_KEY")
    google_project_number = _env("GOOGLE_PROJECT_NUMBER")
    google_ads_developer_token = _env("GOOGLE_ADS_DEVELOPER_TOKEN")
    # "Continue with Google" on sign-in and sign-up. Its own OAuth client if set, else the one above (one Google
    # Cloud client can serve both: add both redirect URIs to it). Empty = the button stays hidden.
    google_signin_client_id = _env("GOOGLE_SIGNIN_CLIENT_ID") or _env("GOOGLE_CLIENT_ID")
    google_signin_client_secret = _env("GOOGLE_SIGNIN_CLIENT_SECRET") or _env("GOOGLE_CLIENT_SECRET")
    linkedin_client_id = _env("LINKEDIN_CLIENT_ID")
    linkedin_client_secret = _env("LINKEDIN_CLIENT_SECRET")
    microsoft_client_id = _env("MICROSOFT_CLIENT_ID")
    microsoft_client_secret = _env("MICROSOFT_CLIENT_SECRET")

    # WhatsApp Cloud API
    whatsapp_verify_token = _env("WHATSAPP_VERIFY_TOKEN", "aimva-verify")

    # Malware scanning of uploads (ClamAV's clamd over TCP, see app/malware.py). Empty = no scanning (development).
    clamav_host = _env("CLAMAV_HOST")
    clamav_port = int(_env("CLAMAV_PORT", "3310") or 3310)

    # Landing page "Made with AIMVA" carousel: comma-separated slugs of published sites whose owners agreed to be shown.
    # Empty = the newest published sites in development, none in production (the page then shows the built-in samples).
    showcase_slugs = [x.strip() for x in _env("SHOWCASE_SLUGS").split(",") if x.strip()]

    # Voice (Twilio for real phone calls)
    twilio_account_sid = _env("TWILIO_ACCOUNT_SID")
    twilio_auth_token = _env("TWILIO_AUTH_TOKEN")
    twilio_from_number = _env("TWILIO_FROM_NUMBER")

    @property
    def smtp_configured(self) -> bool:
        return bool(self.smtp_user and self.smtp_password)

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    def problems(self) -> list[str]:
        """Settings that are fine on a laptop but unsafe on a public server. Production won't start with any of these."""
        out = []
        if not _env("SECRET_KEY"):
            out.append("SECRET_KEY is empty: set a long random value (python -c 'import secrets; print(secrets.token_urlsafe(48))')")
        if self.database_url.startswith("sqlite"):
            out.append("DATABASE_URL points at SQLite: use Postgres (postgresql://user:pass@host/db)")
        if not self.public_url.startswith("https://"):
            out.append("PUBLIC_URL must start with https://")
        if not self.cookie_secure:
            out.append("COOKIE_SECURE must be true so the session cookie is only sent over HTTPS")
        if self.allow_private_providers:
            out.append("ALLOW_PRIVATE_PROVIDERS must be false on a public server (it lets users reach your private network)")
        if not self.meta_app_secret:
            out.append("META_APP_SECRET is empty: every WhatsApp webhook would be rejected")
        if self.whatsapp_verify_token in ("", "aimva-verify"):
            out.append("WHATSAPP_VERIFY_TOKEN is the public default: set your own random value")
        if not self.smtp_configured:
            out.append("SMTP_USER / SMTP_PASSWORD are empty: verification codes would only be printed in the log")
        if self.free_ai:
            out.append("FREE_AI must be false: the free fallback is shared by the whole server, rate-limited and "
                       "sends customer prompts to a public service")
        if not self.token_encryption_keys:
            out.append("TOKEN_ENCRYPTION_KEYS is empty: stored tokens would be encrypted with a key derived from SECRET_KEY "
                       "(generate one: python scripts/db.py tokens new-key)")
        if not self.clamav_host:
            out.append("CLAMAV_HOST is empty: uploads would not be scanned for malware (run the clamav service)")
        return out


settings = Settings()
