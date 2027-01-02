"""Text layers: headlines, prices and buttons typeset by AIMVA on top of an image, never drawn by the image model.

Image models garble lettering, especially prices and Indian scripts. Here the words are real font glyphs, so they're
always spelled right. Each layer is stored with the version it made (params.text_layers) together with the image it
was drawn on (params.text_base), so the user can reopen the text and change it without stacking copies.

Fonts: Inter for Latin text (app/fonts/Inter.ttf) and Noto Sans for Indian scripts (app/fonts/noto/, SIL OFL).
The font is picked per word, so "₹499 ऑफ़र" mixes Inter and Noto Sans Devanagari on one line. Indian scripts need
Pillow's complex text layout (libraqm), which the standard Pillow wheels include.
"""
import colorsys
import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageStat, features

log = logging.getLogger("aimva.text")

FONTS = Path(__file__).parent / "fonts"
LATIN = FONTS / "Inter.ttf"
# Unicode block -> Noto Sans font for that script.
SCRIPTS = [
    ((0x0900, 0x097F), "Devanagari"),  # Hindi, Marathi
    ((0x0980, 0x09FF), "Bengali"),
    ((0x0A00, 0x0A7F), "Gurmukhi"),    # Punjabi
    ((0x0A80, 0x0AFF), "Gujarati"),
    ((0x0B00, 0x0B7F), "Oriya"),       # Odia
    ((0x0B80, 0x0BFF), "Tamil"),
    ((0x0C00, 0x0C7F), "Telugu"),
    ((0x0C80, 0x0CFF), "Kannada"),
    ((0x0D00, 0x0D7F), "Malayalam"),
]
COLOURS = re.compile(r"^#[0-9a-fA-F]{6}$")
# The words that sell: prices, discounts and "free", picked out in the accent colour inside a headline.
PRICE = re.compile(r"^(?:₹|rs\.?|inr)\s?\d[\d,.]*(?:/-|k)?[!.,:]?$|^\d[\d,.]*(?:%|/-)\S*$|^(?:free|मुफ़्त|मुफ्त|ఉచితం|இலவசம்)[!.,]?$", re.I)
MAX_LAYERS = 8


def script_of(word: str) -> Optional[str]:
    for ch in word:
        cp = ord(ch)
        for (lo, hi), name in SCRIPTS:
            if lo <= cp <= hi:
                return name
    return None


def needs_complex_layout(text: str) -> bool:
    return any(script_of(w) for w in text.split())


WEIGHTS = {"regular": 400, "bold": 700, "black": 900}
# Typefaces the owner can pick (2026-11-30). Latin letters only: Indian scripts always use Noto so they stay shaped right.
FACES = {"elegant": {"*": "DMSerifDisplay-Regular.ttf"}, "strong": {"*": "Anton-Regular.ttf"},
         "friendly": {"regular": "Poppins-Regular.ttf", "bold": "Poppins-Bold.ttf", "black": "Poppins-Black.ttf"},
         "hand": {"regular": "Kalam-Regular.ttf", "bold": "Kalam-Bold.ttf", "black": "Kalam-Bold.ttf"}}


@lru_cache(maxsize=128)
def font(script: Optional[str], size: int, weight: str, face: str = "clean") -> ImageFont.FreeTypeFont:
    """weight is "regular", "bold" or "black" (older callers pass "Regular"/"Bold"); face is one of FACES or "clean"."""
    weight = weight.lower()
    files = FACES.get(face) if not script else None
    if files:
        try:
            return ImageFont.truetype(str(FONTS / (files.get(weight) or files.get("*") or files["bold"])), size)
        except OSError:
            log.warning("Font missing: %s", face)
    path = FONTS / "noto" / f"NotoSans{script}.ttf" if script else LATIN
    try:
        f = ImageFont.truetype(str(path), size)
    except OSError:
        log.warning("Font missing: %s", path)
        return ImageFont.load_default(size=size)
    wght = WEIGHTS.get(weight, 700)
    try:
        if script:
            f.set_variation_by_name({400: "Regular", 700: "Bold", 900: "Black"}[wght])
        else:  # Inter's display cut (optical size 32) is tighter and crisper at headline sizes
            f.set_variation_by_axes([32 if size >= 36 else 14, wght])
    except (OSError, ValueError, KeyError):
        pass
    return f


def _hex(c: str, fallback=(255, 255, 255)) -> tuple:
    if not isinstance(c, str) or not COLOURS.match(c):
        return fallback
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def _contrast(rgb: tuple) -> tuple:
    """Black or white, whichever reads better on this colour."""
    r, g, b = rgb
    return (20, 20, 20) if (0.299 * r + 0.587 * g + 0.114 * b) > 150 else (255, 255, 255)


