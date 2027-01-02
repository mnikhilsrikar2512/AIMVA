"""The brand an owner already has, taken from their own website or brochure (owner, 2026-12-23: a website or just a
brochure must be enough to build the website, Facebook Page and Instagram profile).

Website: its logo comes from the page's own markup. Brochure: a PDF gives its text and pictures directly; a photo or
scan of a printed one is read by the picture-reading AI, which also points at the logo. What we find is only offered:
the owner says yes to a logo before anything wears it (POST /api/brand/found-logo).
"""
from __future__ import annotations

import base64
import io
import json
import logging
import re
from typing import Optional
from urllib.parse import urljoin, urlparse

from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from .brand import UPLOADS, BadImage, read_image, save_upload, suggest_palette
from .models import ReferenceFile, User
from .pictures import OPENABLE

log = logging.getLogger("aimva.brand_source")

FILES_KEY, LOGO_KEY = "files_read", "found_logo"  # in onboarding_answers
CONFIRMED_KEY = "confirmed_facts"  # what the owner said yes to, changed or took out after the sign-up scan
MIN_LOGO = 40
# On these sites the icon and colour are the platform's, not the owner's.
NOT_THEIRS = re.compile(r"(?:^|\.)(?:instagram|facebook|fb|google|goo|g|youtube|youtu|justdial|linkedin|linktr|wa|whatsapp|"
                        r"indiamart|zomato|swiggy|practo|x|twitter)\.(?:com|gl|page|be|in|ee|me)$", re.I)
PHONE = re.compile(r"(?<!\d)(?:\+?91[\s-]?|0)?[6-9]\d{4}[\s-]?\d{5}(?!\d)")


def own_site(url: str) -> bool:
    return not NOT_THEIRS.search(urlparse(url).hostname or "")


def neutral(hexc: str) -> bool:
    """Near white or near black: a page background, not a brand colour."""
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    return not 24 < (r + g + b) / 3 < 236


def _attr(tag: str, name: str) -> str:
    import html as H
    m = re.search(rf"\b{name}\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", tag, re.I)
    return H.unescape(next((g for g in m.groups() if g is not None), "")).strip() if m else ""


def logo_links(html: str, base_url: str) -> list:
    """Where the page's logo probably is, best guess first: its own structured data, a picture called "logo", its icon."""
    found = [m.group(1).replace("\\/", "/") for m in
             re.finditer(r"\"logo\"\s*:\s*(?:\{[^{}]*?\"url\"\s*:\s*)?\"([^\"]+)\"", html, re.I)]
    for tag in re.findall(r"<img\b[^>]*>", html, re.I):
        # The class and alt words count as much as the file name. Client and partner logo walls are someone else's.
        words = " ".join(_attr(tag, a) for a in ("class", "id", "alt", "src", "data-src"))
        if re.search(r"logo", words, re.I) and not re.search(r"client|partner|payment|award|footer", words, re.I):
            found.append(_attr(tag, "data-src") or _attr(tag, "src"))
    for tag in re.findall(r"<link\b[^>]*>", html, re.I):
        if "apple-touch-icon" in _attr(tag, "rel").lower():
            found.append(_attr(tag, "href"))
    out = []
    for u in found:
        u = urljoin(base_url, u)
        # SVG files are refused everywhere in AIMVA (they can carry scripts), so don't spend a download on one.
        if u.startswith(("https://", "http://")) and not urlparse(u).path.lower().endswith((".svg", ".ico")) and u not in out:
            out.append(u)
    return out[:4]


def usable_logo(data: bytes) -> bool:
    """A real picture, big enough, and visible on white (a white logo made for a dark header is not)."""
    try:
        img = read_image(data).convert("RGBA")
    except BadImage:
        return False
    if min(img.size) < MIN_LOGO or max(img.size) > 8 * min(img.size):
        return False
    img.thumbnail((80, 80))
    ink = [p for p in img.getdata() if p[3] > 128 and sum(p[:3]) / 3 < 236]
    return len(ink) > 0.01 * img.width * img.height


def site_logo(html: str, base_url: str) -> Optional[bytes]:
    from . import providers as P
    if not own_site(base_url):
        return None
    for url in logo_links(html, base_url):
        try:
            data = P.download(url, 3 * 1024 * 1024, "that website", timeout=8)
        except P.ProviderError:
            continue
        if usable_logo(data):
            return data
    return None


