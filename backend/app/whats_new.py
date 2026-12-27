"""Something new after sign-up: a website, social page or brochure the owner didn't have before (owner, 2026-12-26:
"we wanna give them this freedom and also handle it neatly").

It is read with the same scan as sign-up (POST /api/start/scan). Then the owner says which details are right, and picks
which pages should use them. Nothing they already have changes by itself: each page gets a new version waiting next to
the old one, and goes live only when they press "Use this one" (the page's normal version restore).

  start   remembers what AIMVA knew, so a scan that is given up can be undone
  finish  keeps the owner's picks and says what changed
  page    makes the waiting version of one page
Ads, pictures, videos and the call assistant are in whats_new_uses.py.
"""
import html as H
import re
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import get_db
from .models import Campaign, Site, SiteVersion, User
from .projects import ConfirmIn, _writer_ws, clean_said
from .security import current_user, rate_limit

router = APIRouter()
BEFORE, CHANGES = "before_new", "new_changes"
FIELDS = {"business": "business name", "services": "services", "offer": "offer", "location_line": "area or address",
          "phone": "phone number", "price_from": "starting price"}


def _scan_keys() -> tuple:
    from .brand_source import CONFIRMED_KEY, FILES_KEY, LOGO_KEY
    from .presence import SITE_KEY, SOCIALS_KEY
    return SITE_KEY, SOCIALS_KEY, FILES_KEY, LOGO_KEY, CONFIRMED_KEY


def _put_back(ws: User) -> dict:
    """The project's answers as they were before an unfinished scan."""
    answers = dict(ws.onboarding_answers or {})
    if BEFORE in answers:
        before = answers.pop(BEFORE)
        answers = {**{k: v for k, v in answers.items() if k not in _scan_keys()}, **before}
    return answers


def known(ws: User) -> dict:
    from .brand_source import seen
    facts = seen(ws)["facts"]
    phone = ((ws.onboarding_answers or {}).get("profile") or {}).get("phone") or facts.get("phone", "")
    found = {**facts, "phone": phone, "business": ws.company or facts.get("business", ""),
             "location_line": facts.get("location_line") or facts.get("address", "")}
    return {k: found[k] for k in FIELDS if found.get(k)}


