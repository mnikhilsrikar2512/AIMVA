"""Draws the small grey pictures behind generated websites: what a wall is made of, and the light that falls on it.

    backend/.venv/bin/python scripts/make_light.py      (needs numpy; the finished files are kept in backend/app/light)

Everything is computed here (noise, a height map lit from the top left, branching leaves, folds, water ripples), so there is
nothing to license. White means "fully lit"; app/site_light.py multiplies it into the page's own colour.
"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parents[1] / "backend" / "app" / "light"
rng = np.random.default_rng(7)
N = 256
W, H = 720, 480


def unit(a):
    lo, hi = np.percentile(a, [1, 99])
    return np.clip((a - lo) / (hi - lo), 0, 1)


def noise(size=N, rough=1.6, stretch=1.0, lowest=2):
    """Noise that repeats without a seam. A higher `rough` is smoother; `stretch` pulls it out sideways."""
    fy, fx = np.meshgrid(np.fft.fftfreq(size) * size, np.fft.fftfreq(size) * size, indexing="ij")
    f = np.hypot(fx * stretch, fy)
    amp = np.where(f >= lowest, 1 / np.maximum(f, 1) ** rough, 0)
    a = np.fft.ifft2(np.fft.fft2(rng.standard_normal((size, size))) * amp).real
    return a / a.std()


def lit(height, depth):
    """The height map's slopes lit from the top left: a normal map turned straight into light and shade."""
    dx, dy = (np.roll(height, 1, 1) - np.roll(height, -1, 1)) * depth, (np.roll(height, 1, 0) - np.roll(height, -1, 0)) * depth
    return (-dx * .55 - dy * .55 + .63) / np.sqrt(dx ** 2 + dy ** 2 + 1)


def save(name, a, low, high, q=52):
    a = low + (high - low) * a
    Image.fromarray(np.uint8(np.clip(a, 0, 1) * 255)).save(OUT / f"{name}.webp", quality=q, method=6)


