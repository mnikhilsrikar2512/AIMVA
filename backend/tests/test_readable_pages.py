"""Customer pages anyone can read and fill in: field outlines, autofill, headline and footer words (WCAG 1.3.5, 1.4.3, 1.4.11)."""
import re

import pytest

from app import site_looks, site_studio
from app.design_intel import AUTOFILL, FIELD_LINE, contrast, readable_on
from app.routers import sites as S

PALE = {"business": "Smile Dental", "offer": "Free check-up", "headline": "Free consultation this month", "address": "Kollur, Hyderabad",
        "phone": "+91 98765 43210", "primary": "#0e7490", "accent": "#f59e0b", "use_ai": False}


def page(layout: str, **over) -> str:
    b = S.Brief(**{**PALE, "layout": layout, **over})
    if layout == "studio":
        return site_studio.render(b, "x", {}, {"hero": "", "gallery": [], "logo": ""}, "clinic", "", "", S.FIELD_LABELS)
    return S.template_html(b, "x")


@pytest.mark.parametrize("layout", ["studio", "showcase", "split", "centered", "immersive", "editorial", "bento"])
def test_phones_can_fill_in_the_form_and_its_fields_show(layout):
    html = page(layout)
    for name, token in AUTOFILL.items():
        for tag in re.findall(rf'<input[^>]*name="{name}"[^>]*>', html):
            assert f'autocomplete="{token}"' in tag, tag
    assert 'autocomplete="tel"' in html
    assert re.search(r"padding:13px 14px;border:1(\.5)?px solid " + FIELD_LINE, html)


@pytest.mark.parametrize("card", ["#ffffff", "#f8fafc", "#f6f5f2", "#0b1020", "#121a33", *(p["paper"] for p in site_studio.PRESETS.values())])
def test_the_field_outline_stands_out_on_every_card(card):
    assert contrast(FIELD_LINE, card) >= 3


@pytest.mark.parametrize("look", site_looks.LOOK_IDS)
def test_no_finish_hides_the_field_outline(look):
    css = site_looks._css(look)
    assert "border-color:transparent" not in css
    fields = [rule for rule in re.findall(r"[^{}]+\{[^{}]*\}", css) if "textarea" in rule.split("{")[0] and "select" in rule.split("{")[0]]
    for rule in fields:
        border = re.search(r"border:[^;}]*", rule)
        assert not border or FIELD_LINE in border[0] or "--am-fg" in border[0], rule


@pytest.mark.parametrize("theme,bg", [("light", "#f8fafc"), ("dark", "#0b1020")])
def test_a_pale_headline_colour_is_nudged_until_it_reads(theme, bg):
    html = page("split", theme=theme, look="modern")
    ends = re.search(r"h1 span\{background:linear-gradient\(90deg,(#\w{6}),(#\w{6})\)", html).groups()
    assert min(contrast(c, bg) for c in ends) >= 3
    assert readable_on("#0e7490", "#ffffff", 3) == "#0e7490"  # a colour that reads is left as the owner gave it


def test_the_studio_footer_words_are_not_the_muted_grey():
    foot = re.search(r"\.foot\{[^}]*\}", page("studio"))[0]
    assert "color" not in foot  # it takes the footer's own light text; the page's grey was 2:1 on the dark band
