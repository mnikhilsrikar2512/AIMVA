"""Every project is a closed world: nothing one project holds ever shows up while another project is open.

The owner's own account is their first project; every other project is a workspace (see app/projects.py). This suite
fills one project with a marked row in every table that holds business data, opens a second project, and then:

  * sweeps every GET endpoint, asserting the marker never appears in any answer;
  * asks for each of the first project's rows by id (every GET/PATCH/PUT/DELETE route with an id in its path), and
    asserts it is refused (403/404/405/422) or answers without the marker;
  * checks a team member (Editor) of one project sees only that project, never the owner's other projects.

Billing is account-wide by the owner's decision (one plan covers every project), so /api/billing is the one place
the same numbers appear in every project.
"""
import json
import re
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.main import app
from app.models import (AgentJob, Asset, Booking, BookingBlock, BookingSettings, BrandKit, Call, Campaign, Decision,
                        FollowUp, Lead, LeadEvent, MadeVersion, OptOut, Product, ReferenceFile, Site, SiteVersion, User,
                        VoiceAgent, WaMessage, WaScheduled, utcnow)

from .conftest import make_client, signup_and_verify

MARK = "Zebracorn"  # a word no generated text, template or default will ever contain
STREAMS = ("/api/events",)
ACCOUNT_WIDE = ("/api/billing",)  # one plan covers every project (owner decision 2026-11-15)
# The Projects window lists every project by design (name, latest picture, waiting count); it is not inside one.
PROJECT_LIST = ("/api/projects", "/api/workspaces")
# Not project data: sign-in plumbing, the person's own account, public pages, platform admin.
SKIP = ("/api/auth/", "/api/public/", "/api/webhooks", "/api/whatsapp/webhook", "/api/voice/twiml", "/api/health",
        "/api/ready", "/api/admin", "/api/staff", "/api/console", "/api/integrations/oauth", "/api/account/export")


def _me(db, email):
    return db.scalar(select(User).where(User.email == email))