_OG_IMAGE = re.compile(r"<meta\b[^>]*\bproperty\s*=\s*[\"']og:image[\"'][^>]*>", re.I)


def site_cover(html: str, base_url: str) -> Optional[bytes]:
    """The picture the website itself shows when it is shared, for the sign-up scan. None when it has none."""
    from . import providers as P
    tag = _OG_IMAGE.search(html) if own_site(base_url) else None
    src = _attr(tag.group(0), "content") if tag else ""
    if not src:
        return None
    try:
        data = P.download(urljoin(base_url, src), 3 * 1024 * 1024, "that website", timeout=8)
        return data if min(read_image(data).size) >= 200 else None
    except (P.ProviderError, BadImage):
        return None


def _flat(img: Image.Image) -> bool:
    """Drawn (most of a logo is a few solid colours) rather than photographed (shades spread everywhere)."""
    from collections import Counter
    if img.mode in ("RGBA", "LA", "P"):
        img = Image.alpha_composite(Image.new("RGBA", img.size, (255, 255, 255, 255)), img.convert("RGBA"))
    small = img.convert("RGB").resize((64, 64), Image.Resampling.NEAREST)
    shades = Counter((r >> 4, g >> 4, b >> 4) for r, g, b in small.getdata())
    return sum(n for _, n in shades.most_common(4)) > 0.7 * 64 * 64


def pdf_logo(data: bytes) -> Optional[bytes]:
    """The picture in a PDF most likely to be the logo: drawn, not a photo, and on the cover or repeated.
    shortcut: a logo drawn as vector shapes isn't a picture in the file, so it is missed; the owner is asked for it.
    Add a PDF page renderer when that turns out to be common."""
    import hashlib
    from pypdf import PdfReader
    seen: dict = {}
    try:
        for no, page in enumerate(PdfReader(io.BytesIO(data)).pages[:20]):
            try:
                images = list(page.images)
            except Exception:  # noqa: BLE001 - one odd page shouldn't lose the rest
                continue
            for im in images[:30]:
                try:
                    pic = im.image
                    if pic is None or min(pic.size) < MIN_LOGO or pic.width * pic.height > 4_000_000 or not _flat(pic):
                        continue
                    key = hashlib.sha1(pic.convert("L").resize((16, 16)).tobytes()).hexdigest()
                    got = seen.setdefault(key, {"pic": pic, "first": no, "times": 0, "named": "logo" in (im.name or "").lower()})
                    got["times"] += 1
                except Exception:  # noqa: BLE001 - masks, odd colour spaces, damaged streams: skip that picture
                    continue
    except Exception:  # noqa: BLE001 - the brochure's words were already read; a logo is a bonus
        return None
    best = sorted(seen.values(), key=lambda g: (not g["named"], -g["times"], g["first"]))
    for g in best:
        if g["first"] > 0 and g["times"] < 2 and not g["named"]:
            continue
        out = _png(g["pic"])
        if usable_logo(out):
            return out
    return None


