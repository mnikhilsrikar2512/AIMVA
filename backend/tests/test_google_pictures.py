"""Google makes pictures and whole-image edits first; fal keeps video (owner decision 2026-11-21).

Every Google and fal call here is mocked with respx; no real image or video model is ever reached.
"""
import base64
import io
import json

import httpx

import pytest
from PIL import Image

from app import image_edit as IE
from app.discreet import leaks

G = "https://generativelanguage.googleapis.com/v1beta"
IMAGEN_URL = f"{G}/models/imagen-4.0-fast-generate-001:predict"
GEMINI_IMG_URL = f"{G}/models/gemini-nano-banana-2.1:generateContent"
SCHNELL = "https://fal.run/fal-ai/flux/schnell"
POLL = "https://image.pollinations.ai/prompt/"


def png(color=(200, 80, 40), size=(64, 64)):
    b = io.BytesIO()
    Image.new("RGB", size, color).save(b, "PNG")
    return b.getvalue()


def imagen_answer(n=1, color=(200, 80, 40)):
    return {"predictions": [{"mimeType": "image/png", "bytesBase64Encoded": base64.b64encode(png(color)).decode()}] * n}


def gemini_answer(color=(10, 10, 40), size=(64, 64)):
    return {"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/png",
                                                                  "data": base64.b64encode(png(color, size)).decode()}}]}}]}


@pytest.fixture(autouse=True)
def imagen_configured(monkeypatch):
    monkeypatch.setenv("GOOGLE_PICTURE_MODEL", "imagen-4.0-fast-generate-001")  # most tests here use Imagen


