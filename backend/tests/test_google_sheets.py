"""Leads copied to a Google Sheet in the owner's own Drive (app/google_sheets.py) and bookings to their Google
Calendar (app/google_calendar.py)."""
import json
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx
from sqlalchemy import select

from app import google_calendar, google_sheets
from app.config import settings
from app.consent import MISSED_CALL_TITLE
from app.models import Booking, Campaign, Integration, Job, Lead, LeadEvent, User, utcnow
from app.security import decrypt_json

from .helpers import connect

SHEETS = google_sheets.API
DRIVE_FILE = "https://www.googleapis.com/auth/drive.file"
CAL = "https://www.googleapis.com/auth/calendar.app.created"


def _owner(db, email="owner@example.com"):
    return db.scalar(select(User).where(User.email == email))


def _sheets_on(db, email="owner@example.com", **meta):
    return connect(db, email, "google", {"access_token": "ya29", "refresh_token": "r", "expires_in": 3600},
                   meta={"scopes": ["openid", DRIVE_FILE], "sheets_on": True, **meta})


def _mock_google(mock_http, sheet_id="S1"):
    routes = {
        "create": mock_http.post(SHEETS).respond(json={"spreadsheetId": sheet_id, "spreadsheetUrl": f"https://docs.google.com/{sheet_id}",
                                                       "sheets": [{"properties": {"sheetId": i}} for i in range(6)]}),
        "look": mock_http.get(f"{SHEETS}/{sheet_id}").respond(json={"sheets": []}),
        "format": mock_http.post(f"{SHEETS}/{sheet_id}:batchUpdate").respond(json={}),
        "write": mock_http.post(f"{SHEETS}/{sheet_id}/values:batchUpdate").respond(json={}),
        "clear": mock_http.post(f"{SHEETS}/{sheet_id}/values:batchClear").respond(json={}),
    }
    return routes


def _mock_paint(mock_http, titles, sheet_id="S1", rules=()):
    return mock_http.get(f"{SHEETS}/{sheet_id}").respond(json={"sheets": [
        {"properties": {"sheetId": i, "title": t}, **({"conditionalFormats": [{}]} if t in rules else {})} for i, t in enumerate(titles)]})


def _leads(db, uid):
    camp = Campaign(user_id=uid, platform="meta", name="Diwali offer")
    db.add(camp)
    db.flush()
    ad = Lead(user_id=uid, name="Ravi", phone="+919848022001", source="meta", campaign_id=camp.id, message="Price?")
    web = Lead(user_id=uid, name="Sita", phone="+919848022002", source="website", message="=HYPERLINK(\"x\")", stage="won")
    miss = Lead(user_id=uid, phone="+919848022003", source="voice", message="Called and nobody answered.")
    hand = Lead(user_id=uid, name="Old friend", phone="+919848022004", source="manual")
    db.add_all([ad, web, miss, hand])
    db.flush()
    db.add(LeadEvent(user_id=uid, lead_id=miss.id, kind="call", title=MISSED_CALL_TITLE))
    start = utcnow() + timedelta(days=1)
    db.add(Booking(user_id=uid, lead_id=web.id, kind="visit", starts_at=start, ends_at=start + timedelta(minutes=30), seat=0))
    db.commit()
    return ad, web, miss, hand


def test_tabs_columns_and_where_each_lead_goes(auth_client, db):
    uid = _owner(db).id
    ad, web, miss, hand = _leads(db, uid)
    tabs = google_sheets.build(db, db.get(User, uid))
    assert list(tabs) == ["All leads", "Ads", "Website", "WhatsApp", "Missed calls", "Bookings"]
    for rows in tabs.values():
        assert rows[0] == ["Name", "Phone", "Source", "Ad", "Language", "First message", "Status", "Booked time",
                           "Date", "Last contact"]
    names = {t: [r[1] for r in rows[1:]] for t, rows in tabs.items()}
    assert names["All leads"] == [ad.phone, web.phone, miss.phone, hand.phone]  # oldest first, so rows keep their place
    assert names["Ads"] == [ad.phone] and names["Website"] == [web.phone] and names["Missed calls"] == [miss.phone]
    assert names["WhatsApp"] == [] and names["Bookings"] == [web.phone]
    ad_row = tabs["Ads"][1]
    assert ad_row[3] == "Diwali offer" and ad_row[2] == "Facebook / Instagram ad"
    web_row = tabs["Website"][1]
    assert web_row[6] == "Won" and web_row[7]  # status in the app's words, booked time filled
    assert web_row[5] == '=HYPERLINK("x")'  # written RAW, so Sheets keeps it as text (never runs it)
    assert tabs["Missed calls"][1][2] == "Missed call"


