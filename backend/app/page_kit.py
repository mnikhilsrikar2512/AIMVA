"""What a new Facebook Page and Instagram profile need, made ready from what the owner already gave: the about text and
bio, a cover, and three first posts (owner, 2026-12-23). Drawn here from their own words, logo, colours and photos, so it
costs nothing and never carries a claim they didn't make. With no photo of their own, AIMVA's sample photo for the trade
stands in, and the preview says so and offers to swap it.

What Meta allows (checked 2026-12-23): an ordinary app can't create a Facebook Page or an Instagram account, and can't
change an Instagram profile's name, bio or picture. So page_setup.py fills a connected Page's empty parts, and the owner
copies the Instagram part across. Screens must not promise more than that.
"""
import io
import logging
import re

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Asset, BrandAsset, Campaign, ReferenceFile, Site, User

log = logging.getLogger("aimva.page_kit")
COVER, POST, FACE = (1640, 624), (1080, 1080), (720, 720)
BIO_MAX = 150  # Instagram's limit


def _facts(db: Session, user: User) -> dict:
    from . import brand_book
    from .brand_source import seen
    from .made import _business, _profile
    book, profile, facts = brand_book.build(db, user), _profile(user), seen(user)["facts"]
    return {"name": _business(user), "offer": " ".join(str(profile.get("offer") or "").split()).rstrip("."),
            "services": profile.get("services") or facts.get("services") or [], "trade": profile.get("trade") or "",
            "industry": profile.get("industry") or user.industry or "", "hooks": profile.get("hooks") or [], "phone": str(profile.get("phone") or "").strip(),
            "area": str(profile.get("area") or profile.get("city") or "").strip(),
            "colors": book.get("colors") or ["#1e3a8a"]}


def _card(text: str) -> tuple:
    """("What we do", "Call or WhatsApp") in the script their words are in."""
    from .plain_words import CARD
    from .text_layers import script_of
    return CARD.get(next((x for x in map(script_of, text.split()) if x), ""), ("What we do", "Call or WhatsApp"))


def bio(f: dict) -> str:
    """An Instagram bio in the owner's own facts: whole lines only, never cut mid-word."""
    lines = []
    offer = f["offer"] or " · ".join(f["services"][:3])
    area = "" if f["area"].split(",")[0].lower() in offer.lower() else f["area"]
    for line in (offer, area, f"{_card(offer)[1]}: {f['phone']}" if f["phone"] else ""):
        line = _short(line, 90)
        if line and len("\n".join([*lines, line])) <= BIO_MAX:
            lines.append(line)
    return "\n".join(lines)


def _photos(db: Session, user: User, f: dict) -> tuple:
    """(up to 3 pictures, whether they are samples): the owner's own (uploaded, or inside their brochure), else ours."""
    from .brand import UPLOADS
    from .brand_source import FILES_KEY
    from .site_stock import STOCK, sample_names
    rows = list(db.scalars(select(BrandAsset).where(BrandAsset.user_id == user.id, BrandAsset.kind == "image")
                           .order_by(BrandAsset.id.desc()).limit(3)))
    if not rows:
        ids = ((user.onboarding_answers or {}).get(FILES_KEY) or {}).get("pictures") or []
        rows = [a for a in (db.get(ReferenceFile, i) for i in ids[:3]) if a and a.user_id == user.id]
    paths, sample = [UPLOADS / a.path for a in rows], False
    if not paths:
        words = " ".join([f["name"], f["offer"], *f["services"]])
        paths, sample = [STOCK / f"{n}.webp" for n in sample_names(f["trade"], f["industry"], words)[:3]], True
    out = []
    for path in paths:
        try:
            out.append(ImageOps.exif_transpose(Image.open(path)).convert("RGB"))
        except OSError:
            continue
    return out, sample and bool(out)


def _deep(colour: str) -> tuple:
    """Their colour, deepened when it is too light for white words."""
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    while 0.299 * r + 0.587 * g + 0.114 * b > 110:
        r, g, b = int(r * 0.9), int(g * 0.9), int(b * 0.9)
    return r, g, b


