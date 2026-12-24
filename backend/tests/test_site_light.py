"""The light and surfaces on generated websites never cost a visitor the words, or a phone its data."""
import re

import pytest
from PIL import Image

from app import plain_words as P
from app import site_craft as C
from app import site_light as L
from app import site_studio as ST
from app.design_intel import HEX, contrast
from app.routers import sites as S


def page(trade, scheme=None, lang="en", **kw):
    b = S.Brief(business="Test", trade=trade, features=["Rice and dal", "Oils"], drawn=scheme or C.schemes(trade, True)[0], **kw)
    return ST.render(b, "v", {}, {"hero": "", "gallery": []}, trade, "", "", S.FIELD_LABELS, lang)


def darkest(name):
    return Image.open(L.LIGHT / f"{name}.webp").convert("L").getextrema()[0] / 255


def shaded(mark, surface, lamp, veil):
    """The darkest spot of an accent ground with dark text: surface multiplied in, lamp in soft light, the plain colour on top."""
    out = "#"
    for i in (1, 3, 5):
        m = int(mark[i:i + 2], 16) / 255
        under = m * surface
        under -= (1 - 2 * lamp) * under * (1 - under) if lamp <= .5 else 0
        out += f"{round((m * veil + under * (1 - veil)) * 255):02x}"
    return out


@pytest.mark.parametrize("trade", list(C.TRADES))
def test_words_stay_readable_in_the_darkest_shade(trade):
    surface, lamps = L.TRADES[trade]
    looks = [("", ""), ("#f6c51b", "#7b1e1e"), ("#111827", "#1f2937"), ("#1565c0", "#f16d00")] + [tuple(c[:2]) for c in (P.colours(trade, i) for i in range(6)) if len(c) > 1]
    for main, second in looks:
        css = page(trade, **(dict(palette="brand", primary=main, accent=second) if main else {}))
        val = lambda k: re.search(rf"--{k}:([^;}}]+)", css).group(1)  # noqa: E731
        assert contrast(val("lit"), "#ffffff") >= 5 or val("lit") == val("ink")  # white text sits on this colour or a darker one
        mark, on = val("mark"), val("onmark")
        if HEX.match(on) and HEX.match(mark) and on.lower() != "#ffffff":
            veil = int(re.search(r"--veil:.*?var\(--mark\) (\d+)%", css).group(1)) / 100
            for lamp in lamps:
                assert veil == 1 or contrast(shaded(mark, darkest(surface), darkest(lamp), veil), on) >= 4.5, (trade, mark, on, lamp)


def test_a_page_carries_one_surface_and_one_light_and_stays_light():
    for trade in C.TRADES:
        for i in range(3):
            css = L.css(trade, i, "#0b4d78", "#f7a823", "#111111")
            assert css.count("data:image/webp") == 2 and len(css) < 26_000
            assert "animation" not in css and "http" not in css  # still, and nothing to download


def test_neighbouring_shops_stand_in_different_light():
    lamps = [re.search(r"--lamp:url\(([^)]+)\)", page("food", s)).group(1) for s in C.schemes("food", True)[:2]]
    assert lamps[0] != lamps[1]


def test_other_languages_get_the_light_and_other_trades_are_left_alone():
    assert "--lamp:" in page("shop", lang="te")
    assert L.css("general", 0, "#0b4d78", "#f7a823", "#111111") == ""
