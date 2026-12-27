"""Something new, for what the owner already made: ads, pictures, videos and the call assistant (owner, 2026-12-27).
Pages are in whats_new.py.

Only things that show an old detail are listed, and the new detail goes in where the old one stands, so nothing is
generated again and no plan limit is used. Every one is shown old beside new first; looking changes nothing they have:

  an ad not launched yet   changed when they press use; the old one is a version they can go back to
  a launched ad            stays exactly as it is; the new one is a draft beside it, and nothing is spent
  the call assistant       changed when they press use; the old script is a version they can go back to
  a picture or a video     a new copy beside the old one, which stays
"""
import copy
import re
from types import SimpleNamespace
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .models import Asset, Campaign, MadeVersion, User, VoiceAgent
from .projects import _writer_ws
from .security import current_user, rate_limit
from .whats_new import CHANGES, FIELDS, known, standing, swap

router = APIRouter()
MEDIA_KEYS = ("image_url", "video_url", "images")
AD_LINES = {"headline": "Headline", "headlines": "Headline", "text": "Text", "texts": "Text", "description": "Description",
            "cta": "Button", "link": "Link", "hashtags": "Hashtags"}
SCRIPT_LINES = {"name": "Name", "greeting": "First words", "questions": "Questions", "handoff_number": "Passes calls to",
                "instructions": "How it talks"}
LATEST = "Latest details from the owner, which replace any older ones: "


# ---- putting the new details into words --------------------------------------------------------------------
def put_in(v, changes: dict) -> tuple:
    """(v with the new details where the old ones stood, whether any did). Works through lists and dicts."""
    if isinstance(v, dict):
        got = {k: put_in(x, changes) for k, x in v.items()}
        return {k: x for k, (x, _) in got.items()}, any(hit for _, hit in got.values())
    if isinstance(v, list):
        got = [put_in(x, changes) for x in v]
        return [x for x, _ in got], any(hit for _, hit in got)
    if not isinstance(v, str):
        return v, False
    hit = False
    address = v.startswith(("http://", "https://", "/"))  # only a phone number is ever changed inside a link
    for k, c in changes.items():
        if k != "services" and (k == "phone" or not address):
            v, done = swap(v, k, [c["old"]], c["new"], html=False)
            hit = hit or done
    return v, hit


def dropped(v, changes: dict) -> list:
    """Services the owner no longer has that these words still name: only the owner knows what to say instead."""
    c = changes.get("services") or {}
    now = {s.lower() for s in c.get("new") or []}
    gone = [s for s in c.get("old") or [] if len(s) >= 3 and s.lower() not in now]
    words = " \n".join(_strings(v))
    return [s for s in gone if standing(s, html=False).search(words)]


def _strings(v) -> list:
    if isinstance(v, dict):
        v = list(v.values())
    if isinstance(v, list):
        return [s for x in v for s in _strings(x)]
    return [v] if isinstance(v, str) else []


# ---- pictures and videos -----------------------------------------------------------------------------------
def _words(a: Asset):
    """The words AIMVA set over this picture or video, which can be set again; None when there are none."""
    p = a.params or {}
    if a.kind == "image":
        return p.get("text_layers") if p.get("text_plain_url") or p.get("text_base_url") else None
    return {k: (p.get("words_plan") or {}).get(k) or "" for k in ("words", "button")} if p.get("text_plain_url") else None


def _painted(a: Asset, changes: dict) -> bool:
    """It was asked for with an old detail, but AIMVA didn't set the words, so they may be part of the picture itself."""
    p = a.params or {}
    some = {k: c for k, c in changes.items() if k in ("phone", "offer", "price_from")}
    return _words(a) is None and put_in([a.prompt, p.get("headline"), p.get("cta")], some)[1]


def _assets(db: Session, ws: User, kind: str) -> list:
    """Their newest finished ones, without those that already have a newer version."""
    rows = list(db.scalars(select(Asset).where(Asset.user_id == ws.id, Asset.kind == kind, Asset.status == "done", Asset.url != "")
                           .order_by(Asset.id.desc()).limit(100)))
    older = {(a.params or {}).get("edited_from" if kind == "image" else "parent") for a in rows}
    return [a for a in rows if a.id not in older]


