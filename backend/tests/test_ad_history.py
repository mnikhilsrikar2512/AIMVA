"""Learning from an owner's own past Meta ads (app/ad_history.py): read, learn, and feed copy, pictures and audience."""
from app import ad_history, ad_insights
from app.db import SessionLocal
from app.models import Job, User
from tests.helpers import connect


def _ad(i, spend, leads, head="", text="", video=False, interests=None, picture=""):
    t = {"flexible_spec": [{"interests": [{"id": str(n), "name": n} for n in interests]}]} if interests else {}
    return {"id": str(i), "spend": spend, "leads": leads, "chats": 0, "headline": head, "text": text,
            "video": video, "picture": picture, "targeting": t}


ADS = [  # price-up-front ads cost ₹100 a lead, the others ₹500
    _ad(1, 1000, 10, "Haircut from ₹199", "Walk in today", interests=["Beauty salons"]),
    _ad(2, 1000, 10, "Facial from ₹499", "Kondapur", interests=["Skin care"]),
    _ad(3, 1000, 10, "Rs 299 hair spa", "Book now"),
    _ad(4, 1000, 2, "Look your best", "Book now"),
    _ad(5, 1000, 2, "Glow up this season", "Visit us"),
    _ad(6, 1000, 2, "Your neighbourhood salon", "Visit us"),
]
PEOPLE = ([{"age": a, "gender": "female", "spend": 500, "results": 10} for a in ("25-34", "35-44")]
          + [{"age": a, "gender": "male", "spend": 500, "results": 1} for a in ("25-34", "35-44")]
          + [{"age": "55-64", "gender": "female", "spend": 500, "results": 0}])


def test_results_count_a_lead_once_and_chats_too():
    acts = [{"action_type": "lead", "value": "4"}, {"action_type": "leadgen_grouped", "value": "4"},
            {"action_type": "onsite_conversion.messaging_conversation_started_7d", "value": "3"}]
    assert ad_history._results(acts) == (4, 3)


def test_learns_the_owners_winning_words_best_ads_and_audience():
    lesson = ad_history.learn(ADS, PEOPLE)
    assert lesson["ads"] == 6 and lesson["results"] == 36
    assert lesson["patterns"][0][0] == "price"
    assert lesson["examples"][0]["headline"] in {"Haircut from ₹199", "Facial from ₹499", "Rs 299 hair spa"}
    assert all("Look your best" != e["headline"] for e in lesson["examples"])
    aud = lesson["audience"]
    assert aud["genders"] == [2] and (aud["age_min"], aud["age_max"]) == (25, 44)
    assert aud["interests"].startswith("Beauty salons")


def test_too_little_history_teaches_nothing():
    assert ad_history.learn(ADS[:3], PEOPLE) == {}
    assert ad_history.learn([{**a, "leads": 0} for a in ADS]) == {}


def test_reads_text_from_every_kind_of_creative():
    assert ad_history._text({"object_story_spec": {"link_data": {"name": "H", "message": "B"}}}) == ("H", "B")
    assert ad_history._text({"asset_feed_spec": {"titles": [{"text": "T"}], "bodies": [{"text": "X"}]}}) == ("T", "X")


def _owner(db):
    u = db.query(User).filter_by(email="owner@example.com").one()
    u.industry = "salon"
    db.commit()
    return u


def test_lesson_reaches_copy_pictures_and_new_ad_drafts(auth_client):
    db = SessionLocal()
    try:
        u = _owner(db)
        lesson = ad_history.learn(ADS, PEOPLE)
        lesson["picture"] = "close-up of a smiling customer, warm light, little text"
        ad_history.save(db, u, "act_1", lesson)
        hint = ad_insights.hint(db, u.industry, user=u)
        assert "own past ads" in hint and "price" in hint and "out of date" in hint
        assert "close-up of a smiling customer" in ad_insights.picture_hint(db, u)
        from app.made import draft_campaign
        c = draft_campaign(db, u, "run an ad for our salon", "meta")
        assert (c.targeting["age_min"], c.targeting["age_max"], c.targeting["genders"]) == (25, 44, [2])
        assert c.targeting["interests"].startswith("Beauty salons")
        said = draft_campaign(db, u, "run an ad for men aged 18-30", "meta")  # the owner's words win
        assert (said.targeting["age_min"], said.targeting["genders"]) == (18, [1])
        db.rollback()
    finally:
        db.close()


def test_launch_keeps_the_area_and_adds_the_learned_audience_on_meta_only(auth_client):
    db = SessionLocal()
    try:
        u = _owner(db)
        u.onboarding_answers = {**(u.onboarding_answers or {}), "profile": {"city": "Hyderabad"}}
        ad_history.save(db, u, "act_1", ad_history.learn(ADS, PEOPLE))
    finally:
        db.close()
    auth_client.post("/api/agents/launch", json={"business": "Glow Salon", "description": "Haircuts and facials",
                                                 "platforms": ["meta", "google"]})
    got = {c["platform"]: c["targeting"] for c in auth_client.get("/api/campaigns").json()}
    assert got["meta"]["locations"] == got["google"]["locations"] == "Hyderabad"
    assert (got["meta"]["age_min"], got["meta"]["age_max"], got["meta"]["genders"]) == (25, 44, [2])
    assert (got["google"]["age_min"], got["google"]["age_max"]) == (18, 65) and "genders" not in got["google"]


