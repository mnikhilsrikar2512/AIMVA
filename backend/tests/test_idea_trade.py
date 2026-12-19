"""Customer words never decide the trade (layman walkthrough 2026-11-29: a salon "mostly for college students" was
set up as a coaching institute, with demo-class wording and classroom photos everywhere)."""
import pytest

from app.idea_sense import read_kind
from app.site_studio import preset_for

CASES = [
    ("Glow Up Unisex Salon in Kondapur, Hyderabad. Haircuts, hair colour, facials and bridal makeup. "
     "Mostly working women and college students nearby.", "beauty"),
    ("Unisex salon in Kondapur, mostly working women and college students nearby", "beauty"),
    ("Dental clinic in Kukatpally for families and kids. Implants and braces.", "healthcare"),
    ("Gym in Madhapur, mostly college students and IT professionals", "services"),
    ("Physiotherapy clinic in Banjara Hills, patients are mostly seniors and sportspeople", "healthcare"),
    ("Restaurant in Gachibowli, popular with students and families", "services"),
    ("Bridal makeup parlour in Dilsukhnagar, we get a lot of brides and their families", "beauty"),
    # the real education businesses stay education
    ("Coaching centre for JEE and NEET students in Ameerpet", "education"),
    ("Tuition classes for kids in Kukatpally", "education"),
    ("Play school in Miyapur for kids aged 2 to 5", "education"),
]


@pytest.mark.parametrize("idea,industry", CASES)
def test_trade_not_decided_by_customer_words(idea, industry):
    assert read_kind(idea) == ("local_service", industry)


def test_salon_page_uses_the_beauty_design():
    _, industry = read_kind(CASES[0][0])
    assert preset_for(industry, "Glow Up Salon") == "beauty"


def test_trade_named_first_wins():
    # The page writer's own label for a salon was "Beauty and Wellness": "wellness" used to pick the clinic design and photos.
    assert preset_for("Beauty and Wellness", "Glow Beauty Studio") == "beauty"
    assert preset_for("Skin clinic", "Glow") == "clinic"
    assert preset_for("Dental care", "Smile Studio") == "clinic"


def test_ladies_salon_leads_with_the_womens_photo():
    from app.site_stock import _uri, default_media
    ladies = default_media("Beauty and Wellness", "Glow Beauty Studio", "", "Bridal makeup, hair spa for ladies")
    assert ladies["hero"] == _uri("beauty-g3") and _uri("beauty-hero") not in ladies["gallery"]
    assert default_media("beauty", "Cuts", "", "")["hero"] == _uri("beauty-hero")
