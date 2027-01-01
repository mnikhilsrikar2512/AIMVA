"""Command center: products, attribution, period maths, next steps and decisions."""
from datetime import timedelta

from app.config import settings
from app.db import SessionLocal
from app.models import Lead, Site, User, utcnow


def _uid(email="owner@example.com"):
    db = SessionLocal()
    uid = db.query(User).filter_by(email=email).one().id
    db.close()
    return uid


def _leads(uid, n, campaign_id=None, product_id=None, stage="new", value=0, days_ago=1, phone="", source="meta", message=""):
    db = SessionLocal()
    for i in range(n):
        db.add(Lead(user_id=uid, name=f"L{i}", email=f"l{campaign_id}-{i}-{stage}@x.com", phone=phone, campaign_id=campaign_id,
                    product_id=product_id, stage=stage, value=value, source=source, message=message,
                    created_at=utcnow() - timedelta(days=days_ago, hours=i)))
    db.commit()
    db.close()


def _setup(c):
    # Budget is large on purpose: 11,000 spent "today" projects to over 300,000 on the 1st of a month, and an over-pace
    # product never gets "scale" advice, so a small budget made these tests depend on the calendar date.
    p = c.post("/api/products", json={"name": "2BHK Skyline", "price": 4500000, "target_cpl": 500, "monthly_budget": 400000}).json()
    good = c.post("/api/campaigns", json={"platform": "meta", "name": "Good", "daily_budget": 1000, "product_id": p["id"]}).json()
    bad = c.post("/api/campaigns", json={"platform": "google", "name": "Bad", "daily_budget": 1000, "product_id": p["id"]}).json()
    for x in (good, bad):
        c.patch(f"/api/campaigns/{x['id']}", json={"status": "active"})
    # Good: 20 leads where 12 were expected at target. Enough to be sure it's really cheap, not a lucky week.
    c.post(f"/api/campaigns/{good['id']}/results", json={"spend": 6000, "impressions": 20000, "clicks": 400})
    c.post(f"/api/campaigns/{bad['id']}/results", json={"spend": 8000, "impressions": 30000, "clicks": 150})
    uid = _uid()
    _leads(uid, 20, good["id"], p["id"])
    _leads(uid, 2, bad["id"], p["id"])
    return p, good, bad


def test_products_crud_and_isolation(auth_client, other_client):
    p = auth_client.post("/api/products", json={"name": "Dental implants", "kind": "service", "price": 40000}).json()
    assert auth_client.get("/api/products").json()[0]["name"] == "Dental implants"
    assert other_client.get("/api/products").json() == []
    assert other_client.put(f"/api/products/{p['id']}", json={"name": "Hacked"}).status_code == 404
    c = auth_client.post("/api/campaigns", json={"platform": "other", "name": "Radio", "product_id": p["id"]}).json()
    assert other_client.post("/api/campaigns", json={"platform": "meta", "name": "XY", "product_id": p["id"]}).status_code == 404
    assert auth_client.delete(f"/api/products/{p['id']}").json()["ok"]
    assert auth_client.get("/api/campaigns").json()[0]["product_id"] is None and c["product_id"] == p["id"]  # kept, unlinked


def test_overview_rolls_up_and_scores_campaigns(auth_client):
    p, good, bad = _setup(auth_client)
    o = auth_client.get("/api/command/overview?days=30").json()
    prod = o["products"][0]
    assert prod["spend"] == 14000 and prod["leads"] == 22 and prod["cpl"] == round(14000 / 22, 2)
    by = {c["name"]: c for c in prod["campaigns"]}
    assert by["Good"]["cpl"] == 300 and by["Good"]["health"] == "great"
    assert by["Bad"]["cpl"] == 4000 and by["Bad"]["health"] == "attention"
    assert by["Good"]["verdict"] in ("scale", None) and by["Bad"]["verdict"] in ("fix", "pause")
    assert by["Good"]["ctr"] == 2.0 and o["kpis"]["active_campaigns"] == 2
    keys = {r["key"].split(":")[0] for r in o["recommendations"]}
    assert {"fix", "scale"} <= keys
    fix = next(r for r in o["recommendations"] if r["key"].startswith("fix"))
    assert fix["alt"]["type"] == "move_budget" and "Good" in fix["alt"]["label"]  # cheaper option inside the same product
    assert sum(1 for r in o["recommendations"] if r["campaign_id"] == bad["id"]) == 1  # one card per campaign
    assert o["plan"]["leads_next_7"] == round(22 / 30 * 7, 1) and "22 leads" in o["summary"]
    assert "sure" not in fix["why"] and "lucky" not in fix["why"]  # how the judge decided stays behind the scenes


