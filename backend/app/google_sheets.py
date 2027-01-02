"""A copy of each project's leads in a Google Sheet in the owner's own Google Drive.

The owner presses "Connect Google Sheets" once (Settings, or the nudge after their first lead). Google asks for the
narrow drive.file access: AIMVA can only see and change files it made itself, nothing else in their Drive. AIMVA then
makes one spreadsheet for the project, named after the business, and keeps it up to date. The sheet lives in the
owner's Drive, so the leads stay theirs (no AIMVA-held sheet, no Apps Script).

Tabs: All leads first, then one per first source (Ads, Website, WhatsApp, Missed calls) and Bookings (every lead with
a booked visit or call back). Columns are the same on every tab. One way only, AIMVA -> sheet: each sync rewrites
columns A-J from the database, oldest lead first, so rows keep their place, a status change shows up on the same row,
and anything the owner types in column K onwards stays where it was.

Syncing is a background job ("sheets_sync"). Any saved change to a project's leads, bookings, messages or calls
queues one (at most one a minute per project, see `nudge`), so Sheets never slows down a request and a Google outage
only delays the copy.
"""
import logging
import time
from datetime import datetime
from typing import Optional

import httpx
from sqlalchemy import event, func, select
from sqlalchemy.orm import Session

from .models import Booking, Call, Campaign, Integration, Lead, LeadEvent, User, WaMessage, utcnow

log = logging.getLogger("aimva.sheets")

API = "https://sheets.googleapis.com/v4/spreadsheets"
SCOPE = "https://www.googleapis.com/auth/drive.file"
TABS = ["All leads", "Ads", "Website", "WhatsApp", "Missed calls", "Bookings"]
# In a sheet the owner already had (picked with Google's file picker), AIMVA only adds tabs of its own, named so they
# can't be mistaken for (or overwrite) the owner's tabs, e.g. the one their website form or Apps Script fills.
ADOPTED_PREFIX = "AIMVA · "
HEADER = ["Name", "Phone", "Source", "Ad", "Language", "First message", "Status", "Booked time", "Date", "Last contact"]
LAST_COL = "J"  # HEADER has 10 columns; nothing right of J is ever touched
STATUS = {"new": "New", "contacted": "Contacted", "qualified": "Qualified", "won": "Won", "lost": "Lost"}  # as on Leads
SOURCE = {"meta": "Facebook / Instagram ad", "google": "Google ad", "linkedin": "LinkedIn ad", "website": "Website",
          "whatsapp": "WhatsApp", "voice": "Phone call", "manual": "Added by you", "import": "Your customer list", "booking": "Booking page"}
# The Leads page's colours as light cell tints. The word is always in the cell too.
TINT = {"green": (0.82, 0.94, 0.86), "yellow": (1.0, 0.95, 0.75), "orange": (1.0, 0.88, 0.78), "red": (0.98, 0.83, 0.82)}
AD_SOURCES = ("meta", "google", "linkedin")
FIRST_MESSAGE_MAX = 400
TIMEOUT = 30


class SheetsError(Exception):
    pass


# ---- who is connected -----------------------------------------------------------------------------------------------
def integration(db: Session, user_id: int) -> Optional[Integration]:
    return db.scalar(select(Integration).where(Integration.user_id == user_id, Integration.provider == "google"))


def has_scope(integ: Optional[Integration], scope: str = SCOPE) -> bool:
    return bool(integ) and scope in ((integ.meta or {}).get("scopes") or [])


def is_on(integ: Optional[Integration]) -> bool:
    return has_scope(integ) and bool((integ.meta or {}).get("sheets_on"))


def picker_available() -> bool:
    from .config import settings
    return bool(settings.google_picker_api_key and settings.google_project_number)


def status(integ: Optional[Integration]) -> dict:
    """What Settings and the Leads page show. Never the token, never an error from Google word for word."""
    m = (integ.meta or {}) if integ else {}
    return {"on": is_on(integ), "url": m.get("spreadsheet_url", "") if is_on(integ) else "",
            "title": m.get("spreadsheet_title", "") if is_on(integ) else "", "adopted": bool(m.get("sheets_adopted")),
            "can_pick": picker_available(),
            "last_synced_at": m.get("sheets_synced_at", ""), "needs_reconnect": bool(m.get("needs_reconnect")),
            "problem": bool(m.get("sheets_problem"))}


