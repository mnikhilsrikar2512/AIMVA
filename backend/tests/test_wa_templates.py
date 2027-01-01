"""AIMVA's own WhatsApp templates: they follow Meta's rules, are created once, and are used only when approved."""
import json
import re

from sqlalchemy import select

from app import lead_reply, wa_templates as W
from app.models import Integration, Job, User

from .helpers import connect

GRAPH = "https://graph.facebook.com/v21.0/WABA1/message_templates"
EVERY = [(t["name"], l) for t in W.TEMPLATES for l in W.LANGS]


def uid(db) -> int:
    return db.scalar(select(User.id).where(User.email == "owner@example.com"))


def integ(db) -> Integration:
    db.expire_all()
    return db.scalar(select(Integration).where(Integration.provider == "whatsapp"))


def ready(db, **meta):
    return connect(db, "owner@example.com", "whatsapp", {"access_token": "t"}, {"phone_number_id": "PN1", "waba_id": "WABA1", **meta})


def listing(*rows) -> dict:
    return {"data": [{"name": n, "language": l, "status": s} for n, l, s in rows]}


def test_every_template_follows_whatsapps_rules():
    assert len(EVERY) == 24 and len(set(EVERY)) == 24  # each language counts towards the 250 a new business can have
    for t in W.TEMPLATES:
        assert re.fullmatch(r"[a-z0-9_]{1,120}", t["name"]) and t["category"] in ("UTILITY", "MARKETING")
        for lang in W.LANGS:
            body, footer = W.payload(t, lang, "Glow {Salon}\n& Spa")["components"]
            text = body["text"]
            assert "Glow Salon & Spa" in text and "{business}" not in text and len(text) <= 1024, (t["name"], lang)
            found = re.findall(r"{{(\d)}}", text)
            assert found == [str(i + 1) for i in range(len(t["sample"]))], (t["name"], lang)
            assert not text.startswith("{{") and not re.search(r"}}\W*$", text), (t["name"], lang)
            assert body["example"] == {"body_text": [t["sample"]]}
            assert "STOP" in footer["text"] and len(footer["text"]) <= 60, lang


def test_one_press_creates_only_what_is_missing(auth_client, db, mock_http):
    ready(db)
    mock_http.get(GRAPH).respond(json=listing(("aimva_offer", "en", "APPROVED"), ("my_own", "en", "APPROVED")))
    made = mock_http.post(GRAPH).respond(json={"id": "1", "status": "PENDING"})
    W.run(uid(db), create=True)
    sent = [json.loads(c.request.content) for c in made.calls]
    assert sorted((x["name"], x["language"]) for x in sent) == sorted(set(EVERY) - {("aimva_offer", "en")})


def test_a_refused_sign_in_stops_at_once_and_is_shown(auth_client, db, mock_http):
    ready(db)
    mock_http.get(GRAPH).respond(json=listing())
    made = mock_http.post(GRAPH).respond(403, json={"error": {"message": "Insufficient permissions"}})
    W.run(uid(db), create=True)
    assert len(made.calls) == 1
    assert "Reconnect" in auth_client.get("/api/whatsapp/templates").json()["problem"]


def test_only_approved_languages_are_used_and_the_owners_own_name_stays(auth_client, db, mock_http):
    ready(db, review_template="my_review", template_has_name=False)
    route = mock_http.get(GRAPH)
    route.respond(json=listing(("aimva_booking_confirmed", "en", "APPROVED"), ("aimva_booking_confirmed", "hi", "REJECTED"),
                               ("aimva_first_message", "hi", "APPROVED"), ("aimva_review_request", "en", "APPROVED"), ("aimva_offer", "en", "PENDING")))
    rows = {r["name"]: r["states"] for r in auth_client.get("/api/whatsapp/templates").json()["templates"]}
    assert rows["aimva_booking_confirmed"] == {"en": "approved", "hi": "refused", "te": "missing", "ta": "missing"}
    i = integ(db)
    assert lead_reply.named_template(i, "booking_template", "hi-IN") == {"name": "aimva_booking_confirmed", "lang": "en"}
    assert lead_reply.template_for(i, "first", "en") == {"name": "aimva_first_message", "lang": "hi", "with_name": True}
    assert lead_reply.named_template(i, "review_template", "en")["name"] == "my_review"
    assert lead_reply.named_template(i, "offer_template", "en") is None  # still waiting
    route.respond(json=listing(("aimva_booking_confirmed", "en", "PAUSED")))
    auth_client.get("/api/whatsapp/templates")
    assert lead_reply.named_template(integ(db), "booking_template", "en") is None


def test_the_list_is_read_past_the_first_page(auth_client, db, mock_http):
    import httpx
    ready(db)
    mock_http.get(GRAPH).mock(side_effect=[
        httpx.Response(200, json={**listing(("other", "en", "APPROVED")), "paging": {"cursors": {"after": "A"}, "next": "https://x"}}),
        httpx.Response(200, json=listing(("aimva_offer", "en", "APPROVED")))])
    W.run(uid(db))
    assert integ(db).meta["offer_template"] == "aimva_offer"


def test_create_needs_the_one_tap_connection(auth_client, db):
    assert auth_client.post("/api/whatsapp/templates").status_code == 409
    connect(db, "owner@example.com", "whatsapp", {"access_token": "t"}, {"phone_number_id": "PN1"})
    r = auth_client.post("/api/whatsapp/templates")
    assert r.status_code == 409 and "Connect button" in r.json()["detail"]


def test_pressing_create_queues_the_work_and_later_checks(auth_client, db, mock_http):
    ready(db)
    mock_http.get(GRAPH).respond(json=listing())
    mock_http.post(GRAPH).respond(json={"id": "1", "status": "PENDING"})
    assert auth_client.post("/api/whatsapp/templates").status_code == 200
    assert len(list(db.scalars(select(Job).where(Job.kind == "wa_templates")))) == 4
    assert auth_client.patch("/api/integrations/whatsapp/meta", json={"meta": {"template_ready": {"x": ["en"]}}}).status_code == 400
