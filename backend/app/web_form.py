"""Leads from a form on the owner's own website, one AIMVA didn't make (owner, 2026-12-26).

The owner pastes one script line on their site, once. When a visitor sends a form that has a phone number or email,
the script sends AIMVA a copy and the site's own form carries on as before. From there it is a lead like any other.

- The key in the line names the project and is signed. It sits in the site's public code, so it can only add leads:
  it never reads anything.
- Forms with a password or card field, search boxes, and fields that look private (OTP, Aadhaar, PAN, bank) are skipped
  in the visitor's browser, so those never leave the page.
- AIMVA didn't write the form, so it can't assume the visitor agreed to messages. Unless they ticked a box saying so,
  automatic messages wait as drafts for the owner (consent.may_message).

The connection is an Integration row, provider "webform", made when the line is first seen on a site.
"""
import hashlib
import hmac
import json
import re
from typing import Optional
from urllib.parse import urlparse

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import Integration, User, utcnow
from .security import client_ip, current_user, rate_limit
from .services import one_phone

router = APIRouter()
PROVIDER = "webform"
MAX_BODY = 40_000  # 2,300 letters of Hindi or Telugu take 9 bytes each once encoded


def key_for(user_id: int) -> str:
    sig = hmac.new(settings.secret_key.encode(), f"web-form:{user_id}".encode(), hashlib.sha256).hexdigest()[:20]
    return f"{user_id}-{sig}"


def _project(db: Session, key: str) -> Optional[User]:
    uid = key.split("-")[0]
    if not re.fullmatch(r"[0-9]{1,12}", uid) or not hmac.compare_digest(key_for(int(uid)).encode(), key.encode()):
        return None
    return db.get(User, int(uid))


def _row(db: Session, user_id: int) -> Optional[Integration]:
    return db.scalar(select(Integration).where(Integration.user_id == user_id, Integration.provider == PROVIDER))


def _note(db: Session, user_id: int, **meta) -> None:
    row = _row(db, user_id)
    if not row:
        row = Integration(user_id=user_id, provider=PROVIDER, meta={})
        db.add(row)
    row.meta = {**(row.meta or {}), **meta}
    db.commit()


def _host(url: str) -> str:
    """The website's name, or "" for anything that isn't an outside website (AIMVA's own screens included)."""
    try:
        host = (urlparse(url or "").hostname or "").lower()
    except ValueError:
        return ""
    if not re.fullmatch(r"[a-z0-9.-]{3,100}", host) or host == urlparse(settings.frontend_url).hostname:
        return ""
    return host.removeprefix("www.")


def status(db: Session, user_id: int) -> dict:
    row = _row(db, user_id)
    m = (row.meta or {}) if row else {}
    state = "off" if m.get("off") else "connected" if m.get("last_at") else "found" if m.get("found_at") else "new"
    return {"state": state, "site": m.get("site", ""), "last_at": m.get("last_at", ""),
            "code": f'<script async src="{settings.public_url}/api/public/form/{key_for(user_id)}.js"></script>'}


