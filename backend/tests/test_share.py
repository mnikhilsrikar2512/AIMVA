"""Brochures, vouchers and other files an owner sends to customers (app/routers/share.py)."""
import io
import json

import pytest
from PIL import Image
from sqlalchemy import select

from app.models import ReferenceFile, WaMessage

from .test_auto_reply import GRAPH, ai, inbound, outs, setup_wa

PDF = b"%PDF-1.4 brochure"


def png(size=(40, 40), fmt="PNG"):
    b = io.BytesIO()
    Image.new("RGB", size, (9, 90, 90)).save(b, fmt)
    return b.getvalue()


def add(c, name="Braces brochure.pdf", data=PDF):
    return c.post("/api/share", files={"file": (name, data)})


def path(url):
    return url[url.index("/api/public"):]


@pytest.mark.parametrize("name,data,kind", [
    ("a.pdf", PDF, "application/pdf"), ("a.png", png(), "image/png"), ("a.webp", png(fmt="WEBP"), "image/jpeg"),
    ("a.xlsx", b"PK\x03\x04x", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"), ("a.csv", b"a,b", "text/plain"),
    ("a.mp4", b"\0\0\0\x18ftypisom", "video/mp4"), ("a.mov", b"\0\0\0\x18ftypqt  ", "video/quicktime"), ("a.mp3", b"ID3x", "audio/mpeg")])
def test_everyday_files_are_taken(auth_client, client, name, data, kind):
    f = add(auth_client, name, data).json()
    assert f["type"] == kind and f["as_link"] == (kind == "video/quicktime")
    r = client.get(path(f["url"]))
    assert r.status_code == 200 and r.headers["x-content-type-options"] == "nosniff" and r.headers["content-type"].startswith(kind)


@pytest.mark.parametrize("name,data", [("a.pdf", b""), ("a.pdf", b"not a pdf"), ("a.exe", b"MZ\x90"), ("a.zip", b"PK\x03\x04"),
                                       ("a.html", b"<script>1</script>"), ("a.svg", b"<svg onload=1>"), ("a.mp4", b"x"), ("a", b"x"), ("a.mp3", b"\xff")])
def test_unsafe_empty_or_wrong_files_are_refused(auth_client, name, data):
    assert add(auth_client, name, data).status_code == 400
    assert auth_client.get("/api/share").json()["files"] == []


def test_too_big_is_refused(auth_client, monkeypatch):
    monkeypatch.setattr("app.routers.share.MAX_BYTES", 1024 * 1024)
    r = add(auth_client, data=PDF + b"x" * 1024 * 1024)
    assert r.status_code == 400 and "over 1 MB" in r.json()["detail"]


def test_a_link_opens_only_its_own_file_until_it_is_deleted(auth_client, other_client, client):
    f = add(auth_client).json()
    url = path(f["url"])
    assert client.get(url[:-1] + ("0" if url[-1] != "0" else "1")).status_code == 404
    assert client.get(url.replace(f"/{f['id']}-", f"/{f['id'] + 1}-")).status_code == 404
    assert other_client.delete(f"/api/share/{f['id']}").status_code == 404
    assert other_client.patch(f"/api/share/{f['id']}", json={"auto": True}).status_code == 404
    assert other_client.post("/api/whatsapp/send", json={"to": "919876543210", "file_id": f["id"]}).status_code == 404
    assert auth_client.get("/api/references").json() == []  # never material for the AI
    assert auth_client.delete(f"/api/share/{f['id']}").json()["ok"] and client.get(url).status_code == 404


def test_references_have_no_public_link(auth_client, client, db):
    from app.routers.share import link
    auth_client.post("/api/references", files={"file": ("a.png", png())})
    assert client.get(path(link(db.scalar(select(ReferenceFile))))).status_code == 404


def test_the_file_itself_goes_on_whatsapp(auth_client, client, db, mock_http, monkeypatch):
    route = setup_wa(auth_client, mock_http)
    media = mock_http.post(f"{GRAPH}/PN1/media").respond(json={"id": "M1"})
    ai(monkeypatch)
    inbound(client, "Hello")
    f = add(auth_client).json()
    r = auth_client.post("/api/whatsapp/send", json={"to": "919876543210", "body": "Our prices", "file_id": f["id"]})
    assert r.status_code == 200 and media.called and f["url"] in r.json()["body"]
    sent = json.loads(route.calls.last.request.content)
    assert sent["type"] == "document" and sent["document"] == {"id": "M1", "caption": "Our prices", "filename": "Braces brochure.pdf"}
    long = auth_client.post("/api/whatsapp/send", json={"to": "919876543210", "body": "x" * 2000, "file_id": f["id"]})
    kinds = [json.loads(c.request.content)["type"] for c in route.calls][-2:]
    assert long.status_code == 200 and kinds == ["text", "document"]
    mov = add(auth_client, "clip.mov", b"\0\0\0\x18ftypqt  ").json()  # WhatsApp doesn't take .mov: its link goes
    auth_client.post("/api/whatsapp/send", json={"to": "919876543210", "file_id": mov["id"]})
    last = json.loads(route.calls.last.request.content)
    assert last["type"] == "text" and mov["url"] in last["text"]["body"]


def test_nothing_to_send_is_refused(auth_client):
    assert auth_client.post("/api/whatsapp/send", json={"to": "919876543210", "body": "  "}).status_code == 422


def test_a_lead_gets_a_file(auth_client, db):
    lead = auth_client.post("/api/leads", json={"name": "Asha", "phone": "9876543210"}).json()
    f = add(auth_client).json()
    assert auth_client.post(f"/api/leads/{lead['id']}/reply", json={"file_id": f["id"]}).status_code == 200
    assert f["url"] in db.scalar(select(WaMessage.body))


@pytest.mark.parametrize("said,allowed,goes", [
    ("Please send the brochure", True, True), ("brochure bhejo", True, True), ("Please send the brochure", False, False),
    ("don't send brochure", True, False), ("Is the clinic open today?", True, False), ("What is the price of braces?", True, False)])
def test_aimva_sends_a_file_only_when_asked_and_allowed(auth_client, client, db, mock_http, monkeypatch, said, allowed, goes):
    setup_wa(auth_client, mock_http)
    mock_http.post(f"{GRAPH}/PN1/media").respond(json={"id": "M1"})
    ai(monkeypatch, "Sure!")
    f = add(auth_client).json()
    auth_client.patch(f"/api/share/{f['id']}", json={"auto": allowed})
    inbound(client, said)
    assert any(f["url"] in m.body for m in outs(db)) == goes and len(outs(db)) == 1
    inbound(client, said, wid="wamid.in2")
    assert sum(f["url"] in m.body for m in outs(db)) == int(goes)  # not the same file twice in a day