def test_first_sync_makes_the_sheet_then_only_updates_it(auth_client, db, mock_http):
    integ = _sheets_on(db)
    _leads(db, integ.user_id)
    r = _mock_google(mock_http)
    assert google_sheets.sync(db, integ.user_id)
    created = json.loads(r["create"].calls[0].request.content)
    assert [s["properties"]["title"] for s in created["sheets"]][0] == "All leads"
    assert created["properties"]["title"].endswith("· Leads")
    body = json.loads(r["write"].calls[0].request.content)
    assert body["valueInputOption"] == "RAW"
    assert body["data"][0]["range"] == "'All leads'!A1:J5"
    cleared = json.loads(r["clear"].calls[0].request.content)["ranges"]
    assert cleared[0] == "'All leads'!A6:J"  # only A-J: the owner's own columns to the right stay
    db.refresh(integ)
    assert integ.meta["spreadsheet_id"] == "S1" and integ.meta["sheets_synced_at"]
    assert google_sheets.sync(db, integ.user_id)
    assert r["create"].call_count == 1 and r["write"].call_count == 2


def test_status_carries_the_leads_colour(auth_client, db):
    uid = _owner(db).id
    ad, *_ = _leads(db, uid)
    db.add(Lead(user_id=uid, name="asdf", phone="9999999999", source="meta"))
    db.commit()
    ws = db.get(User, uid)
    rows = google_sheets.build(db, ws)["Ads"]
    assert rows[1][6] == "New · Not sure yet" and rows[2][6] == "New · Fake"  # a fake keeps its row, so notes stay beside it
    ad.synced = {"owner_says": "fake"}
    db.commit()
    assert google_sheets.build(db, ws)["Ads"][1][6] == "New · Fake"


def test_status_cells_are_tinted_once_and_only_on_aimvas_tabs(auth_client, db, mock_http):
    integ = _sheets_on(db, spreadsheet_id="S1")
    r = _mock_google(mock_http)
    looked = _mock_paint(mock_http, ["All leads", "Ads", "My notes"], rules=["Ads"])
    assert google_sheets.sync(db, integ.user_id)
    reqs = json.loads(r["format"].calls[-1].request.content)["requests"]
    rules = [q["addConditionalFormatRule"]["rule"] for q in reqs]
    assert {x["ranges"][0]["sheetId"] for x in rules} == {0}  # not a tab that has rules, not the owner's own tab
    assert {x["booleanRule"]["condition"]["values"][0]["userEnteredValue"] for x in rules} == {
        "· Ready", "· Interested", "· Not sure yet", "· Fake"}
    assert google_sheets.sync(db, integ.user_id) and looked.call_count == 1


def test_a_failed_tint_never_stops_the_leads(auth_client, db, mock_http):
    integ = _sheets_on(db, spreadsheet_id="S1")
    _mock_google(mock_http)
    mock_http.get(f"{SHEETS}/S1").respond(500)
    assert google_sheets.sync(db, integ.user_id)
    db.refresh(integ)
    assert integ.meta["sheets_synced_at"] and not integ.meta["sheets_painted"]


def test_a_deleted_sheet_is_made_again(auth_client, db, mock_http):
    integ = _sheets_on(db, spreadsheet_id="GONE")
    mock_http.post(f"{SHEETS}/GONE/values:batchUpdate").respond(404, json={})
    r = _mock_google(mock_http, "S2")
    assert google_sheets.sync(db, integ.user_id)
    db.refresh(integ)
    assert integ.meta["spreadsheet_id"] == "S2" and r["write"].called


def test_saving_a_lead_queues_one_sync_for_that_project_only(auth_client, other_client, db):
    _sheets_on(db)
    auth_client.post("/api/leads", json={"name": "A", "phone": "+919811111111"})
    auth_client.post("/api/leads", json={"name": "B", "phone": "+919822222222"})
    other_client.post("/api/leads", json={"name": "C", "phone": "+919833333333"})
    owner, intruder = _owner(db), _owner(db, "intruder@example.com")
    jobs = list(db.scalars(select(Job).where(Job.kind == "sheets_sync")))
    assert {j.user_id for j in jobs} == {owner.id}  # the other project has no sheet: nothing for it
    assert len(jobs) == 1  # two leads in the same minute: one sync
    assert intruder.id not in {j.payload["user_id"] for j in jobs}