def _ground(size: tuple, colour: str) -> Image.Image:
    """No photo: their colour with two soft shapes, so it still looks made, not blank."""
    img = Image.new("RGB", size, _deep(colour))
    glow = Image.new("L", size, 0)
    d, w, h = ImageDraw.Draw(glow), *size
    d.ellipse((w * 0.55, -h * 0.35, w * 1.35, h * 0.6), fill=60)
    d.ellipse((-w * 0.3, h * 0.65, w * 0.4, h * 1.4), fill=36)
    img.paste((255, 255, 255), mask=glow.filter(ImageFilter.GaussianBlur(w // 40)))
    return img


def _jpeg(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=92)
    return buf.getvalue()


def _poster(photo, colours: list, words: str, cta: str, logo) -> bytes:
    """An ad-like picture: the photo, one headline placed clear of the subject, a button, and the logo."""
    from .brand import composite_logo
    from .text_layers import design, free_corner, render
    img = ImageOps.fit(photo, POST, Image.Resampling.LANCZOS) if photo else _ground(POST, colours[0])
    # on their own colour the button takes the second one, or it disappears
    layers = design(img, words, cta, colours if photo else [*colours[1:], colours[0]])
    out = _jpeg(render(img, layers))
    return composite_logo(out, logo, free_corner(img, layers)) if logo else out


def _list_card(photo, colours: list, title: str, items: list, foot: str) -> bytes:
    """What they do, one per line, on their colour under a photo."""
    from .text_layers import render
    W, H = POST
    img = _ground(POST, colours[0])
    top = 0
    if photo:
        top = int(H * 0.4)
        img.paste(ImageOps.fit(photo, (W, top), Image.Resampling.LANCZOS), (0, 0))
        ImageDraw.Draw(img).rectangle((0, top, W, top + 10), fill=_deep(colours[-1]) if len(colours) > 1 else (255, 255, 255))
    space = (H - top) / H
    at = lambda share: top / H + space * share  # noqa: E731
    layers = [{"text": title, "weight": "black", "size": 0.062, "x": 0.5, "y": at(0.17), "color": "#ffffff"}]
    step = 0.56 / max(3, len(items))
    layers += [{"text": s, "weight": "bold", "size": 0.044, "x": 0.5, "y": at(0.36 + step * i), "color": "#ffffff"} for i, s in enumerate(items)]
    if foot:
        layers.append({"text": foot, "weight": "regular", "size": 0.032, "x": 0.5, "y": at(0.93), "color": "#ffffff"})
    return _jpeg(render(img, layers))


def _cover(photo, colours: list, name: str, line: str) -> bytes:
    """Facebook trims the sides on phones and lays the profile picture over the bottom left, so the words keep to the middle."""
    from .text_layers import render
    img = ImageOps.fit(photo, COVER, Image.Resampling.LANCZOS, centering=(0.5, 0.4)) if photo else _ground(COVER, colours[0])
    if photo:
        img = Image.blend(img, Image.new("RGB", COVER, _deep(colours[0])), 0.58)
    return _jpeg(render(img, [{"text": name, "weight": "black", "size": 0.05, "x": 0.5, "y": 0.4, "color": "#ffffff"},
                              {"text": line, "weight": "bold", "size": 0.024, "x": 0.5, "y": 0.62, "color": "#ffffff"}]))


def _face(logo) -> bytes:
    """The logo as a profile picture: its empty edges trimmed, centred on white, inside the circle both apps cut."""
    from .brand import asset_bytes
    mark = Image.open(io.BytesIO(asset_bytes(logo))).convert("RGBA")
    flat = Image.alpha_composite(Image.new("RGBA", mark.size, (255, 255, 255, 255)), mark).convert("RGB")
    edge = ImageChops.difference(flat, Image.new("RGB", flat.size, (255, 255, 255))).convert("L").point(lambda v: 255 if v > 12 else 0)
    flat = flat.crop(edge.getbbox() or (0, 0, *flat.size))
    room = 0.92 * FACE[0] / (flat.width ** 2 + flat.height ** 2) ** 0.5  # corner to corner fits the circle
    flat = flat.resize((max(1, int(flat.width * room)), max(1, int(flat.height * room))), Image.Resampling.LANCZOS)
    out = Image.new("RGB", FACE, (255, 255, 255))
    out.paste(flat, ((FACE[0] - flat.width) // 2, (FACE[1] - flat.height) // 2))
    buf = io.BytesIO()
    out.save(buf, "JPEG", quality=95)
    return buf.getvalue()


def _short(text: str, n: int) -> str:
    text = " ".join(text.split())
    if len(text) > n and " · " in text[:n]:
        return text[:text[:n].rfind(" · ")]  # a list of services: whole ones only
    return text if len(text) <= n else text[:n - 1].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def make(db: Session, user: User, again: bool = False) -> int:
    """The cover, profile picture and three first posts, saved with the owner's pictures. Made once, unless `again` (new
    photos or a changed name). Returns how many were made now."""
    from .brand import primary_logo, save_generated
    from .plain_words import CTA
    old = made(db, user)
    if old and not again:
        return 0
    f, logo = _facts(db, user), primary_logo(db, user.id)
    photos, sample = _photos(db, user, f)
    pick = lambda i: photos[i % len(photos)] if photos else None  # noqa: E731
    colours, name, place = f["colors"], _short(f["name"], 40), f["area"]
    line = _short(f["offer"] or " · ".join(f["services"][:3]), 80)
    hooks = [*f["hooks"], _short(line, 48), name]
    what, ring = _card(line)
    native = ring != "Call or WhatsApp"  # their own language: no English button beside it
    cta = None if native else CTA.get(f["trade"], "Book now")
    services = [x for x in f["services"] if len(x) <= 32][:5]  # one line each; a cut-off service says nothing
    call = f"{ring}: {f['phone']}" if f["phone"] else "" if native else "Message us to know more"
    jobs = [("fb-cover", COVER, "Facebook cover", name, _cover(pick(0), colours, name, _short(line, 60))),
            ("1:1", POST, "First post", "\n".join(x for x in (hooks[0], f"{name}: {line}", place, call) if x),
             _poster(pick(0), colours, hooks[0], cta, logo))]
    if len(services) > 1:
        jobs.append(("1:1", POST, "Second post: what you do", "\n".join(x for x in (f"{name}: {what}", *services, call) if x),
                     _list_card(pick(1), colours, what, services, " · ".join(x for x in (name, place) if x)[:60])))
    else:
        jobs.append(("1:1", POST, "Second post: who you are", f"{name}: {line}\n{call}", _poster(None, colours[::-1], name, cta, logo)))
    jobs.append(("1:1", POST, "Third post: how to reach you", "\n".join(x for x in (hooks[1], place, call) if x),
                 _poster(pick(2), colours, hooks[1], (f['phone'] if native else f"Call {f['phone']}") if f["phone"] else None if native else "Message us", logo)))
    if logo:
        jobs.append(("fb-profile", FACE, "Profile picture", "", _face(logo)))
    for a in old:  # kept in Pictures, no longer the ones in use
        a.params = {**a.params, "page_kit": False}
    urls = {}
    for size, (w, h), label, caption, data in jobs:
        url = "/api/files/" + save_generated(user.id, data)
        urls.setdefault(size, url)
        # "logo": these carry words, so a page never picks one as its photo (routers/sites._own_photos)
        db.add(Asset(user_id=user.id, kind="image", prompt=label, model="aimva", status="done", url=url,
                     params={"size": size, "width": w, "height": h, "page_kit": True, "logo": True, "caption": caption,
                             "sample_photo": sample, "no_photo": not photos, "provider_label": "AIMVA"}))
    # A draft ad with no picture, or with the first post just replaced, shows the new one. A launched ad is left alone.
    before = {a.url for a in old}
    for c in db.scalars(select(Campaign).where(Campaign.user_id == user.id, Campaign.status == "draft")):
        if not (c.creative or {}).get("image_url") or c.creative["image_url"] in before:
            c.creative = {**(c.creative or {}), "image_url": urls["1:1"]}
    db.commit()
    return len(jobs)


def made(db: Session, user: User) -> list:
    rows = db.scalars(select(Asset).where(Asset.user_id == user.id, Asset.kind == "image", Asset.model == "aimva").order_by(Asset.id))
    return [a for a in rows if (a.params or {}).get("page_kit")]


def _handle(user: User, name: str) -> str:
    """Instagram usernames are English letters only: from the name, or the AI's spelling when the name has none."""
    from .made import _profile
    plain = re.sub(r"[^a-z0-9]+", "", name.lower())
    return (plain if len(plain) > 2 else str(_profile(user).get("handle") or ""))[:30]


def preview(db: Session, user: User) -> dict:
    """Everything the end of sign-up shows: how the Facebook Page and Instagram profile can look, and the first ad."""
    from .brand import primary_logo
    from .page_setup import _website, about_text
    from .plain_words import category
    from .presence import get as site_read
    from .services import get_integration
    f, logo, kit = _facts(db, user), primary_logo(db, user.id), made(db, user)
    theirs = re.search(r"instagram\.com/([A-Za-z0-9_.]{2,30})", ((site_read(user) or {}).get("links") or {}).get("instagram", ""))
    ad = db.scalar(select(Campaign).where(Campaign.user_id == user.id, Campaign.platform == "meta").order_by(Campaign.id.desc()))
    site = db.scalar(select(Site).where(Site.user_id == user.id).order_by(Site.id.desc()))
    meta = get_integration(db, user.id, "meta")
    face = next((a.url for a in kit if a.params.get("size") == "fb-profile"), "")
    return {"face": face, "name": f["name"], "about": about_text(user), "phone": f["phone"], "website": _website(db, user),
            "logo": f"/api/files/{logo.path}" if logo else "", "colors": f["colors"][:2], "bio": bio(f),
            "handle": theirs.group(1) if theirs else _handle(user, f["name"]),
            "category": category(f["trade"], f["offer"]), "has_instagram": bool(theirs), "site_id": site.id if site else None,
            "no_photos": any(a.params.get("no_photo") for a in kit),
            "sample_photos": any(a.params.get("sample_photo") for a in kit),
            "cover": next((a.url for a in kit if a.params.get("size") == "fb-cover"), ""),
            "posts": [{"id": a.id, "url": a.url, "caption": a.params.get("caption", "")} for a in kit if a.params.get("size") == "1:1"],
            "ad": {"id": ad.id, "creative": ad.creative or {}} if ad else None, "connected": bool(meta and meta.secret)}
