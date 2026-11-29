"""Ask AI in the website editor, and autosave merging of visual edits."""
from datetime import timedelta

from sqlalchemy import select

from app.models import SiteVersion
from app.routers import sites as S

from .test_sites_leads import make_site

IMG = "data:image/png;base64," + "A" * 5000


def fake_writer(reply, seen=None):
    def make(*a, **k):
        def write(prompt, system="", max_tokens=2048):
            if seen is not None:
                seen.append(prompt)
            return reply(prompt) if callable(reply) else reply
        return write
    return make


def test_ai_edit_needs_a_writer(auth_client):
    s = make_site(auth_client)
    r = auth_client.post(f"/api/sites/{s['id']}/ai-edit", json={"instruction": "make it darker", "section": "<section>Hi</section>"})
    assert r.status_code == 400 and "isn't available right now" in r.json()["detail"]


def test_section_edit_returns_sanitized_section_and_keeps_images(auth_client, monkeypatch):
    s = make_site(auth_client)
    seen = []
    monkeypatch.setattr(S, "writer", fake_writer(
        lambda p: "```html\n<section data-aimva-section><h2 onclick=\"x()\">Darker</h2><img src=\"__AIMVA_IMG_0__\"><script>bad()</script></section>\n```", seen))
    src = f'<section data-aimva-section><h2>Hi</h2><img src="{IMG}"></section><!--aimva-script-0-->'
    r = auth_client.post(f"/api/sites/{s['id']}/ai-edit", json={"instruction": "make it darker", "section": src})
    assert r.status_code == 200, r.text
    out = r.json()["section"]
    assert "Darker" in out and IMG in out and "onclick" not in out and "<script" not in out
    assert out.endswith("<!--aimva-script-0-->")  # the page's own scripts are never lost
    assert "AAAA" not in seen[0] and "__AIMVA_IMG_0__" in seen[0]  # the AI never sees the base64 blob


def test_section_edit_cannot_drop_the_lead_form(auth_client, monkeypatch):
    s = make_site(auth_client)
    monkeypatch.setattr(S, "writer", fake_writer("<section><h2>No form</h2></section>"))
    r = auth_client.post(f"/api/sites/{s['id']}/ai-edit",
                         json={"instruction": "shorter", "section": "<section><form data-aimva-lead><input name=phone></form></section>"})
    assert r.status_code == 502 and "lead form" in r.json()["detail"]


def test_section_edit_rejects_non_html(auth_client, monkeypatch):
    s = make_site(auth_client)
    monkeypatch.setattr(S, "writer", fake_writer("Sorry, I can't."))
    r = auth_client.post(f"/api/sites/{s['id']}/ai-edit", json={"instruction": "shorter", "section": "<section>x</section>"})
    assert r.status_code == 502


def test_whole_page_edit_saves_a_version_and_keeps_our_scripts(auth_client, monkeypatch):
    s = make_site(auth_client)
    monkeypatch.setattr(S, "writer", fake_writer(
        "<!doctype html><html><body><h1>New look</h1><form data-aimva-lead><input name=phone></form><script>evil()</script></body></html>"))
    r = auth_client.post(f"/api/sites/{s['id']}/ai-edit", json={"instruction": "make the whole page feel premium"})
    assert r.status_code == 200, r.text
    html = r.json()["site"]["html"]
    assert "New look" in html and "evil()" not in html
    assert f"/api/public/sites/{s['slug']}/lead" in html  # lead-form script carried over from the old page
    notes = [v["note"] for v in auth_client.get(f"/api/sites/{s['id']}/versions").json()]
    assert notes[0] == "Edited with AI"


def test_whole_page_edit_refuses_page_without_form(auth_client, monkeypatch):
    s = make_site(auth_client)
    monkeypatch.setattr(S, "writer", fake_writer("<html><body><h1>No form</h1></body></html>"))
    r = auth_client.post(f"/api/sites/{s['id']}/ai-edit", json={"instruction": "remove everything"})
    assert r.status_code == 502
    assert auth_client.get(f"/api/sites/{s['id']}").json()["html"] == s["html"]


def test_ai_edit_is_owner_only(auth_client, other_client, monkeypatch):
    s = make_site(auth_client)
    monkeypatch.setattr(S, "writer", fake_writer("<section>x</section>"))
    r = other_client.post(f"/api/sites/{s['id']}/ai-edit", json={"instruction": "change it", "section": "<section>x</section>"})
    assert r.status_code == 404


def test_autosaved_visual_edits_merge_into_one_version(auth_client, db):
    s = make_site(auth_client)
    url = f"/api/sites/{s['id']}"
    for i in range(3):
        assert auth_client.patch(url, json={"html": f"<h1>Edit {i}</h1>", "note": "Edited visually"}).status_code == 200
    versions = auth_client.get(f"{url}/versions").json()
    assert [v["note"] for v in versions] == ["Edited visually", "Generated"] and versions[0]["current"]
    # After a pause, the next edit starts a new version so there's something to go back to.
    v = db.scalar(select(SiteVersion).where(SiteVersion.site_id == s["id"]).order_by(SiteVersion.number.desc()))
    v.created_at = v.created_at - timedelta(minutes=10)
    db.commit()
    auth_client.patch(url, json={"html": "<h1>Later</h1>", "note": "Edited visually"})
    assert len(auth_client.get(f"{url}/versions").json()) == 3


