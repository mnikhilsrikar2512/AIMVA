"""Sign-up with the messages owners really type: rough, misspelt, half a sentence (owner, 2026-12-23)."""
import json

import pytest

from app import plain_words as P


def answer(**kw):
    return json.dumps({"clear": True, "trade": "education", "offer": "maths and science coaching for 10th class", "label": "Coaching Classes",
                       "names": ["Bright Path"], "said": ["maths"], "services": ["Maths", "Science"], "handle": "Bright Path!",
                       "hooks": ["Coaching for 10th class", "Learn maths and science"], **kw})


def test_rough_words_come_back_clean():
    got = P.understand(lambda *a, **k: answer(), "coching for 10th class maths scince")
    assert got["offer"] == "Maths and science coaching for 10th class" and got["trade"] == "education" and got["handle"] == "brightpath"


def test_a_number_the_owner_never_typed_is_refused():
    got = P.understand(lambda *a, **k: answer(offer="Maths coaching with 50% off"), "coching for 10th class maths scince")
    assert "50" not in json.dumps(got) and got["offer"] == "Coaching and tuition for students"


@pytest.mark.parametrize("idea,trade,offer", [
    ("i do parlour work at home ladies only kphb", "beauty", "Beauty and hair care services"),
    ("tiffin center near bus stand idli dosa good taste", "food", "Fresh idli, dosa and South Indian tiffins"),
    ("mera gym hai dilsukhnagar me new year offer chahiye", "fitness", "Gym and fitness training"),
    ("coching for 10th class maths scince", "education", "Coaching and tuition for students"),
    ("cake ordrs home made bday", "bakery", "Cakes made to order for birthdays and celebrations"),
    ("ac repair service all hyderabad call me 9848022338", "repairs", "AC and appliance repair at your home"),
    ("flats for sale", "realestate", "Homes and property for sale"),
    ("pipe leakge bathroom fiting work im doing 15 yrs", "repairs", "Plumbing, leak repair and bathroom fitting"),
    ("mehandi design for marrage functions", "beauty", "Mehndi designs for weddings and functions"),
    ("dant ka clinic hai ameerpet mein", "clinic", "Dental care for the whole family"),
    ("kirana shop home delivry free", "shop", "Groceries and daily needs"),
    ("घर का बना अचार बेचती हूँ", "food", "घर का बना अचार बेचती हूँ"),
    ("మా షాప్ లో చీరలు అమ్ముతాం", "fashion", "మా షాప్ లో చీరలు అమ్ముతాం"),
    ("Hair salon in Madhapur", "beauty", "Hair salon in Madhapur"),
])
def test_without_the_ai_the_rough_message_still_never_shows(idea, trade, offer):
    got = P.understand(None, idea)
    assert (got["trade"], got["offer"]) == (trade, offer)
    assert got["label"] and got["hooks"]


def test_a_vague_message_asks_the_trade_then_builds(auth_client):
    first = auth_client.post("/api/start", json={"idea": "need more customers", "hold": True}).json()
    assert first["gaps"] == ["trade"] and P.TRADES["other"] in first["trades"]
    for tapped in P.TRADES.values():  # "Something else" must never end up as a business name or an offer
        got = P.understand(None, f"{tapped}. need more customers")
        assert got["clear"] and "omething else" not in json.dumps(got) and "customers" not in got["offer"]
    second = auth_client.post("/api/start", json={"idea": "need more customers", "hold": True, "trade": P.TRADES["food"]}).json()
    assert second["profile"]["trade"] == "food" and "services" in second["gaps"] and len(second["services"]) > 2


def test_a_seller_with_no_name_gets_a_page_with_a_plain_name(auth_client):
    auth_client.post("/api/start", json={"idea": "cake ordrs home made bday", "hold": True})
    done = auth_client.post("/api/start/name", json={"name": ""}).json()
    assert done["job_id"] and done["profile"]["name"] == "Homemade Cakes"


def test_ticked_services_and_new_pictures(auth_client):
    auth_client.post("/api/start", json={"idea": "ac repair service call me 9848022338", "hold": True})
    r = auth_client.post("/api/start/name", json={"name": "ravi cooling"}).json()
    assert r["profile"]["name"] == "Ravi Cooling" and r["profile"]["phone"].endswith("9848022338")
    again = auth_client.post("/api/start/preview")
    assert again.status_code == 200 and len(again.json()["posts"]) == 3
    assert "ordrs" not in again.text and "our business" not in again.text


def test_sample_photos_fit_the_trade():
    from app.site_stock import sample_names
    from app.site_studio import preset_for
    assert preset_for("i do parlour work at home ladies only") == "beauty"
    plumber = sample_names("repairs", "services", "plumber")
    assert plumber and not any("hero" in n for n in plumber)  # the big repairs photo shows an air conditioner
    assert any("fashion" in n for n in sample_names("fashion", "retail", "sarees"))
    # none beats a wrong one: a washing machine for a sofa shop, dosa for biryani, a dentist's chair for a physio
    assert sample_names("repairs", "", "Sofa repair, new covers and cushions") == [] == sample_names("food", "", "Biryani, made fresh")
    assert sample_names("clinic", "", "Physio at home") == ["clinic-g2"]


@pytest.mark.parametrize("idea,trade,said", [
    ("sofa repair and new covers also cushion hyd kukatpally side 15 yrs exprnce call 9848012345", "repairs", ["Sofa repair", "New sofa covers", "Cushions"]),
    ("ac fridge washing machin repair madhapur", "repairs", ["AC repair", "Fridge repair", "Washing machine repair"]),
    ("silk sarees gadwal", "fashion", ["Silk sarees"]),
    ("flower decoration for weddings", "other", ["Flower decoration"]),
    ("plumber", "repairs", []),
])
def test_services_they_named_are_ticked_without_the_ai(idea, trade, said):
    from app.plain_words import by_rules
    got = by_rules(idea)
    assert got["trade"] == trade and [s for s in got["said"] if s in said] == said and (said or not got["said"])


@pytest.mark.parametrize("idea,name,banned", [
    ("pipe leakge bathroom fiting work", "", ["at Plumbing Services", "leakge"]),
    ("घर का बना अचार बेचती हूँ", "अम्मा अचार", [" at ", "Tap below"]),
])
def test_the_first_ad_reads_naturally_without_the_ai(auth_client, idea, name, banned):
    auth_client.post("/api/start", json={"idea": idea, "hold": True})
    auth_client.post("/api/start/name", json={"name": name})
    got = auth_client.get("/api/start/preview").json()
    copy = got["ad"]["creative"]
    assert not [b for b in banned if b in copy["headline"] + copy["text"]]
    assert got["handle"]


def test_the_guide_names_a_category_to_choose():
    assert P.category("clinic", "Dental care for the whole family") == "Dentist" and P.category("clinic", "Physio at home") == "Medical"
    assert P.category("other", "Groceries and daily needs") == "Grocery store" and P.category("", "") == "Local business"


def test_chatter_is_never_printed_as_the_offer():
    got = P.understand(lambda *a, **k: None, "I am bored. also my brother runs a gym in Pune")
    assert "bored" not in json.dumps(got) and got["trade"] == "fitness"
