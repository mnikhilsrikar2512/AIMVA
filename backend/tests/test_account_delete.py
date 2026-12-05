"""Delete account for someone who only ever signed in with Google: no password to re-type, the email confirms it."""
from sqlalchemy import func, select

from app.brand import UPLOADS
from app.models import Lead, User

from .conftest import PASSWORD
from .test_google_signin import finish, google_on, id_token, start  # noqa: F401 (google_on: autouse fixture)


def _google_person(client, mock_http, db):
    state, nonce, _ = start(client)
    assert finish(client, mock_http, state, id_token(nonce)).status_code == 303
    return db.scalar(select(User).where(User.email == "pat@gmail.com"))


def test_google_only_person_deletes_with_the_typed_email(client, mock_http, db):
    me = _google_person(client, mock_http, db)
    mid = me.id
    client.post("/api/leads", json={"name": "Priya", "phone": "9876543210"})
    (UPLOADS / str(mid)).mkdir(parents=True, exist_ok=True)
    (UPLOADS / str(mid) / "a.png").write_bytes(b"x")
    assert client.get("/api/account/delete-preview").json()["needs_password"] is False
    bad = client.post("/api/account/delete", json={"confirm_email": "someone@else.com"})
    assert bad.status_code == 400
    r = client.post("/api/account/delete", json={"confirm_email": "Pat@Gmail.com"})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.get(User, mid) is None
    assert db.scalar(select(func.count()).select_from(Lead).where(Lead.user_id == mid)) == 0
    assert not (UPLOADS / str(mid)).exists()
    assert client.get("/api/auth/me").status_code == 401


def test_google_only_hash_never_signs_in_with_a_password(client, mock_http, db):
    _google_person(client, mock_http, db)
    for pw in ("!google", "", PASSWORD):
        r = client.post("/api/auth/login", json={"email": "pat@gmail.com", "password": pw or "x"})
        assert r.status_code in (400, 401, 422), r.text


def test_a_password_account_still_needs_its_password(auth_client):
    assert auth_client.get("/api/account/delete-preview").json()["needs_password"] is True
    r = auth_client.post("/api/account/delete", json={"confirm_email": "owner@example.com"})
    assert r.status_code == 400 and "password" in r.text.lower()