def test_selected_words_can_come_back_as_plain_text(auth_client, monkeypatch):
    s = make_site(auth_client)
    monkeypatch.setattr(S, "writer", fake_writer("Book your <free> visit"))
    r = auth_client.post(f"/api/sites/{s['id']}/ai-edit", json={"instruction": "punchier", "section": "<span>Visit us sometime</span>"})
    assert r.status_code == 200 and r.json()["section"] == "<span>Book your &lt;free&gt; visit</span>"


def test_reviews_asked_for_without_real_ones_become_placeholders(auth_client, monkeypatch):
    """Found in the 2026-11-27 live run: "add 3 reviews" made up customer quotes. The AI is told to leave marked
    placeholders instead, and those block publishing until the owner pastes real ones in."""
    from app import quality
    s = make_site(auth_client)
    seen = []
    monkeypatch.setattr(S, "writer", fake_writer("<section><h2>Reviews</h2></section>", seen))
    auth_client.post(f"/api/sites/{s['id']}/ai-edit", json={"instruction": "add 3 reviews", "section": "<section>x</section>"})
    assert S.REVIEW_PLACEHOLDER in seen[0] and "Never write a quote" in seen[0]
    assert quality.PLACEHOLDER_RE.search(S.REVIEW_PLACEHOLDER) and quality.PLACEHOLDER_RE.search(S.REVIEW_NAME_PLACEHOLDER)


def test_owner_testimonials_are_passed_word_for_word():
    rules = S._edit_rules({"testimonials": [{"name": "Asha", "quote": "Painless and quick."}]})
    assert "Painless and quick." in rules and S.REVIEW_PLACEHOLDER not in rules


# ---- layman walkthrough 2026-11-29: an unasked reviews section blocked publishing; photos couldn't be removed ----
REVIEWS = ('<section class="reviews"><h2>What our clients say</h2><div><p>"' + S.REVIEW_PLACEHOLDER + '"</p><p>— '
           + S.REVIEW_NAME_PLACEHOLDER + '</p></div></section>')


def _page(extra):
    return ("<!doctype html><html><body><section><h1>Salon</h1></section>" + extra
            + "<section><form data-aimva-lead><input name=phone></form></section></body></html>")


def test_whole_page_edit_drops_reviews_nobody_asked_for(auth_client, monkeypatch):
    s = make_site(auth_client)
    monkeypatch.setattr(S, "writer", fake_writer(_page(REVIEWS)))
    r = auth_client.post(f"/api/sites/{s['id']}/ai-edit", json={"instruction": "This is a salon, not a training course"})
    assert r.status_code == 200, r.text
    html = r.json()["site"]["html"]
    assert S.REVIEW_PLACEHOLDER not in html and "What our clients say" not in html
    assert "<h1>Salon</h1>" in html and "data-aimva-lead" in html


def test_reviews_section_stays_when_the_owner_asks(auth_client, monkeypatch):
    s = make_site(auth_client)
    monkeypatch.setattr(S, "writer", fake_writer(_page(REVIEWS)))
    r = auth_client.post(f"/api/sites/{s['id']}/ai-edit", json={"instruction": "add a section for customer reviews"})
    assert S.REVIEW_PLACEHOLDER in r.json()["site"]["html"]


def test_section_edit_drops_unasked_reviews_too(auth_client, monkeypatch):
    s = make_site(auth_client)
    monkeypatch.setattr(S, "writer", fake_writer("<section data-aimva-section><h2>Our services</h2>" + REVIEWS + "</section>"))
    r = auth_client.post(f"/api/sites/{s['id']}/ai-edit",
                         json={"instruction": "list haircuts and facials", "section": "<section data-aimva-section><h2>Hi</h2></section>"})
    out = r.json()["section"]
    assert "Our services" in out and S.REVIEW_PLACEHOLDER not in out


def test_picture_requests_tell_the_writer_what_each_sample_photo_shows(auth_client, monkeypatch):
    from app.site_stock import _uri
    hero = _uri("education-hero")
    s = make_site(auth_client)
    seen = []
    monkeypatch.setattr(S, "writer", fake_writer(lambda p: "<section data-aimva-section><h2>Hi</h2></section>", seen))
    auth_client.post(f"/api/sites/{s['id']}/ai-edit",
                     json={"instruction": "remove the classroom photo", "section": f'<section data-aimva-section><img src="{hero}"></section>'})
    assert "__AIMVA_IMG_0__ is one of AIMVA's sample photos: a classroom photo" in seen[0]
    assert "unless the owner asks to remove or change that picture" in seen[0]