def test_no_lesson_changes_nothing(auth_client):
    db = SessionLocal()
    try:
        u = _owner(db)
        assert ad_history.copy_hint(u) == "" and ad_history.picture_hint(u) == "" and ad_history.audience(u) == {}
    finally:
        db.close()


def test_choosing_the_ad_account_queues_one_read_a_month(auth_client, monkeypatch):
    monkeypatch.setattr(ad_history, "run", lambda *a, **k: None)
    db = SessionLocal()
    try:
        connect(db, "owner@example.com", "meta", {"access_token": "t"})
    finally:
        db.close()
    for _ in range(2):
        r = auth_client.patch("/api/integrations/meta/meta", json={"meta": {"ad_account_id": "act_9"}})
        assert r.status_code == 200, r.text
    db = SessionLocal()
    try:
        jobs = db.query(Job).filter_by(kind="meta_history").all()
        assert len(jobs) == 1 and jobs[0].payload["account"] == "act_9"
    finally:
        db.close()


def test_job_reads_meta_and_saves_the_lesson(auth_client, monkeypatch):
    db = SessionLocal()
    try:
        connect(db, "owner@example.com", "meta", {"access_token": "t"})
        uid = _owner(db).id
    finally:
        db.close()
    monkeypatch.setattr(ad_history, "pick_account", lambda token: "act_5")
    monkeypatch.setattr(ad_history, "fetch", lambda token, acct: ADS)
    monkeypatch.setattr(ad_history, "fetch_people", lambda token, acct: PEOPLE)
    monkeypatch.setattr(ad_history, "picture_note", lambda ads: "")
    ad_history.run(uid, "auto")
    db = SessionLocal()
    try:
        saved = ad_history.get(db.get(User, uid))
        assert saved["account"] == "act_5" and saved["patterns"][0][0] == "price" and saved["at"]
    finally:
        db.close()


def test_fetch_joins_insights_and_ads(monkeypatch):
    calls = []

    def fake(path, token, params=None):
        calls.append(path)
        if path.endswith("/insights"):
            return {"data": [{"ad_id": "11", "spend": "250.5", "actions": [{"action_type": "lead", "value": "5"}]},
                             {"ad_id": "12", "spend": "0"}]}
        assert params["ids"] == "11"
        return {"11": {"creative": {"title": "From ₹199", "body": "Book", "image_url": "https://x/y.jpg"},
                       "adset": {"targeting": {"age_min": 25}}}}
    monkeypatch.setattr(ad_history, "_get", fake)
    got = ad_history.fetch("t", "123")
    assert calls[0] == "act_123/insights"
    assert got == [{"id": "11", "spend": 250.5, "leads": 5, "chats": 0, "headline": "From ₹199", "text": "Book",
                    "video": False, "picture": "https://x/y.jpg", "targeting": {"age_min": 25}}]


def test_disconnecting_meta_deletes_the_lesson_and_nothing_else(auth_client, monkeypatch):
    from app import account
    monkeypatch.setattr(account, "revoke_integration", lambda integ: True)
    db = SessionLocal()
    try:
        connect(db, "owner@example.com", "meta", {"access_token": "t"})
        u = _owner(db)
        uid = u.id
        u.onboarding_answers = {**(u.onboarding_answers or {}), "brand_book": {"tone": "warm"}}
        ad_history.save(db, u, "act_5", ad_history.learn(ADS, PEOPLE))
        ad_history.queue(db, uid, "act_5")
        assert db.query(Job).filter_by(kind="meta_history", user_id=uid).count() == 1
    finally:
        db.close()
    assert auth_client.delete("/api/integrations/meta").json()["ok"]
    db = SessionLocal()
    try:
        u = db.get(User, uid)
        assert ad_history.get(u) == {} and u.onboarding_answers["brand_book"] == {"tone": "warm"}
        ad_history.queue(db, uid, "act_5")  # connected again in the same month: it may read again
        assert db.query(Job).filter_by(kind="meta_history", user_id=uid).count() == 1
    finally:
        db.close()


def test_a_read_that_ends_after_disconnecting_saves_nothing(auth_client, monkeypatch):
    db = SessionLocal()
    try:
        connect(db, "owner@example.com", "meta", {"access_token": "t"})
        uid = _owner(db).id
    finally:
        db.close()

    def fetch(token, acct):
        auth_client.delete("/api/integrations/meta")
        return ADS
    from app import account
    monkeypatch.setattr(account, "revoke_integration", lambda integ: True)
    monkeypatch.setattr(ad_history, "fetch", fetch)
    monkeypatch.setattr(ad_history, "fetch_people", lambda token, acct: PEOPLE)
    monkeypatch.setattr(ad_history, "picture_note", lambda ads: "")
    ad_history.run(uid, "act_5")
    db = SessionLocal()
    try:
        assert ad_history.get(db.get(User, uid)) == {}
    finally:
        db.close()