def seed(db, uid: int) -> dict:
    """One marked row per business table for project `uid`. Returns the ids, keyed by the path names routes use."""
    m, now = MARK, utcnow()
    product = Product(user_id=uid, name=f"{m} facial", notes=m)
    db.add(product)
    db.flush()
    lead = Lead(user_id=uid, name=f"{m} Lead", email="zebracorn@example.com", phone="+919800000001",
                message=f"{m} wants a call", source="website", product_id=product.id)
    site = Site(user_id=uid, name=f"{m} Page", slug=f"zebracorn-{uid}", brief={"business": m},
                html=f"<h1>{m}</h1>", published=True)
    camp = Campaign(user_id=uid, platform="meta", name=f"{m} ad", creative={"headline": m}, status="draft")
    asset = Asset(user_id=uid, kind="image", prompt=f"{m} picture", model="test", url=f"/uploads/{uid}/{m}.png")
    video = Asset(user_id=uid, kind="video", prompt=f"{m} reel", model="test", url=f"/uploads/{uid}/{m}.mp4")
    agent = VoiceAgent(user_id=uid, name=f"{m} caller", greeting=f"Hello from {m}", instructions=m)
    db.add_all([lead, site, camp, asset, video, agent])
    db.flush()
    call = Call(user_id=uid, agent_id=agent.id, lead_id=lead.id, to_number="+919800000001", status="completed",
                transcript=[{"role": "user", "text": f"{m} on the phone"}])
    wa = WaMessage(user_id=uid, contact="919800000001", contact_name=f"{m} Lead", direction="in", body=f"{m} hello")
    ev = LeadEvent(user_id=uid, lead_id=lead.id, kind="note", title=f"{m} note", body=m)
    kit = db.scalar(select(BrandKit).where(BrandKit.user_id == uid))
    if kit:
        kit.name, kit.tagline = f"{m} Brand", m
    else:
        db.add(BrandKit(user_id=uid, name=f"{m} Brand", tagline=m))
    job = AgentJob(user_id=uid, kind="launch", title=f"{m} job", status="done", result={"note": m})
    ref = ReferenceFile(user_id=uid, kind="document", filename=f"{m}.pdf", content_type="application/pdf",
                        path=f"{uid}/{m}.pdf", text=m)
    sv = SiteVersion(site_id=site.id, number=1, html=f"<h1>{m}</h1>", note=m)
    mv = MadeVersion(user_id=uid, kind="call_script", ref_id=agent.id, number=1, request=m, data={"greeting": m})
    fu = FollowUp(user_id=uid, lead_id=lead.id, step="day2", due_at=now + timedelta(days=2), note=m)
    sched = WaScheduled(user_id=uid, contact="919800000001", contact_name=f"{m} Lead", body=f"{m} later",
                        send_at=now + timedelta(days=1))
    opt = OptOut(user_id=uid, contact="919800000009", note=f"{m} STOP")
    dec = Decision(user_id=uid, **_decision_fields(m))
    bset = db.scalar(select(BookingSettings).where(BookingSettings.user_id == uid))
    if not bset:
        bset = BookingSettings(user_id=uid, public_key=f"zc{uid:08d}", label=m[:40], confirmed=True,
                               hours={d: [["00:00", "23:59"]] for d in ("mon", "tue", "wed", "thu", "fri", "sat", "sun")})
        db.add(bset)
    start = (now + timedelta(days=1)).replace(minute=0, second=0, microsecond=0)
    booking = Booking(user_id=uid, lead_id=lead.id, starts_at=start, ends_at=start + timedelta(minutes=30), seat=0,
                      name=f"{m} Lead", phone="+919800000001", note=m)
    block = BookingBlock(user_id=uid, starts_at=start + timedelta(days=3), ends_at=start + timedelta(days=3, hours=2), note=m)
    db.add_all([call, wa, ev, job, ref, sv, mv, fu, sched, opt, dec, booking, block])
    db.commit()
    return {"lead": lead.id, "site": site.id, "campaign": camp.id, "asset": asset.id, "image": asset.id,
            "video": video.id, "agent": agent.id, "call": call.id, "job": job.id, "reference": ref.id,
            "product": product.id, "booking": booking.id, "block": block.id, "version": sv.id, "decision": dec.id,
            "event": ev.id, "message": wa.id, "scheduled": sched.id, "followup": fu.id}


def _decision_fields(m: str) -> dict:
    cols = {c.name: c for c in Decision.__table__.columns}
    out = {}
    for name, col in cols.items():
        if name in ("id", "user_id") or col.default is not None or col.nullable:
            continue
        t = col.type.python_type
        out[name] = m if t is str else {"note": m} if t is dict else [m] if t is list else 0 if t in (int, float) else None
    if "title" in cols:
        out["title"] = f"{m} decision"
    return {k: v for k, v in out.items() if v is not None}


def get_routes():
    for path, ops in app.openapi()["paths"].items():
        if "get" in ops and "{" not in path and path.startswith("/api/") and not path.startswith(SKIP):
            yield path


def id_routes():
    for path, ops in app.openapi()["paths"].items():
        if "{" in path and path.startswith("/api/") and not path.startswith(SKIP):
            for method in ("get", "patch", "put", "delete"):
                if method in ops:
                    yield method, path


GET_ROUTES = sorted(set(get_routes()))
ID_ROUTES = sorted(set(id_routes()))

# Which seeded id a path parameter stands for, from the words around it.
PARAM_HINTS = [("lead", "lead"), ("site", "site"), ("page", "site"), ("campaign", "campaign"), ("asset", "asset"),
               ("image", "image"), ("picture", "image"), ("video", "video"), ("agent", "agent"), ("call", "call"),
               ("job", "job"), ("reference", "reference"), ("ref", "reference"), ("product", "product"),
               ("booking", "booking"), ("block", "block"), ("version", "version"), ("decision", "decision"),
               ("event", "event"), ("message", "message"), ("scheduled", "scheduled"), ("follow", "followup")]


