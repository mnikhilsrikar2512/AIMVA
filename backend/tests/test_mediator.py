from app import mediator


def test_guard_blocks_misleading_asks_but_not_normal_ones():
    assert mediator.guard("poster saying guaranteed weight loss in 7 days")
    assert mediator.guard("ad with fake reviews from happy customers")
    assert mediator.guard("cricketer endorsing our shoes")
    assert mediator.guard("FSSAI-approved cure diabetes juice")
    assert mediator.guard("fresh idli and chutney on a banana leaf, morning light") is None
    assert mediator.guard("Diwali sale poster, 20% off sarees") is None


def test_understand_asks_one_question_only_when_nothing_concrete():
    assert mediator.understand("make an ad", "image")["question"]
    assert mediator.understand("poster saying 'Diwali Sale'", "image")["question"] is None


def test_blocked_ask_spends_nothing(auth_client, mock_http):
    r = auth_client.post("/api/content/image", json={"prompt": "clinic ad, 100% cure for hair loss"})
    assert r.status_code == 422 and "promise" in r.json()["detail"]
    assert not mock_http.calls if hasattr(mock_http, "calls") else True
    r = auth_client.post("/api/content/ad-copy", json={"product": "fake reviews for my cafe"})
    assert r.status_code == 422


def test_enrichers_feed_extra_context_and_failures_are_skipped():
    def good(**k):
        return f"{k['kind']} tip"

    def bad(**k):
        raise RuntimeError("down")
    mediator.register_enricher(good)
    mediator.register_enricher(bad)
    try:
        from app import house_rules
        assert mediator.enrich(None, None, "copy", "x", limit=2000) == f"{house_rules.rules('copy')} copy tip"
    finally:
        mediator.ENRICHERS[:] = [f for f in mediator.ENRICHERS if f not in (good, bad)]


def test_checked_redoes_once_quietly_and_keeps_the_cleaner_result():
    notes = []

    def make(note):
        notes.append(note)
        return "Risk-free results, guaranteed returns" if not note else "Tasty food, fast delivery"
    assert mediator.checked(make, str) == "Tasty food, fast delivery"
    assert len(notes) == 2 and "Risk-free" in notes[1]
    assert mediator.checked(lambda n: "Fresh bread daily", str) == "Fresh bread daily"


def test_house_rules_reach_every_generation_kind():
    from app import house_rules
    for kind in ("image", "video", "copy"):
        text = mediator.enrich(None, None, kind, "x")
        assert text.startswith(house_rules.rules(kind)) and len(text) <= 1200
    assert "solid band" not in house_rules.rules("video") and "blank panel" in house_rules.rules("video")


def test_house_rules_fit_the_trade():
    from app import house_rules
    assert house_rules.trade_for("Reel for our salon bridal makeup") == "beauty"
    assert house_rules.trade_for("", "Dental clinic") == "healthcare"
    assert house_rules.trade_for("weekend offer") == ""
    assert "mirror moment" in house_rules.rules("video", "bridal makeup reel")
    assert "never promise cures" in house_rules.rules("copy", "", "dental clinic")
    assert house_rules.rules("image", "weekend offer") == house_rules.BASE["image"]


def test_house_rules_learn_what_owners_keep_asking(db):
    from app import house_rules
    from app.models import Asset, User
    try:
        users = [User(name="Owner", email=f"learn{i}@example.com", password_hash="x", industry="beauty salon") for i in range(2)]
        db.add_all(users); db.flush()
        for u in users:
            for _ in range(2):
                db.add(Asset(user_id=u.id, kind="video", prompt="bridal", model="m", params={"request": "Make it brighter"}))
        db.flush()
        house_rules._cache.clear()
        note = house_rules.learned(db, users[0], "video", "bridal makeup")
        assert "make it brighter" in note
        assert house_rules.learned(db, users[0], "copy", "x") == ""
    finally:
        db.rollback(); house_rules._cache.clear()
