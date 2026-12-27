"""Sign-up websites pick their design, finish, motion and colours from the kind of business (owner, 2026-12-23:
"the websites you built look the same")."""
import re

import pytest

from app import plain_words as P
from app import site_craft as C
from app import site_studio as ST
from app.routers import sites as S
from app.site_looks import FIT, _CARDS


@pytest.mark.parametrize("trade", [t for t in P.TRADES if t != "other"])
def test_every_trade_has_its_own_design(trade):
    assert trade in ST.PRESETS and trade in ST.STRUCTURE and trade in ST.TRADE_PATTERNS
    assert ST.PRESETS[trade]["fonts"] != ST.PRESETS["general"]["fonts"]
    assert ST.LOOK_KIND.get(trade, trade) in FIT
    for shape in ST.ALSO.get(trade, []):  # a mistyped shape would silently fall back to the trade's first one
        hero, feats, move = shape.split("/")
        assert hero in ST.HEROES and feats in ST.FEATURE_KINDS and int(move) < ST.ORDER_MOVES


def sign_up(client, idea, name):
    client.post("/api/start", json={"idea": idea, "hold": True})
    client.post("/api/start/name", json={"name": name})
    return client.get(f"/api/sites/{client.get('/api/start/preview').json()['site_id']}").json()


@pytest.mark.parametrize("idea,trade", [
    ("sarees shop wholesale and retail", "fashion"), ("ac repair service all hyderabad", "repairs"),
    ("cake ordrs home made bday", "bakery"), ("kirana shop home delivry free", "shop")])
def test_sign_up_uses_the_trades_design(auth_client, idea, trade):
    s = sign_up(auth_client, idea, "Lakshmi And Sons")
    assert s["brief"]["trade"] == trade and s["brief"]["layout"] == "studio"
    assert C._TYPE[trade][int(s["brief"]["drawn"].split("/")[1])][1].strip("'") in s["html"]  # one of this trade's own letterings
    assert s["brief"]["studio_shape"].split("/")[0] != "sheet"  # the plain form-first page every one of these used to get
    assert s["brief"]["motion"] == ("calm" if trade in C.TRADES else s["brief"]["motion"]) and s["brief"]["motion"] in (*ST.MOTION.get(trade, ()), "calm")


def test_the_headline_is_the_whole_clean_line(auth_client):
    s = sign_up(auth_client, "tiffin center near bus stand idli dosa good taste", "Sri Balaji Tiffins")
    assert s["brief"]["headline"] == "Fresh idli, dosa and South Indian tiffins"  # it was cut to "Fresh idli"


def test_short_names_keep_their_capitals():
    c = ST.default_copy(S.Brief(business="Ravi Cooling", features=["AC service", "AC repair", "Gas filling"]))
    assert c["subheadline"] == "AC service, AC repair and gas filling."


def test_two_businesses_of_one_kind_differ_and_one_stays_the_same():
    shapes = {ST.pick_shape("beauty", [], seed=i) for i in range(3)}
    assert len(shapes) == 3 and ST.pick_shape("beauty", [], seed=1) == ST.pick_shape("beauty", [], seed=1)
    assert len({tuple(P.colours("beauty", i)) for i in range(3)}) == 3 and P.colours("nothing", 1) == []


def test_the_turning_gallery_waits_for_enough_photos():
    assert ST.motion_for("food", 0, 2) == "smooth" and ST.motion_for("food", 0, 4) == "carousel" and ST.motion_for("clinic", 5, 9) == "calm"
    b = S.Brief(business="Skyline", motion="carousel", trade="realestate")
    html = ST.render(b, "v", {}, {"hero": "H.webp", "gallery": ["1.webp", "2.webp", "3.webp"]}, "realestate", "", "", S.FIELD_LABELS)
    assert html.split('class="pics"')[1].split("</div>")[0].count("<img") == 4


def test_a_finish_never_styles_the_row_around_the_cards():
    assert ":not([class*=tiles])" in _CARDS and ":not([class*=cards])" in _CARDS  # it hid the section's heading


def crafted(trade, **kw):
    b = S.Brief(**{"business": "Test shop", "trade": trade, "drawn": C.schemes(trade, True)[0], "features": ["Rice and dal", "Oils"], **kw})
    return ST.render(b, "v", {}, {"hero": "", "gallery": []}, trade, "", "", S.FIELD_LABELS)