def test_nothing_is_queued_without_sheets(auth_client, db):
    auth_client.post("/api/leads", json={"name": "A", "phone": "+919811111111"})
    assert db.scalar(select(Job).where(Job.kind == "sheets_sync")) is None


def test_connect_asks_only_for_files_aimva_makes_and_switches_sheets_on(auth_client, db, mock_http, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "gid")
    monkeypatch.setattr(settings, "google_client_secret", "gs")
    url = auth_client.get("/api/integrations/google/connect", params={"want": "sheets", "back": "/app/leads"}).json()["url"]
    q = parse_qs(urlparse(url).query)
    assert q["scope"] == [f"openid email {DRIVE_FILE}"] and q["include_granted_scopes"] == ["true"]
    import jwt
    id_token = jwt.encode({"email": "shop@gmail.com"}, "x", "HS256")
    mock_http.post("https://oauth2.googleapis.com/token").respond(json={
        "access_token": "ya29", "refresh_token": "1//r", "expires_in": 3600, "id_token": id_token,
        "scope": f"openid {DRIVE_FILE} https://www.googleapis.com/auth/userinfo.email"})
    r = auth_client.get("/api/integrations/google/callback", params={"code": "c", "state": q["state"][0]},
                        follow_redirects=False)
    assert r.headers["location"].endswith("/app/leads?connected=google_sheets")  # back where the nudge was
    integ = db.scalar(select(Integration).where(Integration.provider == "google"))
    assert integ.meta["sheets_on"] and integ.meta["email"] == "shop@gmail.com"
    assert decrypt_json(integ.secret)["refresh_token"] == "1//r"
    assert db.scalar(select(Job).where(Job.kind == "sheets_sync", Job.user_id == integ.user_id))
    listed = next(i for i in auth_client.get("/api/integrations").json() if i["provider"] == "google")
    assert listed["sheets"]["on"] and listed["email"] == "shop@gmail.com"
    assert "ya29" not in json.dumps(listed)


def test_unticked_access_leaves_sheets_off(auth_client, db, mock_http, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "gid")
    url = auth_client.get("/api/integrations/google/connect", params={"want": "sheets"}).json()["url"]
    state = parse_qs(urlparse(url).query)["state"][0]
    mock_http.post("https://oauth2.googleapis.com/token").respond(json={"access_token": "a", "scope": "openid"})
    r = auth_client.get("/api/integrations/google/callback", params={"code": "c", "state": state}, follow_redirects=False)
    assert "error=google_sheets_unticked" in r.headers["location"]
    integ = db.scalar(select(Integration).where(Integration.provider == "google"))
    assert not google_sheets.is_on(integ)


def test_back_link_must_stay_inside_the_app(auth_client, db, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "gid")
    import jwt
    for bad in ("https://evil.example", "//evil.example", "/app//evil"):
        url = auth_client.get("/api/integrations/google/connect", params={"want": "sheets", "back": bad}).json()["url"]
        st = jwt.decode(parse_qs(urlparse(url).query)["state"][0], settings.secret_key, algorithms=["HS256"])
        assert st["b"] == ""


def test_browser_cannot_set_the_sheet_or_scopes(auth_client, db):
    _sheets_on(db)
    for meta in ({"spreadsheet_id": "theirs"}, {"scopes": [DRIVE_FILE]}, {"needs_reconnect": False}):
        assert auth_client.patch("/api/integrations/google/meta", json={"meta": meta}).status_code == 400
    assert auth_client.patch("/api/integrations/google/meta", json={"meta": {"sheets_on": False}}).status_code == 200


def test_removed_access_asks_to_connect_again(auth_client, db, mock_http, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "gid")
    integ = _sheets_on(db)
    integ.connected_at = utcnow() - timedelta(hours=2)
    db.commit()
    mock_http.post("https://oauth2.googleapis.com/token").respond(400, json={"error": "invalid_grant"})
    assert google_sheets.sync(db, integ.user_id) is False
    db.refresh(integ)
    assert integ.meta["needs_reconnect"]
    r = auth_client.post("/api/integrations/google/sheets/sync")
    assert r.status_code == 409