@lru_cache(maxsize=2048)
def _has(face: str, ch: str) -> bool:
    """Whether this typeface draws ch (DM Serif has no ₹, 2026-11-30): a missing letter is drawn as the empty box."""
    f = font(None, 48, "bold", face)

    def ink(c):
        im = Image.new("L", (96, 96))
        ImageDraw.Draw(im).text((8, 8), c, font=f, fill=255)
        return im.tobytes()
    return ink(ch) != ink("\U0010FFFD")


def _face_for(word: str, face: str) -> str:
    return face if face == "clean" or all(_has(face, c) for c in word) else "clean"


def _words(text: str, size: int, weight: str, face: str = "clean"):
    return [(w, font(script_of(w), size, weight, _face_for(w, face))) for w in text.split()]


def _width(draw, words, space: float) -> float:
    return sum(draw.textlength(w, font=f) for w, f in words) + space * max(0, len(words) - 1)


def _lines(draw, text: str, size: int, weight: str, max_w: float, face: str = "clean") -> list:
    """Wrap by words; each line is a list of (word, font). Typed line breaks are kept."""
    out = []
    space = draw.textlength(" ", font=font(None, size, weight, face))
    for para in text.splitlines() or [""]:
        cur = []
        for item in _words(para, size, weight, face):
            trial = cur + [item]
            if cur and _width(draw, trial, space) > max_w:
                out.append(cur)
                cur = [item]
            else:
                cur = trial
        out.append(cur)
    return [line for line in out if line] or [[]]


def _weight(layer: dict) -> str:
    w = layer.get("weight")
    return w if w in WEIGHTS else "bold"


def _leading(weight: str) -> float:
    return 1.12 if weight == "black" else 1.25


def measure(W: int, text: str, size: float, weight: str = "bold", max_w: float = 0.88) -> tuple:
    """(block width, block height, lines as text) in pixels for this text at this size on an image W wide."""
    px = max(10, int(W * size))
    draw = ImageDraw.Draw(Image.new("RGBA", (8, 8)))
    space = draw.textlength(" ", font=font(None, px, weight))
    lines = _lines(draw, text, px, weight, W * max_w)
    return (max(_width(draw, l, space) for l in lines), int(px * _leading(weight)) * len(lines),
            [" ".join(w for w, _ in l) for l in lines])


def _scrim(base: Image.Image, cy: float, reach: float, sample: Optional[Image.Image] = None) -> Image.Image:
    """A soft gradient from the nearest top/bottom edge, tinted with the picture's own darkest tone in that area, so
    the words sit in the picture's light instead of on a pasted strip."""
    W, H = base.size
    from_top = cy < H / 2
    span = max(1, int(H * min(0.75, reach)))
    region = (sample or base).crop((0, 0, W, span) if from_top else (0, H - span, W, H)).convert("RGB").resize((32, 16))
    r, g, b = [int(sum(c) / len(c)) for c in zip(*region.getdata())]
    lum = max(1, 0.299 * r + 0.587 * g + 0.114 * b)
    k = min(1.0, 26 / lum)  # pull the area's average colour down to a deep shade of itself
    tint = (int(r * k), int(g * k), int(b * k))
    alpha = Image.new("L", (1, span))
    for i in range(span):
        t = i / span  # 0 at the edge, 1 where the scrim ends
        alpha.putpixel((0, i), int(205 * (1 - t) ** 1.6))
    alpha = alpha.resize((W, span))
    if not from_top:
        alpha = alpha.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    over = Image.new("RGBA", (W, span), tint + (0,))
    over.putalpha(alpha)
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    layer.paste(over, (0, 0 if from_top else H - span))
    return Image.alpha_composite(base, layer)