@pytest.mark.parametrize("trade", list(C.TRADES))
def test_a_drawn_page_asks_the_shops_own_question_once(trade):
    html = crafted(trade)
    assert html.count("<form") == 1 and html.count('id="contact"') == 1 and html.count('k-tick"') + html.count('class="k-qty"') >= 2
    assert "How it works" not in html and 'class="ic"' not in html  # no filler steps, no stand-in icons


def test_a_drawn_page_escapes_what_the_owner_typed():
    html = crafted("shop", features=['"><script>x</script>'], headline="<b>Hi</b>")
    assert "<script>x" not in html and "<b>Hi" not in html


def test_ticks_reach_the_owner_even_without_a_message_box():
    assert '<input type="hidden" name="message">' in crafted("repairs", form_fields=["name", "phone"])


def test_the_problems_offered_match_what_is_repaired():
    assert "Not cooling" in crafted("repairs", features=["AC service"]) and "Blocked drain" in crafted("repairs", features=["Pipe fitting"])
    html = crafted("repairs", features=["Sofa repair", "Chair repair"])
    assert 'value="Sofa repair"' in html and "Not cooling" not in html


def test_other_languages_keep_the_usual_page():
    b = S.Brief(business="Test", trade="shop", features=["A"], drawn="shop:poster/0/0")
    assert "k-hero" not in ST.render(b, "v", {}, {}, "shop", "", "", S.FIELD_LABELS, "te").split("<body")[1]


def test_logo_colours_stay_usable():
    assert ST._accent("#0b4d78", "#f7a823", "#FFC83D", "#111111") == "#f7a823"
    r, g, b = (int(ST._readable_ink("#f6d8e0")[i:i + 2], 16) for i in (1, 3, 5))
    assert r - g > 80  # a pale pink goes to a real pink, not grey-brown


def test_only_new_sites_get_a_drawn_page_and_edits_keep_it(auth_client):
    s = sign_up(auth_client, "sarees shop wholesale and retail", "Lakshmi And Sons")
    assert s["brief"]["drawn"].startswith("fashion:") and "k-hero" in s["html"] and s["brief"]["finish"] == "clean"
    old = S.Brief(business="Lakshmi", trade="fashion", features=["Silk sarees"], studio_shape="portrait/cards/0")
    assert "k-hero" not in ST.render(old, "v", {}, {}, "fashion", "", "", S.FIELD_LABELS).split("<body")[1]
    from app.design_intel import contrast
    for ink, mark in (("#d91e18", "#d91e18"), ("#1565c0", "#f16d00"), ("#2e7d32", "#da1961"), ("#111827", "#1f2937")):
        a = ST._accent(ink, mark, "#FFC83D", "#111111")
        assert contrast(ink, a) >= 3 and max(contrast(a, "#111111"), contrast(a, "#ffffff")) >= 4.5
    b = S.Brief(business="Test", palette="brand", primary="#f6c51b", accent="#7b1e1e", drawn="shop:poster/0/0", trade="shop", features=["A"])
    assert "--ink:#7b1e1e" in ST.render(b, "v", {}, {}, "shop", "", "", S.FIELD_LABELS)  # yellow stays yellow, maroon carries the text


@pytest.mark.parametrize("trade", list(C.TRADES))
@pytest.mark.parametrize("photo", [True, False])
def test_shops_of_one_trade_do_not_look_alike(trade, photo):
    """Owner, 2026-12-24: "every 5 websites in 10 will look alike"."""
    recent = []
    for _ in range(40):
        recent.insert(0, C.pick(trade, recent[:60], photo))
    assert len(set(recent[-10:])) == 10
    layouts = [r.split("/")[0] for r in recent]
    n = len({x for x in layouts})
    assert n == (12 if photo else 9) and all(len(set(layouts[i:i + n])) == n for i in range(len(layouts) - n))  # every layout before one repeats
    for a, b in zip(recent, recent[1:]):
        assert a.split("/")[1] != b.split("/")[1]  # neighbours never share the lettering