def surfaces():
    y, x = np.mgrid[0:N, 0:N]
    warp, weft = np.sin(x * 2 * np.pi / 8), np.sin(y * 2 * np.pi / 8)
    over = (x // 8 + y // 8) % 2
    save("weave", unit(lit(np.where(over, np.abs(warp), np.abs(weft)) + noise(rough=1.2) * .16, .5)), .80, 1)
    save("brushed", unit(noise(rough=.75, stretch=26) + noise(rough=1.8) * .35), .82, 1)
    save("paper", unit(lit(noise(rough=1.15) + noise(rough=.9, stretch=.3) * .3, .22)), .85, 1)
    save("plaster", unit(lit(noise(rough=1.75) * 3, .5) + noise(rough=2.4) * .06), .76, 1)
    pits = np.minimum(noise(rough=1.0, lowest=14), -1.5) + 1.5
    save("concrete", unit(lit(noise(rough=1.5) * 1.1 + pits * 2.2, .35) + noise(rough=2.2) * .05), .76, 1)
    flecks = np.array(Image.fromarray(np.uint8((noise(rough=.55, lowest=24) > 2.15) * 255)).filter(ImageFilter.GaussianBlur(.7))) / 255
    save("rubber", np.clip(unit(noise(rough=.8)) * .3 + flecks * 1.4, 0, 1), .74, 1)
    save("slate", unit(noise(rough=1.9, stretch=2.4) + noise(rough=.8) * .35), .80, 1)
    save("grain", unit(noise(rough=.35)), .92, 1)


def pool(cx, cy, r):
    """A soft pool of light: bright at (cx, cy), falling off the way light does."""
    y, x = np.mgrid[0:H, 0:W]
    d = np.hypot((x / W - cx) * 1.5, y / H - cy) / r
    return 1 / (1 + d ** 2.4)


def shape(draw, blur):
    im = Image.new("L", (W, H), 0)
    draw(ImageDraw.Draw(im))
    return np.array(im.filter(ImageFilter.GaussianBlur(blur))) / 255


def frond(d, x, y, angle, length, width):
    """A stem with leaves on both sides, each smaller than the last."""
    steps = 15
    for i in range(1, steps + 1):
        px, py = x + np.cos(angle) * length * i / steps, y + np.sin(angle) * length * i / steps + (i / steps) ** 2 * length * .16
        size = length * .34 * np.sin(np.pi * (i / steps) ** .75 * .93)
        for side in (-1, 1):
            a = angle + side * (.95 - .35 * i / steps)
            tip, n = (px + np.cos(a) * size, py + np.sin(a) * size), a + np.pi / 2
            mid = (px + np.cos(a) * size * .45, py + np.sin(a) * size * .45)
            d.polygon([(px, py), (mid[0] + np.cos(n) * width, mid[1] + np.sin(n) * width), tip, (mid[0] - np.cos(n) * width, mid[1] - np.sin(n) * width)], fill=255)
    d.line([(x, y), (x + np.cos(angle) * length, y + np.sin(angle) * length + length * .16)], fill=255, width=3)


def branch(d, x, y, angle, length, depth):
    """A tree that repeats itself at every fork, ending in leaves."""
    ex, ey = x + np.cos(angle) * length, y + np.sin(angle) * length
    d.line([(x, y), (ex, ey)], fill=255, width=max(2, depth * 2))
    if depth < 3:
        for turn in (-.9, 0, .9):
            a, r = angle + turn + rng.normal(0, .3), rng.uniform(26, 40)
            tip, mx, my, n = (ex + np.cos(a) * r, ey + np.sin(a) * r), ex + np.cos(a) * r * .5, ey + np.sin(a) * r * .5, a + np.pi / 2
            d.polygon([(ex, ey), (mx + np.cos(n) * 8, my + np.sin(n) * 8), tip, (mx - np.cos(n) * 8, my - np.sin(n) * 8)], fill=255)
    if depth == 0:
        return
    for turn in (-.62, .5):
        branch(d, ex, ey, angle + turn + rng.normal(0, .16), length * rng.uniform(.7, .84), depth - 1)


def lights():
    y, x = np.mgrid[0:H, 0:W]
    base = pool(.22, .12, .95)
    save("lamp", unit(pool(.2, .05, .72)), .46, 1, 60)

    fronds = shape(lambda d: [frond(d, 800, -60, 2.55, 560, 13), frond(d, 790, 150, 2.9, 430, 11), frond(d, 560, -70, 2.0, 380, 10)], 7)
    save("fronds", unit(base * (1 - .62 * fronds)), .42, 1, 60)
    tree = shape(lambda d: [branch(d, 780, 40, 2.75, 150, 4), branch(d, 770, 400, 3.45, 130, 4)], 4)
    save("branches", unit(base * (1 - .55 * tree)), .42, 1, 60)

    def panes(d):  # sun through a window, slanting across the wall
        for r in range(3):
            for c in range(2):
                px, py = 270 + c * 190 + r * 46, -30 + r * 170 + c * 62
                d.polygon([(px, py), (px + 168, py + 55), (px + 206, py + 205), (px + 38, py + 150)], fill=255)
    save("window", unit(base * .5 + shape(panes, 8) * .5 * pool(.55, .3, 1.1)), .48, 1, 60)

    def slats(d):
        for i in range(-3, 15):
            d.polygon([(180, i * 44), (760, i * 44 + 150), (760, i * 44 + 172), (180, i * 44 + 22)], fill=255)
    save("blinds", unit(base * .55 + shape(slats, 5) * .42 * pool(.75, .35, .8)), .48, 1, 60)

    def cones(d):
        d.polygon([(520, -40), (560, -40), (820, 520), (330, 520)], fill=150)
        d.polygon([(150, -40), (180, -40), (330, 520), (-40, 520)], fill=110)
    haze = np.array(Image.fromarray(np.uint8(unit(noise(512, 1.9)) * 255)).resize((W, H))) / 255
    save("beams", unit(shape(cones, 16) * (.65 + .5 * haze) * (1.15 - y / H * .75) + base * .18), .40, 1, 60)

    bend = noise(1024, 2.6)[:H, :W]
    folds = np.sin(x / W * 15 + y / H * 3.4 + bend * 1.0) * .5 + .5
    save("drape", unit(folds ** 1.5 * .7 + base * .55), .46, 1, 60)

    # Sun through water: bright lines where bent light gathers. Each cell's edge is where two nearest points are equally far.
    def ripples(count, bend, width):
        pts = rng.uniform(-60, 60 + W, (count, 2)) * (1, H / W)
        wx, wy = x + noise(1024, 1.9)[:H, :W] * bend, y + noise(1024, 1.9)[:H, :W] * bend
        near = np.sort(np.stack([np.hypot(wx - px, (wy - py) * 1.5) for px, py in pts]), axis=0)[:2]
        return np.exp(-(near[1] - near[0]) / width)
    lines = ripples(60, 26, 9) * .7 + ripples(110, 20, 6) * .45
    soft = np.array(Image.fromarray(np.uint8(np.clip(lines, 0, 1) * 255)).filter(ImageFilter.GaussianBlur(3))) / 255
    save("water", unit(base * .6 + soft * .55 * pool(.8, .3, .8)), .52, 1, 60)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    surfaces()
    lights()
    for f in sorted(OUT.glob("*.webp")):
        print(f"{f.stem:10} {f.stat().st_size / 1024:5.1f} KB")