def new_copy(db: Session, ws: User, a: Asset, changes: dict) -> Optional[Asset]:
    """The same picture or video with the new details in its words, as a new version. None when its words don't change.
    Asking twice gives the same copy."""
    words = _words(a)
    fresh, hit = put_in(words, changes) if words else (None, False)
    if not hit:
        return None
    link = "edited_from" if a.kind == "image" else "parent"
    for b in db.scalars(select(Asset).where(Asset.user_id == ws.id, Asset.kind == a.kind, Asset.id > a.id, Asset.status == "done")):
        if (b.params or {}).get(link) == a.id and _words(b) == fresh:
            return b
    from .routers import content as C
    p = a.params
    if a.kind == "image":
        from . import image_edit as IE
        from . import text_layers as TL
        plain = p.get("text_plain_url") or p["text_base_url"]
        try:
            out = TL.render(IE.open_rgb(C._asset_bytes(SimpleNamespace(url=plain))), fresh)
        except IE.EditFailed as e:
            raise C._edit_error(e)
        base = {k: p[k] for k in ("text_base", "text_base_url") if p.get(k)}
        return C._save_version(db, ws, a, out, {**base, "text_layers": fresh, "text_plain_url": plain, "edit_kind": "text",
                                                "edit_engine": "AIMVA text", "edit_precise": True}, "New details")
    from . import video_text
    plan, plain = {**(p.get("words_plan") or {}), **fresh}, p["text_plain_url"]
    raw = C._asset_bytes(SimpleNamespace(url=plain)) if plain.startswith("/api/files/") else C.P.download(plain, C.P.MAX_VIDEO_BYTES, "the video host")
    done = video_text.typeset(raw, plan["words"], plan["button"], plan.get("colors"), plan.get("context", a.prompt))
    if not done:
        raise HTTPException(502, "Couldn't set the new words on this video. Try again, or change them on the video itself.")
    keep = {k: v for k, v in p.items() if k not in ("job", "retry", "request", "changes")}
    b = Asset(user_id=ws.id, kind="video", prompt=a.prompt, model=a.model, status="done",
              url="/api/files/" + C.save_media(ws.id, done[0], "video"),
              params={**keep, "parent": a.id, "words_plan": plan, "text_layers": done[1]})
    db.add(b)
    db.commit()
    return b


# ---- ads ---------------------------------------------------------------------------------------------------
def _ad_words(c: Campaign) -> dict:
    return {"creative": {k: v for k, v in (c.creative or {}).items() if k not in MEDIA_KEYS},
            "thank_you": (c.lead_form or {}).get("thank_you")}


def _ad_media(db: Session, ws: User, c: Campaign) -> list:
    cr = c.creative or {}
    images = cr.get("images") if isinstance(cr.get("images"), list) else []
    urls = [u for u in (cr.get("image_url"), cr.get("video_url"), *images) if isinstance(u, str) and u]
    return list(db.scalars(select(Asset).where(Asset.user_id == ws.id, Asset.url.in_(urls)))) if urls else []


def launched(c: Campaign) -> bool:
    return bool(c.external_id) or c.status != "draft"


def new_ad(db: Session, ws: User, c: Campaign, changes: dict) -> dict:
    """{creative, thank_you, swapped: {old url: new url}, left, painted}. Nothing on the ad is touched."""
    words, _ = put_in(_ad_words(c), changes)
    media, swapped = _ad_media(db, ws, c), {}
    for a in media:
        b = new_copy(db, ws, a, changes)
        if b:
            swapped[a.url] = b.url
    creative = {**(c.creative or {}), **words["creative"]}
    for k in ("image_url", "video_url"):
        if creative.get(k) in swapped:
            creative[k] = swapped[creative[k]]
    if isinstance(creative.get("images"), list):
        creative["images"] = [swapped.get(u, u) if isinstance(u, str) else u for u in creative["images"]]
    return {"creative": creative, "thank_you": words["thank_you"], "swapped": swapped,
            "left": dropped(_ad_words(c), changes), "painted": any(_painted(a, changes) for a in media)}