@pytest.mark.parametrize("scheme", [s for t in C.TRADES for s in C.schemes(t, True)])
def test_every_scheme_makes_a_whole_page(scheme):
    trade = scheme.split(":")[0]
    for hero, gallery in (("H.webp", ["1.webp"]), ("", [])):
        b = S.Brief(business="Test", trade=trade, features=["Rice and dal", "Oils"], drawn=scheme)
        html = ST.render(b, "v", {}, {"hero": hero, "gallery": gallery}, trade, "", "", S.FIELD_LABELS)
        assert html.count("<h1") == 1 and html.count("<form") == 1 and html.count('id="contact"') == 1 and 'src=""' not in html


def test_the_next_shop_and_the_owners_own_choice(auth_client):
    a = sign_up(auth_client, "kirana shop home delivry free", "Sri Rama Stores")["brief"]["drawn"]
    second = auth_client.post("/api/sites", json={"business": "Amma Kirana", "industry": "grocery", "offer": "Groceries", "features": ["Rice"]}).json()
    assert a.startswith("shop:") and second["brief"]["drawn"].split("/")[0] != a.split("/")[0]


def test_a_page_has_its_own_movement_unless_the_owner_asked_for_a_style():
    page = lambda motion: ST.render(S.Brief(business="Test", trade="shop", features=["Rice"], drawn="shop:poster/0/0", motion=motion),  # noqa: E731
                                    "v", {}, {}, "shop", "", "", S.FIELD_LABELS)
    assert 's-poster own"' in page("calm") and 's-poster"' in page("flip")


@pytest.mark.parametrize("kw,number", [({"phone": "98480 22338"}, "919848022338"), ({"phone": "+91 98480 22338"}, "919848022338"),
                                       ({"phone": "040 2331 1234"}, ""), ({"phone": "9848022338", "whatsapp": "+1 415 555 0100"}, "14155550100"), ({}, "")])
def test_whatsapp_uses_the_number_from_sign_up(kw, number):
    html = crafted("shop", contact_mode="own_phone" if kw else "voice_agent", **kw)
    assert (f"https://wa.me/{number}?text=" in html) if number else "Send on WhatsApp" not in html


def test_an_owners_own_photos_get_the_photo_wall():
    def page(**kw):
        b = S.Brief(business="Test", trade="fashion", features=["Silk"], drawn="fashion:split/0/0", **kw)
        return ST.render(b, "v", {}, {"hero": "h.webp", "gallery": [f"{i}.webp" for i in range(6)]}, "fashion", "", "", S.FIELD_LABELS)
    own = page(hero_image="https://x.test/h.webp")
    assert own.count("Open photo") == 5 and 'class="k-wall"' not in page()  # the first two are already on the page


def test_every_photo_added_at_sign_up_goes_on_the_page(client):
    from sqlalchemy import select

    from app.db import SessionLocal
    from app.models import AgentJob, BrandAsset, User
    from app.projects import _queue_launch
    from .conftest import signup_and_verify
    signup_and_verify(client, email="photos@example.com")
    with SessionLocal() as db:
        u = db.scalar(select(User).where(User.email == "photos@example.com"))
        rows = [BrandAsset(user_id=u.id, kind="image", filename=f"{i}.jpg", path=f"{i}.jpg", content_type="image/jpeg") for i in range(4)]
        db.add_all(rows); db.commit()
        job = db.get(AgentJob, _queue_launch(db, u, "Padma Silks", {}))
        assert [job.input["image"], *job.input["gallery"]] == [f"brand:{r.id}" for r in rows]


def test_a_property_owner_with_photos_but_no_brochure_gets_a_drawn_page(client):
    from types import SimpleNamespace

    from app.db import SessionLocal
    b = dict(business="Sri Homes", hero_image="https://x.test/a.jpg", trade="realestate")
    with SessionLocal() as db:
        first = lambda **kw: S.ranked_layouts(db, SimpleNamespace(id=1), S.Brief(**{**b, **kw}), "real_estate")[0]  # noqa: E731
        assert (first(), first(references=[1]), first(trade="")) == ("studio", "showcase", "showcase")


