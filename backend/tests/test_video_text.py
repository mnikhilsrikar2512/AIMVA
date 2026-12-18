"""Words on videos are typeset by AIMVA over clean footage (app/video_text.py), never painted by the video model."""
import subprocess

import pytest

imageio_ffmpeg = pytest.importorskip("imageio_ffmpeg")


def _clip(tmp_path, seconds=3):
    out = tmp_path / "clip.mp4"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"testsrc=size=360x640:rate=12:duration={seconds}", "-pix_fmt", "yuv420p", str(out)], check=True)
    return out.read_bytes()


def test_typeset_sets_the_words_over_the_whole_clip(tmp_path):
    from app import video_text
    raw = _clip(tmp_path)
    out, layers = video_text.typeset(raw, "Glow Up Salon: Bridal makeup 20% off", "WhatsApp to book", ["#8B4A2B"], "salon")
    assert out[4:8] == b"ftyp" and out != raw
    texts = " ".join(l["text"] for l in layers)
    assert "20%" in texts and "WhatsApp to book" in texts


def test_typeset_keeps_the_plain_clip_when_there_is_nothing_to_set(tmp_path):
    from app import video_text
    assert video_text.typeset(_clip(tmp_path), "", "") is None
    assert video_text.typeset(b"not a video", "Hello", "Book now") is None


def test_finished_video_gets_its_words_once(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from app.routers import content
    raw = _clip(tmp_path)
    saved = []
    monkeypatch.setattr(content, "_asset_bytes", lambda a: raw)
    monkeypatch.setattr(content, "save_media", lambda uid, data, kind: saved.append(data) or f"u/{len(saved)}.mp4")
    a = SimpleNamespace(status="done", url="/api/files/u/plain.mp4", user_id=1,
                        params={"words_plan": {"words": "Bridal makeup 20% off", "button": "WhatsApp to book"}})
    assert content._video_with_words(None, a) is True
    assert a.url == "/api/files/u/1.mp4" and a.params["text_plain_url"] == "/api/files/u/plain.mp4"
    assert content._video_with_words(None, a) is False and len(saved) == 1  # never twice


def test_video_rule_keeps_text_off_the_model():
    from app import house_rules
    rule = house_rules.rules("video")
    assert "no words" in rule and "AIMVA adds the text" in rule


def test_owner_changes_video_words_without_a_new_video(auth_client, db, tmp_path, monkeypatch):
    from app.models import Asset, User
    from app.routers import content
    raw = _clip(tmp_path)
    monkeypatch.setattr(content, "_asset_bytes", lambda a: raw)
    saved = []
    monkeypatch.setattr(content, "save_media", lambda uid, data, kind: saved.append(data) or f"u/{len(saved)}.mp4")
    uid = db.query(User).order_by(User.id.desc()).first().id
    a = Asset(user_id=uid, kind="video", prompt="salon reel", model="m", url="/api/files/u/plain.mp4", status="done",
              params={"words_plan": {"words": "Old words", "button": ""}})
    db.add(a); db.commit()
    r = auth_client.post(f"/api/content/video/{a.id}/words", json={"words": "Bridal makeup 20% off", "button": "WhatsApp to book"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["url"] == "/api/files/u/1.mp4" and body["params"]["words_plan"]["words"] == "Bridal makeup 20% off"
    r = auth_client.post(f"/api/content/video/{a.id}/words", json={"words": "", "button": ""})
    assert r.json()["url"] == "/api/files/u/plain.mp4" and len(saved) == 1