def _ad_listed(db: Session, ws: User, c: Campaign, changes: dict) -> bool:
    if put_in(_ad_words(c), changes)[1] or dropped(_ad_words(c), changes):
        return True
    return any(put_in(_words(a), changes)[1] or _painted(a, changes) for a in _ad_media(db, ws, c))


# ---- the call assistant ------------------------------------------------------------------------------------
def new_script(ws: User, a: VoiceAgent, changes: dict) -> dict:
    """The script with the new details, and one line of what is true now: on a call it also reads the newest page,
    which may still say the old thing."""
    from .made import SCRIPT_KEYS
    script = {k: copy.deepcopy(getattr(a, k)) for k in SCRIPT_KEYS}
    script["instructions"] = re.sub(r"\s*" + re.escape(LATEST) + r"[^\n]*", "", script["instructions"] or "")
    script, _ = put_in(script, changes)
    script["name"] = script["name"][:120]
    facts = "; ".join(f"{FIELDS[k]}: {_say(v)}" for k, v in known(ws).items())
    script["instructions"] = f"{script['instructions']}\n{LATEST}{facts}".strip()
    return script


def _say(v) -> str:
    return ", ".join(x for x in v if isinstance(x, str)) if isinstance(v, list) else str(v or "")


# ---- what the owner sees -----------------------------------------------------------------------------------
def uses(db: Session, ws: User, changes: dict) -> dict:
    """What they already have that these changes touch. Pages are listed by whats_new.finish."""
    if not changes:
        return {"ads": [], "pictures": [], "videos": [], "calls": []}
    ads = db.scalars(select(Campaign).where(Campaign.user_id == ws.id).order_by(Campaign.id.desc()).limit(50))
    agents = db.scalars(select(VoiceAgent).where(VoiceAgent.user_id == ws.id).order_by(VoiceAgent.id).limit(5))

    def shown(kind):
        out = []
        for a in _assets(db, ws, kind):
            words = _words(a)
            hit = put_in(words, changes)[1]
            if hit or dropped(words, changes) or _painted(a, changes):
                out.append({"id": a.id, "name": a.prompt[:80], "url": a.url, "by_hand": not hit})
        return out[:20]
    return {"ads": [{"id": c.id, "name": c.name, "live": c.status == "active", "launched": launched(c)}
                    for c in ads if _ad_listed(db, ws, c, changes)][:20],
            "pictures": shown("image"), "videos": shown("video"),
            "calls": [{"id": a.id, "name": a.name, "live": a.enabled is not False} for a in agents]}


def _lines(names: dict, old: dict, new: dict) -> list:
    return [{"what": label, "old": _say(old.get(k)), "new": _say(new.get(k))} for k, label in names.items() if old.get(k) != new.get(k)]


def _open(db: Session, request: Request, user: User, M, ref_id: int) -> tuple:
    ws = _writer_ws(request, user)
    rate_limit(f"new-use:{ws.id}", 200, 3600)  # looking and using are one press each, for up to 20 of a kind
    obj = db.get(M, ref_id)
    if not obj or obj.user_id != ws.id:
        raise HTTPException(404, "Not found.")
    changes = dict((ws.onboarding_answers or {}).get(CHANGES) or {})
    if not changes:
        raise HTTPException(400, "None of your details changed, so this is already right.")
    return ws, obj, changes


