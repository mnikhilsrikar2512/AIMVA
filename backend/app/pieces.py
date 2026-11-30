"""Pieces: tap a part of a picture (a person, product, logo, words drawn into it), pick it up, move it, resize it, flip it
or leave it out, and AI paints in the gap it leaves (owner, 2026-11-30: "like Adobe, where we can edit anything").

Lift = select the thing + paint the picture without it (the "plate"). Place = put the cut-out back on the plate where the
owner dropped it. Placing is plain compositing, so it is instant, free and never changes anything else."""
import io
from typing import Optional

from PIL import Image, ImageChops, ImageFilter, ImageOps

from .image_edit import EditFailed, grow

MIN_SHARE, MAX_SHARE = 0.002, 0.7  # a piece is at least a speck and never most of the picture


def full_mask(size, box, mask_png: Optional[bytes]) -> Image.Image:
    """The segmenter's box mask, laid into a mask the size of the picture. No mask: an ellipse in the box."""
    W, H = size
    x0, y0, x1, y1 = int(box[0] * W), int(box[1] * H), max(int(box[0] * W) + 1, int(box[2] * W)), max(int(box[1] * H) + 1, int(box[3] * H))
    out = Image.new("L", size, 0)
    part = None
    if mask_png:
        try:
            part = Image.open(io.BytesIO(mask_png)).convert("L").resize((x1 - x0, y1 - y0), Image.BILINEAR)
            part = part.point(lambda v: 255 if v > 127 else 0)
        except (OSError, ValueError):
            part = None
    if part is None:
        from PIL import ImageDraw
        part = Image.new("L", (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(part).ellipse((0, 0, x1 - x0 - 1, y1 - y0 - 1), fill=255)
    out.paste(part, (x0, y0))
    return out


def share(mask: Image.Image) -> float:
    return sum(mask.histogram()[128:]) / float(mask.size[0] * mask.size[1])


def changed_near(original: Image.Image, plate: Image.Image, near: Image.Image) -> Image.Image:
    """Where the plate differs from the picture, close to the tap: the thing that was painted out, when no segmenter could
    say what it was."""
    diff = ImageChops.difference(original.filter(ImageFilter.GaussianBlur(2)), plate.filter(ImageFilter.GaussianBlur(2)))
    r, g, b = diff.split()
    changed = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > 26 else 0).filter(ImageFilter.MedianFilter(5))
    return ImageChops.multiply(changed, near)


def checked(mask: Image.Image) -> Image.Image:
    s = share(mask)
    if s < MIN_SHARE:
        raise EditFailed("Nothing to pick up there. Tap right on the person, product or words you want to move.", 422)
    if s > MAX_SHARE:
        raise EditFailed("That's most of the picture. Tap on one thing, like the product or the person.", 422)
    return mask


def cut(img: Image.Image, mask: Image.Image):
    """(cut-out RGBA cropped to the piece, box [x, y, w, h] as shares of the picture)."""
    soft = mask.filter(ImageFilter.GaussianBlur(max(0.6, min(img.size) / 900)))
    rgba = img.convert("RGBA")
    rgba.putalpha(soft)
    bbox = mask.getbbox()
    if not bbox:
        raise EditFailed("Nothing to pick up there. Tap right on the thing you want to move.", 422)
    W, H = img.size
    piece = rgba.crop(bbox)
    return piece, [bbox[0] / W, bbox[1] / H, (bbox[2] - bbox[0]) / W, (bbox[3] - bbox[1]) / H]


def gap_mask(mask: Image.Image) -> Image.Image:
    """A little wider than the piece, so no outline of it is left behind once it's painted out."""
    return grow(mask, max(4, min(mask.size) // 60))


def gap_filled(original: Image.Image, plate: Image.Image, mask: Image.Image) -> bool:
    """Self-check: the plate really lost the piece. If the hole still looks like the piece, the gap wasn't painted and
    moving it would leave a double."""
    inner = mask.filter(ImageFilter.MinFilter(5))
    if not inner.getbbox():
        inner = mask
    diff = ImageChops.difference(original, plate).convert("L").point(lambda v: 255 if v > 24 else 0)
    inner = inner.point(lambda v: 255 if v > 127 else 0)
    n = max(1, sum(inner.histogram()[128:]))
    return sum(ImageChops.multiply(diff, inner).histogram()[128:]) / n >= 0.25


def place(plate: Image.Image, piece: Image.Image, box, flip: bool = False) -> Image.Image:
    """Put the piece on the plate at box [x, y, w, h] (shares of the picture; x, y = top-left). Parts that hang off the
    edge are cut off, like dragging a layer past the canvas."""
    W, H = plate.size
    w, h = max(2, int(round(box[2] * W))), max(2, int(round(box[3] * H)))
    p = piece.convert("RGBA").resize((w, h), Image.LANCZOS)
    if flip:
        p = ImageOps.mirror(p)
    out = plate.convert("RGBA")
    layer = Image.new("RGBA", out.size, (0, 0, 0, 0))
    layer.paste(p, (int(round(box[0] * W)), int(round(box[1] * H))), p)
    return Image.alpha_composite(out, layer).convert("RGB")
