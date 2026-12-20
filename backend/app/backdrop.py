"""A product or person on a clean backdrop in the brand's colours, cut out on our own server (rembg, MIT).

The cut-out runs locally, so it's free and needs no studio key. The model (ISNet general use, about 170 MB) downloads
once on first use, into U2NET_HOME (the Docker image fetches it at build time). The subject's own pixels are kept
exactly; only what's behind it changes.
"""
import logging
import re
from functools import lru_cache
from typing import List, Optional

from PIL import Image, ImageChops, ImageDraw, ImageFilter

log = logging.getLogger("aimva.backdrop")
MODEL = "isnet-general-use"
CLEAN = re.compile(r"\b(?:clean|plain|white|studio|simple|solid|brand(?:ed)?|minimal|neutral|blank)\b", re.I)


def available() -> bool:
    try:
        import rembg  # noqa: F401
        return True
    except ImportError:
        return False


def model_ready() -> bool:
    """True when the cut-out model is already on disk (the Docker image ships it), so using it never starts a
    170 MB download in the middle of a request."""
    try:
        from rembg.sessions.dis_general_use import DisSession
        return DisSession.resolve_existing(f"{MODEL}.onnx") is not None
    except Exception:  # noqa: BLE001 - rembg missing or changed: treat as not ready
        return False


@lru_cache(maxsize=1)
def _session():
    from rembg import new_session
    return new_session(MODEL)


def subject_mask(img: Image.Image) -> Image.Image:
    """An L mask of the main subject (255 = subject), the same size as the image."""
    from rembg import remove
    mask = remove(img.convert("RGB"), session=_session(), only_mask=True)
    return mask.convert("L").resize(img.size)


def _tint(rgb: tuple, white: float) -> tuple:
    return tuple(int(c + (255 - c) * white) for c in rgb)


def clean_backdrop(img: Image.Image, colors: Optional[List[str]] = None, mask: Optional[Image.Image] = None) -> Image.Image:
    """The subject, untouched, on a soft gradient in a light tint of the brand's first colour (warm paper when there
    is none), with a soft contact shadow so it stands on the backdrop instead of floating."""
    img = img.convert("RGB")
    W, H = img.size
    mask = mask if mask is not None else subject_mask(img)
    hexes = [c for c in colors or [] if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c)]
    base = tuple(int(hexes[0][i:i + 2], 16) for i in (1, 3, 5)) if hexes else (214, 196, 170)
    top, bottom = _tint(base, 0.9), _tint(base, 0.72)
    grad = Image.new("RGB", (1, H))
    for y in range(H):
        t = y / max(1, H - 1)
        grad.putpixel((0, y), tuple(int(a + (b - a) * t) for a, b in zip(top, bottom)))
    out = grad.resize((W, H))
    box = mask.point(lambda v: 255 if v > 128 else 0).getbbox()
    if box:  # a soft oval shadow under the subject's base
        x0, _, x1, y1 = box
        shadow = Image.new("L", (W, H), 0)
        sw, sh = (x1 - x0) * 0.42, max(6, H * 0.025)
        cx = (x0 + x1) / 2
        ImageDraw.Draw(shadow).ellipse((cx - sw, y1 - sh, cx + sw, y1 + sh), fill=110)
        shadow = shadow.filter(ImageFilter.GaussianBlur(max(4, W * 0.02)))
        out = Image.composite(Image.new("RGB", (W, H), _tint(base, 0.2) if hexes else (60, 50, 40)), out, shadow)
    soft = ImageChops.multiply(mask, mask.filter(ImageFilter.GaussianBlur(1)))  # trims the halo at the edge
    return Image.composite(img, out, soft.point(lambda v: min(255, int(v * 1.15))))
