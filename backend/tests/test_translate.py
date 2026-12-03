"""Language versions of a page or an ad (owner, 2026-12-03): words change, design, form and scripts don't."""
import json

from app import translate as T


def fake_write(prompt, system="", max_tokens=0):
    items = json.loads(prompt[prompt.index("["):])
    return json.dumps([f"TE:{x}" for x in items], ensure_ascii=False)


def test_page_text_is_translated_but_markup_and_scripts_are_not():
    page = ('<html><head><title>Shop</title><style>.a{color:red}</style></head><body><h1>Book a visit</h1>'
            '<p>Call <b>98480 12345</b> today</p><input placeholder="Your name"><img src="x.jpg" alt="Our shop">'
            '<script>var msg = "Hello there";</script></body></html>')
    out = T.translate_html(fake_write, page, "te-IN")
    assert "TE:Book a visit" in out and "TE:Call" in out and 'placeholder="TE:Your name"' in out and 'alt="TE:Our shop"' in out
    assert 'var msg = "Hello there"' in out and ".a{color:red}" in out and 'lang="te"' in out
    assert "<b>98480 12345</b>" in out  # numbers-only text is left alone


def test_a_bad_answer_changes_nothing():
    assert T.translate_texts(lambda *a, **k: "not json", ["Hello"], "hi-IN") is None
    assert T.translate_texts(lambda *a, **k: '["one", "two"]', ["Hello"], "hi-IN") is None


def test_ad_gets_a_draft_copy_in_the_language(auth_client, monkeypatch):
    from app.routers import providers
    monkeypatch.setattr(providers, "agent_writer", lambda *a, **k: fake_write, raising=False)
    import app.ai_engine as AE
    monkeypatch.setattr(AE, "agent_writer", lambda *a, **k: fake_write)
    c = auth_client.post("/api/campaigns", json={"name": "Spring offer", "platform": "meta", "daily_budget": 500,
                                                 "creative": {"headline": "Free first visit", "text": "Book today"}})
    assert c.status_code == 200, c.text
    out = auth_client.post(f"/api/campaigns/{c.json()['id']}/translate", json={"language": "te-IN"}).json()
    assert out["name"] == "Spring offer (Telugu)" and out["status"] == "draft"
    assert out["creative"]["headline"] == "TE:Free first visit" and out["creative"]["text"] == "TE:Book today"
    assert auth_client.post(f"/api/campaigns/{c.json()['id']}/translate", json={"language": "xx"}).status_code == 400