def test_period_maths_uses_snapshots(auth_client):
    c = auth_client.post("/api/campaigns", json={"platform": "other", "name": "Flyers"}).json()
    old = (utcnow() - timedelta(days=40)).date().isoformat()
    auth_client.post(f"/api/campaigns/{c['id']}/results", json={"spend": 5000, "impressions": 100, "clicks": 10, "day": old, "mode": "total"})
    auth_client.post(f"/api/campaigns/{c['id']}/results", json={"spend": 1200, "impressions": 50, "clicks": 5})
    row = auth_client.get("/api/command/overview?days=30").json()["unassigned"]["campaigns"][0]
    # 1,200 was added between a sample 40 days ago and today; spread evenly, ~30/40 of it falls in this window.
    assert row["spend"] == 6200 and 850 <= row["period_spend"] <= 960
    bad = auth_client.post(f"/api/campaigns/{c['id']}/results", json={"spend": 10, "impressions": 1, "clicks": 1, "mode": "total"})
    assert bad.status_code == 400
    future = (utcnow() + timedelta(days=3)).date().isoformat()
    assert auth_client.post(f"/api/campaigns/{c['id']}/results", json={"spend": 1, "day": future}).status_code == 400


def test_accepting_runs_safe_actions_and_logs(auth_client):
    p, good, bad = _setup(auth_client)
    recs = auth_client.get("/api/command/overview").json()["recommendations"]
    fix = next(r for r in recs if r["key"] == f"fix:{bad['id']}")
    out = auth_client.post(f"/api/command/recommendations/{fix['key']}/decide", json={"decision": "accepted"}).json()
    assert "Paused" in out["result"]
    camps = {c["id"]: c for c in auth_client.get("/api/campaigns").json()}
    assert camps[bad["id"]]["status"] == "paused"
    scale = f"scale:{good['id']}"
    auth_client.post(f"/api/command/recommendations/{scale}/decide", json={"decision": "accepted"})
    assert {c["id"]: c for c in auth_client.get("/api/campaigns").json()}[good["id"]]["daily_budget"] == 1200
    o = auth_client.get("/api/command/overview").json()
    assert not any(r["key"] in (fix["key"], scale) for r in o["recommendations"])  # hidden after acting
    assert [d["decision"] for d in o["decisions"]] == ["accepted", "accepted"]
    assert auth_client.post(f"/api/command/recommendations/{fix['key']}/decide", json={"decision": "accepted"}).status_code == 404


def test_snooze_and_dismiss_hide_suggestions(auth_client, other_client):
    auth_client.post("/api/products", json={"name": "Teeth whitening"})
    keys = [r["key"] for r in auth_client.get("/api/command/overview").json()["recommendations"]]
    assert any(k.startswith("advertise:") for k in keys) and any(k.startswith("landing:") for k in keys)
    adv = next(k for k in keys if k.startswith("advertise:"))
    assert other_client.post(f"/api/command/recommendations/{adv}/decide", json={"decision": "dismissed"}).status_code == 404
    auth_client.post(f"/api/command/recommendations/{adv}/decide", json={"decision": "snoozed", "note": "after Diwali"})
    keys2 = [r["key"] for r in auth_client.get("/api/command/overview").json()["recommendations"]]
    assert adv not in keys2


def test_pause_when_spending_without_leads(auth_client):
    c = auth_client.post("/api/campaigns", json={"platform": "linkedin", "name": "Leaky", "daily_budget": 500}).json()
    auth_client.patch(f"/api/campaigns/{c['id']}", json={"status": "active"})
    # 60 clicks and no lead happens to 1 in 6 healthy campaigns (3% convert), so no target and 60 clicks isn't enough.
    auth_client.post(f"/api/campaigns/{c['id']}/results", json={"spend": 4000, "impressions": 9000, "clicks": 60})
    assert not any(r["key"] == f"pause:{c['id']}" for r in auth_client.get("/api/command/overview").json()["recommendations"])
    auth_client.post(f"/api/campaigns/{c['id']}/results", json={"spend": 2000, "impressions": 5000, "clicks": 60})
    r = next(r for r in auth_client.get("/api/command/overview").json()["recommendations"] if r["key"] == f"pause:{c['id']}")
    assert r["priority"] == "high" and "no leads" in r["title"]