def test_questions_and_photos_follow_what_the_business_does():
    assert "Feel calmer" in crafted("fitness", business="Shanti Yoga", features=["Beginner yoga"]) and "Lose weight" in crafted("fitness", features=["Cardio"])
    assert "Not sure yet" in crafted("clinic", features=["Fever"])
    def lead(trade, business, features):
        b = S.Brief(business=business, trade=trade, features=features, drawn=f"{trade}:split/0/0")
        html = ST.render(b, "v", {}, {"hero": "0.webp", "gallery": ["1.webp", "2.webp", "3.webp"]}, trade, "", "", S.FIELD_LABELS)
        return re.findall(r'src="(\d)\.webp"', html)
    assert lead("fitness", "Shanti Yoga", ["Beginner yoga"]) == ["2"]
    assert lead("clinic", "Asha Clinic", ["Fever"]) == ["2"]  # no dentist's chair for a general doctor
    assert lead("clinic", "Asha Dental", ["Braces"])[0] == "0"


def test_property_pages_never_show_a_sample_building(auth_client):
    from app.site_stock import default_media, sample_names
    from app.site_stock import name_of
    media = default_media("real estate", "Sri Homes", about="plots", trade="realestate")
    assert name_of(media["hero"]) == "realestate-m3" and media["gallery"] == [] and sample_names("realestate", "real estate", "flats") == []
    s = sign_up(auth_client, "flats and plots selling shamshabad", "Sri Homes")
    main = s["html"].split("<body")[1]
    assert s["brief"]["drawn"].startswith("realestate:") and "not a property on sale" in main and "An architect&#x27;s model" in main
    used = {name_of(x) for x in re.findall(r'src="(data:image/webp[^"]+)"', main)}
    assert used and all(x.startswith("realestate-m") for x in used)


def test_a_grocery_gets_groceries_and_a_phone_shop_does_not():
    from app.site_stock import default_media, name_of
    assert name_of(default_media("", "Sri Rama", about="kirana", trade="shop")["hero"]) == "shop-hero"
    assert default_media("", "Raj Mobiles", about="mobile phones and covers", trade="shop")["hero"] == ""


def test_ask_us_steps_aside_and_stays_in_the_footer():
    from types import SimpleNamespace

    from app.site_talk import button_html
    html = button_html(SimpleNamespace(slug="a-shop"))
    assert 'id="am-ask"' in html and "am-ask-foot" in html and "visibility" in html


@pytest.mark.parametrize("structure", ["cover", "fan", "doors", "counter"])
def test_layouts_learnt_from_real_sites(structure):
    def page(**kw):
        b = S.Brief(**{"business": "Test", "trade": "food", "features": ["Idli", "Dosa"], "drawn": f"food:{structure}/0/0", **kw})
        return ST.render(b, "v", {}, {"hero": "h.webp", "gallery": ["1.webp", "2.webp", "3.webp"]}, "food", "", "", S.FIELD_LABELS).split("<body")[1]
    html = page()
    assert f"s-{structure}" in html and html.count('id="contact"') == 1 and html.count("<h1") == 1 and "Idli" in html
    assert (html.count('data-pick="') == 2) == (structure in ("doors", "counter"))  # a service there goes straight into the message
    assert "s-split" in page(features=[]) if structure in ("doors", "counter") else f"s-{structure}" in page(features=[])


def test_photos_added_at_the_end_of_sign_up_reach_the_website(auth_client):
    """2026-12-24: they reached the posts and the ad only."""
    from .test_providers import png_bytes
    s = sign_up(auth_client, "sofa repair and new covers", "Ravi Sofa Works")
    page = lambda: auth_client.get(f"/api/sites/{s['id']}").json()  # noqa: E731
    add = lambda c: auth_client.post("/api/brand/assets", files={"file": ("p.png", png_bytes(c, (900, 700)), "image/png")}, data={"kind": "image"})  # noqa: E731
    assert not s["brief"]["hero_image"]
    for c in ((200, 50, 50), (50, 90, 200)):
        assert add(c).status_code == 200
    auth_client.post("/api/start/preview")
    now = page()
    assert now["brief"]["hero_image"].startswith("brand:") and len(now["brief"]["gallery"]) == 1
    assert now["html"].count("data:image") > s["html"].count("data:image")
    auth_client.post("/api/start/preview")
    assert page()["html"] == now["html"]  # once is enough