def _set_meta(db: Session, integ: Integration, **kw) -> None:
    integ.meta = {**(integ.meta or {}), **kw}
    db.commit()


# ---- queueing -------------------------------------------------------------------------------------------------------
def queue(db: Session, user_id: int, bg=None, delay_s: float = 0) -> None:
    """Sync this project's sheet soon. At most one waiting sync per project per minute. Never raises."""
    from . import jobs
    try:
        jobs.start(bg, db, "sheets_sync", {"user_id": user_id}, user_id=user_id,
                   key=f"sheets_sync:{user_id}:{int(time.time() // 60)}", delay_s=delay_s, max_attempts=3)
    except Exception:  # noqa: BLE001
        log.info("sheets: couldn't queue a sync for %s", user_id, exc_info=True)


def nudge(user_ids: set, booking_ids: set = frozenset()) -> None:
    """After a commit that changed leads or bookings: queue a sheet sync for each of those projects that has Sheets
    on, and a calendar copy for each changed booking whose project has Calendar on. The short wait lets a burst of
    changes (a lead, its welcome message, its first call) go out as one sync."""
    if not user_ids:
        return
    from .db import SessionLocal
    db = SessionLocal()
    try:
        rows = list(db.scalars(select(Integration).where(Integration.provider == "google",
                                                         Integration.user_id.in_(list(user_ids)))))
        for integ in rows:
            if is_on(integ):
                queue(db, integ.user_id, delay_s=20)
        cal = [i.user_id for i in rows if (i.meta or {}).get("calendar_on")]
        if cal and booking_ids:
            from . import google_calendar
            for bid, uid in db.execute(select(Booking.id, Booking.user_id).where(Booking.id.in_(list(booking_ids)))):
                if uid in cal:
                    google_calendar.queue(db, uid, bid)
    except Exception:  # noqa: BLE001  (a copy in Google must never break saving a lead)
        log.info("google: nudge failed", exc_info=True)
    finally:
        db.close()


WATCHED = (Lead, LeadEvent, Booking, WaMessage, Call)


@event.listens_for(Session, "after_flush")
def _note_changes(session, _ctx) -> None:
    ids = session.info.setdefault("google_dirty", set())
    bookings = session.info.setdefault("google_bookings", set())
    for obj in list(session.new) + list(session.dirty) + list(session.deleted):
        if isinstance(obj, WATCHED) and getattr(obj, "user_id", None):
            ids.add(obj.user_id)
            if isinstance(obj, Booking) and obj.id and obj not in session.deleted:
                bookings.add(obj.id)


@event.listens_for(Session, "after_commit")
def _after_commit(session) -> None:
    ids = session.info.pop("google_dirty", None)
    bookings = session.info.pop("google_bookings", None) or set()
    if ids:
        nudge(ids, bookings)


@event.listens_for(Session, "after_rollback")
def _after_rollback(session) -> None:
    session.info.pop("google_dirty", None)
    session.info.pop("google_bookings", None)


# ---- the rows -------------------------------------------------------------------------------------------------------
def _when(at: Optional[datetime]) -> str:
    if not at:
        return ""
    from .booking import to_local
    return to_local(at).strftime("%d %b %Y, %I:%M %p").replace(" 0", " ").lstrip("0")


