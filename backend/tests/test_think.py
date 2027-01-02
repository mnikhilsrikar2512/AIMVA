"""AIMVA thinks before it shows: understand the ask, draft, criticise, fix, and learn from the owner (app/think.py)."""
import json

import pytest

from app import house_rules, think
from app.models import Asset, Campaign, Lead, MadeVersion, User

GOOD = {"headline": "Fresh idli batter by 7 am", "text": "Ground every morning in Kondapur. Message us to order."}
INVENTED = {"headline": "Idli batter at ₹49", "text": "Loved by 5,000 families. Order now."}
WORN = {"headline": "Elevate your breakfast!", "text": "Unlock a world-class idli experience today!"}
FACTS = {"business": "Amma Batter", "offer": "Idli batter, ground at 7 am", "location_line": "Kondapur"}


def writer_of(*answers):
    """A stand-in writer: gives each answer once, in order, and remembers what it was asked."""
    calls, left = [], list(answers)

    def write(prompt, system="", max_tokens=0):
        calls.append(prompt)
        return left.pop(0) if left else None
    write.calls = calls
    return write


def ads(*rows):
    return json.dumps({"owner_wants": "orders", "reader": "busy parents", "ads": list(rows)})


def test_the_draft_is_criticised_and_the_fixed_ad_is_shown():
    write = writer_of(ads(WORN, INVENTED), ads(GOOD))
    got = think.write_ads(write, "ad for my idli batter", FACTS)
    assert got == [GOOD]
    assert "₹49" in write.calls[1] and "not in the facts" in write.calls[1]  # the editor is told what was wrong
    assert "worn-out phrase" in write.calls[1]


def test_a_made_up_number_is_never_shown_even_when_the_editor_leaves_it_in():
    assert think.write_ads(writer_of(ads(INVENTED), ads(INVENTED)), "", FACTS) == []
    assert think.write_ads(writer_of(ads(INVENTED, GOOD), ads(INVENTED)), "", FACTS) == [GOOD]


def test_the_best_draft_stands_in_when_the_second_look_fails():
    assert think.write_ads(writer_of(ads(WORN, GOOD)), "", FACTS)[0] == GOOD
    assert think.write_ads(writer_of("sorry, no"), "", FACTS) == []
    assert think.write_ads(None, "", FACTS) == []


def test_an_ad_stays_in_the_owners_language_unless_they_ask_otherwise():
    telugu = {**FACTS, "offer": "తాజా ఇడ్లీ పిండి"}
    write = writer_of(ads(GOOD), ads(GOOD))
    think.write_ads(write, "", telugu)
    assert "own language and script" in write.calls[1]
    write = writer_of(ads(GOOD), ads(GOOD))
    think.write_ads(write, "make it in English", telugu)
    assert "own language and script" not in write.calls[1]


@pytest.mark.parametrize("answer", [json.dumps([GOOD]), json.dumps(GOOD), "```json\n" + ads(GOOD) + "\n```",
                                    f"**Headline:** {GOOD['headline']}\n**Text:** {GOOD['text']}"])
def test_answers_in_any_shape_are_read(answer):
    assert think.read_ads(answer) == [GOOD]


# The way shop owners really type: the writer must get their words, not just an "offer" cut out of them.
ROUGH = ["pls make funny ad for collage students, biryani combo", "ad chahiye mere salon ka, ladies ke liye, thoda classy",
         "gym ad. people are lazy in winter push them", "500rs per day ad for tution class 10th, parents shud feel safe",
         "need ad for ac repair fast service, not too salesy", "bridal makeup ad emotional type", "మా పచ్చళ్ళ కోసం యాడ్ కావాలి",
         "dental clinic ad, ppl r scared of pain so say gentle", "new boutique opening, make it feel premium",
         "tiffin for bachelors near hitech city homely feel"]


@pytest.mark.parametrize("ask", ROUGH)
def test_rough_messages_reach_the_writer_whole(auth_client, monkeypatch, ask):
    write = writer_of()
    monkeypatch.setattr("app.ai_engine.agent_writer", lambda *a, **k: write)
    monkeypatch.setattr("app.routers.providers.writer", lambda *a, **k: write)
    r = auth_client.post("/api/campaigns/draft", json={"prompt": ask})
    assert r.status_code == 200 and r.json()["creative"]["headline"]  # no answer from the AI: the built-in words stand in
    assert any(ask in p for p in write.calls)


def test_a_drafted_campaign_uses_the_checked_ad_and_two_other_ideas(auth_client, monkeypatch):
    second = {"headline": "Skip the grinding tonight", "text": "Batter from Kondapur, ready to pour. Message us."}
    write = writer_of(ads(INVENTED), ads(GOOD, second))
    monkeypatch.setattr("app.routers.providers.writer", lambda *a, **k: write)
    c = auth_client.post("/api/campaigns/draft", json={"prompt": "Ad for our idli batter, ground at 7 am"}).json()["creative"]
    assert (c["headline"], c["text"], c["headlines"]) == (GOOD["headline"], GOOD["text"], [second["headline"]])


# ---- learning ------------------------------------------------------------------------------------------------
@pytest.fixture
def owner(db):
    house_rules._cache.clear()
    u = User(name="Owner", email="think@example.com", password_hash="x", industry="beauty salon")
    db.add(u)
    db.flush()
    yield u
    db.rollback()
    house_rules._cache.clear()