def _png(img: Image.Image) -> bytes:
    img = img.convert("RGBA")
    img.thumbnail((1000, 1000))
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def read_photo(pages: list) -> dict:
    """{"text": the words, "logo": PNG bytes or None} from photos or scans of a brochure (JPEG/PNG bytes). {} if it can't."""
    from . import google_media as G
    k = G.key()
    if not k or not pages:
        return {}
    shots = []
    for data in pages[:4]:
        img = Image.open(io.BytesIO(data), formats=OPENABLE)
        from PIL import ImageOps
        img = ImageOps.exif_transpose(img).convert("RGB")  # phone photos carry their rotation as a note
        img.thumbnail((2000, 2000))
        shots.append(img)
    parts = [{"text": "These are photos or scans of one business's brochure. Copy out every word you can read, exactly as "
                      "printed, in reading order. Never guess a digit or word you can't read: leave it out. Also find the "
                      "business's own logo. Answer ONLY JSON: {\"text\": \"...\", \"logo\": {\"picture\": 0-based picture "
                      "number, \"box_2d\": [y0, x0, y1, x1] on a 0-1000 scale} or null}."}]
    for img in shots:
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=88)
        parts.append({"inlineData": {"mimeType": "image/jpeg", "data": base64.b64encode(buf.getvalue()).decode()}})
    try:
        model = G._env("GEMINI_MODEL", "gemini-3.5-flash")
        data = G._post(f"models/{model}:generateContent", k, {"contents": [{"role": "user", "parts": parts}],
                       "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}, timeout=60)
        got = json.loads("".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"]))
        out = {"text": " ".join(str(got.get("text") or "").split()), "logo": None}
    except Exception:  # noqa: BLE001 - unreadable: the caller tells the owner in plain words
        log.warning("brochure photo not read", exc_info=True)
        return {}
    try:
        spot = got.get("logo") or {}
        img = shots[int(spot["picture"])]
        y0, x0, y1, x1 = [max(0.0, min(1.0, float(v) / 1000)) for v in spot["box_2d"]]
        pad = 0.01
        crop = img.crop((int(max(0, x0 - pad) * img.width), int(max(0, y0 - pad) * img.height),
                         int(min(1, x1 + pad) * img.width), int(min(1, y1 + pad) * img.height)))
        out["logo"] = _png(crop)
    except (KeyError, IndexError, TypeError, ValueError):
        pass  # no logo printed on it, or none it could point at
    return out


def logo_colours(data: bytes) -> list:
    """The logo's brand colours. Greys are mostly the paper or shadow in a photographed logo: kept only when there is
    nothing brighter."""
    colours = [c for c in suggest_palette(data) if not neutral(c)]
    vivid = [c for c in colours if max(v := [int(c[i:i + 2], 16) for i in (1, 3, 5)]) - min(v) > 40]
    return (vivid or colours)[:3]


def offer_logo(ws: User, data: Optional[bytes], source: str) -> list:
    """Keep a found logo aside for the owner to say yes or no to, and return its colours. The first one found stays."""
    if not data or not usable_logo(data):
        return []
    answers = dict(ws.onboarding_answers or {})
    if not answers.get(LOGO_KEY):
        ws.onboarding_answers = {**answers, LOGO_KEY: {**save_upload(ws.id, data), "from": source}}
    return logo_colours(data)


def found_logo(ws: User) -> Optional[dict]:
    got = (ws.onboarding_answers or {}).get(LOGO_KEY)
    return got if isinstance(got, dict) and (UPLOADS / str(got.get("path"))).is_file() else None


def learn_files(db: Session, ws: User, refs: list) -> dict:
    """Read the brochures given at sign-up into the same facts a website gives. {} when nothing could be read."""
    from .presence import FACT_KEYS, clean_facts
    from .routers.providers import writer
    from .routers.references import MAX_TEXT, reference_text
    colors: list = []
    for r in refs:
        data = (UPLOADS / r.path).read_bytes()
        logo = pdf_logo(data) if r.content_type == "application/pdf" else None
        if len(r.text) < 20 and (r.kind == "image" or r.content_type == "application/pdf"):  # a photo or scan: no text inside
            got = read_photo([data] if r.kind == "image" else _scanned_pages(data))
            if got.get("text"):
                # From here on it is a document like any other, so the page writer reads it too.
                r.kind, r.text = "document", got["text"][:MAX_TEXT]
            logo = got.get("logo") or logo
        colors = colors or offer_logo(ws, logo, "brochure")
    db.commit()
    text = reference_text(db, ws.id, [r.id for r in refs], limit=12000)
    if not text:
        return {}
    from .routers.sites import _ai_extract
    write = writer(db, ws.id, "auto", agent="site_reader")
    found = _ai_extract(write, text) if write else {}
    digits = re.sub(r"\D", "", text)
    for k in ("phone", "whatsapp"):  # a wrong number costs the owner customers: keep only one that is printed there
        if found.get(k) and re.sub(r"\D", "", found[k])[-10:] not in digits:
            found.pop(k)
    phone = PHONE.search(text)
    if phone and not found.get("phone"):
        found["phone"] = phone.group(0).strip()
    facts = clean_facts({k: found[k] for k in FACT_KEYS if found.get(k)}, found.get("features"))
    result = {"facts": facts, "colors": colors, "files": [r.filename for r in refs], "ids": [r.id for r in refs], "pictures": _photos_inside(db, ws, refs)}
    ws.onboarding_answers = {**(ws.onboarding_answers or {}), FILES_KEY: result}
    db.commit()
    return result


def _photos_inside(db: Session, ws: User, refs: list) -> list:
    """Ids of the photos the upload took out of these PDFs, for the page and first posts. Drawings and scans are left out."""
    out = []
    for r in refs:
        if r.content_type != "application/pdf":
            continue
        stem = r.filename.rsplit(".", 1)[0][:120] + " · page "
        for p in db.scalars(select(ReferenceFile).where(ReferenceFile.user_id == ws.id, ReferenceFile.id > r.id,
                                                        ReferenceFile.kind == "image").order_by(ReferenceFile.id).limit(12)):
            if p.filename.startswith(stem) and p.text:  # a scanned page has no text beside it
                try:
                    if not _flat(Image.open(UPLOADS / p.path)):
                        out.append(p.id)
                except OSError:
                    continue
    return out[:8]


def _scanned_pages(data: bytes) -> list:
    """A scanned PDF holds one big picture per page."""
    from .routers.references import pdf_pictures
    return [p[0] for p in pdf_pictures(data, 4)]


def seen(ws: User) -> dict:
    """What their website, brochures and social pages say, merged, with the owner's own corrections on top: {"facts": {...}, "colors": [...]}. The website wins a clash, as it
    does when the page is made (agents/launch._facts), because it is usually the newer of the two."""
    from .presence import get as site_read, socials
    answers = ws.onboarding_answers or {}
    site, files, facts = site_read(ws) or {}, answers.get(FILES_KEY) or {}, {}
    for page in reversed(list(socials(ws).values())):  # the first one given wins; a website or brochure beats them all
        facts.update(page.get("facts") or {})
    facts = {**facts, **(files.get("facts") or {}), **(site.get("facts") or {}), **(answers.get(CONFIRMED_KEY) or {})}
    return {"facts": {k: v for k, v in facts.items() if v},
            "colors": site.get("colors") or files.get("colors") or []}


def read_all(db: Session, ws: User, link: str, refs: list) -> dict:
    """Setup's one read of everything the owner gave. Something we can't read is skipped: setup never fails over it."""
    from . import presence
    if link and not presence.get(ws):
        presence.learn_quietly(db, ws, link)
    read = ((ws.onboarding_answers or {}).get(FILES_KEY) or {}).get("ids")
    if refs and read != [r.id for r in refs]:  # the sign-up scan has usually read them already
        try:
            learn_files(db, ws, refs)
        except Exception:  # noqa: BLE001 - a brochure we can't read is not an error the owner needs to see here
            log.warning("brochure skipped for %s", ws.id, exc_info=True)
            db.rollback()
    return seen(ws)


# A fact the owner changes or takes out carries its twin with it: a wrong phone is a wrong WhatsApp number too.
TWIN = {"phone": "whatsapp", "location_line": "address"}


def forget_scan(db: Session, ws: User) -> None:
    """Scanning again starts clean, so nothing stays from a website or brochure the owner has taken back."""
    from .presence import SITE_KEY, SOCIALS_KEY
    ws.onboarding_answers = {k: v for k, v in (ws.onboarding_answers or {}).items()
                             if k not in (SITE_KEY, SOCIALS_KEY, FILES_KEY, LOGO_KEY, CONFIRMED_KEY)}
    db.commit()


def confirm(db: Session, ws: User, said: dict) -> dict:
    """The owner's word on what the scan found. An empty value takes the fact out; facts not mentioned stay as read."""
    from .presence import SITE_KEY
    answers = dict(ws.onboarding_answers or {})
    before = seen(ws)["facts"]
    for k, twin in TWIN.items():
        if k in said and said[k] != (before.get(k) or before.get(twin)):
            said = {**said, twin: ""}
    for key in (SITE_KEY, FILES_KEY):
        if isinstance(answers.get(key), dict):
            answers[key] = {**answers[key], "facts": {k: v for k, v in {**(answers[key].get("facts") or {}), **said}.items() if v}}
    if "phone" in said and answers.get("profile"):
        answers["profile"] = {**answers["profile"], "phone": said["phone"]}
    ws.onboarding_answers = {**answers, CONFIRMED_KEY: said}
    db.commit()
    return seen(ws)["facts"]


def use_confirmed(ws: User, facts: dict) -> dict:
    """The page's facts with the owner's word on top: making the page reads the website and brochure again, and that
    read must not bring back what the owner corrected."""
    said = dict((ws.onboarding_answers or {}).get(CONFIRMED_KEY) or {})
    if "services" in said:
        said["features"] = said.pop("services")[:6]
    return {k: v for k, v in {**facts, **said}.items() if v}


def refs_of(db: Session, ws: User, ids: list) -> Optional[list]:
    """The owner's own files for these ids, or None when any isn't theirs."""
    out = [db.get(ReferenceFile, i) for i in dict.fromkeys(ids)]
    return None if any(r is None or r.user_id != ws.id for r in out) else out