def test_overspend_pace_trims_budgets(auth_client):
    p = auth_client.post("/api/products", json={"name": "Course", "monthly_budget": 1000}).json()
    c = auth_client.post("/api/campaigns", json={"platform": "meta", "name": "Ads", "daily_budget": 1000, "product_id": p["id"]}).json()
    auth_client.patch(f"/api/campaigns/{c['id']}", json={"status": "active"})
    auth_client.post(f"/api/campaigns/{c['id']}/results", json={"spend": 5000, "impressions": 100, "clicks": 1})
    r = next(r for r in auth_client.get("/api/command/overview").json()["recommendations"] if r["key"].startswith("pace:"))
    out = auth_client.post(f"/api/command/recommendations/{r['key']}/decide", json={"decision": "accepted"}).json()
    assert "Trimmed 1 daily budget" in out["result"]
    assert auth_client.get("/api/campaigns").json()[0]["daily_budget"] < 1000


def test_hot_leads_need_twilio_and_say_so(auth_client):
    _leads(_uid(), 2, source="website", message="What is the price?", days_ago=1, phone="+919848022010")
    r = next(r for r in auth_client.get("/api/command/overview").json()["recommendations"] if r["key"].startswith("call_hot"))
    out = auth_client.post(f"/api/command/recommendations/{r['key']}/decide", json={"decision": "accepted"})
    assert out.status_code == 400 and "voice agent" in out.json()["detail"]
    auth_client.post("/api/voice/agents", json={"name": "Asha", "greeting": "Hi", "questions": ["Name?"]})
    out = auth_client.post(f"/api/command/recommendations/{r['key']}/decide", json={"decision": "accepted"})
    assert out.status_code == 400 and "agreed to an automated call" in out.json()["detail"]  # nobody said yes to a call
    from app import consent
    db = SessionLocal()
    for lead in db.query(Lead).all():
        consent.record(db, lead, "call", True, "website")
    db.commit()
    db.close()
    out = auth_client.post(f"/api/command/recommendations/{r['key']}/decide", json={"decision": "accepted"})
    assert out.status_code == 400 and "phone line isn't connected" in out.json()["detail"]
    assert auth_client.get("/api/command/overview").json()["decisions"] == []  # nothing logged when it didn't run


def test_landing_page_leads_are_attributed_to_campaign(auth_client, client):
    p = auth_client.post("/api/products", json={"name": "Villas"}).json()
    camp = auth_client.post("/api/campaigns", json={"platform": "meta", "name": "Villa ads", "product_id": p["id"]}).json()
    s = auth_client.post("/api/sites", json={"business": "Villas", "use_ai": False}).json()
    auth_client.post("/api/products/link", json={"kind": "site", "id": s["id"], "product_id": p["id"]})
    auth_client.post(f"/api/sites/{s['id']}/publish", json={"name": "Villas", "slug": "villas-x"})
    client.post("/api/public/sites/villas-x/lead", data={"name": "A", "email": "a@b.com", "aimva_c": str(camp["id"]),
                                                         "utm_source": "facebook"})
    o = auth_client.get("/api/command/overview").json()
    assert o["products"][0]["leads"] == 1 and o["products"][0]["campaigns"][0]["leads"] == 1
    assert o["products"][0]["pages"][0]["id"] == s["id"]
    lead = auth_client.get("/api/leads").json()[0]
    assert "utm_source=facebook" in lead["message"]


def test_foreign_campaign_tag_is_ignored(auth_client, other_client, client):
    other = other_client.post("/api/campaigns", json={"platform": "meta", "name": "Theirs"}).json()
    s = auth_client.post("/api/sites", json={"business": "Mine", "use_ai": False}).json()
    auth_client.post(f"/api/sites/{s['id']}/publish", json={"name": "Mine", "slug": "mine-x"})
    client.post("/api/public/sites/mine-x/lead", data={"email": "z@z.com", "aimva_c": str(other["id"])})
    assert other_client.get("/api/command/overview").json()["unassigned"]["campaigns"][0]["leads"] == 0


def test_brief_without_ai_uses_rules(auth_client):
    r = auth_client.get("/api/command/brief").json()
    assert r["source"] == "rules" and "No campaigns" in r["text"]