def test_old_sheet_id_sync_is_gone(auth_client):
    assert auth_client.post("/api/leads/sync/google").status_code == 404


# ---- Calendar ---------------------------------------------------------------------------------------------------------
def _cal_on(db, monkeypatch, **meta):
    monkeypatch.setattr(settings, "feature_google_calendar", True)
    return connect(db, "owner@example.com", "google", {"access_token": "ya29", "refresh_token": "r", "expires_in": 3600},
                   meta={"scopes": ["openid", CAL], "calendar_on": True, **meta})


def _booking(db, uid, **kw):
    start = utcnow() + timedelta(days=2)
    b = Booking(user_id=uid, kind="visit", starts_at=start, ends_at=start + timedelta(minutes=30), seat=0,
                name="Ravi", phone="+919848022001", **kw)
    db.add(b)
    db.commit()
    return b


def test_calendar_is_hidden_until_switched_on(auth_client, db, monkeypatch):
    monkeypatch.setattr(settings, "google_client_id", "gid")
    assert auth_client.get("/api/integrations/google/connect", params={"want": "calendar"}).status_code == 404
    integ = connect(db, "owner@example.com", "google", {"access_token": "a"}, meta={"scopes": [CAL], "calendar_on": True})
    b = _booking(db, integ.user_id)
    assert google_calendar.sync_booking(db, integ.user_id, b.id) == "off"


def test_booking_goes_to_aimvas_own_calendar_and_cancel_removes_it(auth_client, db, mock_http, monkeypatch):
    integ = _cal_on(db, monkeypatch)
    b = _booking(db, integ.user_id)
    api = google_calendar.API
    made = mock_http.post(f"{api}/calendars").respond(json={"id": "cal1"})
    eid = google_calendar.event_id(b)
    put = mock_http.put(f"{api}/calendars/cal1/events/{eid}").respond(404, json={})
    post = mock_http.post(f"{api}/calendars/cal1/events").respond(json={"id": eid})
    assert google_calendar.sync_booking(db, integ.user_id, b.id) == "saved"
    ev = json.loads(post.calls[0].request.content)
    assert ev["id"] == eid and ev["summary"].endswith("Ravi") and "+919848022001" in ev["description"]
    assert made.call_count == 1 and put.called
    db.refresh(integ)
    assert integ.meta["calendar_id"] == "cal1"
    b.status, b.seat = "cancelled", None
    db.commit()
    gone = mock_http.delete(f"{api}/calendars/cal1/events/{eid}").respond(204)
    assert google_calendar.sync_booking(db, integ.user_id, b.id) == "removed" and gone.called
    assert made.call_count == 1  # the calendar is made once


def test_calendar_entry_says_what_they_asked(auth_client, db, monkeypatch):
    integ = _cal_on(db, monkeypatch)
    lead = Lead(user_id=integ.user_id, name="Ravi", phone="+919848022001", source="website",
                message="Do you do root canals?\nCame from: Instagram")
    db.add(lead)
    db.commit()
    text = google_calendar.body(db, _booking(db, integ.user_id, lead_id=lead.id), db.get(User, integ.user_id))["description"]
    assert "They asked: Do you do root canals?" in text and "Came from" not in text and f"/app/leads?lead={lead.id}" in text


def test_saving_a_booking_queues_its_calendar_copy(auth_client, db, monkeypatch):
    integ = _cal_on(db, monkeypatch)
    b = _booking(db, integ.user_id)
    job = db.scalar(select(Job).where(Job.kind == "gcal_sync"))
    assert job and job.payload == {"user_id": integ.user_id, "booking_id": b.id}


def test_event_ids_are_ones_google_accepts(auth_client, db):
    b = Booking(id=123, user_id=45)
    eid = google_calendar.event_id(b)
    assert 5 <= len(eid) and all(ch in "abcdefghijklmnopqrstuv0123456789" for ch in eid)