def fill(path: str, ids: dict):
    """The path with every {param} replaced by the seeded id it most likely means, or None if a param isn't an id."""
    out = path
    for m in re.finditer(r"\{(\w+)\}", path):
        name = m.group(1).lower()
        before = path[:m.start()].rstrip("/").rsplit("/", 1)[-1].lower()
        key = next((k for hint, k in PARAM_HINTS if hint in name), None) or \
            next((k for hint, k in PARAM_HINTS if hint in before), None)
        if key is None and name in ("id", "pk"):
            key = next((k for hint, k in PARAM_HINTS if hint in path.lower()), None)
        if key is None:
            return None
        out = out.replace(m.group(0), str(ids[key]), 1)
    return out


@pytest.fixture
def two_projects(db):
    """The owner's first project (their own account) full of marked data, and a second, empty project that is open."""
    c = make_client()
    signup_and_verify(c, email="owner@example.com")
    me = _me(db, "owner@example.com")
    ids = seed(db, me.id)
    r = c.post("/api/projects", json={"name": "Second Shop"})
    assert r.status_code == 200, r.text
    second = r.json()
    assert c.get("/api/auth/me").json()["workspace"]["id"] == second["id"]
    return c, me.id, second["id"], ids


def _no_mark(r, where):
    text = r.text if "json" in r.headers.get("content-type", "") or "text" in r.headers.get("content-type", "") else ""
    assert MARK.lower() not in text.lower(), f"{where} showed another project's data: {text[:400]}"


@pytest.mark.parametrize("path", GET_ROUTES)
def test_no_list_shows_another_projects_data(two_projects, mock_http, path):
    c, *_ = two_projects
    if path in STREAMS or path.startswith(ACCOUNT_WIDE) or path in PROJECT_LIST:
        pytest.skip("stream / account-wide by design")
    r = c.get(path)
    assert r.status_code < 500, f"{path} -> {r.status_code}: {r.text[:300]}"
    _no_mark(r, path)


@pytest.mark.parametrize("method,path", ID_ROUTES)
def test_no_row_of_another_project_can_be_opened_by_id(two_projects, mock_http, method, path):
    c, own_id, second_id, ids = two_projects
    url = fill(path, ids)
    if url is None or "/api/projects/" in path or "/api/workspaces/" in path:
        pytest.skip("not a project-data id route")
    body = {} if method in ("patch", "put") else None
    r = c.request(method.upper(), url, json=body)
    if r.status_code < 300:
        _no_mark(r, f"{method.upper()} {url}")
    assert r.status_code < 500, f"{method.upper()} {url} -> {r.status_code}: {r.text[:300]}"
    # Whatever the answer, the first project's row is untouched: switch back and it is all still there.
    if method == "delete":
        c.post(f"/api/workspaces/{own_id}/switch")
        assert MARK in c.get("/api/leads").text and MARK in c.get("/api/sites").text


def test_the_marked_project_does_show_its_own_data(two_projects):
    """Guard against a sweep that passes because nothing shows at all."""
    c, own_id, _, _ = two_projects
    c.post(f"/api/workspaces/{own_id}/switch")
    for path in ("/api/leads", "/api/sites", "/api/campaigns"):
        assert MARK in c.get(path).text, path


