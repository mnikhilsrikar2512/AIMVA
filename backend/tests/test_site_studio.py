"""Studio pages: the default design for new sites (owner feedback 2026-11-27)."""
import json

from app.routers import sites as S

from .test_sites_leads import make_site  # noqa: F401  (shared fixtures)


def studio_writer(copy):
    def make(*a, **k):
        def write(prompt, system="", max_tokens=2048):
            return json.dumps(copy)
        return write
    return make


def test_auto_layout_makes_a_studio_page_with_the_writers_words(auth_client, monkeypatch):
    monkeypatch.setattr(S, "writer", studio_writer({"headline": "JEE coaching in Vijayawada", "subheadline": "Small batches.",
                                                    "proof": {"value": "20", "label": "Students per batch"}}))
    s = auth_client.post("/api/sites", json={"business": "Vidya Coaching", "industry": "coaching institute",
                                             "offer": "Free demo class", "features": ["Batches of 20", "Weekly tests"]}).json()
    assert s["brief"]["layout"] == "studio" and s["generator"] == "ai"
    html = s["html"]
    assert "JEE coaching in Vijayawada" in html and ">20<" in html and "data-aimva-lead" in html
    assert 'name="aimva:preset" content="education"' in html
    assert "data:image/webp;base64," in html  # the trade's default photos, since the owner gave none


def test_owner_colours_win_on_studio_pages(auth_client, monkeypatch):
    monkeypatch.setattr(S, "writer", studio_writer({}))
    s = auth_client.post("/api/sites", json={"business": "Acme Dental", "industry": "dental clinic", "offer": "Free check-up",
                                             "primary": "#123456", "accent": "#abcdef"}).json()
    assert s["brief"]["palette"] == "brand" and "--ink:#123456" in s["html"]


def test_no_photos_for_an_unknown_trade_means_no_stock(auth_client, monkeypatch):
    monkeypatch.setattr(S, "writer", studio_writer({}))
    s = auth_client.post("/api/sites", json={"business": "QuickFix", "industry": "plumbing", "offer": "Free visit"}).json()
    assert s["brief"]["layout"] == "studio" and "data:image/webp" not in s["html"]


def test_writer_numbers_not_in_the_brief_are_dropped(auth_client, monkeypatch):
    monkeypatch.setattr(S, "writer", studio_writer({"headline": "Gym", "proof": {"value": "5000", "label": "Members"}}))
    s = auth_client.post("/api/sites", json={"business": "Stride Fitness", "industry": "gym", "offer": "Free trial",
                                             "features": ["Morning yoga"]}).json()
    assert "5000" not in s["html"]


def test_each_trade_gets_its_own_page_shape(auth_client, monkeypatch):
    """Owner, 2026-11-28: "all the websites have same structure". Trades differ in hero, sections and fonts."""
    import re
    monkeypatch.setattr(S, "writer", studio_writer({}))
    trades = {"dental clinic": "clinic", "real estate": "realestate", "coaching institute": "education",
              "gym": "fitness", "marketing agency": "general"}
    shapes = {}
    for industry, preset in trades.items():
        html = auth_client.post("/api/sites", json={"business": f"Test {industry}", "industry": industry, "offer": "Free visit",
                                                    "features": ["One", "Two", "Three"]}).json()["html"]
        assert f'name="aimva:preset" content="{preset}"' in html
        hero = re.search(r'class="hero ?([a-z-]*)', html).group(1)
        order = tuple(re.findall(r'data-aimva-section="([a-z_]+)"', html))
        font = re.search(r"family=([A-Za-z+]+)", html).group(1)
        shapes[preset] = (hero, order, font)
    assert len({s[0] for s in shapes.values()}) == len(trades)  # five different heroes
    assert len({s[1] for s in shapes.values()}) >= 3  # the form and the closing section sit in different places
    assert len({s[2] for s in shapes.values()}) == len(trades)  # five different display fonts
    again = auth_client.post("/api/sites", json={"business": "Test real estate", "industry": "real estate", "offer": "Free visit",
                                                 "features": ["One", "Two", "Three"]}).json()["html"]
    assert re.search(r'class="hero ?([a-z-]*)', again).group(1) == shapes["realestate"][0]  # same business, same shape