@pytest.fixture
def both_keys(auth_client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g-platform-key")
    monkeypatch.setenv("FAL_KEY", "fal-test")
    return auth_client


# ---- pictures --------------------------------------------------------------------------------------------------
def test_google_draws_first_and_fal_is_not_charged(both_keys, mock_http):
    google = mock_http.post(IMAGEN_URL).respond(json=imagen_answer(4))
    fal = mock_http.post(SCHNELL).respond(json={"images": [{"url": "https://cdn.fal/1.png"}]})
    r = both_keys.post("/api/content/image", json={"prompt": "a cup of filter coffee", "model": "fal-ai/flux/schnell",
                                                   "count": 4, "size": "9:16", "smart_prompt": False})
    assert r.status_code == 200, r.text
    assert len(r.json()) == 4 and google.call_count == 1 and not fal.called
    sent = google.calls[0].request
    assert sent.headers["x-goog-api-key"] == "g-platform-key" and "key=" not in str(sent.url)
    assert '"aspectRatio":"9:16"' in sent.read().decode().replace(" ", "")
    a = r.json()[0]
    assert a["url"].startswith("/api/files/")  # our own copy
    assert not leaks(str(a)) and "served_by" not in a["params"] and "google" not in str(a).lower()


def test_default_picture_model_is_nano_banana(both_keys, mock_http, monkeypatch):
    monkeypatch.setenv("GOOGLE_PICTURE_MODEL", "")  # Imagen isn't offered to every key, so it isn't the default
    imagen = mock_http.post(IMAGEN_URL).respond(json=imagen_answer())
    lite = mock_http.post(GEMINI_IMG_URL).respond(json=gemini_answer())
    r = both_keys.post("/api/content/image", json={"prompt": "a cat", "count": 2, "smart_prompt": False})
    assert r.status_code == 200, r.text
    assert len(r.json()) == 2 and lite.call_count == 2 and not imagen.called


def test_free_engine_choice_also_goes_to_google(both_keys, mock_http):
    google = mock_http.post(IMAGEN_URL).respond(json=imagen_answer())
    free = mock_http.get(url__startswith=POLL).respond(200, content=png(), headers={"content-type": "image/png"})
    r = both_keys.post("/api/content/image", json={"prompt": "a cat", "model": "pollinations/flux", "smart_prompt": False})
    assert r.status_code == 200 and google.called and not free.called


def test_fal_stands_in_when_google_fails_and_google_is_tried_once(both_keys, mock_http):
    google = mock_http.post(IMAGEN_URL).respond(429, json={"error": {"message": "Quota exceeded. limit: 0"}})
    fal = mock_http.post(SCHNELL).respond(json={"images": [{"url": "https://cdn.fal/1.png"}]})
    r = both_keys.post("/api/content/image", json={"prompt": "a cat", "model": "fal-ai/flux/schnell", "smart_prompt": False})
    assert r.status_code == 200 and r.json()[0]["url"] == "https://cdn.fal/1.png"
    assert google.call_count == 1 and fal.called  # no second paid try on the backup path


def test_google_failure_on_free_choice_goes_to_paid_fal_not_free(both_keys, mock_http):
    mock_http.post(IMAGEN_URL).respond(500)
    fal = mock_http.post(SCHNELL).respond(json={"images": [{"url": "https://cdn.fal/1.png"}]})
    free = mock_http.get(url__startswith=POLL).respond(200, content=png(), headers={"content-type": "image/png"})
    r = both_keys.post("/api/content/image", json={"prompt": "a cat", "model": "pollinations/flux", "smart_prompt": False})
    assert r.status_code == 200 and fal.called and not free.called


def test_reference_picture_goes_to_the_gemini_image_model(both_keys, mock_http):
    ref = both_keys.post("/api/references", files={"file": ("ref.png", png(), "image/png")}).json()
    imagen = mock_http.post(IMAGEN_URL).respond(json=imagen_answer())
    gemini = mock_http.post(GEMINI_IMG_URL).respond(json=gemini_answer())
    r = both_keys.post("/api/content/image", json={"prompt": "same style, Diwali lights", "reference": ref["ref"],
                                                   "smart_prompt": False})
    assert r.status_code == 200, r.text
    assert gemini.called and not imagen.called
    assert '"inlineData"' in gemini.calls[0].request.read().decode()


def test_picture_engine_fal_puts_fal_back_first(both_keys, mock_http, monkeypatch):
    monkeypatch.setenv("PICTURE_ENGINE", "fal")
    google = mock_http.post(IMAGEN_URL).respond(json=imagen_answer())
    fal = mock_http.post(SCHNELL).respond(json={"images": [{"url": "https://cdn.fal/1.png"}]})
    r = both_keys.post("/api/content/image", json={"prompt": "a cat", "model": "fal-ai/flux/schnell", "smart_prompt": False})
    assert r.status_code == 200 and fal.called and not google.called


def test_no_google_key_keeps_fal(auth_client, mock_http, monkeypatch):
    monkeypatch.setenv("FAL_KEY", "fal-test")
    google = mock_http.post(IMAGEN_URL).respond(json=imagen_answer())
    fal = mock_http.post(SCHNELL).respond(json={"images": [{"url": "https://cdn.fal/1.png"}]})
    r = auth_client.post("/api/content/image", json={"prompt": "a cat", "model": "fal-ai/flux/schnell", "smart_prompt": False})
    assert r.status_code == 200 and fal.called and not google.called


def test_customers_own_connection_is_never_rerouted(both_keys, mock_http, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "admin_emails", {"owner@example.com"})  # only the platform owner adds engines
    c = both_keys.post("/api/providers", json={"preset": "openai_images", "api_key": "sk-x", "model": "gpt-image-1",
                                               "verify": False}).json()
    google = mock_http.post(IMAGEN_URL).respond(json=imagen_answer())
    own = mock_http.post("https://api.openai.com/v1/images/generations").respond(
        json={"data": [{"b64_json": base64.b64encode(png()).decode()}]})
    r = both_keys.post("/api/content/image", json={"prompt": "a cat", "provider": f"conn:{c['id']}", "smart_prompt": False})
    assert r.status_code == 200, r.text
    assert own.called and not google.called


# ---- whole-image edits -----------------------------------------------------------------------------------------
def _picture(client, mock_http):
    mock_http.post(IMAGEN_URL).respond(json=imagen_answer(color=(20, 40, 200)))
    r = client.post("/api/content/image", json={"prompt": "a living room", "size": "1:1", "smart_prompt": False})
    assert r.status_code == 200, r.text
    return r.json()[0]


def test_whole_image_edit_goes_to_google_first(both_keys, mock_http):
    a = _picture(both_keys, mock_http)
    gemini = mock_http.post(GEMINI_IMG_URL).respond(json=gemini_answer(size=(512, 512)))
    kontext = mock_http.post(f"https://fal.run/{IE.FAL_INSTRUCT}").respond(json={"images": [{"url": "https://fal.media/n.png"}]})
    r = both_keys.post(f"/api/content/image/{a['id']}/edit", json={"instruction": "make it night time"})
    assert r.status_code == 200, r.text
    assert gemini.called and not kontext.called
    assert "make it night time" in gemini.calls[0].request.read().decode()
    e = r.json()
    assert (e["params"]["width"], e["params"]["height"]) == (64, 64)  # same size as the original
    assert "google" not in str(e).lower() and "gemini" not in str(e).lower()


def test_whole_image_edit_falls_back_to_fal(both_keys, mock_http):
    a = _picture(both_keys, mock_http)
    mock_http.post(GEMINI_IMG_URL).respond(500)
    kontext = mock_http.post(f"https://fal.run/{IE.FAL_INSTRUCT}").respond(json={"images": [{"url": "https://fal.media/n.png"}]})
    mock_http.get("https://fal.media/n.png").respond(200, content=png((10, 10, 40)), headers={"content-type": "image/png"})
    r = both_keys.post(f"/api/content/image/{a['id']}/edit", json={"instruction": "make it night time"})
    assert r.status_code == 200, r.text
    assert json.loads(kontext.calls[0].request.content)["prompt"] == "make it night time"


# ---- video on Gemini Omni Flash first, fal as the backup (owner 2026-12-01) -------------------------------------
OMNI = f"{G}/interactions"
FAL_LTX = "https://queue.fal.run/fal-ai/ltx-2/text-to-video"


def _fal_video(mock_http):
    return mock_http.post(FAL_LTX).respond(
        json={"request_id": "r1", "status_url": "https://queue.fal.run/x/status", "response_url": "https://queue.fal.run/x"})


def test_video_goes_to_omni_first_and_comes_back_as_our_file(both_keys, mock_http):
    fal = _fal_video(mock_http)
    omni = mock_http.post(OMNI).respond(json={"id": "v1_abc123XYZ", "status": "in_progress"})
    clip = b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 64
    mock_http.get(f"{OMNI}/v1_abc123XYZ").mock(side_effect=[
        httpx.Response(200, json={"id": "v1_abc123XYZ", "status": "in_progress"}),
        httpx.Response(200, json={"id": "v1_abc123XYZ", "status": "completed", "steps": [
            {"type": "user_input", "content": []},
            {"type": "model_output", "content": [{"type": "video", "mime_type": "video/mp4",
                                                  "data": base64.b64encode(clip).decode()}]}]})])
    a = both_keys.post("/api/content/video", json={"prompt": "chai being poured", "model": "fal-ai/ltx-2/text-to-video",
                                                   "duration": "6", "aspect_ratio": "9:16"}).json()
    assert a["status"] == "queued" and not leaks(str(a)) and not fal.called
    sent = json.loads(omni.calls[0].request.content)
    assert sent["model"] == "gemini-omni-1.2-flash" and sent["background"] is True
    assert sent["response_modalities"] == ["video"] and "generation_config" not in sent  # image_config fails live
    assert "Vertical 9:16 video, 6 seconds long." in sent["input"][0]["text"]
    assert both_keys.get(f"/api/content/video/{a['id']}").json()["status"] == "queued"
    done = both_keys.get(f"/api/content/video/{a['id']}").json()
    assert done["status"] == "done" and done["url"].startswith("/api/files/") and not leaks(str(done))


def test_video_falls_back_to_fal_when_omni_refuses(both_keys, mock_http):
    fal = _fal_video(mock_http)
    mock_http.post(OMNI).respond(429, json={"error": {"message": "quota"}})
    r = both_keys.post("/api/content/video", json={"prompt": "chai being poured", "model": "fal-ai/ltx-2/text-to-video",
                                                   "duration": "6"})
    assert r.status_code == 200, r.text
    assert fal.called


def test_video_engine_fal_keeps_fal_first(both_keys, mock_http, monkeypatch):
    monkeypatch.setenv("VIDEO_ENGINE", "fal")
    fal = _fal_video(mock_http)
    omni = mock_http.post(OMNI).respond(json={"id": "v1_abc123XYZ"})
    r = both_keys.post("/api/content/video", json={"prompt": "chai being poured", "model": "fal-ai/ltx-2/text-to-video",
                                                   "duration": "6"})
    assert r.status_code == 200, r.text
    assert fal.called and not omni.called


def test_nano_banana_failure_tries_the_lite_image_model_before_fal(both_keys, mock_http, monkeypatch):
    monkeypatch.setenv("GOOGLE_PICTURE_MODEL", "")
    nb = mock_http.post(GEMINI_IMG_URL).respond(503, json={"error": {"message": "overloaded"}})
    lite = mock_http.post(f"{G}/models/gemini-3.1-flash-lite-image:generateContent").respond(json=gemini_answer())
    fal = mock_http.post(SCHNELL).respond(json={"images": [{"url": "https://cdn.fal/1.png"}]})
    r = both_keys.post("/api/content/image", json={"prompt": "a cat", "smart_prompt": False})
    assert r.status_code == 200, r.text
    assert nb.called and lite.called and not fal.called


# ---- spot edits and new sizes on Google when there's no studio key (2026-11-27) ----------------------------------
@pytest.fixture
def google_only(auth_client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g-platform-key")
    monkeypatch.delenv("FAL_KEY", raising=False)
    return auth_client


def test_spot_edit_goes_to_google_and_keeps_the_rest_of_the_picture(google_only, mock_http):
    a = _picture(google_only, mock_http)
    gemini = mock_http.post(GEMINI_IMG_URL).respond(json=gemini_answer(color=(250, 250, 250), size=(64, 64)))
    free = mock_http.get(url__startswith=POLL).respond(500)
    r = google_only.post(f"/api/content/image/{a['id']}/edit",
                         json={"pins": [{"x": 0.25, "y": 0.25, "r": 0.1, "text": "add a white lamp"}]})
    assert r.status_code == 200, r.text
    assert gemini.called and not free.called
    assert "add a white lamp" in gemini.calls[0].request.read().decode()
    e = r.json()
    assert e["params"]["edit_engine"] == "AIMVA Studio edit" and not leaks(str(e)) and "flux" not in str(e).lower()
    img = Image.open(io.BytesIO(google_only.get(e["url"]).content)).convert("RGB")
    assert img.getpixel((16, 16))[0] > 150  # the commented spot changed
    assert img.getpixel((60, 60)) == (20, 40, 200)  # far from the comment: untouched


def test_spot_edit_falls_back_to_the_free_engine_when_google_fails(google_only, mock_http):
    a = _picture(google_only, mock_http)
    mock_http.post(GEMINI_IMG_URL).respond(500)
    free = mock_http.get(url__startswith=POLL).respond(200, content=png((250, 250, 250)), headers={"content-type": "image/png"})
    r = google_only.post(f"/api/content/image/{a['id']}/edit",
                         json={"pins": [{"x": 0.5, "y": 0.5, "r": 0.1, "text": "add a white lamp"}]})
    assert r.status_code == 200, r.text
    assert free.called and "flux" not in str(r.json()).lower()


def test_extend_goes_to_google(google_only, mock_http):
    a = _picture(google_only, mock_http)
    gemini = mock_http.post(GEMINI_IMG_URL).respond(json=gemini_answer(color=(250, 250, 250), size=(36, 64)))
    free = mock_http.get(url__startswith=POLL).respond(500)
    r = google_only.post(f"/api/content/image/{a['id']}/extend", json={"size": "9:16"})
    assert r.status_code == 200, r.text
    assert gemini.called and not free.called and r.json()["params"]["edit_engine"] == "AIMVA Studio edit"


def test_reference_with_typeset_words_sends_the_plain_picture(google_only, mock_http):
    mock_http.post(IMAGEN_URL).respond(json=imagen_answer(color=(20, 40, 200)))
    r = google_only.post("/api/content/image", json={"prompt": "poster saying 'Diwali Sale'", "size": "1:1", "smart_prompt": False})
    a = r.json()[0]
    assert a["params"].get("text_layers"), a  # words were typeset on top
    gemini = mock_http.post(GEMINI_IMG_URL).respond(json=gemini_answer())
    r = google_only.post("/api/content/image", json={"prompt": "same poster at the beach", "reference": f"asset:{a['id']}",
                                                     "smart_prompt": False})
    assert r.status_code == 200, r.text
    sent = json.loads(gemini.calls[0].request.content)["contents"][0]["parts"][1]["inlineData"]["data"]
    plain = Image.open(io.BytesIO(base64.b64decode(sent))).convert("RGB")
    assert plain.getpixel((32, 58)) == (20, 40, 200)  # no white text band copied into the reference


def test_reference_guides_the_look_but_its_words_are_not_copied(google_only, mock_http):
    """A reference someone uploaded can have words baked into its pixels: the model is told not to copy them."""
    from app import google_media
    mock_http.post(IMAGEN_URL).respond(json=imagen_answer(color=(20, 40, 200)))
    a = google_only.post("/api/content/image", json={"prompt": "a cup of chai", "size": "1:1", "smart_prompt": False}).json()[0]
    gemini = mock_http.post(GEMINI_IMG_URL).respond(json=gemini_answer())
    google_only.post("/api/content/image", json={"prompt": "same cup at the beach", "reference": f"asset:{a['id']}",
                                                 "smart_prompt": False})
    text = json.loads(gemini.calls[0].request.content)["contents"][0]["parts"][0]["text"]
    assert google_media.REFERENCE_RULE in text and "same cup at the beach" in text


def test_edits_are_not_told_to_drop_words(google_only, mock_http):
    from app import google_media
    a = _picture(google_only, mock_http)
    gemini = mock_http.post(GEMINI_IMG_URL).respond(json=gemini_answer(size=(64, 64)))
    r = google_only.post(f"/api/content/image/{a['id']}/edit", json={"instruction": "make it night time"})
    text = json.loads(gemini.calls[0].request.content)["contents"][0]["parts"][0]["text"]
    assert google_media.REFERENCE_RULE not in text
    # The label says who did the work: never the free engine's "approximate" name (2026-11-27 live run).
    assert r.json()["params"]["edit_engine"] == "AIMVA Studio edit" and "approximate" not in str(r.json()).lower()


def test_videos_screen_is_on_with_only_the_google_key(google_only):
    """No studio key: the Videos screen must still open, because Google's video model makes the clip."""
    opts = google_only.get("/api/providers/options?kind=video").json()
    assert any(o["available"] for o in opts) and not leaks(str(opts))
    assert google_only.get("/api/capabilities").json()["video"] is True
    assert all(m["available"] for m in google_only.get("/api/content/models").json()["video"])


def test_videos_screen_stays_off_without_any_video_engine(auth_client, monkeypatch):
    monkeypatch.delenv("FAL_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    opts = auth_client.get("/api/providers/options?kind=video").json()
    assert not any(o["available"] for o in opts)