def render(img: Image.Image, layers: List[dict], overlay: bool = False) -> Image.Image:
    """Draw each layer on a copy of the image. Positions are fractions of the image (x, y = centre of the block);
    size is the letter height as a fraction of the image width. align lines the words up inside the block; scrim
    (0-0.75) lays a soft gradient from the nearest edge over that share of the height first. overlay=True returns
    only the words (and scrim) on a transparent canvas, tinted from the image, to lay over a video (app/video_text.py)."""
    if any(needs_complex_layout(l.get("text", "")) for l in layers) and not features.check("raqm"):
        log.warning("Pillow has no raqm: Indian-script text will render without proper shaping.")
    sample = img.convert("RGBA")
    base = Image.new("RGBA", sample.size, (0, 0, 0, 0)) if overlay else sample
    W, H = base.size
    for layer in layers[:MAX_LAYERS]:
        if float(layer.get("scrim") or 0) > 0:
            base = _scrim(base, float(layer.get("y", 0.5)) * H, float(layer["scrim"]), sample)
    for layer in layers[:MAX_LAYERS]:
        text = (layer.get("text") or "").strip()
        if not text:
            continue
        size = max(10, int(W * min(0.2, max(0.02, float(layer.get("size", 0.06))))))
        weight = _weight(layer)
        face = layer.get("face") if layer.get("face") in FACES else "clean"
        align = layer.get("align") if layer.get("align") in ("left", "right") else "center"
        colour = _hex(layer.get("color", "#ffffff"))
        accent = _hex(layer.get("accent"), None) if layer.get("accent") else None
        bg = layer.get("bg", "none")
        over = Image.new("RGBA", base.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(over)
        space = draw.textlength(" ", font=font(None, size, weight, face))
        lines = _lines(draw, text, size, weight, W * 0.88, face)
        line_h = int(size * _leading(weight))
        widths = [_width(draw, line, space) for line in lines]
        block_w, block_h = max(widths or [0]), line_h * len(lines)
        cx, cy = float(layer.get("x", 0.5)) * W, float(layer.get("y", 0.5)) * H
        top = max(0, min(H - block_h, cy - block_h / 2))
        left = max(0, min(W - block_w, cx - block_w / 2))
        pad = int(size * 0.45)
        if bg == "band":  # full-width soft band behind the text
            draw.rectangle((0, top - pad, W, top + block_h + pad), fill=(0, 0, 0, 140))
        elif bg == "pill":  # a button: filled with the colour, text in black or white, with a soft drop shadow
            px, py = size * 0.95, size * 0.5
            box = (left - px, top - py * 0.85, left + block_w + px, top + block_h + py * 0.55)
            radius = int((box[3] - box[1]) / 2)
            shade = Image.new("RGBA", base.size, (0, 0, 0, 0))
            ImageDraw.Draw(shade).rounded_rectangle((box[0], box[1] + size * 0.18, box[2], box[3] + size * 0.18), radius=radius,
                                                    fill=(0, 0, 0, 90))
            over = Image.alpha_composite(over, shade.filter(ImageFilter.GaussianBlur(max(2, size * 0.3))))
            draw = ImageDraw.Draw(over)
            draw.rounded_rectangle(box, radius=radius, fill=colour + (255,))
            colour = _contrast(colour)
        if bg == "none":  # a soft blurred shadow lifts the letters off busy areas without a visible box
            shade = Image.new("RGBA", base.size, (0, 0, 0, 0))
            sd = ImageDraw.Draw(shade)
            off = max(1, size // 24)
            for i, (line, lw) in enumerate(zip(lines, widths)):
                x = left + {"left": 0, "right": block_w - lw}.get(align, (block_w - lw) / 2)
                for word, f in line:
                    sd.text((x, top + i * line_h + off), word, font=f, fill=(0, 0, 0, 150))
                    x += sd.textlength(word, font=f) + space
            over = Image.alpha_composite(shade.filter(ImageFilter.GaussianBlur(max(1.5, size * 0.09))), over)
            draw = ImageDraw.Draw(over)
        for i, (line, lw) in enumerate(zip(lines, widths)):
            x = left + {"left": 0, "right": block_w - lw}.get(align, (block_w - lw) / 2)
            y = top + i * line_h
            for word, f in line:
                ink = accent if accent and PRICE.match(word) else colour
                draw.text((x, y), word, font=f, fill=ink + (255,))
                x += draw.textlength(word, font=f) + space
        base = Image.alpha_composite(base, over)
    return base if overlay else base.convert("RGB")


# ---- designed layouts: the words a new picture was asked to carry, set like an ad, not stuck on as a caption ----
_CTA = re.compile(r"^(?:book|call|order|shop|buy|visit|whats\s?app|message|dm|enquire|enroll|enrol|join|register|sign up|"
                  r"get|claim|reserve|try|apply|grab|walk in|learn|know|start|chat|download)\b.{0,22}$", re.I)
_SPLIT_CTA = re.compile(r"^(.*\S)\s*(?:[.!|–—]|\s-)\s*([^.!|–—]+?)[.!]?$")
_KICKER = re.compile(r"^([^:|–—]{2,32}?)\s*(?::|\||–|—|\s-\s)\s*(.{3,})$")
DEFAULT_ACCENT = "#F5A524"  # AIMVA marigold, when neither the brand nor the picture offers a strong colour


def split_words(words: str) -> dict:
    """{"kicker", "headline", "cta"} from one line of ad words: "Weekend special: 2 coffees for ₹199. Order now"
    -> kicker "Weekend special", headline "2 coffees for ₹199", cta "Order now"."""
    text = re.sub(r"\s+", " ", (words or "").strip())
    cta = None
    m = _SPLIT_CTA.match(text)
    if m and _CTA.match(m.group(2).strip()):
        text, cta = m.group(1).strip(" .!|-–—"), m.group(2).strip()
    kicker = None
    k = _KICKER.match(text)
    if k and len(k.group(1).split()) <= 4:
        kicker, text = k.group(1).strip(), k.group(2).strip()
    return {"kicker": kicker, "headline": text, "cta": cta}


def default_cta(context: str) -> str:
    """A button that fits the business, read from the prompt and brand name."""
    c = (context or "").lower()
    if re.search(r"caf[eé]|coffee|tea|chai|restaurant|food|biryani|pizza|bakery|cake|sweet|kitchen|dine|meal|thali|juice", c):
        return "Order now"
    if re.search(r"shop|store|boutique|fashion|saree|wear|jewel|sale\b|collection|retail|mart", c):
        return "Shop now"
    if re.search(r"course|class|coaching|tuition|academy|school|batch|learn|training|institute", c):
        return "Enrol now"
    if re.search(r"flat|apartment|villa|plot|property|real estate|homes?\b|realty", c):
        return "Enquire now"
    return "Book now"


def _accent(img: Image.Image, brand: Optional[List[str]]) -> str:
    """The brand's first colour when it is strong enough for a button, else the picture's most vivid colour."""
    for c in brand or []:
        rgb = _hex(c, None) if isinstance(c, str) else None
        if rgb and max(rgb) - min(rgb) > 40:
            return c.upper()
    small = img.convert("RGB").resize((64, 64)).quantize(12, method=Image.Quantize.MEDIANCUT).convert("RGB")
    best, score = None, 0.0
    for count, (r, g, b) in small.getcolors(64 * 64) or []:
        hi, lo = max(r, g, b), min(r, g, b)
        sat = (hi - lo) / hi if hi else 0
        if hi < 150 or sat < 0.6:  # muddy browns and greys make a dull button; marigold reads better
            continue
        s = sat * (hi / 255) * min(1.0, count / 60)
        if s > score:
            best, score = (r, g, b), s
    if not best:
        return DEFAULT_ACCENT
    h, s_, v = colorsys.rgb_to_hsv(*(c / 255 for c in best))
    r, g, b = colorsys.hsv_to_rgb(h, max(s_, 0.75), max(v, 0.88))  # the picture's hue, at button strength
    return "#%02X%02X%02X" % (int(r * 255), int(g * 255), int(b * 255))


def _readable(hex_colour: str) -> str:
    """The colour, lifted towards white until it reads on the dark scrim (a deep brand green becomes a light one)."""
    r, g, b = _hex(hex_colour, (245, 165, 36))
    while 0.299 * r + 0.587 * g + 0.114 * b < 150:
        r, g, b = (int(c + (255 - c) * 0.2) for c in (r, g, b))
    return "#%02X%02X%02X" % (r, g, b)


def _skin(img: Image.Image) -> Image.Image:
    """A 128x128 mask (255 = skin tone, YCrCb box that holds light to dark Indian skin), to keep words off faces."""
    y, cb, cr = img.convert("YCbCr").resize((128, 128)).split()
    keep = [y.point(lambda v: 255 if v > 50 else 0), cr.point(lambda v: 255 if 138 <= v <= 175 else 0),
            cb.point(lambda v: 255 if 82 <= v <= 128 else 0)]
    return ImageChops.multiply(ImageChops.multiply(keep[0], keep[1]), keep[2])


YUNET = Path(__file__).parent / "vision" / "face_detection_yunet_2023mar.onnx"  # OpenCV Zoo, MIT


def faces(img: Image.Image) -> Optional[List[tuple]]:
    """Face boxes as fractions of the image (x0, y0, x1, y1), from OpenCV's YuNet detector. None when the detector
    isn't available (the skin-tone check then stands in), [] when the picture has no faces."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return None
    try:
        small = img.convert("RGB")
        small.thumbnail((640, 640))
        w, h = small.size
        det = cv2.FaceDetectorYN.create(str(YUNET), "", (w, h), 0.6, 0.3, 50)
        _, found = det.detect(np.asarray(small)[:, :, ::-1].copy())
    except Exception:  # noqa: BLE001 - a detector failure never blocks a picture
        log.warning("face detection failed; using the skin-tone check", exc_info=True)
        return None
    out = []
    for f in found if found is not None else []:
        x, y, fw, fh = (float(v) for v in f[:4])
        pad = 0.35  # hair, chin and a little air around the face
        out.append((max(0, (x - fw * pad) / w), max(0, (y - fh * pad) / h),
                    min(1, (x + fw * (1 + pad)) / w), min(1, (y + fh * (1 + pad)) / h)))
    return out


def _overlap(box: tuple, found: List[tuple]) -> float:
    """Share of the box (fractions) covered by face boxes."""
    x0, y0, x1, y1 = box
    area = max(1e-6, (x1 - x0) * (y1 - y0))
    return min(1.0, sum(max(0, min(x1, a1) - max(x0, a0)) * max(0, min(y1, b1) - max(y0, b0)) for a0, b0, a1, b1 in found) / area)


GRID = 96  # the picture is judged on a 96x96 grid: fine enough for a headline's footprint, quick on any server


def _face_boxes(found: Optional[List[tuple]]) -> List[tuple]:
    """Each face grown to the whole head (hair above, ears beside), plus the shoulders and chest below it, where
    hands, cups and phones usually are. Fractions of the picture, (x0, y0, x1, y1, weight)."""
    out = []
    for x0, y0, x1, y1 in found or []:
        fw, fh = x1 - x0, y1 - y0
        out.append((max(0, x0 - fw * 0.15), max(0, y0 - fh * 0.35), min(1, x1 + fw * 0.15), min(1, y1 + fh * 0.1), 1.0))
        out.append((max(0, x0 - fw * 0.8), min(1, y1), min(1, x1 + fw * 0.8), min(1, y1 + fh * 2.2), 0.65))
    return out


_MAPS: dict = {}  # the last few pictures' maps: design(), free_corner() and calm_side() look at the same picture


def _cut_out(img: Image.Image):
    """The main subject(s) as a GRID x GRID 0-1 map from the server's cut-out model (ISNet, app/backdrop.py): the
    product, the people with their hands and what they hold. None when the model isn't on this server."""
    from . import backdrop
    if not backdrop.model_ready():
        return None
    try:
        import numpy as np
        small = img.convert("RGB")
        small.thumbnail((640, 640))
        mask = backdrop.subject_mask(small).resize((GRID, GRID), Image.Resampling.BOX)
        return np.asarray(mask.filter(ImageFilter.MaxFilter(3))).astype("float32") / 255
    except Exception:  # noqa: BLE001 - a cut-out failure never blocks a picture
        log.warning("subject cut-out failed; placing words by the picture's detail alone", exc_info=True)
        return None


def subject_map(img: Image.Image):
    """A GRID x GRID map (0-1) of what matters in the picture: the product, the people, their props. The cut-out
    model finds the main subjects; faces (grown to whole heads, with the hands and chest below) always count; and
    what stands out by colour, what the eye jumps to (spectral residual) and crisp detail catch the props the
    cut-out leaves out. Words go where this map is low. None if numpy/OpenCV are missing."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return None
    thumb = img.convert("RGB").resize((24, 24))
    key = (img.size, thumb.tobytes())
    if key in _MAPS:
        return _MAPS[key]
    rgb = np.asarray(img.convert("RGB").resize((GRID * 2, GRID * 2), Image.Resampling.BILINEAR))
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB).astype(np.float32)
    small = cv2.resize(lab, (GRID, GRID), interpolation=cv2.INTER_AREA)

    def norm(a):
        hi = float(np.percentile(a, 99))
        return np.clip(a / hi, 0, 1) if hi > 1e-6 else np.zeros_like(a)

    # Colour that stands out: far from the picture's average and from its border (the usual backdrop).
    soft = cv2.GaussianBlur(small, (0, 0), 1.2)
    ring = np.concatenate([small[:4].reshape(-1, 3), small[-4:].reshape(-1, 3), small[:, :4].reshape(-1, 3), small[:, -4:].reshape(-1, 3)])
    colour = np.minimum(np.linalg.norm(soft - small.reshape(-1, 3).mean(0), axis=2),
                        np.linalg.norm(soft - np.median(ring, 0), axis=2) * 1.3)
    # Where the eye goes first (Hou & Zhang's spectral residual on the lightness).
    grey = cv2.resize(lab[:, :, 0], (64, 64), interpolation=cv2.INTER_AREA)
    f = np.fft.fft2(grey)
    amp = np.log(np.abs(f) + 1e-6)
    pop = np.abs(np.fft.ifft2(np.exp(amp - cv2.blur(amp, (3, 3)) + 1j * np.angle(f)))) ** 2
    pop = cv2.resize(cv2.GaussianBlur(pop.astype(np.float32), (0, 0), 2.5), (GRID, GRID))
    # Fine detail: crisp, in-focus things (the subject), not the soft backdrop.
    edges = cv2.Canny(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), 60, 160).astype(np.float32)
    detail = cv2.resize(cv2.GaussianBlur(edges, (0, 0), 3), (GRID, GRID), interpolation=cv2.INTER_AREA)
    m = 0.4 * norm(colour) + 0.3 * norm(pop) + 0.3 * norm(detail)
    m = norm(cv2.GaussianBlur(m.astype(np.float32), (0, 0), 2.0))
    # Pictures are made with the subject towards the middle: a gentle lean, never a rule.
    yy, xx = np.mgrid[0:GRID, 0:GRID] / (GRID - 1) - 0.5
    m = m * (0.7 + 0.3 * np.exp(-(xx ** 2 + yy ** 2) / 0.18))
    cut = _cut_out(img)
    if cut is not None:  # the subjects decide; the rest only nudges between equally clear spots
        m = np.maximum(cut, 0.45 * m)
    found = faces(img)
    if found is None and cut is None:  # no detector: skin tone stands in, more softly (wood and walls can look like skin)
        skin = np.asarray(_skin(img).resize((GRID, GRID))).astype(np.float32) / 255
        m = np.maximum(m, 0.7 * cv2.GaussianBlur(skin, (0, 0), 1.5))
    for x0, y0, x1, y1, w in _face_boxes(found):
        a, b, c, d = int(x0 * GRID), int(y0 * GRID), int(np.ceil(x1 * GRID)), int(np.ceil(y1 * GRID))
        m[b:d, a:c] = np.maximum(m[b:d, a:c], w)
    m = np.clip(m, 0, 1)
    if len(_MAPS) >= 4:
        _MAPS.pop(next(iter(_MAPS)))
    _MAPS[key] = m
    return m


def hidden_share(img_or_map, boxes: List[tuple]) -> float:
    """Share of what matters in the picture (subject_map) that these boxes (fractions x0, y0, x1, y1) cover. The
    self-check for a layout: 0 = nothing important under the words."""
    import numpy as np
    m = subject_map(img_or_map) if isinstance(img_or_map, Image.Image) else img_or_map
    if m is None:
        return 0.0
    mask = np.zeros_like(m, dtype=bool)
    for x0, y0, x1, y1 in boxes:
        mask[max(0, int(y0 * GRID)):int(np.ceil(y1 * GRID)), max(0, int(x0 * GRID)):int(np.ceil(x1 * GRID))] = True
    key = m ** 2  # what clearly matters counts far more than a busy backdrop
    return float(key[mask].sum() / max(1e-6, key.sum()))


def _clash(m, boxes: List[tuple]) -> float:
    """Share of the boxes' own area that sits on a clear subject (a head, a hand, the product). Unlike hidden_share
    it doesn't shrink when the subject is big, so words never just graze a head because the people fill the frame."""
    import numpy as np
    area = hit = 0
    for x0, y0, x1, y1 in boxes:
        cell = m[max(0, int(y0 * GRID)):int(np.ceil(y1 * GRID)), max(0, int(x0 * GRID)):int(np.ceil(x1 * GRID))]
        area += cell.size
        hit += int((cell > 0.6).sum())
    return hit / max(1, area)


def _corner_cost(img: Image.Image) -> List[tuple]:
    """The old corner check (detail + skin + faces), used when numpy/OpenCV aren't installed."""
    edges = img.convert("L").resize((128, 128)).filter(ImageFilter.FIND_EDGES)
    skin = _skin(img)
    found = faces(img)
    band, col = int(128 * 0.4), int(128 * 0.62)
    out = []
    for i, (v, h) in enumerate([("top", "left"), ("top", "right"), ("bottom", "left"), ("bottom", "right")]):
        box = (0 if h == "left" else 128 - col, 0 if v == "top" else 128 - band,
               col if h == "left" else 128, band if v == "top" else 128)
        c = (ImageStat.Stat(edges.crop(box)).mean[0] + (0.5 if found is not None else 1.5) * ImageStat.Stat(skin.crop(box)).mean[0]) / 255
        if found:
            c += 4 * _overlap(tuple(v / 128 for v in box), found)
        out.append(((v, h), c * (1 + 0.06 * i)))
    return out


def calm_side(img: Image.Image) -> tuple:
    """("top" | "bottom", "left" | "right"): the corner that hides the least of the picture's subject (subject_map).
    Ties go to the top left, the classic ad layout (and where the picture was asked to leave room)."""
    m = subject_map(img)
    if m is None:
        return min(_corner_cost(img), key=lambda t: t[1])[0]
    best, cost = ("top", "left"), None
    for i, (v, h) in enumerate([("top", "left"), ("top", "right"), ("bottom", "left"), ("bottom", "right")]):
        box = (0 if h == "left" else 0.38, 0 if v == "top" else 0.6, 0.62 if h == "left" else 1, 0.4 if v == "top" else 1)
        c = hidden_share(m, [box]) * (1 + 0.06 * i)
        if cost is None or c < cost:
            best, cost = (v, h), c
    return best


def layer_box(W: int, H: int, layer: dict) -> tuple:
    """Where a layer's words (and a button's pill) land, as fractions (x0, y0, x1, y1), the way render() draws them."""
    bw, bh, _ = measure(W, layer.get("text") or "", float(layer.get("size", 0.06)), _weight(layer))
    size = W * float(layer.get("size", 0.06))
    if layer.get("bg") == "pill":
        bw, bh = bw + size * 1.9, bh + size * 1.4
    cx, cy = float(layer.get("x", 0.5)) * W, float(layer.get("y", 0.5)) * H
    return (max(0, cx - bw / 2) / W, max(0, cy - bh / 2) / H, min(W, cx + bw / 2) / W, min(H, cy + bh / 2) / H)


def free_corner(img: Image.Image, layers: List[dict], mark: tuple = (0.24, 0.14)) -> str:
    """"top-left" | ... : the corner for the logo that keeps clear of the words and hides the least of the subject."""
    W, H = img.size
    m = subject_map(img)
    taken = [layer_box(W, H, l) for l in layers]
    best, cost = "bottom-right", None
    for i, (v, h) in enumerate([("bottom", "right"), ("bottom", "left"), ("top", "right"), ("top", "left")]):
        box = (0 if h == "left" else 1 - mark[0], 0 if v == "top" else 1 - mark[1], mark[0] if h == "left" else 1, mark[1] if v == "top" else 1)
        clash = sum(max(0, min(box[2], b[2]) - max(box[0], b[0])) * max(0, min(box[3], b[3]) - max(box[1], b[1])) for b in taken)
        c = clash * 50 + (hidden_share(m, [box]) if m is not None else 0) + 0.01 * i
        if cost is None or c < cost:
            best, cost = f"{v}-{h}", c
    return best


def _stack(W: int, H: int, parts: dict, button: str, accent: str, side: str, edge: str, size: float, max_w: float,
           tall: bool, inset: float = 0.0) -> tuple:
    """(layers, boxes): the kicker, headline and button stacked on one side of the picture, at this headline size."""
    margin_x, margin_y = 0.07, 0.07 * max(1.0, W / H)
    bw, bh, rows = measure(W, parts["headline"], size, "black", max_w) if parts["headline"] else (0, 0, [])
    k_size = max(0.026, size * 0.34)
    b_size = max(0.045 if tall else 0.03, min(0.065 if tall else 0.048, size * 0.42))
    blocks = []  # (layer, height px, width px, gap after px)
    if parts["kicker"]:
        kw, kh, _ = measure(W, parts["kicker"].upper(), k_size, "bold")
        blocks.append(({"text": parts["kicker"].upper(), "size": round(k_size, 4), "color": _readable(accent), "weight": "bold", "bg": "none"},
                       kh, kw, H * 0.012))
    if parts["headline"]:
        head = {"text": "\n".join(rows), "size": round(size, 4), "color": "#FFFFFF", "weight": "black", "bg": "none"}
        if any(PRICE.match(w) for w in parts["headline"].split()):
            head["accent"] = _readable(accent)
        blocks.append((head, bh, bw, H * 0.035))
    if button:
        tw, th, _ = measure(W, button, b_size, "bold")
        pad_x = W * b_size * 0.95
        blocks.append(({"text": button, "size": round(b_size, 4), "color": accent, "weight": "bold", "bg": "pill"},
                       th + W * b_size * 0.7, tw + 2 * pad_x, 0))
    total = sum(h + gap for _, h, _, gap in blocks)
    y = H * (margin_y + inset) if side == "top" else H * (1 - margin_y - inset) - total
    layers, boxes = [], []
    for layer, h, w, gap in blocks:
        extra = W * layer["size"] * 0.15 if layer["bg"] == "pill" else 0  # the pill's padding sits mostly above its text
        x = {"left": W * margin_x + w / 2, "right": W * (1 - margin_x) - w / 2}.get(edge, W / 2)
        layers.append({**layer, "align": edge, "x": round(x / W, 4), "y": round((y + h / 2 + extra) / H, 4)})
        air = 0.02 if layer["bg"] == "pill" else 0.012  # a little room around the words, more for the pill's shadow
        boxes.append(((x - w / 2) / W - air, y / H - air, (x + w / 2) / W + air, (y + h) / H + air * 1.5))
        y += h + gap
    return layers, boxes


def design(img: Image.Image, words: str, cta: Optional[str] = None, brand_colors: Optional[List[str]] = None,
           context: str = "") -> List[dict]:
    """Layers that set a headline (with an optional small kicker above it) and a call-to-action button where they
    hide the least of the picture's subject, over a soft scrim in the picture's own tones. Each possible layout (top
    or bottom; left, centre or right; a step in from the edge; the headline a little smaller) is checked against
    the picture before one is kept, so the words frame the product, the people and their props instead of covering
    them. Plain layers, so the editor reopens and changes them like any others."""
    parts = split_words(words)
    button = (cta or parts["cta"] or "").strip()
    if not parts["headline"] and not button:
        return []
    W, H = img.size
    if parts["headline"] and not button and not needs_complex_layout(parts["headline"]):
        button = default_cta(context + " " + words)  # an Indian-script headline keeps its own words, no English button
    accent = _accent(img, brand_colors)
    margin_x = 0.07
    # The headline as large as fits in three short lines on one side, so it frames the subject instead of crossing it.
    tall, wide = H > W * 1.3, W > H * 1.2
    max_w, size, most = (0.86, 0.12, 4) if tall else (0.5, 0.068, 3) if wide else (0.62, 0.11, 3)
    if parts["headline"]:
        while size > 0.035:
            bw, bh, rows = measure(W, parts["headline"], size, "black", max_w)
            if len(rows) <= most and bw <= W * (1 - 2 * margin_x) and bh <= H * (0.4 if wide else 0.32):
                break
            size -= 0.003
        else:  # too long for a narrow column even at the smallest size: let it run wider
            max_w = 0.86
    m = subject_map(img)
    if m is None:  # no numpy/OpenCV: the corner check alone
        side, edge = calm_side(img)
        if not parts["headline"]:
            side = "bottom"
        layers, _ = _stack(W, H, parts, button, accent, side, edge, size, max_w, tall)
    else:
        sides = [("top", "left"), ("top", "right"), ("bottom", "left"), ("bottom", "right"), ("top", "center"), ("bottom", "center")]
        if not parts["headline"]:
            sides = [s for s in sides if s[0] == "bottom"]  # a button on its own sits where the eye ends, at the foot
        best = None
        for i, (side, edge) in enumerate(sides):
            for shrink in (1.0, 0.88, 0.76, 0.66, 0.56):
                s = max(0.035, size * shrink)
                for inset in (0.0, 0.05, 0.1):
                    layers, boxes = _stack(W, H, parts, button, accent, side, edge, s, max_w if edge != "center" else (0.5 if wide else 0.8), tall, inset)
                    if any(b[1] < -0.02 or b[3] > 1.02 for b in boxes):
                        continue
                    # What the words hide decides; then a light lean to bigger words, the edge, and the usual
                    # reading order (top left first), so equally clear layouts keep the classic ad look.
                    cost = hidden_share(m, boxes) + 1.5 * _clash(m, boxes) + 0.12 * (1 - shrink) + 0.06 * inset + 0.004 * i
                    if best is None or cost < best[0]:
                        best = (cost, layers)
        layers = best[1]
    head_bottom = max(l["y"] for l in layers)
    top = layers[0]["y"] < 0.5
    reach = ((1 - min(l["y"] for l in layers)) if not top else head_bottom) + 0.1
    headline = next((l for l in layers if l["weight"] == "black"), layers[0])
    if headline["bg"] != "pill":
        headline["scrim"] = round(min(0.75, reach), 3)
    # The headline first: version labels and older readers take the first layer as "the words".
    return [headline] + [l for l in layers if l is not headline]
