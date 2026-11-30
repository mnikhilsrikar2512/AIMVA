from app import gen_styles as G
from app.routers import content as C


def test_slash_picks_a_known_look_and_strips_it():
    m = C.ImageIn(prompt="/cinematic chai stall at dusk")
    assert (m.prompt, m.style) == ("chai stall at dusk", "cinematic")


def test_slash_keeps_unknown_or_wrong_kind():
    assert C.ImageIn(prompt="/2 offer on haircuts").style is None
    assert C.ImageIn(prompt="/timelapse city").style is None  # a video-only look
    assert C.VideoIn(prompt="/timelapse city").style == "timelapse"


def test_picked_style_wins_over_typed_one():
    assert C.ImageIn(prompt="/anime cake", style="watercolor").style == "watercolor"


def test_unknown_style_refused_and_old_ids_still_work():
    import pytest
    with pytest.raises(Exception):
        C.ImageIn(prompt="cake", style="nope")
    for old in ("photographic", "cinematic", "illustration", "3d_render", "flat", "minimal_product", "watercolor", "anime", "neon"):
        assert C.ImageIn(prompt="cake", style=old).style == old


def test_menu_lists_per_kind_without_prompt_words():
    img, vid = G.public("image"), G.public("video")
    assert {"animation", "cinematic"} <= {s["id"] for s in img} & {s["id"] for s in vid}
    assert "timelapse" not in {s["id"] for s in img} and "minimal_product" in {s["id"] for s in vid}
    assert {"flat", "pixel_art", "wool_felt", "low_poly", "storybook", "toy_bricks"} <= {s["id"] for s in vid}  # owner 2026-11-30
    assert all(set(s) == {"id", "name", "hint"} for s in img + vid)


def test_brief_writer_is_told_the_look():
    from app import image_brief
    seen = {}
    image_brief.brief_prompt(lambda ask, **k: seen.setdefault("ask", ask), "cake shop", look="anime style")
    assert "anime style" in seen["ask"]