def test_offline_campaigns_get_tracking_advice_not_pause(auth_client):
    c = auth_client.post("/api/campaigns", json={"platform": "other", "name": "Radio spots"}).json()
    auth_client.patch(f"/api/campaigns/{c['id']}", json={"status": "active"})
    auth_client.post(f"/api/campaigns/{c['id']}/results", json={"spend": 12000})
    keys = [r["key"] for r in auth_client.get("/api/command/overview").json()["recommendations"]]
    assert f"track:{c['id']}" in keys and f"pause:{c['id']}" not in keys
    out = auth_client.post(f"/api/command/recommendations/track:{c['id']}/decide", json={"decision": "accepted"}).json()
    assert out["result"] == "Noted."


def test_lifetime_totals_are_spread_over_the_running_period(auth_client):
    c = auth_client.post("/api/campaigns", json={"platform": "meta", "name": "Old campaign"}).json()
    # the owner's local day (IST), as the app counts days: a UTC date is a day behind after 18:30 UTC
    since = (utcnow() + timedelta(minutes=settings.tz_offset_minutes) - timedelta(days=60)).date().isoformat()
    auth_client.post(f"/api/campaigns/{c['id']}/results", json={"spend": 60000, "impressions": 600000, "clicks": 6000,
                                                                "mode": "total", "since": since})
    week = auth_client.get("/api/command/overview?days=7").json()["unassigned"]["campaigns"][0]
    assert 6500 <= week["period_spend"] <= 7500  # ~7 of 60 days, not the whole 60,000


def test_budget_moves_stay_within_a_product(auth_client):
    a = auth_client.post("/api/products", json={"name": "Plots", "target_cpl": 900}).json()
    b = auth_client.post("/api/products", json={"name": "Loans", "target_cpl": 250}).json()
    uid = _uid()
    for pid, name, spend, n in ((a["id"], "Plots ads", 20000, 10), (b["id"], "Loan ads", 2000, 10)):
        c = auth_client.post("/api/campaigns", json={"platform": "meta", "name": name, "daily_budget": 1000, "product_id": pid}).json()
        auth_client.patch(f"/api/campaigns/{c['id']}", json={"status": "active"})
        auth_client.post(f"/api/campaigns/{c['id']}/results", json={"spend": spend, "impressions": 50000, "clicks": 900})
        _leads(uid, n, c["id"], pid)
    recs = auth_client.get("/api/command/overview").json()["recommendations"]
    assert not any(r["key"].startswith("move") or (r.get("alt") or {}).get("type") == "move_budget" for r in recs)


def test_no_scaling_while_product_is_over_pace(auth_client):
    p = auth_client.post("/api/products", json={"name": "Towers", "target_cpl": 600, "monthly_budget": 1000}).json()
    c = auth_client.post("/api/campaigns", json={"platform": "meta", "name": "Cheap reels", "daily_budget": 1000, "product_id": p["id"]}).json()
    auth_client.patch(f"/api/campaigns/{c['id']}", json={"status": "active"})
    auth_client.post(f"/api/campaigns/{c['id']}/results", json={"spend": 3000, "impressions": 20000, "clicks": 400})
    _leads(_uid(), 12, c["id"], p["id"])
    keys = [r["key"] for r in auth_client.get("/api/command/overview").json()["recommendations"]]
    assert any(k.startswith("pace:") for k in keys) and f"scale:{c['id']}" not in keys


def test_accepting_the_alternative_moves_budget(auth_client):
    p, good, bad = _setup(auth_client)
    fix = next(r for r in auth_client.get("/api/command/overview").json()["recommendations"] if r["key"] == f"fix:{bad['id']}")
    out = auth_client.post(f"/api/command/recommendations/{fix['key']}/decide", json={"decision": "accepted", "alt": True}).json()
    assert out["result"].startswith("Moved")
    camps = {c["id"]: c for c in auth_client.get("/api/campaigns").json()}
    assert camps[bad["id"]]["status"] == "active" and camps[bad["id"]]["daily_budget"] == 700 and camps[good["id"]]["daily_budget"] == 1300


def test_hot_leads_card_promises_what_it_does(auth_client):
    _leads(_uid(), 9, source="website", message="What is the price?", days_ago=1, phone="+919848022010")
    r = next(r for r in auth_client.get("/api/command/overview").json()["recommendations"] if r["key"].startswith("call_hot"))
    assert r["title"] == "Call your 5 readiest leads now" and "9 ready or interested leads" in r["why"] and r["group"] == "leads"


