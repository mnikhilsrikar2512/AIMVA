"""Customers' words shown to the owner in the language the owner reads (their own or English)."""
from sqlalchemy import select

from app import call_notes, owner_lang
from app.models import Lead, User, WaMessage

TELUGU = "నాకు రేపు అపాయింట్‌మెంట్ కావాలి"
HINDI = "मुझे कल अपॉइंटमेंट चाहिए"


def owner(db) -> User:
    return db.scalar(select(User).where(User.email == "owner@example.com"))


def fake_ai(monkeypatch, out="I need an appointment tomorrow"):
    calls = []
    monkeypatch.setattr(owner_lang, "translate_one", lambda db, user, text, lang: calls.append((text, lang)) or out)
    return calls


def test_owner_picks_their_reading_language(auth_client):
    assert auth_client.get("/api/auth/me").json()["user"]["reading_language"] == "en"
    r = auth_client.put("/api/auth/reading-language", json={"language": "hi-IN"})
    assert r.status_code == 200 and r.json()["user"]["reading_language"] == "hi-IN"
    assert auth_client.put("/api/auth/reading-language", json={"language": "fr"}).status_code == 400


def test_chat_shows_a_translation_next_to_the_original(auth_client, db, monkeypatch):
    calls = fake_ai(monkeypatch)
    db.add(WaMessage(user_id=owner(db).id, contact="919800000001", direction="in", body=TELUGU))
    db.add(WaMessage(user_id=owner(db).id, contact="919800000001", direction="in", body="Hi, what are your timings?"))
    db.commit()
    first = auth_client.get("/api/whatsapp/messages/919800000001").json()
    assert first[0]["body"] == TELUGU and first[0]["translation"] is None  # made after the reply, not while waiting
    again = auth_client.get("/api/whatsapp/messages/919800000001").json()
    assert again[0]["translation"] == "I need an appointment tomorrow"
    assert again[1]["translation"] is None and len(calls) == 1  # English needs none; nothing made twice


def test_no_translation_in_the_owners_own_language(auth_client, db, monkeypatch):
    calls = fake_ai(monkeypatch)
    auth_client.put("/api/auth/reading-language", json={"language": "te-IN"})
    db.add(WaMessage(user_id=owner(db).id, contact="919800000002", direction="in", body=TELUGU))
    db.commit()
    auth_client.get("/api/whatsapp/messages/919800000002")
    assert auth_client.get("/api/whatsapp/messages/919800000002").json()[0]["translation"] is None and not calls


def test_lead_panel_translates_the_leads_message(auth_client, db, monkeypatch):
    fake_ai(monkeypatch)
    l = Lead(user_id=owner(db).id, name="Ravi", phone="+919800000003", message=HINDI, source="website")
    db.add(l)
    db.commit()
    auth_client.get(f"/api/leads/{l.id}")
    assert auth_client.get(f"/api/leads/{l.id}").json()["message_translation"] == "I need an appointment tomorrow"


def test_translations_stay_in_their_project(auth_client, other_client, db, monkeypatch):
    fake_ai(monkeypatch)
    db.add(WaMessage(user_id=owner(db).id, contact="919800000004", direction="in", body=TELUGU))
    db.commit()
    auth_client.get("/api/whatsapp/messages/919800000004")
    assert other_client.get("/api/whatsapp/messages/919800000004").json() == []


def test_no_ai_means_just_the_original(auth_client, db, monkeypatch):
    monkeypatch.setattr(owner_lang, "translate_one", lambda *a: None)
    db.add(WaMessage(user_id=owner(db).id, contact="919800000005", direction="in", body=TELUGU))
    db.commit()
    for _ in range(2):
        r = auth_client.get("/api/whatsapp/messages/919800000005")
        assert r.status_code == 200 and r.json()[0]["translation"] is None


def test_lead_alert_carries_the_translation(auth_client, db, monkeypatch):
    from app import alerts
    fake_ai(monkeypatch)
    sent = []
    monkeypatch.setattr(alerts, "send_email", lambda to, subject, text, html: sent.append(text) or True)
    l = Lead(user_id=owner(db).id, name="Ravi", phone="+919800000006", message=HINDI, source="website")
    db.add(l)
    db.commit()
    alerts.on_new_lead(db, l.id)
    assert sent and "In your language: I need an appointment tomorrow" in sent[0]


def test_call_notes_follow_the_reading_language():
    assert "Hindi script" in call_notes.system_for("Hindi")
    hindi = '{"wanted": "कल का अपॉइंटमेंट चाहिए", "details": [], "next": "उन्हें वापस कॉल करें"}'
    assert call_notes._parse(hindi, "hi-IN")["wanted"].startswith("कल")
    assert call_notes._parse(hindi, "en") is None


def test_what_needs_a_translation():
    assert owner_lang.needs_translation(TELUGU, "en")
    assert not owner_lang.needs_translation("Hello, price please", "en")
    assert not owner_lang.needs_translation("Hello, price please", "hi-IN")  # English is always fine
    assert owner_lang.needs_translation(TELUGU, "hi-IN")
    assert not owner_lang.needs_translation(HINDI, "hi-IN")


def test_leads_list_shows_translated_previews(auth_client, db, monkeypatch):
    fake_ai(monkeypatch)
    db.add(Lead(user_id=owner(db).id, name="Ravi", phone="+919800000007", message=HINDI, source="website"))
    db.add(Lead(user_id=owner(db).id, name="Sam", phone="+919800000008", message="Price for a haircut?", source="website"))
    db.commit()
    auth_client.get("/api/leads")
    rows = {r["name"]: r for r in auth_client.get("/api/leads").json()}
    assert rows["Ravi"]["message_translation"] == "I need an appointment tomorrow"
    assert rows["Sam"]["message_translation"] is None


def test_call_conversation_lines_translated_in_one_go(auth_client, db, monkeypatch):
    calls = []

    def many(db_, user, texts, lang, release=False):
        calls.append(list(texts))
        return {t: f"EN: {i}" for i, t in enumerate(texts)}
    monkeypatch.setattr(owner_lang, "translate_many", many)
    lines = [TELUGU, HINDI, "Okay, thank you"]
    first = auth_client.post("/api/auth/translations", json={"texts": lines}).json()
    assert first == {"translations": {}, "pending": True}
    again = auth_client.post("/api/auth/translations", json={"texts": lines}).json()
    assert again["translations"] == {TELUGU: "EN: 0", HINDI: "EN: 1"} and again["pending"] is False
    assert calls == [[TELUGU, HINDI]]  # one AI call for the whole conversation; English left alone


def test_batch_answer_that_cant_be_read_falls_back_to_one_by_one(auth_client, db, monkeypatch):
    import app.ai_engine as E
    monkeypatch.setattr(E, "agent_writer", lambda *a, **k: (lambda *x, **y: "sorry, no JSON here"))
    fake_ai(monkeypatch, "translated")
    out = owner_lang.translate_many(db, owner(db), [TELUGU, HINDI], "en")
    assert out == {TELUGU: "translated", HINDI: "translated"}
