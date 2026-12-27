"""Online presence: read an existing business's own website once, keep it per project, feed the brand book."""
from app import presence

SITE = """<html><head><title>Sri Sai Dental | Kukatpally</title><meta property="og:site_name" content="Sri Sai Dental – Best Dentist Near Me"><meta name="theme-color" content="#0F766E">
<meta name="description" content="Gentle family dentistry in Kukatpally since 2009."></head>
<body><h1>Smiles for the whole family</h1><p>Call 98765 43210 for an appointment.</p><p>Our dentists treat children and parents with care and patience. Our dentists treat children and parents with care and patience. Our dentists treat children and parents with care and patience. Our dentists treat children and parents with care and patience. Our dentists treat children and parents with care and patience. Our dentists treat children and parents with care and patience. Our dentists treat children and parents with care and patience. Our dentists treat children and parents with care and patience. </p>
<a href="https://www.instagram.com/srisaidental/">Insta</a>
<a href="https://www.facebook.com/sharer/sharer.php?u=x">Share</a>
<a href="https://maps.app.goo.gl/AbC123">Find us</a></body></html>"""


def test_learn_reads_facts_links_and_gaps(auth_client, mock_http):
    mock_http.get("https://srisai.example/").respond(200, text=SITE)
    r = auth_client.post("/api/presence", json={"url": "srisai.example/"})
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["known"] and p["facts"]["business"] == "Sri Sai Dental" and p["facts"]["primary"] == "#0f766e"
    assert {l["key"] for l in p["links"]} == {"instagram", "google"}  # the share button is not their page
    keys = [g["key"] for g in p["gaps"]]
    assert "whatsapp" in keys and "call" in keys and "prices" in keys and "reviews" not in keys
    assert len(keys) <= 5
    assert auth_client.get("/api/presence").json()["url"] == "https://srisai.example/"


def test_presence_feeds_brand_book_but_owner_wins(auth_client, mock_http):
    mock_http.get("https://srisai.example/").respond(200, text=SITE)
    auth_client.post("/api/presence", json={"url": "https://srisai.example/"})
    book = auth_client.get("/api/brand/book").json()
    assert book["colors"] == ["#0f766e"] and "Gentle family dentistry" in book["tagline"]
    auth_client.put("/api/brand/book", json={"tagline": "Painless dentistry"})
    assert auth_client.get("/api/brand/book").json()["tagline"] == "Painless dentistry"


def test_presence_is_private_and_forgettable(auth_client, other_client, mock_http):
    mock_http.get("https://srisai.example/").respond(200, text=SITE)
    auth_client.post("/api/presence", json={"url": "https://srisai.example/"})
    assert other_client.get("/api/presence").json() == {"known": False}
    assert auth_client.delete("/api/presence").json() == {"known": False}
    assert auth_client.get("/api/presence").json() == {"known": False}


def test_bad_link_is_plain_400(auth_client, mock_http):
    mock_http.get("https://files.example/x").respond(200, text="just text")
    r = auth_client.post("/api/presence", json={"url": "https://files.example/x"})
    assert r.status_code == 400 and "web page" in r.json()["detail"]


def test_gaps_rules():
    filler = "<p>" + "We care for every smile with gentle hands. " * 12 + "</p>"
    html = '<html><head><meta name="viewport" content="x"></head><body><a href="tel:1">Book now</a> from ₹499 ' \
           '<a href="https://wa.me/919999999999">WA</a> Google reviews' + filler + '</body></html>'
    from app.quality import visible_text
    links = presence.links_of(html + '<a href="https://instagram.com/abc">i</a>')
    gaps = presence.gaps_of(html, visible_text(html), "https://x.example/", {}, links)
    assert gaps == []
    assert [g["key"] for g in presence.gaps_of(html, visible_text(html), "http://x.example/", {}, links)] == ["secure"]


def test_script_built_page_gets_no_guessed_gaps():
    html = '<html><body><div id="root"></div><script>render()</script></body></html>'
    assert presence.gaps_of(html, "", "http://x.example/", {}, {}) == []


def test_setup_channel_list_does_not_break_or_get_lost(auth_client, mock_http):
    # Setup saves the social channels the owner uses under "presence" as a list; the website read must not
    # crash on it (it was a 500 on the Brand page) nor overwrite it.
    r = auth_client.post("/api/onboarding/answers", json={"answers": {"presence": ["instagram", "whatsapp"]}})
    assert r.status_code < 300, r.text
    assert auth_client.get("/api/presence").json() == {"known": False}
    assert auth_client.get("/api/brand/book").status_code == 200
    mock_http.get("https://srisai.example/").respond(200, text=SITE)
    assert auth_client.post("/api/presence", json={"url": "https://srisai.example/"}).json()["known"]
    assert auth_client.get("/api/presence").json()["known"]
    assert auth_client.get("/api/onboarding").json()["answers"]["presence"] == ["instagram", "whatsapp"]


def test_an_empty_or_broken_page_title_is_not_the_business_name():
    for title in ("Coming Soon", "404 Not Found", "404", "Log in", "sunrise.example is for sale", "502 Bad Gateway"):
        assert presence._NOT_A_NAME.fullmatch(title), title
    for name in ("420 Cafe", "500 Degrees Pizza", "404 Kitchen", "Home Style Foods", "Welcome Hotel"):
        assert not presence._NOT_A_NAME.fullmatch(name), name