@router.post("/api/new/start")
def start(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    ws = _writer_ws(request, user)
    answers = _put_back(ws)
    ws.onboarding_answers = {**answers, BEFORE: {k: answers[k] for k in _scan_keys() if k in answers}}
    db.commit()
    return {"facts": known(ws)}


@router.post("/api/new/cancel")
def cancel(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    ws = _writer_ws(request, user)
    ws.onboarding_answers = _put_back(ws)
    db.commit()
    return {"ok": True}


def _same(a, b) -> bool:
    norm = lambda v: sorted(x.lower() for x in v) if isinstance(v, list) else " ".join(str(v or "").lower().split())  # noqa: E731
    return norm(a) == norm(b)


@router.post("/api/new/finish")
def finish(body: ConfirmIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from . import brand_source
    ws = _writer_ws(request, user)
    answers = dict(ws.onboarding_answers or {})
    if BEFORE not in answers:
        raise HTTPException(409, "Start again: add what's new first.")
    said = clean_said(body)
    old = known(_as(ws, _put_back(ws)))
    changes = {k: {"old": old.get(k) or "", "new": v} for k, v in said.items() if v and not _same(old.get(k) or "", v)}
    answers.pop(BEFORE)
    ws.onboarding_answers = {**answers, CHANGES: changes}
    if "business" in changes:
        ws.company = said["business"]
    db.commit()
    brand_source.confirm(db, ws, said)
    from .whats_new_uses import uses
    pages = list(db.scalars(select(Site).where(Site.user_id == ws.id, Site.html != "").order_by(Site.id.desc()).limit(20)))
    ads = db.scalar(select(func.count(Campaign.id)).where(Campaign.user_id == ws.id, Campaign.status == "active")) or 0
    return {"changes": [{"key": k, **c} for k, c in changes.items()], "ads_running": ads,
            **uses(db, ws, changes),
            "pages": [{"id": s.id, "name": s.name, "live": bool(s.published)} for s in pages]}


class _as:  # noqa: N801 - reads like a sentence: known(_as(ws, answers))
    """The project with other answers, for reading only."""
    def __init__(self, ws: User, answers: dict):
        self.onboarding_answers, self.company, self.id = answers, ws.company, ws.id


def _digits(v: str) -> str:
    return re.sub(r"\D", "", v or "")[-10:]


def standing(old: str, html: bool = True, new: str = "") -> re.Pattern:
    """Finds a detail as whole words: "Rs 500" is not in "Rs 5000". Outside a page's code, capitals don't matter.
    Where the new detail already stands it is found as "new", so "Rose" to "Rose Homes" never becomes "Rose Homes Homes"."""
    form = lambda v: r"\s+".join(re.escape(w) for w in v.split())  # noqa: E731
    words = f"(?:(?P<new>{form(new)})|{form(old)})" if new else form(old)
    return re.compile(r"(?<!\w)(?<!\d[.,])" + words + r"(?!\w)(?![.,]\d)", 0 if html else re.I)


def swap(page: str, key: str, olds: list, new: str, html: bool = True) -> tuple:
    """Put a changed detail into the page where the old one stands word for word. Returns (page, whether it stood there).
    html=False for plain words (an ad, a picture, a call script)."""
    done = False
    for old in olds:
        if key == "phone":
            a, b = _digits(old), _digits(new)
            if len(a) == 10 and len(b) == 10:  # links (tel:, wa.me) and any spacing; the country code in front stays
                pat = re.compile(r"(?<!\d)((?:\+?91[\s-]?)?0?)" + r"([\s-]?)".join(a) + r"(?!\d)")
                page, n = pat.subn(lambda m: m.group(1) + "".join(x + (m.group(i + 2) if i < 9 else "") for i, x in enumerate(b)), page)
                done = done or n > 0
        elif isinstance(old, str) and len(old) >= 3:
            to = H.escape(new, quote=False) if html else new
            for form in {old, H.escape(old), H.escape(old, quote=False)} if html else {old}:
                find = standing(form, html, to)
                if any(not m["new"] for m in find.finditer(page)):
                    done = True
                    page = find.sub(lambda m: m.group() if m["new"] else to.upper() if m.group().isupper() and not form.isupper() else to, page)
    return page, done


def ask_for(changes: dict) -> str:
    """The rest, in words for the page writer."""
    lines = []
    for k, c in changes.items():
        new = ", ".join(c["new"]) if isinstance(c["new"], list) else c["new"]
        old = ", ".join(c["old"]) if isinstance(c["old"], list) else c["old"]
        lines.append(f"{FIELDS[k]}: {new}" + (f" (it was: {old})" if old else ""))
    return ("Update the page to match these details and change nothing else: " + "; ".join(lines)
            + ". Where a detail isn't on the page yet, add it where it fits. Don't invent anything")


@router.post("/api/new/pages/{site_id}")
def renew_page(site_id: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Make the page's new version and leave it waiting. The page itself is not touched."""
    from .routers.providers import writer
    from .routers.sites import _own, add_version, rewrite_page
    ws = _writer_ws(request, user)
    rate_limit(f"new-page:{ws.id}", 20, 3600)
    s = _own(db, user, site_id)
    changes = dict((ws.onboarding_answers or {}).get(CHANGES) or {})
    if not changes:
        raise HTTPException(400, "None of your details changed, so this page is already right.")
    brief, page, rest = dict(s.brief or {}), s.html or "", {}
    for k, c in changes.items():
        field = "features" if k == "services" else k
        olds = [x for x in dict.fromkeys([c["old"], brief.get(field)] if k != "services" else []) if isinstance(x, str) and x]
        page, done = swap(page, k, olds, c["new"]) if k != "services" else (page, False)
        if not done:
            rest[k] = c
        if field in ("business", "offer", "features", "phone") or field in brief:
            brief[field] = c["new"][:8] if isinstance(c["new"], list) else c["new"]
    if "phone" in changes and _digits(brief.get("whatsapp", "")) == _digits(changes["phone"]["old"]):
        brief["whatsapp"] = changes["phone"]["new"]
    left = []
    if rest:
        write = writer(db, ws.id, brief.get("writer") or "auto", agent="page_writer")
        try:
            if not write:
                raise HTTPException(503, "We couldn't update this page just now. Try again in a few minutes.")
            page = rewrite_page(write, brief, page, ask_for(rest))
        except HTTPException:
            if len(rest) == len(changes):
                raise
            left = list(rest)  # the plain swaps still count; the owner is told what's left
    now = db.scalar(select(SiteVersion).where(SiteVersion.site_id == s.id, SiteVersion.page == "", SiteVersion.html == s.html)
                    .order_by(SiteVersion.number.desc()).limit(1))
    now = now or add_version(db, s, "Before your new details")
    fresh = add_version(db, s, "Your new details, waiting for your OK", "ai", html=page)
    fresh.brief = brief
    db.commit()
    return {"id": s.id, "name": s.name, "live": bool(s.published), "now": now.id, "fresh": fresh.id, "left": left}
