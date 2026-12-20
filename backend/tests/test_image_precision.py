"""Image precision: structured prompt briefs, keeping the real product, and text layers typeset by AIMVA."""
import io
import json

from PIL import Image, ImageDraw

from app import image_brief as B
from app import image_edit as IE
from app import text_layers as TL


def png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def upload(client, img, name="product.png"):
    r = client.post("/api/content/image/upload", files={"file": (name, png(img), "image/png")}, data={"description": "our bottle"})
    assert r.status_code == 200, r.text
    return r.json()


BRIEF = {"subject": "the product on the left third", "setting": "a marble kitchen counter",
         "composition": "eye level, plenty of space above", "lighting": "soft window light from the left",
         "camera": "50mm lens, shallow depth of field", "colours": "warm whites and sage", "mood": "fresh and calm"}


# ---- structured briefs --------------------------------------------------------------------------------------
def test_brief_keeps_the_users_words_first_and_orders_fields():
    out, brief = B.brief_prompt(lambda p, system="", max_tokens=0: "Sure!\n" + json.dumps(BRIEF), "Steel water bottle")
    assert brief and out.startswith("Steel water bottle. the product on the left third. Setting: a marble kitchen counter")
    assert out.index("Lighting:") < out.index("Camera:") < out.index("Mood:")


def test_brief_falls_back_to_the_idea_when_the_writer_cant_help():
    assert B.brief_prompt(None, "red car") == ("red car", None)
    assert B.brief_prompt(lambda *a, **k: None, "red car") == ("red car", None)
    assert B.brief_prompt(lambda *a, **k: "not json at all", "red car") == ("red car", None)
    assert B.brief_prompt(lambda *a, **k: '{"subject": "a car"}', "red car") == ("red car", None)  # too thin to use


def test_product_brief_tells_the_writer_not_to_redraw_the_product():
    asked = {}

    def write(prompt, system="", max_tokens=0):
        asked["prompt"], asked["system"] = prompt, system
        return json.dumps(BRIEF)
    B.brief_prompt(write, "bottle on a beach", product=True, for_ad=True)
    assert "don't describe or change the product" in asked["prompt"] and "headline" in asked["prompt"]
    assert "Don't invent" in asked["system"]


def test_generation_sends_the_brief_and_keeps_it(auth_client, mock_http, monkeypatch):
    from app.routers import content
    monkeypatch.setattr(content, "writer", lambda *a, **k: (lambda p, system="", max_tokens=0: json.dumps(BRIEF)))
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), (90, 140, 200)).save(buf, "JPEG")
    route = mock_http.get(url__startswith="https://image.pollinations.ai/prompt/").respond(
        200, content=buf.getvalue(), headers={"content-type": "image/jpeg"})
    a = auth_client.post("/api/content/image", json={"prompt": "steel bottle"}).json()[0]
    assert "marble%20kitchen%20counter" in str(route.calls.last.request.url)
    assert a["prompt"] == "steel bottle" and a["params"]["brief"]["setting"] == "a marble kitchen counter"
    # Turned off: the idea goes as typed.
    a = auth_client.post("/api/content/image", json={"prompt": "steel bottle", "smart_prompt": False}).json()[0]
    assert "marble" not in str(route.calls.last.request.url) and a["params"]["brief"] is None


# ---- keep the real product ------------------------------------------------------------------------------------
def product_photo():
    img = Image.new("RGB", (300, 300), (255, 255, 255))
    for x in range(100, 200):
        for y in range(60, 260):
            img.putpixel((x, y), (200 + (x % 7), 30 + (y % 11), 40))  # a textured red "bottle"
    mask = Image.new("L", img.size, 0)
    mask.paste(255, (100, 60, 200, 260))
    return img, mask