def test_photos_never_replace_a_page_the_owner_changed(auth_client):
    from .test_providers import png_bytes
    s = sign_up(auth_client, "sofa repair and new covers", "Ravi Sofa Works")
    mine = s["html"].replace("</body>", "<p>My own words</p></body>")
    assert auth_client.patch(f"/api/sites/{s['id']}", json={"html": mine}).status_code == 200
    auth_client.post("/api/brand/assets", files={"file": ("p.png", png_bytes(), "image/png")}, data={"kind": "image"})
    auth_client.post("/api/start/preview")
    now = auth_client.get(f"/api/sites/{s['id']}").json()
    assert "My own words" in now["html"] and not now["brief"]["hero_image"]


def test_what_the_owner_told_us_is_on_the_page_and_nothing_else_is():
    kw = {"sections": ["features", "about"], "about": "We cook at home. Open 7 am to 9 pm. We pack for offices.", "price_from": "₹62 lakh", "approvals": "RERA P024", "address": "Main Road, Kompally"}
    html = crafted("food", **kw).split("<body")[1]
    assert "<h2>We cook at home</h2><p>We pack for offices.</p>" in html and "<dt>Timings</dt><dd>Open 7 am to 9 pm.</dd>" in html
    assert "From ₹62 lakh" in html and "RERA P024" in html and "query=Test%20shop%2C%20Main%20Road" in html
    assert "k-facts" not in crafted("food", address="Main Road").split("<body")[1] and "k-facts" not in crafted("food", **{**kw, "sections": ["features"], "price_from": "", "approvals": ""}).split("<body")[1]
    assert "<script>x" not in crafted("food", **{**kw, "about": "<script>x</script>", "approvals": "<script>x"})


def test_a_button_nobody_chose_becomes_the_trades_own():
    assert "Get a free quote" not in crafted("fashion").split("<body")[1] and "Book a fitting" in crafted("fashion", cta="Book a fitting")


@pytest.mark.parametrize("trade", list(C.TRADES))
def test_each_trade_asks_one_more_thing_that_is_not_a_form_field(trade):
    html = crafted(trade)
    assert html.count("<fieldset class=\"k-when\"") == 1 and 'name="k-when" form="k-none"' in html
    assert ('class="k-qty"' in html) == (trade == "food") and ('class="k-much"' in html) == (trade == "shop")


def test_photos_stand_with_every_service_or_with_none():
    from app.site_stock import default_media
    for feats, n in ((["Filter coffee"], 1), (["Lemon rice", "Filter coffee"], 0)):
        b = S.Brief(business="Annapurna Tiffins", trade="food", features=feats, drawn="food:cover/0/0", offer="idli dosa")
        m = default_media("food", b.business, "", b.offer, "food")
        rows = ST.render(b, "v", {}, m, "food", "", "", S.FIELD_LABELS).split('id="offer"')[1].split("</ul>")[0]
        assert rows.count("<img") == n
    assert "<img" not in ST.render(b, "v", {}, {"hero": "own1.webp", "gallery": ["own2.webp", "own3.webp"]}, "food", "", "", S.FIELD_LABELS).split('id="offer"')[1].split("</ul>")[0]


@pytest.mark.parametrize("structure", C.STRUCTURES)
@pytest.mark.parametrize("n", [1, 2, 3, 4])
def test_two_photos_never_touch(structure, n):
    """Owner, 2026-12-25: "the side by side images are not good"."""
    for about in ("", "We cook at home. Open 7 am to 9 pm."):
        b = S.Brief(business="Test", trade="food", features=["Meals", "Rice"], drawn=f"food:{structure}/0/0", about=about, sections=["features", "about"])
        main = ST.render(b, "v", {}, {"hero": "0.webp", "gallery": [f"{i}.webp" for i in range(1, n)]}, "food", "", "", S.FIELD_LABELS).split("<main>")[1].split("</main>")[0]
        assert not re.search(r"<img[^>]*k-img[^>]*><img", main) and "k-band" not in main
        assert not re.search(r'k-wide[^>]*><img[^>]*></div>(?:<div class="k-orn[^>]*></div>)?<div class="k-wide', main)
        assert structure != "doors" or not main.split('class="k-doors"')[1].split("</section>", 1)[1].startswith('<div class="k-wide')
        if structure == "fan":
            assert len(re.findall("<img", main.split('class="k-fan"')[1].split("</section>")[0])) == 1
        shown = re.findall(r'src="(\d)\.webp"', main)
        assert len(shown) == len(set(shown))