# ---- a sheet the owner already has (Google's file picker) -----------------------------------------------------------
def test_picked_sheet_gets_aimva_tabs_and_owner_tabs_are_left_alone(auth_client, db, mock_http):
    integ = _sheets_on(db)
    _leads(db, integ.user_id)
    sid = "OwnersOldSheet_1"
    meta = mock_http.get(f"{SHEETS}/{sid}").respond(json={
        "properties": {"title": "Cyber Homes Website Leads"}, "spreadsheetUrl": "https://docs.google.com/x",
        "sheets": [{"properties": {"title": "Sheet1"}}, {"properties": {"title": "All leads"}}]})
    add = mock_http.post(f"{SHEETS}/{sid}:batchUpdate").respond(json={})
    write = mock_http.post(f"{SHEETS}/{sid}/values:batchUpdate").respond(json={})
    clear = mock_http.post(f"{SHEETS}/{sid}/values:batchClear").respond(json={})
    r = auth_client.post("/api/integrations/google/sheets/use", json={"spreadsheet_id": sid})
    assert r.status_code == 200 and r.json()["adopted"] and r.json()["title"] == "Cyber Homes Website Leads"
    added = [q["addSheet"]["properties"]["title"] for q in json.loads(add.calls[0].request.content)["requests"]]
    assert added[0] == "AIMVA · All leads" and len(added) == 6  # their own "All leads" tab is not ours to rewrite
    db.refresh(integ)
    assert google_sheets.sync(db, integ.user_id)
    ranges = [d["range"] for d in json.loads(write.calls[0].request.content)["data"]]
    assert all(x.startswith("'AIMVA · ") for x in ranges)
    assert all(x.startswith("'AIMVA · ") for x in json.loads(clear.calls[0].request.content)["ranges"])
    assert meta.called


def test_a_sheet_aimva_cannot_open_is_refused(auth_client, db, mock_http):
    _sheets_on(db)
    mock_http.get(f"{SHEETS}/NotGranted").respond(404, json={})
    r = auth_client.post("/api/integrations/google/sheets/use", json={"spreadsheet_id": "NotGranted"})
    assert r.status_code == 400
    integ = db.scalar(select(Integration).where(Integration.provider == "google"))
    db.refresh(integ)
    assert not integ.meta.get("spreadsheet_id")


def test_bad_sheet_ids_never_reach_google(auth_client, db):
    _sheets_on(db)
    for bad in ("../../x", "a/b", "x?y=1"):
        assert auth_client.post("/api/integrations/google/sheets/use", json={"spreadsheet_id": bad}).status_code == 422


def test_back_to_a_fresh_aimva_sheet(auth_client, db):
    integ = _sheets_on(db, spreadsheet_id="Old", sheets_adopted=True)
    r = auth_client.post("/api/integrations/google/sheets/use", json={"spreadsheet_id": ""})
    assert r.status_code == 200 and not r.json()["adopted"]
    db.refresh(integ)
    assert integ.meta["spreadsheet_id"] == ""


def test_a_deleted_tab_is_added_back(auth_client, db, mock_http):
    integ = _sheets_on(db, spreadsheet_id="S3")
    writes = mock_http.post(f"{SHEETS}/S3/values:batchUpdate").mock(side_effect=[httpx.Response(400, json={}), httpx.Response(200, json={})])
    mock_http.get(f"{SHEETS}/S3").respond(json={"sheets": [{"properties": {"sheetId": 0, "title": "All leads"}}]})
    add = mock_http.post(f"{SHEETS}/S3:batchUpdate").respond(json={})
    mock_http.post(f"{SHEETS}/S3/values:batchClear").respond(json={})
    assert google_sheets.sync(db, integ.user_id)
    assert writes.call_count == 2 and len(json.loads(add.calls[0].request.content)["requests"]) == 5


def test_picker_needs_its_keys_and_a_connection(auth_client, db, monkeypatch):
    assert auth_client.get("/api/integrations/google/sheets/picker").status_code == 400
    _sheets_on(db)
    assert auth_client.get("/api/integrations/google/sheets/picker").status_code == 400  # no picker keys yet
    monkeypatch.setattr(settings, "google_picker_api_key", "AIza-browser")
    monkeypatch.setattr(settings, "google_project_number", "1234")
    d = auth_client.get("/api/integrations/google/sheets/picker").json()
    assert d == {"api_key": "AIza-browser", "app_id": "1234", "token": "ya29"}


def test_browser_cannot_mark_a_sheet_adopted(auth_client, db):
    _sheets_on(db)
    assert auth_client.patch("/api/integrations/google/meta", json={"meta": {"sheets_adopted": True}}).status_code == 400