def test_product_pixels_survive_the_new_scene():
    product, mask = product_photo()
    seen = {}

    def fake_fill(key, canvas, repaint, prompt):
        seen["prompt"], seen["repaint"] = prompt, repaint
        return Image.new("RGB", canvas.size, (10, 200, 10))  # the model paints everything green, product included
    out = IE.product_scene("k", product, (512, 640), "a beach at sunset", subject_mask=lambda k, img: mask, fill_fn=fake_fill)
    assert out.size == (512, 640) and "a beach at sunset" in seen["prompt"] and "No text" in seen["prompt"]
    canvas, pmask = IE.place_product(product, mask, (512, 640))
    inner = pmask.point(lambda v: 255 if v == 255 else 0).filter(__import__("PIL.ImageFilter").ImageFilter.MinFilter(11))  # a few px in from the feathered edge
    box = inner.getbbox()
    assert box
    # Inside the product, every pixel is the original; outside it is the model's scene.
    assert out.crop(box).tobytes() == canvas.crop(box).tobytes()
    assert out.getpixel((5, 5)) == (10, 200, 10)
    assert seen["repaint"].getpixel((5, 5)) == 255 and seen["repaint"].getpixel(((box[0] + box[2]) // 2, (box[1] + box[3]) // 2)) == 0


def test_product_without_a_subject_is_refused():
    import pytest
    blank = Image.new("L", (50, 50), 0)
    with pytest.raises(IE.EditFailed) as e:
        IE.place_product(Image.new("RGB", (50, 50)), blank, (100, 100))
    assert e.value.status == 422


def test_keep_product_endpoint(auth_client, monkeypatch):
    from app.routers import content
    product, mask = product_photo()
    up = upload(auth_client, product)
    body = {"prompt": "bottle on a beach", "keep_product": True, "size": "1:1", "model": "studio-fast"}
    r = auth_client.post("/api/content/image", json=body)
    assert r.status_code == 400 and "reference" in r.json()["detail"]
    body["reference"] = f"asset:{up['id']}"
    r = auth_client.post("/api/content/image", json=body)
    assert r.status_code == 400 and "switched on" in r.json()["detail"]
    monkeypatch.setattr(content, "_fal_key", lambda db, user: "k")
    monkeypatch.setattr(IE, "fal_subject_mask", lambda key, img: mask.resize(img.size))
    monkeypatch.setattr(IE, "fill", lambda key, canvas, repaint, prompt: Image.new("RGB", canvas.size, (0, 0, 255)))
    r = auth_client.post("/api/content/image", json={**body, "count": 2})
    assert r.status_code == 200, r.text
    assets = r.json()
    assert len(assets) == 2 and assets[0]["params"]["kept_product"] is True
    assert assets[0]["params"]["provider_label"] == "Your product, new scene"
    from app.discreet import leaks
    assert not leaks(str(assets))


# ---- text layers ------------------------------------------------------------------------------------------------
def test_script_detection_picks_noto_for_indian_scripts():
    assert TL.script_of("ऑफ़र") == "Devanagari" and TL.script_of("ఆఫర్") == "Telugu" and TL.script_of("சலுகை") == "Tamil"
    assert TL.script_of("₹499") is None and TL.script_of("Sale") is None
    for _, name in TL.SCRIPTS:
        assert (TL.FONTS / "noto" / f"NotoSans{name}.ttf").is_file()


def test_render_draws_text_and_keeps_the_rest():
    img = Image.new("RGB", (400, 300), (40, 60, 90))
    out = TL.render(img, [{"text": "₹499 ऑफ़र", "x": 0.5, "y": 0.2, "size": 0.08, "color": "#ffffff", "weight": "bold"},
                          {"text": "Book now", "x": 0.5, "y": 0.8, "size": 0.05, "color": "#ffcc00", "bg": "pill"}])
    assert out.size == img.size
    top = out.crop((0, 20, 400, 100))
    assert max(p[0] for p in top.getdata()) > 200  # white glyphs drawn
    assert out.getpixel((5, 150)) == (40, 60, 90)  # untouched away from the text
    assert (255, 204, 0) in set(out.crop((0, 200, 400, 300)).getdata())  # the button


def test_text_versions_replace_old_text_instead_of_stacking(auth_client):
    up = upload(auth_client, Image.new("RGB", (400, 400), (40, 60, 90)))
    layer = {"text": "Diwali sale ₹999", "x": 0.5, "y": 0.15, "size": 0.07, "color": "#ffffff", "weight": "bold", "bg": "band"}
    v1 = auth_client.post(f"/api/content/image/{up['id']}/text", json={"layers": [layer]})
    assert v1.status_code == 200, v1.text
    v1 = v1.json()
    assert v1["params"]["text_base"] == up["id"] and v1["params"]["text_layers"][0]["text"] == "Diwali sale ₹999"
    assert v1["params"]["edited_from"] == up["id"]
    # Editing the text again draws on the original, not on the old text.
    v2 = auth_client.post(f"/api/content/image/{v1['id']}/text", json={"layers": []}).json()
    assert v2["params"]["text_base"] == up["id"] and v2["params"]["text_layers"] == []
    plain = Image.open(io.BytesIO(auth_client.get(up["url"]).content)).convert("RGB")
    cleared = Image.open(io.BytesIO(auth_client.get(v2["url"]).content)).convert("RGB")
    assert cleared.getpixel((200, 60)) == plain.getpixel((200, 60))
    bad = {**layer, "color": "red"}
    assert auth_client.post(f"/api/content/image/{up['id']}/text", json={"layers": [bad]}).status_code == 422
    assert auth_client.post("/api/content/image/999999/text", json={"layers": [layer]}).status_code == 404


# ---- ad briefs without a fixed structure (owner rule 2026-11-21) ------------------------------------------------
def test_free_prose_brief_is_used_as_written_after_the_owners_words():
    prose = ("A steaming cup of filter coffee in a steel dabara on a sunlit Chennai doorstep, morning steam catching "
             "the light, the cup filling most of the frame")
    out, brief = B.brief_prompt(lambda *a, **k: json.dumps({"prompt": prose}), "Filter coffee for my cafe")
    assert brief == {"prompt": prose}
    assert out == f"Filter coffee for my cafe. {prose}."
    assert "Setting:" not in out and "Camera:" not in out  # no forced sections


def test_prose_that_already_opens_with_the_idea_isnt_repeated():
    prose = "Filter coffee for my cafe, served in a steel tumbler on a banana leaf, close up so it fills a phone screen."
    out, _ = B.brief_prompt(lambda *a, **k: json.dumps({"prompt": prose}), "Filter coffee for my cafe")
    assert out == prose


def test_too_short_prose_falls_back_to_the_idea():
    assert B.brief_prompt(lambda *a, **k: '{"prompt": "coffee"}', "Filter coffee") == ("Filter coffee", None)


def test_writer_is_asked_for_what_sells_not_a_template():
    asked = {}

    def write(prompt, system="", max_tokens=0):
        asked["prompt"], asked["system"] = prompt, system
        return json.dumps({"prompt": "x" * 60})
    B.brief_prompt(write, "Diwali sweets box", hint="warm festive colours", for_ad=True)
    sys = asked["system"]
    assert "not by a template" in sys and "hero" in sys and "stops the scroll" in sys
    assert "subject" not in sys and "lower third" not in asked["prompt"]
    assert "use only if it fits" in asked["prompt"]


def test_editing_keeps_the_typeset_words(auth_client, mock_http):
    # Found in the 2026-11-21 sample run: "add mint leaves" dropped the "₹199 only" headline.
    from app.models import Asset
    from tests.conftest import SessionLocal
    blue, green = Image.new("RGB", (256, 256), (20, 40, 200)), Image.new("RGB", (256, 256), (0, 160, 60))
    mock_http.get(url__startswith="https://image.pollinations.ai/prompt/").mock(side_effect=[
        __import__("httpx").Response(200, content=png(blue), headers={"content-type": "image/png"}),
        __import__("httpx").Response(200, content=png(green), headers={"content-type": "image/png"})])
    a = auth_client.post("/api/content/image", json={"prompt": 'biryani handi, saying "₹199 only"', "size": "1:1",
                                                     "smart_prompt": False}).json()[0]
    assert a["params"].get("text_layers")
    e = auth_client.post(f"/api/content/image/{a['id']}/edit", json={"instruction": "add mint leaves on top"})
    assert e.status_code == 200, e.text
    e = e.json()
    assert e["params"]["text_layers"] == a["params"]["text_layers"]  # the words are back on the new version
    with SessionLocal() as db:
        plain = db.get(Asset, e["id"]).params["text_plain_url"]
    flat = Image.open(io.BytesIO(auth_client.get(plain).content)).convert("RGB")
    shown = Image.open(io.BytesIO(auth_client.get(e["url"]).content)).convert("RGB")
    assert flat.getpixel((128, 245)) == shown.getpixel((128, 245))  # same picture away from the words (they sit on the calm top)
    assert flat.tobytes() != shown.tobytes()  # and the words are drawn on the shown one


def test_words_are_set_like_an_ad_not_a_caption_strip():
    # Owner, 2026-11-29: "adding a text is like a row detail not something which came with the image... images dont
    # have buttons". New pictures get a headline on their calm side, a small kicker and a call-to-action button.
    assert TL.split_words("Weekend special: 2 coffees for ₹199. Order now") == \
        {"kicker": "Weekend special", "headline": "2 coffees for ₹199", "cta": "Order now"}
    assert TL.split_words("Diwali Sale 50% Off") == {"kicker": None, "headline": "Diwali Sale 50% Off", "cta": None}
    assert TL.default_cta("filter coffee cafe") == "Order now" and TL.default_cta("dental clinic") == "Book now"
    busy_top = Image.new("RGB", (512, 512), (60, 90, 140))
    d = ImageDraw.Draw(busy_top)
    for i in range(0, 512, 6):
        d.line((i, 0, i, 180), fill=(0, 0, 0))  # detail across the top: the words should go to the bottom
    layers = TL.design(busy_top, "Weekend special: 2 coffees for ₹199", context="cafe", brand_colors=["#1F6F5C"])
    head, *rest = layers
    assert head["weight"] == "black" and head["scrim"] > 0 and head["y"] > 0.5
    assert [l["bg"] for l in rest] == ["none", "pill"]
    button = rest[-1]
    assert button["text"] == "Order now" and button["color"] == "#1F6F5C" and button["y"] > head["y"]
    out = TL.render(busy_top, layers)
    assert out.size == busy_top.size and out.getpixel((256, 20)) == busy_top.getpixel((256, 20))  # top untouched
    # An Indian-script headline keeps its own words: no English button is added unasked.
    assert [l["bg"] for l in TL.design(Image.new("RGB", (512, 512), (40, 40, 40)), "దీపావళి ఆఫర్")] == ["none"]
    # A button on its own sits at the foot of the picture.
    only = TL.design(Image.new("RGB", (512, 512), (40, 40, 40)), "", cta="WhatsApp us")
    assert len(only) == 1 and only[0]["bg"] == "pill" and only[0]["y"] > 0.8


def test_a_button_asked_for_in_the_prompt_is_drawn_not_painted():
    from app.prompt_sense import read_prompt
    r = read_prompt('salon poster with the text "Bridal makeup", button: WhatsApp us')
    assert r["words"] == "Bridal makeup" and r["button"] == "WhatsApp us" and "WhatsApp" not in r["scene"]
    r = read_prompt('cafe ad with text "2 coffees for ₹199" and a "Order now" button')
    assert r["button"] == "Order now" and "Order now" not in r["scene"] and "room for a headline" in r["scene"]
    assert read_prompt("photo of a gym, square")["button"] is None


def test_words_keep_off_faces_and_prices_stand_out():
    # A face-coloured patch in the top left: the headline moves to another corner instead of covering it.
    img = Image.new("RGB", (512, 512), (60, 70, 90))
    ImageDraw.Draw(img).ellipse((40, 30, 230, 200), fill=(198, 134, 102))
    side = TL.calm_side(img)
    assert side != ("top", "left")
    layers = TL.design(img, "Weekend special: 2 coffees for ₹199", context="cafe")
    head = layers[0]
    patch = (40 / 512, 30 / 512, 230 / 512, 200 / 512)
    for l in layers:  # no word or button lands on the face
        x0, y0, x1, y1 = TL.layer_box(512, 512, l)
        assert min(x1, patch[2]) <= max(x0, patch[0]) or min(y1, patch[3]) <= max(y0, patch[1]), l["text"]
    assert head["accent"]
    assert [w for w in "2 coffees for ₹199 30% off FREE 3 months".split() if TL.PRICE.match(w)] == ["₹199", "30%", "FREE"]
    assert "accent" not in TL.design(img, "Fresh coffee every morning")[0]  # nothing to pick out


def test_words_frame_the_product_instead_of_covering_it():
    # Owner, 2026-12-20: "in the generated images the text is overshadowing the important props". A product with
    # smooth sides on a plain backdrop has little edge detail, so the old corner check could put a headline on it.
    # Every layout is now checked against what matters in the picture before one is kept.
    import pytest
    pytest.importorskip("cv2")
    img = Image.new("RGB", (600, 600), (222, 214, 200))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((60, 40, 330, 330), radius=40, fill=(150, 70, 40))  # a big cup in the top left
    d.ellipse((380, 380, 560, 560), fill=(40, 120, 60))  # and a plate in the bottom right
    layers = TL.design(img, "Weekend special: 2 coffees for ₹199", context="cafe")
    boxes = [TL.layer_box(600, 600, l) for l in layers]
    for x0, y0, x1, y1 in boxes:
        for o in ((60 / 600, 40 / 600, 330 / 600, 330 / 600), (380 / 600, 380 / 600, 560 / 600, 560 / 600)):
            assert min(x1, o[2]) <= max(x0, o[0]) or min(y1, o[3]) <= max(y0, o[1])
    assert TL.hidden_share(img, boxes) < 0.05  # the self-check agrees: nothing important is hidden
    # The logo takes a corner that keeps clear of the words.
    corner = TL.free_corner(img, layers)
    assert corner in ("top-right", "bottom-left", "bottom-right", "top-left")
    v, h = corner.split("-")
    logo = (0.76 if h == "right" else 0, 0.86 if v == "bottom" else 0, 1 if h == "right" else 0.24, 1 if v == "bottom" else 0.14)
    assert all(min(b[2], logo[2]) <= max(b[0], logo[0]) or min(b[3], logo[3]) <= max(b[1], logo[1]) for b in boxes)


def test_a_picture_without_words_comes_out_as_a_finished_ad():
    # Owner, 2026-11-30: "once generated they are ready to use... should not feel like we still need to make edits".
    from types import SimpleNamespace
    from app import ad_words as AW
    kit = SimpleNamespace(name="Sri Sai Dental", tagline="Gentle care for the whole family")
    said = lambda answer: (lambda p, system="", max_tokens=0: answer)  # noqa: E731
    out = AW.write_words(said('{"kicker": "Kukatpally", "headline": "Smiles that stay bright", "button": "Book now"}'),
                         "dentist checking a smiling patient", kit)
    assert out == {"words": "Kukatpally: Smiles that stay bright", "button": "Book now"}
    # A price or discount the owner never gave is never printed: the brand's own words stand in.
    out = AW.write_words(said('{"headline": "Flat 50% off cleaning", "button": "Book now"}'), "dentist with a patient", kit)
    assert out == {"words": "Sri Sai Dental: Gentle care for the whole family", "button": ""}
    # ...but one the owner did give is fine.
    assert AW.write_words(said('{"headline": "Cleaning at ₹499", "button": "Book"}'), "teeth cleaning offer ₹499", kit)["words"] \
        == "Cleaning at ₹499"
    # Page photos, backgrounds and "no text" stay word-free; no writer and no brand means nothing to say.
    assert AW.write_words(said("{}"), "clean photo of our clinic for the website", kit) is None
    assert AW.write_words(said("{}"), "clinic interior, no text", kit) is None
    assert AW.write_words(None, "clinic interior", SimpleNamespace(name="", tagline="")) is None


def test_new_pictures_get_written_words_a_button_and_the_logo(auth_client, mock_http, monkeypatch):
    from app.routers import content
    from app.models import Asset
    from tests.conftest import SessionLocal
    copy = '{"kicker": "This weekend", "headline": "Fresh filter coffee", "button": "Order now"}'
    monkeypatch.setattr(content, "writer", lambda *a, agent="", **k: (lambda p, system="", max_tokens=0: copy)
                        if agent == "copywriter" else None)
    logo = io.BytesIO()
    Image.new("RGBA", (80, 40), (200, 30, 30, 255)).save(logo, "PNG")
    assert auth_client.post("/api/brand/assets", files={"file": ("logo.png", logo.getvalue(), "image/png")},
                            data={"kind": "logo"}).status_code in (200, 201)
    mock_http.get(url__startswith="https://image.pollinations.ai/prompt/").respond(
        200, content=png(Image.new("RGB", (512, 512), (40, 60, 90))), headers={"content-type": "image/png"})
    a = auth_client.post("/api/content/image", json={"prompt": "filter coffee on a brass tumbler", "smart_prompt": False}).json()[0]
    layers = a["params"]["text_layers"]
    assert [l["text"] for l in layers][1:] == ["THIS WEEKEND", "Order now"] and "Fresh filter" in layers[0]["text"]
    assert a["params"]["logo"] is True
    with SessionLocal() as db:
        plain = db.get(Asset, a["id"]).params["text_plain_url"]
    assert plain != a["url"]  # the page-photo copy is kept without the words


def test_clean_backdrop_keeps_the_subject_and_paints_brand_colours_behind():
    from app import backdrop
    img = Image.new("RGB", (200, 200), (30, 30, 30))
    ImageDraw.Draw(img).rectangle((70, 60, 130, 160), fill=(200, 40, 40))
    mask = Image.new("L", (200, 200), 0)
    ImageDraw.Draw(mask).rectangle((70, 60, 130, 160), fill=255)
    out = backdrop.clean_backdrop(img, ["#146E5A"], mask=mask)
    assert out.getpixel((100, 100)) == (200, 40, 40)  # the product itself is untouched
    r, g, b = out.getpixel((10, 10))
    assert g > r and min(r, g, b) > 200  # a light tint of the brand green, not the old dark room
    assert backdrop.CLEAN.search("clean backdrop in my brand colours") and not backdrop.CLEAN.search("a sunny beach")


def test_clean_backdrop_needs_no_studio_key(auth_client, monkeypatch):
    from app import backdrop
    monkeypatch.setattr(backdrop, "available", lambda: True)
    monkeypatch.setattr(backdrop, "subject_mask", lambda img: Image.new("L", img.size, 255))
    up = auth_client.post("/api/content/image/upload", files={"file": ("p.png", png(Image.new("RGB", (64, 64), (9, 9, 9))), "image/png")}).json()
    r = auth_client.post(f"/api/content/image/{up['id']}/background", json={"prompt": "clean backdrop in my brand colours"})
    assert r.status_code == 200, r.text
    assert r.json()["params"]["edit_kind"] == "background"
    assert auth_client.get("/api/content/image/edit-engines").json()["replace_background"] is True