def test_a_product_without_a_target_is_offered_its_break_even(auth_client):
    p = auth_client.post("/api/products", json={"name": "Facial", "price": 3000}).json()
    c = auth_client.post("/api/campaigns", json={"platform": "meta", "name": "Glow", "daily_budget": 500, "product_id": p["id"]}).json()
    auth_client.patch(f"/api/campaigns/{c['id']}", json={"status": "active"})
    auth_client.post(f"/api/campaigns/{c['id']}/results", json={"spend": 5000, "impressions": 9000, "clicks": 200})
    uid = _uid()
    _leads(uid, 18, c["id"], p["id"])
    _leads(uid, 2, c["id"], p["id"], stage="won", value=3000)
    r = next(r for r in auth_client.get("/api/command/overview").json()["recommendations"] if r["key"] == f"target:{p['id']}")
    assert r["action"]["target_cpl"] == 300 and "2 of your last 20" in r["why"]  # 3,000 × 2/20
    out = auth_client.post(f"/api/command/recommendations/{r['key']}/decide", json={"decision": "accepted"}).json()
    assert "₹300" in out["result"] and auth_client.get("/api/products").json()[0]["target_cpl"] == 300


def test_judge_waits_for_enough_data():
    from app.judge import judge
    assert judge(500, 0, 20, 500)["verdict"] is None  # 1 lead expected at target: zero is bad luck, not proof
    assert judge(5000, 0, 200, 500)["verdict"] == "pause"
    assert judge(1500, 1, 40, 500)["verdict"] is None  # ₹1,500 a lead after one lead: too early
    assert judge(20000, 8, 600, 500)["verdict"] == "fix"


def test_results_funnel_counts_one_period_in_order(auth_client, db):
    """Results' journey: leads made in the period, then how many got a reply, a call, a booking or a sale."""
    from datetime import timedelta
    from app.models import Lead, WaMessage, utcnow
    a = auth_client.post("/api/leads", json={"phone": "+919812345701", "name": "A"}).json()
    b = auth_client.post("/api/leads", json={"phone": "+919812345702", "name": "B"}).json()
    auth_client.post("/api/leads", json={"phone": "+919812345703", "name": "C"})
    old = auth_client.post("/api/leads", json={"phone": "+919812345704", "name": "Old"}).json()
    row = db.get(Lead, old["id"])
    row.created_at = utcnow() - timedelta(days=10)  # outside a 7-day window, inside the 7 days before it
    lead_a = db.get(Lead, a["id"])
    db.add(WaMessage(user_id=lead_a.user_id, contact="919812345701", direction="out", body="Hi"))
    db.commit()
    auth_client.patch(f"/api/leads/{b['id']}", json={"stage": "won", "value": 500})
    f = auth_client.get("/api/command/overview?days=7").json()["funnel"]
    assert (f["leads"], f["replied"], f["booked"], f["won"]) == (3, 2, 1, 1)
    assert f["prev"]["leads"] == 1 and f["days"] == 7 and f["any_leads"]
    assert f["seen"] is None and f["clicked"] is None  # no ads: not tracked, never a fake 0
    assert f["per_booking"] is None and f["spend"] == 0
    assert any("1 of 3 leads never got a reply" in t for t in f["reading"])
    assert f["next"] == {"text": f["reading"][0], "label": "Reply now", "to": "/app/leads"}  # the one thing to do next, with its button


def test_results_leave_fakes_out_and_show_the_rest_by_colour(auth_client, db):
    from app.models import Campaign, Lead
    camp = auth_client.post("/api/campaigns", json={"name": "Ad", "platform": "linkedin", "goal": "leads", "audience": "x", "daily_budget": 100}).json()
    auth_client.post(f"/api/campaigns/{camp['id']}/results", json={"spend": 900, "impressions": 5000, "clicks": 100})
    uid = db.get(Campaign, camp["id"]).user_id
    db.add_all([Lead(user_id=uid, name="Fake", phone="9999999999", campaign_id=camp["id"]),
                Lead(user_id=uid, name="Won", phone="+919812345601", stage="won", value=700),  # came on their own, not from the ad
                Lead(user_id=uid, name="New", phone="+919812345602"),
                Lead(user_id=uid, name="Lost", phone="+919812345603", stage="lost")])
    db.add(Lead(user_id=uid, name="Other ad", phone="+919812345604", source="meta"))  # an ad made outside AIMVA
    db.commit()
    f = auth_client.get("/api/command/overview?days=7").json()["funnel"]
    assert (f["leads"], f["junk"], f["ad_leads"], f["won"], f["ad_won"]) == (4, 1, 0, 1, 0)
    assert f["other_ads"] == 1
    assert f["colours"] == {"green": 1, "yellow": 0, "orange": 2}
    assert f["reading"][0].startswith("3 of 4 leads never got a reply")  # never "reply to the fake one"
    assert any("100 people clicked your ads but nobody left their details" in t for t in f["reading"])
    chart = auth_client.get("/api/analytics/overview?days=7").json()
    assert chart["kpis"]["leads"] == 4 == sum(d["leads"] for d in chart["series"])  # the chart agrees with the count


