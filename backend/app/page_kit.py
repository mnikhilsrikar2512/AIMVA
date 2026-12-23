"""What a new Facebook Page and Instagram profile need, made ready from what the owner already gave: the about text and
bio, a cover, and three first posts (owner, 2026-12-23). Drawn here from their own words, logo, colours and photo, so it
costs nothing and never carries a claim they didn't make.

What Meta allows (checked 2026-12-23): an ordinary app can't create a Facebook Page or an Instagram account, and can't
change an Instagram profile's name, bio or picture. So page_setup.py fills a connected Page's empty parts, and the owner
copies the Instagram part across. Screens must not promise more than that.
"""
import io
import logging
import re
from typing import Optional

from PIL import Image, ImageChops, ImageEnhance, ImageOps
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
            "services": facts.get("services") or [], "phone": str(profile.get("phone") or "").strip(),
            "area": str(profile.get("area") or profile.get("city") or "").strip(),
            "colors": book.get("colors") or ["#1e3a8a"]}


def bio(f: dict) -> str:
    """An Instagram bio in the owner's own facts: whole lines only, never cut mid-word."""
    lines = []
    for line in (f["offer"] or " · ".join(f["services"][:3]), f["area"], f"Call or WhatsApp {f['phone']}" if f["phone"] else ""):
        line = _short(line, 90)
        if line and len("\n".join([*lines, line])) <= BIO_MAX:
            lines.append(line)
    return "\n".join(lines)


def _photo(db: Session, user: User) -> Optional[Image.Image]:
    """One of the owner's own photos (uploaded at sign-up, or inside their brochure). Never a stock picture."""
    from .brand import UPLOADS
    from .brand_source import FILES_KEY
    a = db.scalar(select(BrandAsset).where(BrandAsset.user_id == user.id, BrandAsset.kind == "image").order_by(BrandAsset.id.desc()))
    if not a:
        ids = ((user.onboarding_answers or {}).get(FILES_KEY) or {}).get("pictures") or []
        a = db.get(ReferenceFile, ids[0]) if ids else None
        if a and a.user_id != user.id:
            return None
    try:
        return Image.open(UPLOADS / a.path).convert("RGB") if a else None
    except OSError:
        return None


def _canvas(size: tuple, colour: str, photo: Optional[Image.Image]) -> Image.Image:
    """Their photo, darkened so words read on it, or their brand colour, deepened when it is too light for white words."""
    if photo:
        return ImageEnhance.Brightness(ImageOps.fit(photo, size, Image.Resampling.LANCZOS)).enhance(0.45)
    r, g, b = (int(colour[i:i + 2], 16) for i in (1, 3, 5))
    while 0.299 * r + 0.587 * g + 0.114 * b > 120:
        r, g, b = int(r * 0.9), int(g * 0.9), int(b * 0.9)
    return Image.new("RGB", size, (r, g, b))


def _draw(size: tuple, colour: str, photo, layers: list, logo) -> bytes:
    from .brand import composite_logo
    from .text_layers import render
    buf = io.BytesIO()
    render(_canvas(size, colour, photo), layers).save(buf, "JPEG", quality=92)
    return composite_logo(buf.getvalue(), logo, "bottom-right") if logo else buf.getvalue()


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


def make(db: Session, user: User) -> int:
    """The cover and first posts, saved with the owner's pictures. Made once; returns how many were made now."""
    from .brand import primary_logo, save_generated
    if made(db, user):
        return 0
    f, photo, logo = _facts(db, user), _photo(db, user), primary_logo(db, user.id)
    main = f["colors"][0]
    second = f["colors"][1] if len(f["colors"]) > 1 else main
    line = _short(f["offer"] or " · ".join(f["services"][:3]), 80)
    big = {"weight": "black", "color": "#ffffff", "x": 0.5}
    small = {"weight": "bold", "color": "#ffffff", "x": 0.5}
    # Facebook trims the cover's sides on phones, so its words stay in the middle and the logo is left off it (the
    # profile picture sits right beside it).
    jobs = [("fb-cover", COVER, "Facebook cover", f["name"],
             _draw(COVER, main, photo, [{**big, "text": _short(f["name"], 40), "size": 0.05, "y": 0.4},
                                        {**small, "text": _short(line, 60), "size": 0.022, "y": 0.62}], None)),
            ("1:1", POST, "First post: who you are", ". ".join(x for x in (f["name"], f["offer"], f["area"]) if x),
             _draw(POST, main, photo, [{**big, "text": _short(f["name"], 40), "size": 0.085, "y": 0.38},
                                       {**small, "text": line, "size": 0.042, "y": 0.6}], logo))]
    if logo:
        jobs.append(("fb-profile", FACE, "Profile picture", "", _face(logo)))
    services = [s for s in f["services"] if len(s) <= 32][:5]  # one line each; a cut-off service says nothing
    if services:
        jobs.append(("1:1", POST, "Second post: what you do", f"{f['name']}: " + ", ".join(f["services"]),
                     _draw(POST, second, None, [{**big, "text": "What we do", "size": 0.085, "y": 0.17},
                                                {**small, "text": "\n".join(services), "size": 0.056, "y": 0.5}], logo)))
    if f["phone"]:
        jobs.append(("1:1", POST, "Third post: how to reach you", f"Call or WhatsApp {f['name']} on {f['phone']}",
                     _draw(POST, main, None, [{**big, "text": "Call or WhatsApp", "size": 0.07, "y": 0.34},
                                              {**big, "text": f["phone"], "size": 0.08, "y": 0.48},
                                              {**small, "text": _short(f["area"], 60), "size": 0.042, "y": 0.62}], logo)))
    for size, (w, h), label, caption, data in jobs:
        # "logo": these carry words, so a page never picks one as its photo (routers/sites._own_photos)
        db.add(Asset(user_id=user.id, kind="image", prompt=label, model="aimva", status="done",
                     url="/api/files/" + save_generated(user.id, data),
                     params={"size": size, "width": w, "height": h, "page_kit": True, "logo": True, "caption": caption,
                             "provider_label": "AIMVA"}))
    db.commit()
    return len(jobs)


def made(db: Session, user: User) -> list:
    rows = db.scalars(select(Asset).where(Asset.user_id == user.id, Asset.kind == "image", Asset.model == "aimva").order_by(Asset.id))
    return [a for a in rows if (a.params or {}).get("page_kit")]


def preview(db: Session, user: User) -> dict:
    """Everything the end of sign-up shows: how the Facebook Page and Instagram profile can look, and the first ad."""
    from .brand import primary_logo
    from .page_setup import _website, about_text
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
            "handle": theirs.group(1) if theirs else re.sub(r"[^a-z0-9]+", "", f["name"].lower())[:30],
            "has_instagram": bool(theirs), "site_id": site.id if site else None,
            "cover": next((a.url for a in kit if a.params.get("size") == "fb-cover"), ""),
            "posts": [{"id": a.id, "url": a.url, "caption": a.params.get("caption", "")} for a in kit if a.params.get("size") == "1:1"],
            "ad": {"id": ad.id, "creative": ad.creative or {}} if ad else None, "connected": bool(meta and meta.secret)}
