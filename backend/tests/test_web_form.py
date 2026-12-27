"""Entries from a form on the owner's own website (app/web_form.py)."""
from sqlalchemy import select

from app import consent, web_form
from app.models import FollowUp, Lead, LeadEvent, User

SITE = {"origin": "https://www.lotusdental.in"}
ENTRY = {"name": "Meena", "phone": "98480 22077", "message": "Do you do braces?", "more": "Service: Braces",
         "page": "https://www.lotusdental.in/contact"}


def _uid(db, email="owner@example.com"):
    return db.scalar(select(User.id).where(User.email == email))


def _send(client, db, data=None, **kw):
    return client.post(f"/api/public/form/{web_form.key_for(_uid(db))}", data={**ENTRY, **(data or {})}, headers={**SITE, **kw})


def test_line_is_found_then_an_entry_connects_it(auth_client, client, db):
    s = auth_client.get("/api/web-form").json()
    key = web_form.key_for(_uid(db))
    assert s["state"] == "new" and f"/api/public/form/{key}.js" in s["code"]
    r = client.get(f"/api/public/form/{key}.js", headers={"referer": "https://www.lotusdental.in/"})
    assert r.status_code == 200 and "javascript" in r.headers["content-type"] and f"/api/public/form/{key}" in r.text and "__URL__" not in r.text
    s = auth_client.get("/api/web-form").json()
    assert s["state"] == "found" and s["site"] == "lotusdental.in"
    assert _send(client, db).status_code == 204
    assert auth_client.get("/api/web-form").json()["state"] == "connected"
    lead = db.scalar(select(Lead))
    assert (lead.name, lead.source, lead.source_ref) == ("Meena", "website", "lotusdental.in")
    assert lead.message == "Do you do braces?\nService: Braces\nCame from: lotusdental.in/contact"


def test_wrong_key_reaches_no_project(auth_client, client, db):
    uid = _uid(db)
    good = web_form.key_for(uid)
    for bad in (f"{uid + 1}-{good.split('-')[1]}", f"{uid}-", "x", f"{uid}-é"):
        assert client.post(f"/api/public/form/{bad}", data=ENTRY, headers=SITE).status_code == 204
        assert client.get(f"/api/public/form/{bad}.js").status_code == 404
    assert db.scalar(select(Lead)) is None


def test_entries_without_a_real_contact_are_dropped(auth_client, client, db):
    _send(client, db, {"phone": "12", "email": "not an email"})
    _send(client, db, {"message": "x" * (web_form.MAX_BODY + 1)})
    assert db.scalar(select(Lead)) is None


def test_no_automatic_message_or_call_unless_the_form_asked(auth_client, client, db):
    _send(client, db)
    lead = db.scalar(select(Lead))
    assert not consent.may_message(db, lead) and not consent.may_ring(db, lead)
    welcome = db.scalar(select(FollowUp).where(FollowUp.lead_id == lead.id, FollowUp.step == "welcome"))
    assert welcome.status == "drafted" and "didn't ask" in welcome.note
    assert db.scalar(select(LeadEvent).where(LeadEvent.lead_id == lead.id, LeadEvent.title == "Welcome message ready to send"))
    _send(client, db, {"agreed": "I agree to be contacted on WhatsApp"})  # the same person, now with the box ticked
    db.expire_all()
    assert consent.may_message(db, lead) and not consent.may_ring(db, lead)
    _send(client, db, {"message": "One more thing"})  # a later entry without the box doesn't take the yes back
    assert consent.may_message(db, lead)


def test_stopping_ignores_entries_until_started_again(auth_client, client, db):
    assert auth_client.delete("/api/web-form").json()["state"] == "off"
    _send(client, db)
    assert db.scalar(select(Lead)) is None
    auth_client.post("/api/web-form")
    _send(client, db)
    assert db.scalar(select(Lead))


def test_one_person_cannot_be_sent_in_over_and_over(auth_client, client, db):
    assert [_send(client, db, {"message": str(i)}).status_code for i in range(4)] == [204, 204, 204, 429]


def test_two_numbers_in_one_box_and_a_very_long_message_still_arrive(auth_client, client, db):
    assert _send(client, db, {"phone": "98480 22338 / 98480 22339", "message": "दाम " * 375}).status_code == 204
    assert [x.phone for x in db.scalars(select(Lead))] == ["98480 22338"]