def test_different_words_for_the_same_wish_count_together(db, owner):
    for ask in ("make it brighter", "too dark, fix pls"):
        db.add(Asset(user_id=owner.id, kind="image", prompt="bridal", model="m", params={"instruction": ask}))
    db.flush()
    assert "make it brighter" in house_rules.learned(db, owner, "image", "bridal makeup")


def _version(db, owner, n, headline, request="", note=""):
    db.add(MadeVersion(user_id=owner.id, kind="campaign", ref_id=1, number=n, request=request, note=note,
                       data={"creative": {"headline": headline, "text": "Same text"}}))


def test_ads_learn_from_what_the_owner_rewrites_and_asks_for(db, owner):
    _version(db, owner, 1, "Premium bridal services")
    _version(db, owner, 2, "Bride-to-be? Come for a free trial", note="Edited by hand")
    _version(db, owner, 3, "Come for a trial", request="shorter pls")
    _version(db, owner, 4, "Trial", request="too long, make short")
    db.flush()
    note = house_rules.learned(db, owner, "copy", "bridal")
    assert "Premium bridal services" in note and "Bride-to-be?" in note
    assert "use fewer words" in note


def test_ads_learn_from_the_ad_that_brought_the_cheapest_leads(db, owner):
    def campaign(headline, spend, leads):
        c = Campaign(user_id=owner.id, platform="meta", name=headline, objective="leads", spend=spend,
                     creative={"headline": headline, "text": "Text"}, targeting={}, lead_form={})
        db.add(c)
        db.flush()
        for i in range(leads):
            db.add(Lead(user_id=owner.id, campaign_id=c.id, name=f"L{i}", source="meta"))
        db.flush()
    campaign("Salon offers", 1000, 5)
    assert house_rules.learned(db, owner, "copy", "bridal") == ""  # one ad alone proves nothing
    house_rules._cache.clear()
    campaign("Wedding in March?", 500, 10)
    assert "Wedding in March?" in house_rules.learned(db, owner, "copy", "bridal")


# ---- pictures and videos ---------------------------------------------------------------------------------------
def test_a_video_idea_becomes_a_planned_shot():
    from app.image_brief import video_scene
    scene = "Slow push-in on steam rising from a biryani pot as a hand lifts the lid. Warm light. Ambient sound: sizzling."
    write = writer_of(json.dumps({"viewer": "hungry office staff", "prompt": scene}))
    assert video_scene(write, "biryani reel", seconds=8) == scene
    assert "biryani reel" in write.calls[0]
    assert video_scene(writer_of("no idea"), "biryani reel") == "" and video_scene(None, "x") == ""


def test_a_faulty_picture_is_redrawn_once(monkeypatch):
    from app import google_media as G
    from app.routers import content
    drawn = []
    monkeypatch.setattr(G, "check_picture", lambda k, png, ask: {"ok": png != b"bad", "fix": "five fingers on each hand"})
    monkeypatch.setattr(G, "generate_images", lambda k, prompt, *a, **kw: drawn.append(prompt) or [b"better"])
    out = content._looked_over("k", [b"bad", b"good", b"bad"], "mehndi hands", "PROMPT", 1024, 1024, [])
    assert out == [b"better", b"good", b"bad"]  # one redraw a request, so the cost stays small
    assert drawn == ["PROMPT\n\nGet this right: five fingers on each hand"]


def test_the_redraw_is_checked_too_and_a_wrong_picture_is_said(monkeypatch):
    """Owner, 2027-01-02: "the generations should be accurate to the point" - a kickboxing ad is not a rowing machine."""
    from app import google_media as G
    from app.routers import content
    monkeypatch.setattr(G, "check_picture", lambda k, png, ask: {"ok": png == b"kick", "fix": "show kickboxing"})
    monkeypatch.setattr(G, "generate_images", lambda *a, **kw: [b"rowing again"])
    doubts = {}
    assert content._looked_over("k", [b"rowing", b"kick", b"yoga"], "kickboxing", "P", 10, 10, [], doubts) == [b"rowing again", b"kick", b"yoga"]
    assert doubts == {0: "show kickboxing", 2: "show kickboxing"}
    monkeypatch.setattr(G, "generate_images", lambda *a, **kw: [b"kick"])
    doubts = {}
    assert content._looked_over("k", [b"rowing"], "kickboxing", "P", 10, 10, [], doubts) == [b"kick"] and doubts == {}


def test_the_writer_is_told_to_keep_to_the_exact_subject():
    from app import image_brief
    for system in (image_brief.SYSTEM, image_brief.VIDEO_SYSTEM):
        assert image_brief.EXACT in system


def test_a_failed_redraw_keeps_the_first_picture(monkeypatch):
    from app import google_media as G, providers as P
    from app.routers import content

    def down(*a, **k):
        raise P.ProviderError("down", 502)
    monkeypatch.setattr(G, "check_picture", lambda *a: {"ok": False, "fix": "x"})
    monkeypatch.setattr(G, "generate_images", down)
    assert content._looked_over("k", [b"bad"], "a", "P", 10, 10, []) == [b"bad"]


def test_picture_words_take_the_first_clean_option():
    from app import ad_words
    answer = json.dumps({"options": [{"headline": "Flat 40% off", "button": "Buy"}, {"headline": "Unlock your glow", "button": "Book"},
                                     {"kicker": "Bridal", "headline": "Ready before the baraat", "button": "Book now"}]})
    assert ad_words.from_writer(lambda *a, **k: answer, "bridal makeup", "Glow") == \
        {"words": "Bridal: Ready before the baraat", "button": "Book now"}
