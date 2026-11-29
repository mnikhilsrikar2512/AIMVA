"""The brand book: assembled from what the owner gave us, editable, and read by every generator."""
from app import brand_book, lead_reply


def test_book_builds_from_kit_and_profile(auth_client):
    auth_client.put("/api/brand", json={"name": "Smile Studio", "tagline": "Gentle dental care", "colors": ["#0B6B67", "#F4A21C"],
                                        "voice": "professional", "voice_notes": "", "style": ["clean"], "audience": "families",
                                        "avoid": "needles"})
    b = auth_client.get("/api/brand/book").json()
    assert b["name"] == "Smile Studio" and [c.lower() for c in b["colors"]] == ["#0b6b67", "#f4a21c"] and b["voice"] == "professional"
    assert "# Smile Studio" in b["markdown"] and "Gentle dental care" in b["markdown"]
    assert 0 < b["complete"] <= 1


def test_edits_win_and_clear(auth_client):
    auth_client.put("/api/brand", json={"name": "Smile Studio", "tagline": "", "colors": ["#0B6B67"], "voice": "friendly",
                                        "voice_notes": "", "style": [], "audience": "", "avoid": ""})
    b = auth_client.put("/api/brand/book", json={"never_say": "cheap, best in town", "colors": ["zz", "#123abc"],
                                                 "voice": "nonsense", "font_heading": "Fraunces<script>"}).json()
    assert b["never_say"] == ["cheap", "best in town"] and b["colors"] == ["#123abc"]
    assert b["voice"] == "friendly"  # an unknown voice is ignored
    assert b["font_heading"] == "Frauncesscript"[:40] or b["font_heading"].isalnum()
    assert set(b["edited"]) >= {"never_say", "colors"}
    b = auth_client.put("/api/brand/book", json={"colors": []}).json()
    assert [c.lower() for c in b["colors"]] == ["#0b6b67"]  # cleared edit falls back to the Brand Kit


def test_markdown_download(auth_client):
    r = auth_client.get("/api/brand/book.md")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/markdown") and r.text.startswith("# ")


def test_book_is_private(auth_client, other_client):
    auth_client.put("/api/brand/book", json={"tagline": "Owner's secret tagline"})
    assert "secret" not in other_client.get("/api/brand/book").json()["markdown"]


def test_copy_rules_reach_whatsapp_replies(auth_client, monkeypatch):
    auth_client.put("/api/brand/book", json={"never_say": ["cheap"], "voice": "luxury"})
    seen = {}

    def fake_write(db, user, prompt, system):
        seen["system"] = system
        return None
    monkeypatch.setattr(lead_reply, "_write", fake_write)
    r = auth_client.post("/api/leads", json={"name": "Asha Rao", "phone": "+919800000001", "message": "Price?"})
    assert r.status_code in (200, 201), r.text
    lead_id = r.json()["id"]
    assert auth_client.post(f"/api/leads/{lead_id}/reply-draft", json={}).status_code == 200
    assert "Never use these words: cheap" in seen["system"] and "refined" in seen["system"]


def test_effective_kit_none_without_brand(auth_client):
    from app.db import SessionLocal
    from app.models import User
    with SessionLocal() as db:
        u = db.query(User).filter_by(email="owner@example.com").first()
        assert brand_book.effective_kit(db, u) is None


def test_no_kit_no_page_gets_colours_for_the_kind_of_business(auth_client, db):
    from app import brand_book
    from app.design_intel import match_design
    from app.models import User
    u = db.query(User).filter_by(email="owner@example.com").one()
    u.industry = "dental clinic"
    db.commit()
    m = match_design("dental clinic")
    book = auth_client.get("/api/brand/book").json()
    assert book["colors"][0].lower() == m["primary"].lower() and book["font_heading"] == m["font_heading"]
    assert brand_book.effective_kit(db, u).colors  # pictures pick them up too


# ---- layman walkthrough 2026-11-29: an empty kit after setup, codes for languages, the idea shown as the "offer" ----
def test_kit_and_book_start_from_setup(auth_client, db):
    from app.models import User
    u = db.query(User).filter_by(email="owner@example.com").one()
    idea = "Glow Up Unisex Salon in Kondapur, Hyderabad. Haircuts, hair colour, facials and bridal makeup."
    u.company = "Glow Up Salon"
    u.onboarding_answers = {"idea": idea, "profile": {"name": "Glow Up Salon", "offer": idea[:200], "area": "Kondapur",
                                                       "customer_languages": ["te-IN", "hi-Latn", "en"]}}
    db.commit()
    kit = auth_client.get("/api/brand").json()
    assert kit["name"] == "Glow Up Salon" and kit["colors"]  # a start, not an empty form
    assert kit["is_set_up"] is False  # nothing was saved, so generators don't treat it as the owner's choice
    b = auth_client.get("/api/brand/book").json()
    assert b["languages"] == ["Telugu", "Hinglish", "English"]
    assert b["offer"] == "" and b["what"] == idea


def test_language_codes_read_as_names():
    assert [brand_book.lang_name(c) for c in ("te-IN", "hi-Latn", "ta-Latn", "od-IN", "English")] == [
        "Telugu", "Hinglish", "Tamil (English letters)", "Odia", "English"]
