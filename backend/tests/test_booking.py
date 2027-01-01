"""Bookings: hours, free slots without double-booking, WhatsApp booking and call backs, reminders, the booking page."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app import booking, lead_reply
from app.models import Booking, Job, Lead, LeadEvent, User, WaMessage

from .test_auto_reply import inbound, setup_wa

# Monday 30 Nov 2026, 9:00 am in India (03:30 UTC). Default hours: Mon-Sat 10:00-19:00, 30-minute slots, 2 hours' notice.
MONDAY_9AM = datetime(2026, 11, 30, 3, 30)


def ist(day: int, h: int, m: int = 0) -> datetime:
    """A time in India on day `day` of Nov/Dec 2026 (30 = Mon 30 Nov, 31 = Tue 1 Dec...), as naive UTC."""
    return booking.to_utc(datetime(2026, 11, 30, h, m) + timedelta(days=day - 30))


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    monkeypatch.setattr(booking, "now", lambda: MONDAY_9AM)


def owner(db) -> User:
    return db.scalar(select(User).where(User.email == "owner@example.com"))


def turn_on(auth_client, **extra):
    r = auth_client.put("/api/bookings/settings", json={"confirmed": True, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def add_lead(db, phone="+919876543210", name="Ravi Kumar", **kw) -> Lead:
    lead = Lead(user_id=owner(db).id, name=name, phone=phone, source="website", **kw)
    db.add(lead)
    db.commit()
    return lead


# ---- free slots -----------------------------------------------------------------------------------------------------
def test_nothing_is_offered_until_the_owner_confirms_hours(auth_client, db):
    s = auth_client.get("/api/bookings/settings").json()
    assert s["confirmed"] is False and s["hours"]["sun"] == [] and s["hours"]["mon"] == [["10:00", "19:00"]]
    assert booking.free_slots(db, owner(db).id) == []
    assert auth_client.get("/api/bookings/slots").json() == {"enabled": False, "days": []}
    turn_on(auth_client)
    free = booking.free_slots(db, owner(db).id, days=1)
    assert free[0] == ist(30, 11, 0)  # 9 am now + 2 hours' notice
    assert free[-1] == ist(30, 18, 30)  # last 30 minutes before 7 pm
    assert len(free) == 16


def test_hours_are_validated(auth_client):
    r = auth_client.put("/api/bookings/settings", json={"hours": {"mon": [["19:00", "10:00"]]}})
    assert r.status_code == 400 and "start must be before" in r.json()["detail"]
    r = auth_client.put("/api/bookings/settings", json={"hours": {"mon": [["10:00", "14:00"], ["13:00", "18:00"]]}})
    assert r.status_code == 400 and "overlap" in r.json()["detail"]
    assert auth_client.put("/api/bookings/settings", json={"slot_minutes": 7}).status_code == 400
    r = auth_client.put("/api/bookings/settings", json={"hours": {"mon": [["14:00", "18:00"], ["09:30", "13:00"]]}})
    assert r.json()["hours"]["mon"] == [["09:30", "13:00"], ["14:00", "18:00"]] and r.json()["hours"]["tue"] == []


def test_sunday_and_closed_days_have_no_slots(auth_client, db):
    turn_on(auth_client)
    uid = owner(db).id
    sunday = booking.free_slots(db, uid, start=ist(36, 0), days=1)  # Sun 6 Dec
    assert sunday == []
    r = auth_client.post("/api/bookings/blocks", json={"starts_at": (ist(31, 0)).isoformat() + "Z",
                                                       "ends_at": (ist(32, 0)).isoformat() + "Z", "note": "Holiday"})
    assert r.status_code == 200
    assert booking.free_slots(db, uid, start=ist(31, 0), days=1) == []
    assert booking.free_slots(db, uid, start=ist(32, 0), days=1)[0] == ist(32, 10)


def test_a_slot_cannot_be_booked_twice(auth_client, db):
    turn_on(auth_client)
    user = owner(db)
    booking.book(db, user, ist(30, 11), name="A")
    with pytest.raises(booking.SlotTaken):
        booking.book(db, user, ist(30, 11), name="B")
    assert ist(30, 11) not in booking.free_slots(db, user.id, days=1)
    # Even when the check is skipped (two requests racing past it), the database refuses the second seat.
    with pytest.raises(booking.SlotTaken):
        booking.book(db, user, ist(30, 11), name="C", check=False)
    r = auth_client.post("/api/bookings", json={"at": ist(30, 11).isoformat() + "Z", "name": "D"})
    assert r.status_code == 409


def test_capacity_lets_several_people_share_a_slot(auth_client, db):
    turn_on(auth_client, capacity=2)
    user = owner(db)
    booking.book(db, user, ist(30, 11), name="A")
    booking.book(db, user, ist(30, 11), name="B")
    with pytest.raises(booking.SlotTaken):
        booking.book(db, user, ist(30, 11), name="C")


def test_cancelling_gives_the_slot_back(auth_client, db):
    turn_on(auth_client)
    user = owner(db)
    b = booking.book(db, user, ist(30, 11), name="A")
    booking.cancel(db, b, "test")
    assert ist(30, 11) in booking.free_slots(db, user.id, days=1)
    assert booking.book(db, user, ist(30, 11), name="B").id != b.id


def test_offered_times_are_spread_out(auth_client, db):
    turn_on(auth_client)
    picked = booking.spread(booking.free_slots(db, owner(db).id))
    assert picked == [ist(30, 11), ist(30, 14), ist(30, 17)]


# ---- reading times ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, day, minutes", [
    ("tomorrow 5pm", 31, 17 * 60), ("kal shaam 5 baje", 31, 17 * 60), ("Saturday 11am", 35, 11 * 60),
    ("sat 11:30", 35, 11 * 60 + 30), ("today 17:00", 30, 17 * 60), ("call me at 6", None, 18 * 60),
    ("repu 4 gantalaki", 31, 16 * 60), ("naalaikku 11 mani", 31, 11 * 60), ("2 Dec at 12", 32, 12 * 60),
    ("Saturday", 35, None), ("evening 6", None, 18 * 60), ("I have 2 kids", None, None), ("कल शाम 5 बजे", 31, 17 * 60),
])
def test_reads_days_and_times(text, day, minutes):
    d, m = booking.parse_when(text)
    want = (datetime(2026, 11, 30) + timedelta(days=day - 30)).date() if day else None
    assert (d, m) == (want, minutes)


# ---- WhatsApp -----------------------------------------------------------------------------------------------------
def no_ai(monkeypatch):
    monkeypatch.setattr(lead_reply, "_write", lambda *a, **k: None)


def last_out(db) -> str:
    return db.scalar(select(WaMessage.body).where(WaMessage.direction == "out").order_by(WaMessage.id.desc()).limit(1))


def test_whatsapp_lead_books_a_visit_by_number_then_cancels(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    no_ai(monkeypatch)
    turn_on(auth_client)
    add_lead(db)
    inbound(client, "Can I book a visit?", wid="w1")
    offer = last_out(db)
    assert "1) Today, 11:00 am\n2) Today, 2:00 pm\n3) Today, 5:00 pm" in offer and "Reply 1, 2 or 3" in offer
    inbound(client, "2", wid="w2")
    b = db.scalar(select(Booking))
    assert b.starts_at == ist(30, 14) and b.status == "booked" and b.source == "whatsapp"
    assert "booked for Today, 2:00 pm" in last_out(db)
    assert b.assigned_to == owner(db).id  # the only person on the team
    inbound(client, "cancel", wid="w3")
    db.refresh(b)
    assert b.status == "cancelled" and "is cancelled" in last_out(db)


def test_whatsapp_named_time_that_is_taken_gets_the_nearest_free_times(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    no_ai(monkeypatch)
    turn_on(auth_client)
    booking.book(db, owner(db), ist(31, 17), name="Someone else")
    add_lead(db)
    inbound(client, "I want to visit tomorrow 5pm", wid="w1")
    text = last_out(db)
    assert text.startswith("Sorry Ravi, that time isn't free")
    assert "Tomorrow, 4:30 pm" in text and "Tomorrow, 5:30 pm" in text and "Tomorrow, 5:00 pm" not in text
    inbound(client, "Tomorrow 5:30 pm then", wid="w2")
    assert db.scalar(select(Booking).where(Booking.name == "Ravi Kumar")).starts_at == ist(31, 17, 30)


def test_whatsapp_call_back_at_a_time_in_hinglish(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    no_ai(monkeypatch)
    turn_on(auth_client)
    add_lead(db, language="hi-Latn")
    inbound(client, "kal shaam 5 baje call karo", wid="w1")
    b = db.scalar(select(Booking))
    assert b.kind == "callback" and b.starts_at == ist(31, 17)
    assert last_out(db).startswith("Ho gaya Ravi! Hum aapko Tomorrow, 5:00 pm call karenge")
    # the AI voice agent isn't asked to call: call backs go to a person unless the owner chose otherwise
    assert not db.scalar(select(Job.id).where(Job.kind == "booking_call"))


def test_change_moves_the_booking(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    no_ai(monkeypatch)
    turn_on(auth_client)
    lead = add_lead(db)
    b = booking.book(db, owner(db), ist(31, 11), lead=lead)
    inbound(client, "Can I change the time?", wid="w1")
    assert "Reply 1, 2 or 3" in last_out(db)
    inbound(client, "3", wid="w2")
    db.refresh(b)
    assert b.status == "booked" and b.starts_at == ist(30, 17)
    assert db.scalar(select(Booking.id).where(Booking.id != b.id)) is None  # moved, not a second booking


def test_without_confirmed_hours_whatsapp_never_offers_times(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    prompts = []
    monkeypatch.setattr(lead_reply, "_write", lambda db, user, prompt, system: prompts.append(prompt) or "Hi Ravi! The team will confirm a time.")
    add_lead(db)
    inbound(client, "Can I book a visit tomorrow 5pm?", wid="w1")
    assert last_out(db) == "Hi Ravi! The team will confirm a time."
    assert "Free booking times" not in prompts[0]
    assert db.scalar(select(Booking.id)) is None


def test_ai_writer_is_given_only_real_free_times(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    prompts = []
    monkeypatch.setattr(lead_reply, "_write", lambda db, user, prompt, system: prompts.append(prompt) or "Hi Ravi! Happy to help.")
    turn_on(auth_client)
    add_lead(db)
    inbound(client, "What is the price?", wid="w1")
    assert "Free booking times (the only times you may offer" in prompts[0] and "Today, 11:00 am" in prompts[0]


def test_closed_lead_can_still_cancel(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    no_ai(monkeypatch)
    turn_on(auth_client)
    lead = add_lead(db, stage="qualified")
    b = booking.book(db, owner(db), ist(31, 11), lead=lead)
    inbound(client, "Cancel please", wid="w1")
    db.refresh(b)
    assert b.status == "cancelled"
    inbound(client, "what is the price", wid="w2")  # anything else: a closed lead still gets no auto-reply
    assert db.scalar(select(WaMessage.id).where(WaMessage.direction == "out").offset(1)) is None


# ---- reminders ------------------------------------------------------------------------------------------------------
def test_reminders_are_queued_and_skip_a_moved_booking(auth_client, db):
    turn_on(auth_client)
    lead = add_lead(db)
    b = booking.book(db, owner(db), ist(31, 15), lead=lead)
    steps = sorted(j.payload["step"] for j in db.scalars(select(Job).where(Job.kind == "booking_remind")))
    assert steps == ["day_before", "soon", "team"]
    job = db.scalar(select(Job).where(Job.kind == "booking_remind", Job.payload["step"].as_string() == "soon"))
    booking.move(db, owner(db), b, ist(31, 16))
    booking.remind(**job.payload)  # the old reminder: the time changed, so nothing is sent
    assert not db.scalar(select(LeadEvent.id).where(LeadEvent.title.like("%reminder%")))
    new = db.scalar(select(Job).where(Job.kind == "booking_remind", Job.key.like(f"%:soon:{ist(31, 16).strftime('%Y%m%d%H%M')}")))
    booking.remind(**new.payload)  # no WhatsApp connected: the reminder is drafted on the lead
    db.expire_all()
    ev = db.scalar(select(LeadEvent).where(LeadEvent.title == "Reminder ready to send"))
    assert ev and "Tomorrow, 4:00 pm" in ev.body


def test_ai_call_back_is_queued_when_the_owner_chose_it(auth_client, db):
    turn_on(auth_client, callback_by="ai")
    lead = add_lead(db)
    booking.book(db, owner(db), ist(31, 17), kind="callback", lead=lead)
    assert db.scalar(select(Job).where(Job.kind == "booking_call"))


# ---- the app ----------------------------------------------------------------------------------------------------
def test_team_books_moves_and_marks_done_in_the_app(auth_client, db):
    turn_on(auth_client)
    lead = add_lead(db)
    days = auth_client.get("/api/bookings/slots?days=2").json()["days"]
    assert days[0]["label"] == "Today" and days[0]["times"][0]["time"] == "11:00 am"
    r = auth_client.post("/api/bookings", json={"at": days[1]["times"][0]["at"], "lead_id": lead.id})
    assert r.status_code == 200, r.text
    b = r.json()
    assert b["label"] == "Tomorrow, 10:00 am" and b["told"] == "drafted"
    assert auth_client.get(f"/api/leads/{lead.id}").json()["booking"]["id"] == b["id"]
    r = auth_client.patch(f"/api/bookings/{b['id']}", json={"at": ist(31, 12).isoformat() + "Z"})
    assert r.json()["label"] == "Tomorrow, 12:00 pm"
    r = auth_client.patch(f"/api/bookings/{b['id']}", json={"status": "done"})
    assert r.json()["status"] == "done"
    listed = auth_client.get("/api/bookings").json()["bookings"]
    assert [x["id"] for x in listed] == [b["id"]]


def test_someone_elses_bookings_are_private(auth_client, other_client, db):
    turn_on(auth_client)
    b = booking.book(db, owner(db), ist(30, 11), name="A")
    assert other_client.patch(f"/api/bookings/{b.id}", json={"status": "done"}).status_code == 404
    assert other_client.get("/api/bookings").json()["bookings"] == []


# ---- public booking page ----------------------------------------------------------------------------------------
def test_public_booking_page(auth_client, client, db):
    key = auth_client.get("/api/bookings/settings").json()["page_url"].rsplit("/", 1)[-1]
    assert client.get(f"/api/public/book/{key}").status_code == 404  # hours not confirmed yet
    turn_on(auth_client)
    page = client.get(f"/api/public/book/{key}").json()
    at = page["days"][0]["times"][0]["at"]
    r = client.post(f"/api/public/book/{key}", json={"at": at, "name": "Asha", "phone": "98765 43210"})
    assert r.status_code == 200 and r.json()["label"] == "Today, 11:00 am"
    lead = db.scalar(select(Lead).where(Lead.name == "Asha"))
    assert lead.phone == "+919876543210" and lead.source == "booking"
    assert db.scalar(select(Booking.lead_id)) == lead.id
    r = client.post(f"/api/public/book/{key}", json={"at": at, "name": "Bala", "phone": "9123456780"})
    assert r.status_code == 409
    assert client.get(f"/api/public/book/{key}").json()["days"][0]["times"][0]["time"] == "11:30 am"


@pytest.mark.parametrize("text, books", [
    ("Can I book a visit?", True), ("book a site visit", True), ("slots available?", True),
    ("kya appointment mil sakta hai", True), ("please call me back", True),
    ("What is the booking amount?", False), ("I visited your site, price?", False),
    ("don't call me, whatsapp only", False), ("call mat karo", False),
])
def test_only_clear_asks_start_a_booking(auth_client, db, text, books):
    turn_on(auth_client)
    lead = add_lead(db)
    assert (booking.handle_message(db, owner(db), lead, text, "en") is not None) is books


# ---- calendar feed for Google / Apple / Outlook ----------------------------------------------------------------------
def test_calendar_feed_lists_bookings_and_needs_the_secret_link(auth_client, client, db):
    turn_on(auth_client)
    user = owner(db)
    booking.book(db, user, ist(30, 11), name="Ravi, Kumar")
    url = auth_client.get("/api/bookings/feed").json()["url"]
    path = url[url.index("/api/"):]
    r = client.get(path)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/calendar")
    assert "BEGIN:VEVENT" in r.text and "SUMMARY:Visit: Ravi\\, Kumar" in r.text and "DTSTART:20261130T053000Z" in r.text
    assert client.get(path.replace(".ics", "x.ics")).status_code == 404  # a tampered link shows nothing


def test_a_time_agreed_on_a_call_goes_on_the_calendar(auth_client, db):
    turn_on(auth_client)
    a = auth_client.post("/api/voice/agents", json={"name": "Desk", "language": "en-IN", "greeting": "Hi.",
                                                   "questions": ["May I have your name?", "What's your phone number?",
                                                                 "When would you like to visit?"]}).json()
    cid = auth_client.post(f"/api/voice/agents/{a['id']}/calls").json()["call"]["id"]
    from app.models import Call
    db.get(Call, cid).channel = "phone"  # a real call (a practice call never books)
    db.commit()
    for text in ["Yes", "Ravi Kumar", "+919876543210", "today at 4 pm"]:
        r = auth_client.post(f"/api/voice/calls/{cid}/turn", json={"text": text})
        assert r.status_code == 200, r.text
    assert r.json()["status"] == "completed"
    b = db.scalar(select(Booking).where(Booking.source == "call"))
    assert b and b.starts_at == ist(30, 16) and b.kind == "visit" and b.lead_id


def test_a_question_back_on_a_call_is_not_taken_as_the_answer(auth_client, db):
    a = auth_client.post("/api/voice/agents", json={"name": "Desk", "language": "en-IN", "greeting": "Hi.",
                                                   "questions": ["May I have your name?", "What's your phone number?"]}).json()
    cid = auth_client.post(f"/api/voice/agents/{a['id']}/calls").json()["call"]["id"]
    r = auth_client.post(f"/api/voice/calls/{cid}/turn", json={"text": "Where are you located?"}).json()
    assert r["call"]["answers"] == {} and r["status"] == "active"


def _time_call(auth_client, db):
    a = auth_client.post("/api/voice/agents", json={"name": "Desk", "language": "en-IN", "greeting": "Hi.",
                                                   "questions": ["May I have your name?", "When would you like to visit?",
                                                                 "What's your phone number?"]}).json()
    cid = auth_client.post(f"/api/voice/agents/{a['id']}/calls").json()["call"]["id"]
    from app.models import Call
    db.get(Call, cid).channel = "phone"
    db.commit()
    say = lambda text: auth_client.post(f"/api/voice/calls/{cid}/turn", json={"text": text}).json()
    say("Yes, go ahead")
    return say


def test_a_taken_time_on_a_call_offers_the_nearest_and_books_it_on_yes(auth_client, db):
    """4 pm is taken: the assistant offers the nearest free time on the call and books it only after a yes."""
    turn_on(auth_client)
    booking.book(db, owner(db), ist(30, 16), name="Someone else")
    say = _time_call(auth_client, db)
    say("Ravi Kumar")
    r = say("today at 4 pm")
    assert "already booked" in r["reply"] and "Does that work" in r["reply"] and r["status"] == "active"
    assert db.scalar(select(Booking).where(Booking.source == "call")) is None  # nothing booked before they agree
    say("Yes, that's fine")
    r = say("+919876543210")
    assert r["status"] == "completed"
    b = db.scalar(select(Booking).where(Booking.source == "call"))
    assert b and b.starts_at in (ist(30, 15, 30), ist(30, 16, 30))


def test_saying_no_to_the_offered_time_asks_for_another(auth_client, db):
    turn_on(auth_client)
    booking.book(db, owner(db), ist(30, 16), name="Someone else")
    say = _time_call(auth_client, db)
    say("Ravi Kumar")
    say("today at 4 pm")
    r = say("No, that doesn't suit me")
    assert "When would you like to visit?" not in r["call"]["answers"] and r["status"] == "active"
    say("tomorrow at 11 am")  # free: agreed straight away
    r = say("+919876543210")
    assert r["status"] == "completed"
    b = db.scalar(select(Booking).where(Booking.source == "call"))
    assert b and b.starts_at == ist(31, 11)


def test_a_leaked_calendar_link_can_be_reset(auth_client, client, db):
    turn_on(auth_client)
    old = auth_client.get("/api/bookings/feed").json()["url"]
    assert auth_client.get("/api/bookings/feed").json()["url"] == old  # the same link until reset
    new = auth_client.post("/api/bookings/feed/reset").json()["url"]
    assert new != old
    assert client.get(old[old.index("/api/"):]).status_code == 404
    assert client.get(new[new.index("/api/"):]).status_code == 200


@pytest.mark.parametrize("typed", ["098480 22338", "98480 22338 / 98480 22339", "+91 98480 22338"])
def test_booking_reads_the_number_however_it_is_typed(auth_client, client, db, typed):
    key = turn_on(auth_client)["page_url"].rsplit("/", 1)[-1]
    at = client.get(f"/api/public/book/{key}").json()["days"][0]["times"][0]["at"]
    assert client.post(f"/api/public/book/{key}", json={"at": at, "name": "Asha", "phone": typed}).status_code == 200
    assert db.scalar(select(Lead.phone)) == "+919848022338"


# ---- services, and the confirmation for people who book on the page ------------------------------------------------
SALON = [{"name": "Haircut", "minutes": 30}, {"name": "Bridal makeup", "minutes": 120}]


def page_key(auth_client) -> str:
    return auth_client.get("/api/bookings/settings").json()["page_url"].rsplit("/", 1)[-1]


def test_services_start_from_sign_up_and_the_owner_can_change_them(auth_client, db):
    owner(db).onboarding_answers = {"profile": {"services": ["Haircut", "Facial"]}}
    db.commit()
    assert turn_on(auth_client)["services"] == [{"name": "Haircut", "minutes": 30}, {"name": "Facial", "minutes": 30}]
    assert turn_on(auth_client, services=SALON)["services"] == SALON
    assert turn_on(auth_client, services=[])["services"] == []  # cleared, not back to the sign-up list
    assert auth_client.put("/api/bookings/settings", json={"services": [{"name": "X", "minutes": 7}]}).status_code == 400


def test_a_long_service_takes_its_whole_time(auth_client, client, db):
    turn_on(auth_client, services=SALON)
    key = page_key(auth_client)
    booking.book(db, owner(db), ist(31, 12), name="Asha")  # 12:00 to 12:30 tomorrow
    times = {d["label"]: [x["time"] for x in d["times"]] for d in
             client.get(f"/api/public/book/{key}?service=Bridal makeup").json()["days"]}["Tomorrow"]
    assert times[:2] == ["10:00 am", "12:30 pm"] and times[-1] == "5:00 pm"  # clear of 12:00, and done by closing at 7 pm
    body = {"name": "Bala", "phone": "98765 43210", "service": "Bridal makeup"}
    assert client.post(f"/api/public/book/{key}", json={**body, "at": ist(31, 11).isoformat() + "Z"}).status_code == 409
    r = client.post(f"/api/public/book/{key}", json={**body, "at": ist(31, 14).isoformat() + "Z"})
    assert r.status_code == 200 and r.json()["service"] == "Bridal makeup" and r.json()["told"] is False
    b = db.scalar(select(Booking).where(Booking.name == "Bala"))
    assert b.ends_at - b.starts_at == timedelta(hours=2)
    assert not booking.is_free(db, owner(db).id, "visit", ist(31, 15))
    booking.move(db, owner(db), b, ist(31, 15))  # overlaps only itself, and keeps its two hours
    assert b.ends_at == ist(31, 17)
    with pytest.raises(booking.SlotTaken):
        booking.move(db, owner(db), b, ist(31, 18))  # would run past closing time


def test_a_service_the_business_does_not_offer_is_refused(auth_client, client, db):
    turn_on(auth_client, services=SALON)
    key = page_key(auth_client)
    r = client.post(f"/api/public/book/{key}", json={"at": ist(31, 14).isoformat() + "Z", "name": "B", "phone": "9876543210", "service": "Tattoo"})
    assert r.status_code == 400 and not db.scalar(select(Booking.id))


def test_booking_on_the_page_is_confirmed_with_the_approved_template(auth_client, client, db, mock_http):
    import json
    from .helpers import connect
    turn_on(auth_client, services=SALON)
    connect(db, "owner@example.com", "whatsapp", {"access_token": "t"}, {"phone_number_id": "PN1", "booking_template": "booking_done"})
    sent = mock_http.post("https://graph.facebook.com/v21.0/PN1/messages").respond(json={"messages": [{"id": "wamid.1"}]})
    r = client.post(f"/api/public/book/{page_key(auth_client)}", json={"at": ist(31, 14).isoformat() + "Z", "name": "Asha Rao",
                                                                        "phone": "9876543210", "service": "Haircut"})
    assert r.json()["told"] is True
    tpl = json.loads(sent.calls[0].request.content)["template"]
    assert tpl["name"] == "booking_done"
    assert [x["text"] for x in tpl["components"][0]["parameters"]] == ["Asha", "Tomorrow, 2:00 pm"]


def test_the_page_says_the_same_words_that_are_saved_as_consent():
    from pathlib import Path
    from app.consent import BOOKING_NOTICE
    page = (Path(__file__).parents[2] / "frontend/src/pages/Book.jsx").read_text()
    assert BOOKING_NOTICE.replace("{business}", "{page.business}") in page
