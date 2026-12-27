"""Voice notes, photos and files customers send on WhatsApp (app/wa_media.py)."""
import struct

import httpx
import pytest
from sqlalchemy import select

from app import opt_out, speech, wa_media
from app.brand import UPLOADS
from app.models import Lead, WaMessage

from .test_auto_reply import GRAPH, ai, inbound, outs, setup_wa
from .test_share import PDF, png

MEDIA = "https://lookaside.fbsbx.com/m1"


def voice(seconds):
    """An Opus-shaped voice note: two header pages, then one page a second."""
    def page(body, granule, seq):
        head = b"OggS\0\0" + struct.pack("<qIII", granule, 7, seq, 0) + bytes([1, len(body)])
        return wa_media._page(head, body, granule, seq, False)
    return page(b"OpusHead", 0, 0) + page(b"OpusTags", 0, 1) + b"".join(page(bytes([s % 250]) * 40, (s + 1) * 48000, s + 2) for s in range(seconds))


def arrives(client, mock_http, kind="audio", data=None, url=MEDIA, size=100, **extra):
    data = voice(3) if data is None else data
    mock_http.get(f"{GRAPH}/M9").respond(json={"url": url, "file_size": size})
    got = mock_http.get(MEDIA).mock(return_value=httpx.Response(200, content=data))
    inbound(client, "", type=kind, text=None, **{kind: {"id": "M9", **extra}})
    return got


def hears(monkeypatch, *texts):
    said, seen = list(texts), []
    monkeypatch.setattr(speech, "listens", lambda: True)
    monkeypatch.setattr(speech, "transcribe", lambda a, f="", lang=None: (seen.append(a), {"text": said.pop(0) if said else ""})[1])
    return seen


def the_message(db):
    return db.scalar(select(WaMessage).where(WaMessage.direction == "in"))


def test_a_voice_note_is_heard_kept_and_answered(auth_client, client, other_client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    prompts = ai(monkeypatch, "Hi Ravi! When can you visit?")
    hears(monkeypatch, "What is the price of braces?")
    arrives(client, mock_http)
    m = the_message(db)
    assert wa_media.words(m.body) == "What is the price of braces?" and [o.body for o in outs(db)] == ["Hi Ravi! When can you visit?"]
    assert "price of braces" in prompts[0] and "/api/files" not in prompts[0]
    assert db.scalar(select(Lead.message)) == "What is the price of braces?"
    url = "/api/files/" + wa_media.kept_file(m.body)
    assert auth_client.get(url).status_code == 200 and other_client.get(url).status_code == 404
    lead = auth_client.get("/api/leads").json()[0]
    auth_client.delete(f"/api/leads/{lead['id']}")
    assert not (UPLOADS / wa_media.kept_file(m.body)).exists()  # erased with the person


def test_a_long_voice_note_is_heard_in_pieces(monkeypatch):
    seen = hears(monkeypatch, "one", "two", "three")
    assert wa_media.listen(voice(70), "ogg") == ("one two three", "")
    lengths = [wa_media.split_voice(p)[0] for p in seen]
    assert len(seen) == 3 and all(x <= 28 for x in lengths) and sum(lengths) == 70
    assert wa_media.listen(voice(301), "ogg") == ("", "off") and len(seen) == 3  # too long to pay for: the owner listens


@pytest.mark.parametrize("data", [b"", b"OggS", b"OggS" + b"\xff" * 40, voice(2)[:-10], b"junk"])
def test_broken_sound_never_crashes_the_splitter(data):
    assert wa_media.split_voice(data)[1]


def test_a_voice_note_nobody_can_make_out_is_said_so_once(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    ai(monkeypatch)
    hears(monkeypatch)
    arrives(client, mock_http)
    inbound(client, "", wid="wamid.in2", type="audio", text=None, audio={"id": "M9"})
    assert ["couldn't hear" in o.body for o in outs(db)] == [True]


def test_a_spoken_stop_counts(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    ai(monkeypatch)
    hears(monkeypatch, "Please stop messaging me")
    arrives(client, mock_http)
    assert opt_out.is_out(db, the_message(db).user_id, "919876543210") and not outs(db)


def test_photos_get_one_honest_answer_and_a_caption_a_real_one(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    ai(monkeypatch, "Thanks! When can you visit?")
    arrives(client, mock_http, "image", png())
    inbound(client, "", wid="wamid.in2", type="image", text=None, image={"id": "M9"})
    assert ["we got it" in o.body for o in outs(db)] == [True]
    inbound(client, "", wid="wamid.in3", type="image", text=None, image={"id": "M9", "caption": "When do you open?"})
    assert outs(db)[-1].body == "Thanks! When can you visit?"


@pytest.mark.parametrize("kind,data,extra", [("document", b"MZ\x90", {"filename": "bill.exe"}), ("document", b"<script>", {"filename": "a.html"}), ("image", b"", {})])
def test_unsafe_or_empty_files_are_not_kept(auth_client, client, db, mock_http, monkeypatch, kind, data, extra):
    setup_wa(auth_client, mock_http)
    ai(monkeypatch)
    arrives(client, mock_http, kind, data, **extra)
    assert not wa_media.kept_file(the_message(db).body) and "couldn't be opened" in the_message(db).body and not outs(db)


def test_a_pdf_keeps_its_name(auth_client, client, db, mock_http, monkeypatch):
    setup_wa(auth_client, mock_http)
    ai(monkeypatch)
    arrives(client, mock_http, "document", PDF, filename="../My report.pdf")
    assert "📎 ..My report.pdf\n/api/files/" in the_message(db).body


@pytest.mark.parametrize("url,size", [("https://evil.example/m1", 1), ("http://lookaside.fbsbx.com/m1", 1), ("https://fbsbx.com.evil.example/x", 1), (MEDIA, 99_000_000)])
def test_the_token_only_goes_to_meta_and_huge_files_are_left(auth_client, client, db, mock_http, monkeypatch, url, size):
    setup_wa(auth_client, mock_http)
    ai(monkeypatch)
    got = arrives(client, mock_http, "image", png(), url=url, size=size)
    assert not got.called and not wa_media.kept_file(the_message(db).body)
