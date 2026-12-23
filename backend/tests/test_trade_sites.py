"""Sign-up websites pick their design, finish, motion and colours from the kind of business (owner, 2026-12-23:
"the websites you built look the same")."""
import pytest

from app import plain_words as P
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
    assert ST.PRESETS[trade]["display"].strip("'") in s["html"]
    assert s["brief"]["studio_shape"].split("/")[0] != "sheet"  # the plain form-first page every one of these used to get
    assert s["brief"]["motion"] in ST.MOTION.get(trade, ("calm",))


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