def test_an_editor_of_one_project_sees_only_that_project(two_projects, db):
    c, own_id, second_id, ids = two_projects
    r = c.post("/api/projects/invite", json={"email": "editor@example.com", "role": "editor", "project_ids": [second_id]})
    assert r.status_code == 200, r.text
    ed = make_client()
    signup_and_verify(ed, email="editor@example.com", name="Editor")
    projects = ed.get("/api/projects").json()
    assert second_id in [p["id"] for p in projects] and own_id not in [p["id"] for p in projects]
    ed.post(f"/api/workspaces/{second_id}/switch")
    for path in ("/api/leads", "/api/sites", "/api/campaigns", "/api/whatsapp/conversations", "/api/content/assets"):
        r = ed.get(path)
        _no_mark(r, f"editor {path}")
    # Neither the header nor the cookie opens the owner's other project.
    assert ed.get("/api/leads", headers={"X-AIMVA-Workspace": str(own_id)}).status_code == 403
    assert ed.post(f"/api/workspaces/{own_id}/switch").status_code == 404
    assert ed.get(f"/api/leads/{ids['lead']}").status_code in (403, 404)


def test_a_project_with_its_own_data_never_sees_the_first_projects(two_projects, db):
    """Both directions: the second project fills up too, and each side sees only its own rows."""
    c, own_id, second_id, _ = two_projects
    other = "Quokkafern"
    db.add(Lead(user_id=second_id, name=f"{other} Lead", phone="+919800000002", source="website"))
    db.commit()
    leads = c.get("/api/leads").json()
    rows = leads if isinstance(leads, list) else leads.get("leads") or leads.get("items") or []
    names = json.dumps(rows)
    assert other in names and MARK not in names
    c.post(f"/api/workspaces/{own_id}/switch")
    names = c.get("/api/leads").text
    assert MARK in names and other not in names


def test_one_whatsapp_number_cannot_serve_two_projects(two_projects):
    """Messages arrive by number: one number in two projects would drop one business's chats into the other."""
    c, own_id, second_id, _ = two_projects
    c.post(f"/api/workspaces/{own_id}/switch")
    vals = {"values": {"access_token": "EAAG-test", "phone_number_id": "111222333"}}
    assert c.post("/api/integrations/whatsapp/key", json=vals).status_code == 200
    c.post(f"/api/workspaces/{second_id}/switch")
    r = c.post("/api/integrations/whatsapp/key", json=vals)
    assert r.status_code == 409 and "another project" in r.json()["detail"]
    other = {"values": {"access_token": "EAAG-test", "phone_number_id": "444555666"}}
    assert c.post("/api/integrations/whatsapp/key", json=other).status_code == 200
    # The number can't be swapped through settings at all: it changes only by connecting again.
    assert c.patch("/api/integrations/whatsapp/meta", json={"meta": {"phone_number_id": "111222333"}}).status_code == 400
    # Saving the same project's own number again is fine.
    c.post(f"/api/workspaces/{own_id}/switch")
    assert c.post("/api/integrations/whatsapp/key", json=vals).status_code == 200


def test_the_header_shows_the_name_the_projects_window_shows(two_projects, db):
    c, own_id, second_id, _ = two_projects
    ws = db.get(User, second_id)
    ws.company, ws.onboarding_answers = "", {"idea": "Dental clinic in Kukatpally"}
    db.commit()
    names = {p["id"]: p["name"] for p in c.get("/api/projects").json()}
    assert c.get("/api/auth/me").json()["workspace"]["name"] == names[second_id] == "Dental clinic"


def test_a_call_is_never_tied_to_another_projects_lead(two_projects, db, monkeypatch):
    import app.routers.voice as voice
    c, own_id, second_id, ids = two_projects
    agent = VoiceAgent(user_id=second_id, name="Second caller")
    db.add(agent)
    db.commit()
    monkeypatch.setattr(voice, "_twilio", lambda db, uid: ("sid", "tok", "+10000000000"))
    monkeypatch.setattr(voice.call_hours, "is_open", lambda to: False)  # saved as scheduled: nothing is dialled
    call = voice.place_phone_call(db, db.get(User, second_id), agent, "+919800000001", lead_id=ids["lead"])
    assert call.lead_id is None and MARK not in json.dumps(call.transcript)