def build(db: Session, ws: User) -> dict:
    """{tab: [rows]} for one project, header included, oldest lead first."""
    from . import owner_lang
    from .consent import MISSED_CALL_TITLE
    uid = ws.id
    leads = list(db.scalars(select(Lead).where(Lead.user_id == uid).order_by(Lead.id)))
    ids = [l.id for l in leads]
    camps = {c.id: c.name for c in db.scalars(select(Campaign).where(Campaign.user_id == uid))}
    missed = set(db.scalars(select(LeadEvent.lead_id).where(LeadEvent.user_id == uid,
                                                            LeadEvent.title == MISSED_CALL_TITLE))) if ids else set()
    booked: dict = {}
    for b in db.scalars(select(Booking).where(Booking.user_id == uid, Booking.lead_id.is_not(None),
                                              Booking.status != "cancelled").order_by(Booking.starts_at)):
        # The next visit still to come wins; otherwise the latest one that happened.
        cur = booked.get(b.lead_id)
        if cur is None or (cur.starts_at < utcnow() and (b.starts_at >= utcnow() or b.starts_at > cur.starts_at)):
            booked[b.lead_id] = b
    last: dict = dict(db.execute(select(LeadEvent.lead_id, func.max(LeadEvent.created_at))
                                 .where(LeadEvent.user_id == uid).group_by(LeadEvent.lead_id)).all())
    for lid, at in db.execute(select(Call.lead_id, func.max(Call.created_at)).where(
            Call.user_id == uid, Call.lead_id.is_not(None)).group_by(Call.lead_id)).all():
        if at and (not last.get(lid) or at > last[lid]):
            last[lid] = at
    by_contact = dict(db.execute(select(WaMessage.contact, func.max(WaMessage.created_at))
                                 .where(WaMessage.user_id == uid).group_by(WaMessage.contact)).all())

    lang = owner_lang.project_language(db, ws)
    firsts = {l.id: " ".join((l.message or "").split())[:FIRST_MESSAGE_MAX] for l in leads}
    texts = [t for t in set(firsts.values()) if t]
    if texts and lang:
        owner_lang.fill(uid, texts, lang)  # what's missing, in one AI call; quietly skipped without AI
        shown = owner_lang.cached(db, uid, texts, lang)
    else:
        shown = {}

    from .lead_quality import WORD_OF, grades
    from .lead_reply import LANGUAGES
    quality = grades(db, uid, leads)
    tabs = {t: [HEADER] for t in TABS}
    for l in leads:
        digits = "".join(ch for ch in (l.phone or "") if ch.isdigit())
        wa_at = max((at for c, at in by_contact.items() if digits and c and c.endswith(digits[-10:])), default=None)
        contact = max([x for x in (last.get(l.id), wa_at) if x], default=None)
        b = booked.get(l.id)
        is_missed = l.source == "voice" and l.id in missed
        status_txt = STATUS.get(l.stage, (l.stage or "").title())
        word = WORD_OF.get(quality[l.id]["colour"])
        if word and l.stage != "won":
            status_txt += f" · {word}"
        if l.opted_out_at:
            status_txt += " (asked not to be messaged)"
        row = [l.name or "", l.phone or "", "Missed call" if is_missed else SOURCE.get(l.source, (l.source or "").title()),
               camps.get(l.campaign_id) or (l.source_ref if l.source in AD_SOURCES else "") or "",
               LANGUAGES.get(l.language or "", ""), shown.get(firsts[l.id], firsts[l.id]), status_txt,
               _when(b.starts_at) if b else "", "" if l.source == "import" else _when(l.created_at), _when(contact)]
        tabs["All leads"].append(row)
        tab = ("Ads" if l.source in AD_SOURCES else "Website" if l.source == "website" else
               "WhatsApp" if l.source == "whatsapp" else "Missed calls" if is_missed else None)
        if tab:
            tabs[tab].append(row)
        if b:
            tabs["Bookings"].append(row)
    return tabs


# ---- Google ---------------------------------------------------------------------------------------------------------
def _call(method: str, url: str, token: str, **kw) -> httpx.Response:
    return httpx.request(method, url, headers={"Authorization": f"Bearer {token}"}, timeout=TIMEOUT, **kw)


def _title(ws: User) -> str:
    from .projects import project_name
    return f"{project_name(ws)} · Leads"[:100]