@router.get("/api/web-form")
def get_status(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return status(db, user.id)


@router.delete("/api/web-form")
def stop(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Ignore the site's entries from now on, even while the line is still on the site."""
    _note(db, user.id, off=True)
    return status(db, user.id)


@router.post("/api/web-form")
def start_again(user: User = Depends(current_user), db: Session = Depends(get_db)):
    _note(db, user.id, off=False)
    return status(db, user.id)


@router.get("/api/public/form/{key}.js")
def script(key: str, request: Request, db: Session = Depends(get_db)):
    user = _project(db, key)
    if not user:
        return Response("", status_code=404, media_type="application/javascript")
    site = _host(request.headers.get("referer", ""))
    row = _row(db, user.id)
    if site and not (row and (row.meta or {}).get("found_at")):
        _note(db, user.id, found_at=utcnow().isoformat(), site=site)
    js = SCRIPT.replace("__URL__", json.dumps(f"{settings.public_url}/api/public/form/{key}"))
    return Response(js, media_type="application/javascript", headers={
        "Cache-Control": "public, max-age=3600", "Cross-Origin-Resource-Policy": "cross-origin"})


@router.post("/api/public/form/{key}")
async def entry(key: str, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db)):
    """One copy of a form entry. Always the same small answer: a public address shouldn't say what it kept."""
    done = Response(status_code=204, headers={"Access-Control-Allow-Origin": "*"})
    user = _project(db, key)
    size = request.headers.get("content-length", "")
    if not user or not size.isdigit() or int(size) > MAX_BODY:
        return done
    ip = client_ip(request)
    rate_limit(f"webform:{user.id}:{ip}", 10, 600)
    rate_limit(f"publead-ip:{ip}", 30, 3600)  # shared with AIMVA's own pages
    if ((_row(db, user.id) or Integration(meta={})).meta or {}).get("off"):
        return done
    try:
        form = await request.form()
    except Exception:  # noqa: BLE001 - not a form at all
        return done
    get = lambda k, n: str(form.get(k, "") or "").replace("\x00", "")[:n].strip()  # noqa: E731
    name, email, phone = get("name", 160), get("email", 255), one_phone(get("phone", 80))[:40]
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        email = ""
    if not 8 <= len(re.sub(r"\D", "", phone)) <= 15:
        phone = ""
    if not (email or phone):
        return done
    rate_limit(f"webform-contact:{user.id}:{re.sub(r'[^0-9]', '', phone)[-10:] or email.lower()}", 3, 3600)
    page = get("page", 300)
    site = _host(request.headers.get("origin", "")) or _host(page)
    message = "\n".join(x for x in (get("message", 1500), get("more", 800)) if x)
    if site:
        message = f"{message}\nCame from: {site}{urlparse(page).path[:100] if _host(page) == site else ''}".strip()
    agreed = get("agreed", 400)
    from .routers.leads import create_lead
    create_lead(db, user.id, bg, name=name, email=email, phone=phone, message=message, source="website",
                source_ref=site[:120], event={"title": f"Sent the form on {site or 'your website'}"},
                consent={"contact": bool(agreed), "ref": site, "ip": ip, "user_agent": request.headers.get("user-agent", ""),
                         "notice": f"Ticked on {site or 'the website'}: {agreed}" if agreed else
                         f"Sent the form on {site or 'the business website'}. They weren't asked about messages from the business."})
    _note(db, user.id, last_at=utcnow().isoformat(), **({"site": site} if site else {}))
    return done


# Runs on other people's websites: no libraries, no cookies, and every step guarded so it can never break their page.
SCRIPT = r"""(function () {
  if (window.__aimvaForm) return; window.__aimvaForm = 1;
  var URL_ = __URL__, sent = {};
  var PRIVATE = /pass(word|code)|\botp\b|cvv|cvc|card.?(no|num)|aadhaa?r|\bpan\b|pan.?(no|num|card)|account.?(no|num)|ifsc|\bupi\b|\bpin\b|captcha|token|ssn|birth|\bdob\b/i;
  function words(el) {
    var l = el.labels && el.labels[0] ? el.labels[0].textContent : "";
    return (l || el.getAttribute("aria-label") || el.placeholder || el.name || "").replace(/[\s*:]+/g, " ").trim().slice(0, 300);
  }
  function read(form) {
    var out = { name: "", email: "", phone: "", message: "", agreed: "" }, more = [], els = form.elements, i;
    for (i = 0; i < els.length; i++) {
      if (els[i].type === "password" || els[i].type === "search" || /^cc-/.test(els[i].autocomplete || "")) return null;
    }
    for (i = 0; i < els.length; i++) {
      var el = els[i], type = (el.type || "").toLowerCase(), label = words(el), v = (el.value || "").trim();
      var hint = [el.name, el.id, el.autocomplete, label].join(" ").replace(/[_-]+/g, " ");
      if (!v || el.disabled || /^(hidden|file|submit|button|reset|image|fieldset)$/.test(type) || PRIVATE.test(hint)) continue;
      if (type === "checkbox" || type === "radio") {
        if (!el.checked) continue;
        if (type === "checkbox" && /\b(contact|call|whats ?app|message|sms|e ?mail) (me|us|you)\b|\b(agree|consent|happy|ok(ay)?)\b.*\b(contact|call|whats ?app|messag|sms|e ?mail)/i.test(label)) { out.agreed = label; continue; }
        more.push((el.name || "Choice").replace(/[_\[\]-]+/g, " ").trim() + ": " + (label || v)); continue;
      }
      if (type === "email" || /e ?mail/i.test(hint)) { out.email = out.email || v; continue; }
      if (type === "tel" || /phone|mobile|whats ?app|\btel\b|contact ?(no|num)/i.test(hint)) { out.phone = out.phone || v; continue; }
      if (el.tagName === "TEXTAREA") { out.message = out.message ? out.message + "\n" + v : v; continue; }
      if (/name/i.test(hint) && !/company|business|user ?name|project/i.test(hint)) { out.name = (out.name ? out.name + " " : "") + v; continue; }
      if (el.tagName === "SELECT" && el.selectedIndex >= 0) v = el.options[el.selectedIndex].text.trim();
      more.push((label ? label.slice(0, 60) + ": " : "") + v);
    }
    // Kept short here: a body over the limit is refused, and the lead would be lost with it.
    out.message = (out.message || "").slice(0, 1500); out.more = more.join("\n").slice(0, 800);
    out.name = (out.name || "").slice(0, 160);
    return out.email || out.phone ? out : null;
  }
  document.addEventListener("submit", function (e) {
    try {
      var data = read(e.target); if (!data) return;
      data.page = location.origin + location.pathname;
      var body = new URLSearchParams(data), id = body.toString();
      if (sent[id]) return; sent[id] = 1;
      if (!(navigator.sendBeacon && navigator.sendBeacon(URL_, body)))
        fetch(URL_, { method: "POST", body: body, mode: "no-cors", keepalive: true }).catch(function () {});
    } catch (err) {}
  }, true);
})();
"""
