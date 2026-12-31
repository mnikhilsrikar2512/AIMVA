"""Test leads (design.md 12.1a, 12.5): a lead sent only to check that leads reach the owner. It is kept and shown,
marked "Test", but never counted: not in Home or Results numbers, cost per lead, milestones, reports or the signals
sent back to Meta. Its welcome and owner alert still go out, because checking those is the point of the test.

A lead is a test when:
- Meta's Lead Ads Testing Tool made it: Meta fills every answer with "<test lead: dummy data for ...>";
- its phone is one of the AIMVA team's test numbers (TEST_LEAD_PHONES, comma separated);
- it came from the "Send yourself a test lead" link, shown only to the AIMVA team during the pilot (the page link carries a signed aimva_test token);
- the owner marked it as a test on the lead.
"""
import hashlib
import hmac
import re

from sqlalchemy import false

from .config import settings
from .models import Lead

META_DUMMY = re.compile(r"<\s*test lead", re.I)


def _digits(phone: str) -> str:
    return re.sub(r"\D", "", phone or "")[-10:]


def team_phones() -> set:
    return {_digits(p) for p in (settings.test_lead_phones or "").split(",") if _digits(p)}


def looks_like_test(**fields) -> bool:
    if any(META_DUMMY.search(str(fields.get(k) or "")) for k in ("name", "email", "phone", "message")):
        return True
    d = _digits(fields.get("phone") or "")
    return bool(d) and d in team_phones()


def page_token(slug: str) -> str:
    """The signed value of ?aimva_test= on the owner's own test link for one page."""
    return hmac.new(settings.secret_key.encode(), f"test-lead:{slug}".encode(), hashlib.sha256).hexdigest()[:16]


def page_token_ok(slug: str, token: str) -> bool:
    return bool(token) and hmac.compare_digest(page_token(slug), token)


def real(q):
    """Leave test leads out of a select over Lead."""
    return q.where(Lead.is_test.is_(false()))


def drop(leads) -> list:
    return [l for l in leads if not getattr(l, "is_test", False)]
