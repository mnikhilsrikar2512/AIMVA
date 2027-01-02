"""Pictures from outside: only the common kinds are opened, so flaws in the decoders for rare formats can't be reached."""
import io

import pytest
from fastapi import HTTPException
from PIL import Image

from app import image_edit as IE
from app.brand import BadImage, read_image, save_media
from app.routers.references import classify
from app.routers.share import kind_of

RARE = ["BMP", "TIFF", "ICO", "PPM", "TGA", "PCX"]


def picture(fmt):
    out = io.BytesIO()
    Image.new("RGB", (32, 32), "#0F282F").save(out, fmt)
    return out.getvalue()


@pytest.mark.parametrize("fmt", RARE)
def test_rare_formats_are_refused_before_their_decoder_runs(fmt, monkeypatch):
    data = picture(fmt)
    _, accept = Image.OPEN[fmt]

    def decoder(*_):
        pytest.fail(f"the {fmt} decoder ran")

    monkeypatch.setitem(Image.OPEN, fmt, (decoder, accept))
    with pytest.raises(BadImage):
        read_image(data)
    with pytest.raises(BadImage):
        save_media(1, data)
    with pytest.raises(IE.EditFailed):
        IE.open_rgb(data)
    assert IE.as_mask(data, (32, 32)) is None
    for check in (classify, kind_of):
        with pytest.raises(HTTPException) as refused:
            check(f"photo.{fmt.lower()}", data)
        assert refused.value.status_code == 400


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_common_formats_still_open(fmt):
    data = picture(fmt)
    assert read_image(data).format == fmt
    assert IE.open_rgb(data).size == (32, 32)
    assert classify(f"photo.{fmt.lower()}", data)["kind"] == "image"
    assert kind_of(f"photo.{fmt.lower()}", data)[0] == f"image/{fmt.lower()}"


def test_gif_opens_for_files_but_not_as_a_logo():
    data = picture("GIF")
    assert classify("a.gif", data)["ext"] == "gif" and kind_of("a.gif", data)[1] == "gif"
    with pytest.raises(BadImage):
        read_image(data)
