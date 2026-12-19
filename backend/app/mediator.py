"""The mediator: one step every generation passes through (owner decision 2026-12-07).

1. Understand: read what the owner asked (prompt_sense) and ask one short question only when nothing usable is left.
2. Guard: stop requests that ad platforms reject or that would mislead customers, before any credits are spent.
3. Enrich: add what we know (brand kit is applied by the callers; extra context comes from registered enrichers,
   e.g. the competitor-ads phase plugs in with `register_enricher`).
4. Check the result: text results are checked and quietly redone once when they break the rules (`checked`).
   Pages keep their own audit and auto-fix loop (quality.audit_page, page_score.improve); pictures and videos are
   not re-checked here, because a vision check would cost a second paid run.
"""
import logging
import re
from typing import Callable, List, Optional

from fastapi import HTTPException

from .prompt_sense import read_prompt
from .quality import RISKY_RE

log = logging.getLogger(__name__)

# Asks we refuse before generating: ad platforms reject them and they mislead customers. Narrower than RISKY_RE,
# which also flags softer wording ("best in the city") that only gets a warning on a finished page.
BLOCK = [
    (re.compile(r"\b(?:guaranteed?|100%|permanent(?:ly)?)\s+(?:cure|cured|healing|weight loss|results?|returns?|profit|"
                r"income|approval|admission|selection)\b|\bcures?\s+(?:diabetes|cancer|covid|bp|thyroid|hair loss|acne|"
                r"infertility)\b|\bno side[- ]effects\b|\blose \d+\s?(?:kg|kgs|lbs|pounds) in\b|\bdouble your "
                r"(?:money|income|investment)\b", re.I),
     "Ads can't promise health or money results, so this wasn't made. Describe what you offer instead, "
     "e.g. “personal diet plans with weekly check-ins”."),
    (re.compile(r"\b(?:fake|made[- ]up|invented)\s+(?:reviews?|testimonials?|ratings?|customers?|discounts?|offers?|"
                r"prices?)\b", re.I),
     "We can't make up reviews, customers or offers. Tell us a real one and we'll use it."),
    (re.compile(r"\b(?:celebrity|bollywood star|cricketer|actor|actress)\s+(?:endors\w*|approved|recommend\w*|"
                r"using|holding)\b|\bendorsed by\s+(?:a\s+)?(?:celebrity|bollywood|actor|cricketer)\b", re.I),
     "Ads can't show a famous person endorsing you without their permission. Show your product or a real customer instead."),
    (re.compile(r"\b(?:government|govt|rbi|sebi|fssai|who)[- ](?:approved|certified|backed)\b", re.I),
     "We can't claim a government approval in an ad unless you hold it. If you do, add it to your business details first."),
]

VAGUE = {"ad", "ads", "post", "poster", "image", "picture", "photo", "video", "reel", "banner", "something", "anything",
         "nice", "good", "cool", "make", "create", "generate", "a", "an", "the", "me", "my", "for", "please", "one"}


def guard(text: str) -> Optional[str]:
    """The reason to refuse this ask, or None."""
    for pattern, message in BLOCK:
        if pattern.search(text or ""):
            return message
    return None


def understand(text: str, kind: str) -> dict:
    """What the owner asked, plus one short question when nothing concrete is left to draw or write."""
    sense = read_prompt(text or "")
    words = [w for w in re.findall(r"[^\W\d_]+", (text or "").lower()) if w not in VAGUE]
    noun = {"video": "video", "page": "page", "copy": "ad"}.get(kind, "picture")
    sense["question"] = None if words else f"What should the {noun} show? Name your product or service in a few words."
    return sense


def before(kind: str, text: str) -> dict:
    """Run before any credits are spent. Raises 422 with a short, owner-facing reason; otherwise returns the reading."""
    problem = guard(text)
    if problem:
        log.info("mediator refused a %s ask", kind)
        raise HTTPException(422, problem)
    sense = understand(text, kind)
    if sense["question"] and kind != "page":  # pages already ask for missing facts (quality.review_brief)
        raise HTTPException(422, sense["question"])
    return sense


# ---- enrich: a clean hook other features feed ---------------------------------------------------
Enricher = Callable[..., Optional[str]]
ENRICHERS: List[Enricher] = []


def register_enricher(fn: Enricher) -> Enricher:
    """fn(db=, user=, kind=, idea=) -> extra context for the writer, or None. A failing enricher is skipped."""
    if fn not in ENRICHERS:
        ENRICHERS.append(fn)
    return fn


def enrich(db, user, kind: str, idea: str, limit: int = 1200) -> str:
    bits = []
    for fn in ENRICHERS:
        try:
            extra = fn(db=db, user=user, kind=kind, idea=idea)
        except Exception:  # noqa: BLE001 - extra context must never break a generation
            log.warning("mediator enricher %s failed", getattr(fn, "__name__", fn), exc_info=True)
            continue
        if extra and extra.strip():
            bits.append(extra.strip())
    return " ".join(bits)[:limit]


# ---- check the result -----------------------------------------------------------------------------
def problems(text: str) -> List[str]:
    """Rule breaks in a written result: refused claims and wording ad platforms flag."""
    text = text or ""
    found = [m.group(0) for m in RISKY_RE.finditer(text)]
    found += [m.group(0) for m in (p.search(text) for p, _ in BLOCK) if m]
    return list(dict.fromkeys(found))


def checked(make: Callable[[str], object], text_of: Callable[[object], str]):
    """make(note) -> result. Redo once, quietly, with a note when the first result breaks the rules; keep the cleaner one."""
    first = make("")
    bad = problems(text_of(first)) if first else []
    if not bad:
        return first
    second = make("Don't use these phrases or any like them: " + ", ".join(f"“{b}”" for b in bad[:5]) + ".")
    if second and len(problems(text_of(second))) < len(bad):
        return second
    return first


from . import house_rules  # noqa: E402,F401 - registers the house rules for every generation (app/house_rules.py)