@router.post("/api/new/ads/{cid}")
def see_ad(cid: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    ws, c, changes = _open(db, request, user, Campaign, cid)
    new, old = new_ad(db, ws, c, changes), c.creative or {}
    lines = _lines(AD_LINES, old, new["creative"])
    lines += _lines({"thank_you": "Thank-you message"}, c.lead_form or {}, new)
    media = next(({"kind": kind, "old": u, "new": new["swapped"][u]} for kind, u in
                  (("video", old.get("video_url")), ("image", old.get("image_url"))) if u in new["swapped"]), None)
    return {"lines": lines, "media": media, "left": new["left"], "painted": new["painted"],
            "same": not lines and not new["swapped"]}


@router.post("/api/new/ads/{cid}/use")
def use_ad(cid: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from .made import _person, _with_campaign, record
    from .routers.campaigns import _fresh_form
    ws, c, changes = _open(db, request, user, Campaign, cid)
    new = new_ad(db, ws, c, changes)
    if launched(c):
        d = Campaign(user_id=ws.id, platform=c.platform, name=f"{c.name[:180]} (new details)", objective=c.objective,
                     daily_budget=c.daily_budget, creative=new["creative"], targeting=dict(c.targeting or {}),
                     lead_form=_fresh_form(c.lead_form), product_id=c.product_id)
        db.add(d)
        db.flush()
        d.creative = {**d.creative, "link": _with_campaign(d.creative.get("link") or "", d.id)}  # its leads count for it, not the old ad
    else:
        d, back = c, _before(db, "campaign", c, _person(request))
        d.creative = new["creative"]
    if new["thank_you"]:
        d.lead_form = {**(d.lead_form or {}), "thank_you": new["thank_you"]}
    record(db, "campaign", d, _person(request), note="Your new details")
    db.commit()
    return {"draft": d.id} if d is not c else {"back": back}


@router.post("/api/new/calls/{aid}")
def see_calls(aid: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from .routers.voice import CALL_TYPES
    ws, a, changes = _open(db, request, user, VoiceAgent, aid)
    new, old = new_script(ws, a, changes), {k: getattr(a, k) for k in (*SCRIPT_LINES, "call_types")}
    plain = lambda s: (s or "").split(LATEST)[0].strip()  # noqa: E731 - the line of details is shown as details, below
    lines = _lines(SCRIPT_LINES, {**old, "instructions": plain(old["instructions"])}, {**new, "instructions": plain(new["instructions"])})
    for k, t in CALL_TYPES.items():
        was, now = (old["call_types"] or {}).get(k), (new["call_types"] or {}).get(k)
        if was != now:
            lines.append({"what": t["label"], "old": " ".join(_strings(was)), "new": " ".join(_strings(now))})
    lines += [{"what": f"Tells callers your {FIELDS[k]}", "old": _say(c["old"]), "new": _say(c["new"])} for k, c in changes.items()]
    return {"lines": lines, "media": None, "left": dropped(new | {"instructions": plain(new["instructions"])}, changes), "same": False}


@router.post("/api/new/calls/{aid}/use")
def use_calls(aid: int, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    from .made import _person, _script_changed, record
    ws, a, changes = _open(db, request, user, VoiceAgent, aid)
    back = _before(db, "call_script", a, _person(request))
    _script_changed(a, new_script(ws, a, changes))
    record(db, "call_script", a, _person(request), note="Your new details")
    db.commit()
    return {"back": back}


@router.post("/api/new/{kind}/{asset_id}")
def see_asset(kind: Literal["pictures", "videos"], asset_id: int, request: Request, user: User = Depends(current_user),
              db: Session = Depends(get_db)):
    """The copy with the new details. The old one stays, so there is nothing to go back from."""
    ws, a, changes = _open(db, request, user, Asset, asset_id)
    if a.kind != ("image" if kind == "pictures" else "video"):
        raise HTTPException(404, "Not found.")
    b = new_copy(db, ws, a, changes)
    if not b:
        raise HTTPException(409, "These words need changing by hand.")
    return {"lines": [], "media": {"kind": a.kind, "old": a.url, "new": b.url}, "left": dropped(_words(b), changes), "same": False, "id": b.id}


def _before(db: Session, kind: str, obj, by: Optional[int]) -> int:
    """The version to go back to: what it looks like right now."""
    from .made import record
    last = db.scalar(select(MadeVersion).where(MadeVersion.kind == kind, MadeVersion.ref_id == obj.id)
                     .order_by(MadeVersion.number.desc()).limit(1))
    now = record(db, kind, obj, by, note="Before your new details")
    if last and last.data == now.data:
        db.delete(now)
        db.flush()
        return last.id
    return now.id
