"""Edits typed the way owners really type (2026-11-30 run): mashed keys and complaints change nothing, comments on
typed-on words go to Text, words survive picture edits, and the edit keeps only what really changed."""
import pytest
from PIL import Image, ImageDraw

from app import image_edit as IE
from app.prompt_sense import edit_ask
from app.routers import sites as S

from .test_image_edit import PIN, make_image, pixel, png
from .test_site_ai_edit import fake_writer
from .test_sites_leads import make_site


@pytest.mark.parametrize("text,ask", [
    ("asdfgh", "nonsense"), ("kjhkjh", "nonsense"), ("???", "nonsense"), ("hmm", "nonsense"), ("ok", "nonsense"),
    ("you removed the text..?", "complaint"), ("you changed my heading??", "complaint"), ("not what i asked", "complaint"),
    ("undo", "complaint"), ("make the test better", "change"), ("saree make greeen pls", "change"),
    ("make it more nice", "change"), ("too dark make brite", "change"), ("logo hatao", "change"),
    ("भाई इसे लाल करो", "change"), ("why is it so dark, make brighter", "change"), ("remove bg", "change")])
def test_reading_sloppy_edits(text, ask):
    assert edit_ask(text) == ask


def test_mashed_keys_and_complaints_change_nothing(auth_client, mock_http):
    a = make_image(auth_client, mock_http)
    for text, says in (("asdfgh", "Tell us what to change"), ("you removed the text..?", "earlier look back")):
        r = auth_client.post(f"/api/content/image/{a['id']}/edit", json={"pins": [{**PIN, "text": text}]})
        assert r.status_code == 400 and says in r.json()["detail"]
    r = auth_client.post(f"/api/content/image/{a['id']}/edit", json={"pins": [], "instruction": "kjhkjh"})
    assert r.status_code == 400


def test_comment_on_typed_words_goes_to_text_and_words_survive_edits(auth_client, mock_http):
    a = make_image(auth_client, mock_http)
    t = auth_client.post(f"/api/content/image/{a['id']}/text",
                         json={"layers": [{"text": "Add Test", "x": 0.5, "y": 0.15, "size": 0.08}]}).json()
    r = auth_client.post(f"/api/content/image/{t['id']}/edit",
                         json={"pins": [{"x": 0.5, "y": 0.14, "r": 0.12, "text": "make the test better"}]})
    assert r.status_code == 400 and "in Text" in r.json()["detail"]
    # A comment elsewhere edits the picture underneath and keeps the words as editable text on top.
    mock_http.get(url__startswith="https://image.pollinations.ai/prompt/").respond(
        200, content=png((250, 10, 10)), headers={"content-type": "image/png"})
    r = auth_client.post(f"/api/content/image/{t['id']}/edit", json={"pins": [{**PIN, "x": 0.5, "y": 0.75}]})
    assert r.status_code == 200, r.text
    assert r.json()["params"]["text_layers"][0]["text"] == "Add Test"


def test_changed_blend_keeps_only_real_changes_and_follows_the_whole_change():
    orig = Image.new("RGB", (200, 200), (20, 20, 120))
    edited = orig.copy()
    ImageDraw.Draw(edited).rectangle([60, 60, 150, 150], fill=(10, 160, 60))  # the change runs past the circle
    edited.putpixel((5, 5), (21, 21, 121))  # the model's tiny drift elsewhere is not kept
    out = IE.changed_blend(orig, edited, [IE.Pin(0.45, 0.45, 0.15, "make it green")])
    assert out.getpixel((150, 150)) == (10, 160, 60) and out.getpixel((5, 5)) == (20, 20, 120)
    with pytest.raises(IE.EditFailed):  # nothing changed: no identical copy saved
        IE.changed_blend(orig, orig.copy(), [IE.Pin(0.5, 0.5, 0.1, "x")])


def test_page_edit_ignores_mashed_keys_and_complaints(auth_client, monkeypatch):
    s = make_site(auth_client)
    monkeypatch.setattr(S, "writer", fake_writer("<section><h1>Changed</h1></section>"))
    for ins in ("kjhkjh", "you changed my heading??"):
        r = auth_client.post(f"/api/sites/{s['id']}/ai-edit", json={"instruction": ins, "section": "<section><h1>Hi</h1></section>"})
        assert r.status_code == 400 and "Nothing was changed" in r.json()["detail"]


def test_the_product_checks_its_edit_and_redoes_it_before_showing():
    img = Image.new("RGB", (100, 100), (200, 20, 20))
    tries, checks = [], iter([{"ok": False, "fix": "make the whole saree green"}, {"ok": True}])
    def attempt(text):
        tries.append(text)
        return Image.new("RGB", (100, 100), (20, 160, 60))
    out = IE.checked(attempt, img, "Edit it.", "saree green", lambda a, b, ask: next(checks))
    assert len(tries) == 2 and "make the whole saree green" in tries[1] and out.getpixel((1, 1)) == (20, 160, 60)
    with pytest.raises(IE.EditFailed):  # missed twice: no wrong picture is shown
        IE.checked(attempt, img, "Edit it.", "x", lambda a, b, ask: {"ok": False})


def test_page_edit_checks_itself_redoes_once_and_fills_the_whatsapp_number(auth_client, monkeypatch):
    s = make_site(auth_client)
    calls = []
    def reply(p):
        calls.append(p)
        if p.startswith("An owner asked"):  # the check: first attempt missed, second is fine
            return '{"ok": false, "fix": "add the WhatsApp button"}' if len(calls) == 2 else '{"ok": true}'
        return '<section><h1>Hi</h1><a href="https://wa.me/">Chat on WhatsApp</a></section>'
    monkeypatch.setattr(S, "writer", fake_writer(reply))
    from app.db import SessionLocal
    from app.models import Site
    with SessionLocal() as db:
        site = db.get(Site, s["id"]); site.brief = {**(site.brief or {}), "whatsapp": "+91 98480 22338"}; db.commit()
    r = auth_client.post(f"/api/sites/{s['id']}/ai-edit", json={"instruction": "add whatsapp button", "section": "<section><h1>Hi</h1></section>"})
    assert r.status_code == 200, r.text
    assert len(calls) == 4 and "add the WhatsApp button" in calls[2]
    assert 'href="https://wa.me/919848022338"' in r.json()["section"]
