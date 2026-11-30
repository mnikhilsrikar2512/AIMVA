"""Pieces (2026-11-30, owner: "edit like Adobe"): tap a thing in a picture, pick it up, move/resize/flip it or leave it
out; the gap is painted in, and the product checks the gap really is filled before it shows anything."""
from PIL import Image

from app import google_media
from app import pieces as PC
from app import text_layers as TL
from app.routers import content as C

from .test_image_edit import make_image, pixel

BOX = [0.25, 0.25, 0.5, 0.5]  # x0, y0, x1, y1


def _engines(monkeypatch, fill=(0, 200, 0), segment=True):
    monkeypatch.setattr(google_media, "primary_key", lambda: "k")
    monkeypatch.setattr(C, "_fal_key", lambda db, user: "")
    monkeypatch.setattr(google_media, "segment", lambda k, png, x, y: {"box": BOX, "mask": None, "label": "bottle"} if segment else None)

    def paint(img, pins, prompt, masks):
        out = img.copy()
        W, H = img.size
        if fill:
            out.paste(fill, (int(BOX[0] * W) - 4, int(BOX[1] * H) - 4, int(BOX[2] * W) + 4, int(BOX[3] * H) + 4))
        return out
    monkeypatch.setattr(C, "_google_spot_edit", paint)


def test_pick_up_move_and_drop(auth_client, mock_http, monkeypatch):
    a = make_image(auth_client, mock_http)
    _engines(monkeypatch)
    r = auth_client.post(f"/api/content/image/{a['id']}/lift", json={"x": 0.37, "y": 0.37})
    assert r.status_code == 200, r.text
    lift = r.json()
    assert lift["label"] == "bottle" and abs(lift["box"][0] - 0.25) < 0.02
    # the gap is painted, the piece is the old pixels with a see-through outside
    assert pixel(auth_client, lift["plate"], (96, 96)) == (0, 200, 0)
    piece = auth_client.get(lift["piece"])
    assert piece.status_code == 200
    r = auth_client.post(f"/api/content/image/{a['id']}/place", json={"piece": lift["piece"], "plate": lift["plate"],
                         "x": 0.6, "y": 0.6, "w": 0.3, "h": 0.3, "label": "bottle"})
    assert r.status_code == 200, r.text
    v = r.json()
    assert pixel(auth_client, v["url"], (96, 96)) == (0, 200, 0)  # where it was: filled in
    assert pixel(auth_client, v["url"], (190, 190)) == (20, 40, 200)  # where it was dropped: the piece


def test_leave_it_out_and_self_checks(auth_client, mock_http, monkeypatch):
    a = make_image(auth_client, mock_http)
    _engines(monkeypatch, fill=None)  # the gap wasn't painted: moving it would leave a copy, so nothing is shown
    r = auth_client.post(f"/api/content/image/{a['id']}/lift", json={"x": 0.37, "y": 0.37})
    assert r.status_code == 422 and "nothing was changed" in r.json()["detail"]
    _engines(monkeypatch)
    lift = auth_client.post(f"/api/content/image/{a['id']}/lift", json={"x": 0.37, "y": 0.37}).json()
    off = {"piece": lift["piece"], "plate": lift["plate"], "x": 0.97, "y": 0.97, "w": 0.3, "h": 0.3}
    r = auth_client.post(f"/api/content/image/{a['id']}/place", json=off)
    assert r.status_code == 422 and "off the picture" in r.json()["detail"]
    r = auth_client.post(f"/api/content/image/{a['id']}/place", json={**off, "keep": False})
    assert r.status_code == 200 and pixel(auth_client, r.json()["url"], (96, 96)) == (0, 200, 0)


def test_someone_elses_piece_is_refused(auth_client, mock_http, monkeypatch):
    a = make_image(auth_client, mock_http)
    bad = "/api/files/999999/generated/" + "a" * 32 + ".png"
    r = auth_client.post(f"/api/content/image/{a['id']}/place", json={"piece": bad, "plate": bad, "x": 0, "y": 0, "w": .2, "h": .2})
    assert r.status_code == 404


def test_tap_on_nothing_or_everything_is_refused_calmly():
    tiny = PC.full_mask((200, 200), [0.5, 0.5, 0.505, 0.505], None)
    huge = PC.full_mask((200, 200), [0, 0, 1, 1], None)
    for m in (tiny, huge):
        try:
            PC.checked(m)
            raise AssertionError("should refuse")
        except PC.EditFailed as e:
            assert e.status == 422


def test_typefaces_change_the_letters():
    img = Image.new("RGB", (400, 200), (0, 0, 0))
    shots = {f: TL.render(img, [{"text": "Diwali Sale", "size": 0.1, "face": f}]).tobytes() for f in ("clean", "elegant", "strong", "friendly", "hand")}
    assert len(set(shots.values())) == 5
    # Indian scripts keep Noto whatever face is picked, so they stay shaped right
    assert TL.font("Devanagari", 40, "bold", "strong").path.endswith("NotoSansDevanagari.ttf")


def test_a_letter_the_typeface_lacks_falls_back_instead_of_a_box():
    assert TL._face_for("₹999", "elegant") == "clean" and TL._face_for("Sale", "elegant") == "elegant"
