"""Search and share tags for published pages, added when a page is served, so every page (old ones too) gets them.

Only tags the page is missing are added: the address search engines should treat as the page's own (canonical),
link-preview tags for WhatsApp/Facebook/X (title, picture, address), and a LocalBusiness record (JSON-LD) that
search engines read for the name, phone, address and area. Everything comes from the page and its brief; nothing
is invented, and no keyword stuffing (search engines ignore or penalise it).
"""
import html as H
import json
import re

from .config import settings


def page_url(s, current: str = "") -> str:
    if getattr(s, "custom_domain", "") and getattr(s, "domain_verified_at", None):
        base = f"https://{s.custom_domain.strip().strip('/')}"
        return f"{base}/{current}" if current else base + "/"
    base = f"{settings.public_url}/s/{s.slug}"
    return f"{base}/{current}" if current else base


def _meta(html: str, attr: str, key: str) -> str:
    m = re.search(rf'<meta\s+{attr}=["\']{re.escape(key)}["\']\s+content=["\']([^"\']*)', html, re.I)
    return H.unescape(m.group(1)) if m else ""


def _absolute(url: str) -> str:
    url = (url or "").strip()
    if url.startswith("https://"):
        return url
    return f"{settings.public_url}{url}" if url.startswith("/") else ""


def add(html: str, s, current: str = "") -> str:
    head_end = re.search(r"</head\s*>", html, re.I)
    if not head_end:
        return html
    head = html[:head_end.start()]
    brief = getattr(s, "brief", None) or {}
    url = page_url(s, current)
    title = re.search(r"<title>([\s\S]*?)</title>", head, re.I)
    title = H.unescape(title.group(1)).strip() if title else (brief.get("business") or s.name)
    desc = _meta(head, "name", "description")
    img = _meta(head, "property", "og:image") or next(
        (a for a in (_absolute(m) for m in re.findall(r'<img[^>]+src=["\']([^"\']+)', html, re.I)) if a), "")
    e = lambda v: H.escape(str(v), quote=True)
    tags = []
    if not re.search(r'rel=["\']canonical', head, re.I):
        tags.append(f'<link rel="canonical" href="{e(url)}">')
    for key, val in (("og:type", "website"), ("og:url", url), ("og:site_name", brief.get("business") or s.name),
                     ("og:title", title), ("og:description", desc), ("og:image", img)):
        if val and not _meta(head, "property", key):
            tags.append(f'<meta property="{key}" content="{e(val)}">')
    if not _meta(head, "name", "twitter:card"):
        tags.append(f'<meta name="twitter:card" content="{"summary_large_image" if img else "summary"}">')
    if "application/ld+json" not in html.lower():
        biz = {"@context": "https://schema.org", "@type": "LocalBusiness", "name": brief.get("business") or s.name, "url": url}
        for key, val in (("description", desc), ("image", img), ("telephone", brief.get("phone")),
                         ("email", brief.get("contact_email")), ("address", brief.get("address")),
                         ("areaServed", brief.get("location_line"))):
            if val:
                biz[key] = str(val)[:300]
        data = json.dumps(biz, ensure_ascii=False).replace("<", "\\u003c")  # no "</script>" inside the record
        tags.append(f'<script type="application/ld+json">{data}</script>')
    return html[:head_end.start()] + "".join(tags) + html[head_end.start():] if tags else html