def create(token: str, ws: User) -> dict:
    """Make the spreadsheet with its six tabs, header row frozen and bold."""
    body = {"properties": {"title": _title(ws)},
            "sheets": [{"properties": {"title": t, "index": i, "gridProperties": {"frozenRowCount": 1}}}
                       for i, t in enumerate(TABS)]}
    r = _call("POST", API, token, json=body)
    if r.status_code >= 400:
        raise SheetsError(f"create {r.status_code}")
    d = r.json()
    reqs = [{"repeatCell": {"range": {"sheetId": s["properties"]["sheetId"], "startRowIndex": 0, "endRowIndex": 1},
                            "cell": {"userEnteredFormat": {"textFormat": {"bold": True}}},
                            "fields": "userEnteredFormat.textFormat.bold"}} for s in d.get("sheets", [])]
    if reqs:
        _call("POST", f"{API}/{d['spreadsheetId']}:batchUpdate", token, json={"requests": reqs})  # looks only
    return {"spreadsheet_id": d["spreadsheetId"], "spreadsheet_url": d.get("spreadsheetUrl", "")}


def tab_title(name: str, adopted: bool) -> str:
    return f"{ADOPTED_PREFIX}{name}" if adopted else name


def ensure_tabs(token: str, sheet_id: str, adopted: bool) -> int:
    """Add any of AIMVA's tabs that are missing (a picked sheet has none yet; the owner may have deleted one).
    Never touches the owner's own tabs. Returns Google's status code (200 when the tabs are there)."""
    r = _call("GET", f"{API}/{sheet_id}", token, params={"fields": "properties.title,spreadsheetUrl,sheets.properties.title"})
    if r.status_code >= 400:
        return r.status_code
    have = {s["properties"]["title"] for s in r.json().get("sheets", [])}
    missing = [tab_title(t, adopted) for t in TABS if tab_title(t, adopted) not in have]
    if not missing:
        return 200
    reqs = [{"addSheet": {"properties": {"title": t, "gridProperties": {"frozenRowCount": 1}}}} for t in missing]
    r = _call("POST", f"{API}/{sheet_id}:batchUpdate", token, json={"requests": reqs})
    return r.status_code if r.status_code >= 400 else 200


def paint(token: str, sheet_id: str, adopted: bool) -> bool:
    """Tint the Status cells of AIMVA's tabs by lead colour. A tab that already has colour rules is left alone, so
    this can run again after a tab is added back. Looks only: a failure never stops the sync."""
    try:
        r = _call("GET", f"{API}/{sheet_id}", token, params={"fields": "sheets(properties(sheetId,title),conditionalFormats)"})
        if r.status_code >= 400:
            return False
        ours, col = {tab_title(t, adopted) for t in TABS}, HEADER.index("Status")
        from .lead_quality import WORD_OF
        reqs = [{"addConditionalFormatRule": {"index": 0, "rule": {
                    "ranges": [{"sheetId": s["properties"]["sheetId"], "startRowIndex": 1,
                                "startColumnIndex": col, "endColumnIndex": col + 1}],
                    "booleanRule": {"condition": {"type": "TEXT_CONTAINS", "values": [{"userEnteredValue": f"· {word}"}]},
                                    "format": {"backgroundColor": dict(zip(("red", "green", "blue"), TINT[colour]))}}}}}
                for s in r.json().get("sheets", [])
                if s["properties"].get("title") in ours and not s.get("conditionalFormats")
                for colour, word in WORD_OF.items()]
        return not reqs or _call("POST", f"{API}/{sheet_id}:batchUpdate", token, json={"requests": reqs}).status_code < 400
    except httpx.HTTPError:
        return False


def write(token: str, sheet_id: str, tabs: dict, adopted: bool = False) -> int:
    """Rewrite A-J of every tab and clear the rows below. Returns Google's status code (200 when done)."""
    tabs = {tab_title(t, adopted): rows for t, rows in tabs.items()}
    data = [{"range": f"'{t}'!A1:{LAST_COL}{len(rows)}", "values": rows} for t, rows in tabs.items()]
    r = _call("POST", f"{API}/{sheet_id}/values:batchUpdate", token,
              json={"valueInputOption": "RAW", "data": data})  # RAW: a lead's "=..." stays text, never a formula
    if r.status_code >= 400:
        return r.status_code
    ranges = [f"'{t}'!A{len(rows) + 1}:{LAST_COL}" for t, rows in tabs.items()]
    r = _call("POST", f"{API}/{sheet_id}/values:batchClear", token, json={"ranges": ranges})
    return r.status_code if r.status_code >= 400 else 200


