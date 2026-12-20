"""Many files in one prompt (owner 2026-12-20: "not restricted to 1 or 2 files"). Every attached picture guides a
new picture or video, every document briefs the page, and each model gets no more pictures than it takes.

Google calls are mocked with respx; no real model is reached.
"""
import json

import pytest

from tests.test_google_pictures import G, GEMINI_IMG_URL, IMAGEN_URL, gemini_answer, imagen_answer, png

OMNI = f"{G}/interactions"


@pytest.fixture(autouse=True)
def imagen_configured(monkeypatch):
    monkeypatch.setenv("GOOGLE_PICTURE_MODEL", "imagen-4.0-fast-generate-001")


@pytest.fixture
def google_only(auth_client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "g-platform-key")
    monkeypatch.delenv("FAL_KEY", raising=False)
    return auth_client


def _upload(client, n, color0=10):
    return [client.post("/api/references", files={"file": (f"r{i}.png", png((color0 + i * 20, 80, 40)), "image/png")}).json()
            for i in range(n)]


def _pictures_sent(call):
    return [p for p in json.loads(call.request.content)["contents"][0]["parts"] if "inlineData" in p]


def test_every_attached_picture_guides_the_new_picture(google_only, mock_http):
    from app import google_media
    refs = _upload(google_only, 4)
    mock_http.post(IMAGEN_URL).respond(json=imagen_answer())
    gemini = mock_http.post(GEMINI_IMG_URL).respond(json=gemini_answer())
    r = google_only.post("/api/content/image", json={"prompt": "all four products on one table", "smart_prompt": False,
                                                     "reference": refs[0]["ref"], "references": [x["ref"] for x in refs[1:]]})
    assert r.status_code == 200, r.text
    assert len(_pictures_sent(gemini.calls[0])) == 4
    text = json.loads(gemini.calls[0].request.content)["contents"][0]["parts"][0]["text"]
    assert google_media.REFERENCES_RULE in text  # plural rule: words on any of them are not copied


def test_the_same_file_twice_counts_once(google_only, mock_http):
    refs = _upload(google_only, 2)
    gemini = mock_http.post(GEMINI_IMG_URL).respond(json=gemini_answer())
    r = google_only.post("/api/content/image", json={"prompt": "the two side by side", "smart_prompt": False,
                                                     "reference": refs[0]["ref"], "references": [refs[0]["ref"], refs[1]["ref"]]})
    assert r.status_code == 200, r.text
    assert len(_pictures_sent(gemini.calls[0])) == 2


def test_a_model_that_takes_three_gets_three(google_only, mock_http, monkeypatch):
    monkeypatch.setenv("GOOGLE_IMAGE_MODEL", "gemini-2.5-flash-image")
    refs = _upload(google_only, 5)
    gemini = mock_http.post(f"{G}/models/gemini-2.5-flash-image:generateContent").respond(json=gemini_answer())
    r = google_only.post("/api/content/image", json={"prompt": "a flat lay of these", "smart_prompt": False,
                                                     "reference": refs[0]["ref"], "references": [x["ref"] for x in refs[1:]]})
    assert r.status_code == 200, r.text
    assert len(_pictures_sent(gemini.calls[0])) == 3  # quietly cut, never an error


def test_more_than_ten_files_in_one_prompt_is_refused(google_only):
    r = google_only.post("/api/content/image", json={"prompt": "x" * 5, "references": [f"ref:{i}" for i in range(11)]})
    assert r.status_code == 422


def test_video_opens_on_the_first_picture_and_is_shown_the_rest(google_only, mock_http):
    refs = _upload(google_only, 3)
    omni = mock_http.post(OMNI).respond(json={"id": "v1_abc123XYZ", "status": "in_progress"})
    a = google_only.post("/api/content/video", json={"prompt": "our café, morning rush", "duration": "6",
                                                     "start_ref": refs[0]["ref"], "refs": [x["ref"] for x in refs[1:]]})
    assert a.status_code == 200, a.text
    sent = json.loads(omni.calls[0].request.content)["input"]
    assert sum(1 for p in sent if p["type"] == "image") == 3
    assert "opening frame" in sent[0]["text"] and "other attached pictures" in sent[0]["text"]


def test_page_reads_every_document_and_uses_every_photo(google_only):
    from app.agents.launch import LaunchIn, _docs, _gallery
    body = LaunchIn(description="Glow Salon in Kondapur", reference_id=4, reference_ids=[4, 7, 9],
                    image="ref:1", gallery=["ref:1", "ref:2", "ref:3", "ref:2", "javascript:alert(1)"])
    assert _docs(body) == [4, 7, 9]
    assert _gallery(body) == ["ref:2", "ref:3"]  # hero left out, repeats and bad links dropped