def test_results_say_so_when_every_lead_is_fake(auth_client):
    auth_client.post("/api/leads", json={"phone": "9999999999", "name": "X"})
    f = auth_client.get("/api/command/overview?days=7").json()["funnel"]
    assert f["leads"] == 0 and f["junk"] == 1 and f["next"]["to"] == "/app/leads?colour=red"


def test_results_funnel_empty_is_honest(auth_client):
    f = auth_client.get("/api/command/overview?days=30").json()["funnel"]
    assert f["leads"] == 0 and not f["any_leads"] and not f["has_ads"]
    assert f["reading"] == ["No leads in these 30 days. Launch an ad or share your page to start getting enquiries."]
    assert f["next"]["to"] == "/app/campaigns?view=prompt"


def _fix(c, name):
    o = c.get("/api/command/overview?days=30").json()
    return next(x for x in o["products"][0]["campaigns"] + o["unassigned"]["campaigns"] if x["name"] == name)["fix"]


def test_fix_it_names_the_step_that_loses_people(auth_client):
    p, good, bad = _setup(auth_client)
    # Bad: 150 of 30,000 clicked (0.5%): the ad itself is the weak step. Good is cheap, so there is nothing to fix.
    f = _fix(auth_client, "Bad")
    assert f["cause"] == "Few people click the ad" and "150 clicked" in f["why"]
    assert f["to"].startswith("/app/campaigns/google?view=prompt&prompt=")
    assert _fix(auth_client, "Good") is None
    auth_client.patch(f"/api/campaigns/{bad['id']}", json={"status": "paused"})
    assert _fix(auth_client, "Bad") is None  # already stopped


def test_fix_it_opens_the_page_only_when_the_ad_sends_people_there(auth_client):
    p, good, bad = _setup(auth_client)
    site = _site()
    link = f"https://aimva.example/s/{site[1]}?aimva_c={bad['id']}"
    auth_client.patch(f"/api/campaigns/{bad['id']}", json={"creative": {"headline": "Flats", "link": link}})
    auth_client.post(f"/api/campaigns/{bad['id']}/results", json={"spend": 8000, "impressions": 30000, "clicks": 900, "mode": "total"})
    f = _fix(auth_client, "Bad")
    assert f["cause"] == "People click, then leave the page" and f["to"].startswith(f"/app/pages?site={site[0]}&ask=")
    # A Meta lead ad opens Meta's own form: the page never sees those people, so changing it would fix nothing.
    from app.routers.command import fix_for
    x = {"platform": "meta", "objective": "leads", "name": "M", "period_impressions": 30000, "period_clicks": 900, "period_spend": 8000,
         "leads": 2, "ctr": 3.0, "conv": 0.2, "creative": {"link": link}}
    db = SessionLocal()
    sites = list(db.query(Site).all())
    assert fix_for(x, sites)["to"].startswith("/app/campaigns/meta?")
    assert fix_for({**x, "objective": "traffic"}, sites)["to"].startswith("/app/pages?")
    # Good click rate, good form rate, still too dear: the clicks themselves cost too much. No clicks at all is said plainly.
    assert fix_for({**x, "leads": 40, "conv": 4.4}, sites)["cause"] == "Each click costs too much"
    assert fix_for({**x, "period_clicks": 0, "period_impressions": 500, "ctr": 0, "leads": 0, "conv": None}, sites)["cause"] == "Nobody clicks the ad"
    db.close()


def _site():
    db = SessionLocal()
    s = Site(user_id=_uid(), name="Skyline page", slug="skyline-fix", html="<p>x</p>", published=True)
    db.add(s)
    db.commit()
    out = (s.id, s.slug)
    db.close()
    return out