def sync(db: Session, user_id: int) -> bool:
    """Bring the project's sheet up to date, making it first if needed. True when the sheet matches AIMVA."""
    from .routers.integrations import oauth_access_token
    ws = db.get(User, user_id)
    integ = integration(db, user_id)
    if not ws or not is_on(integ):
        return False
    token = oauth_access_token(db, user_id, "google")
    integ = integration(db, user_id)
    if not token or (integ.meta or {}).get("needs_reconnect"):
        return False
    m = integ.meta or {}
    tabs = build(db, ws)
    for attempt in (1, 2):
        sheet_id = m.get("spreadsheet_id")
        adopted = bool(m.get("sheets_adopted"))
        if not sheet_id:
            made = create(token, ws)
            _set_meta(db, integ, **made, sheets_adopted=False, spreadsheet_title=_title(ws))
            m, sheet_id, adopted = integ.meta, made["spreadsheet_id"], False
        code = write(token, sheet_id, tabs, adopted)
        painted = m.get("sheets_painted") == sheet_id
        if code == 400 and ensure_tabs(token, sheet_id, adopted) == 200:
            code = write(token, sheet_id, tabs, adopted)  # a tab was missing: added, written again
            painted = False
        if code == 200:
            painted = painted or paint(token, sheet_id, adopted)
            _set_meta(db, integ, sheets_synced_at=utcnow().isoformat(), sheets_problem=False,
                      sheets_painted=sheet_id if painted else "")
            return True
        if code in (401,):
            _set_meta(db, integ, needs_reconnect=True)
            return False
        if code in (403, 404) and attempt == 1:
            # The owner deleted the sheet, or it went to the bin: make a fresh one rather than stop for good.
            _set_meta(db, integ, spreadsheet_id="", spreadsheet_url="", sheets_adopted=False)
            m = integ.meta
            continue
        _set_meta(db, integ, sheets_problem=True)
        raise SheetsError(f"write {code}")  # retried by the job with backoff
    return False


def use_existing(db: Session, user_id: int, sheet_id: str) -> dict:
    """The owner picked a sheet they already have. Google granted AIMVA that one file when they picked it; check it
    opens, add AIMVA's tabs to it, and sync. Returns the status. Raises SheetsError when Google won't open it."""
    from .routers.integrations import oauth_access_token
    integ = integration(db, user_id)
    token = oauth_access_token(db, user_id, "google") if has_scope(integ) else None
    if not token:
        raise SheetsError("not connected")
    r = _call("GET", f"{API}/{sheet_id}", token, params={"fields": "properties.title,spreadsheetUrl"})
    if r.status_code >= 400:
        raise SheetsError(f"open {r.status_code}")
    d = r.json()
    if ensure_tabs(token, sheet_id, True) != 200:
        raise SheetsError("tabs")
    integ = integration(db, user_id)
    _set_meta(db, integ, spreadsheet_id=sheet_id, spreadsheet_url=d.get("spreadsheetUrl", ""), sheets_adopted=True,
              spreadsheet_title=(d.get("properties") or {}).get("title", "")[:200], sheets_on=True, sheets_problem=False)
    queue(db, user_id)
    return status(integ)


def picker_config(db: Session, user_id: int) -> Optional[dict]:
    """What Google's file picker needs in the owner's browser. The access token is the owner's own, short-lived and
    limited to drive.file (files AIMVA made or the owner picks); it never leaves their browser for anyone else."""
    from .config import settings
    from .routers.integrations import oauth_access_token
    integ = integration(db, user_id)
    if not picker_available() or not has_scope(integ):
        return None
    token = oauth_access_token(db, user_id, "google")
    if not token:
        return None
    return {"api_key": settings.google_picker_api_key, "app_id": settings.google_project_number, "token": token}


def run(user_id: int) -> None:
    """The job."""
    from .db import SessionLocal
    db = SessionLocal()
    try:
        sync(db, user_id)
    finally:
        db.close()
