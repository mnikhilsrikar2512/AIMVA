"""Whatever is typed in the one change box works: sizes and sharpness go to the tools made for them (owner, 2026-11-29)."""
import pytest

from app.routers import content as C


@pytest.mark.parametrize("typed,expect", [
    ("make it tall for Stories", ("extend", "9:16")), ("make it square for the feed", ("extend", "1:1")),
    ("a version for YouTube", ("extend", "16:9")), ("sharper please", ("upscale", 2)), ("upscale 4x", ("upscale", 4)),
    ("warmer colours", None), ("make the offer bigger", None), ("remove the car", None),
    ("resize to 9:16", ("extend", "9:16")), ("make this a story", ("extend", "9:16")),
    ("for an instagram post", ("extend", "1:1")), ("turn it into a banner", ("extend", "16:9")),
    # what is IN the picture, not its size: these are edits
    ("make the building look tall and grand", None), ("change the background to a wide beach", None),
    ("make the smile wide and bright", None), ("turn it into a fairy tale story book look", None),
    ("change the sky to a landscape painting", None), ("make the coffee cup square shaped", None),
    ("add a banner that says 50% off", None),
])
def test_typed_changes_reach_the_right_tool(monkeypatch, typed, expect):
    monkeypatch.setattr(C, "extend_image", lambda aid, body, user, db: ("extend", body.size))
    monkeypatch.setattr(C, "upscale_image", lambda aid, body, user, db: ("upscale", body.factor))
    assert C._routed(1, typed, None, None) == expect
