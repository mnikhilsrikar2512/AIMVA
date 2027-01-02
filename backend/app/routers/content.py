"""Image & video generation.

Images: fal.ai models when a fal key is connected, otherwise the free, keyless Pollinations
(github.com/pollinations/pollinations) FLUX endpoint so the module works out of the box.
Videos: fal.ai queue API (needs a key). The key never reaches the browser.
"""
import logging
import random
import re
import uuid
from types import SimpleNamespace
from typing import List, Literal, Optional
from urllib.parse import quote

import httpx
from PIL import Image
from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import discreet, malware, mediator
from ..config import settings
from ..db import get_db
from ..prompt_sense import read_prompt
from .. import providers as P
from ..brand import BadImage, brand_prompt, composite_logo, data_uri, fetch_image, primary_logo, save_generated, save_media
from ..brand_book import effective_kit
from ..models import Asset, BrandAsset, User
from ..pictures import OPENABLE
from ..security import current_user, rate_limit
from ..services import integration_secret
from .providers import http_error, resolve, writer

router = APIRouter(prefix="/api/content", tags=["content"])
log = logging.getLogger(__name__)

IMAGE_MODELS = [
    {"id": "pollinations/flux", "label": "FLUX (free, no key)", "provider": "pollinations"},
    {"id": "pollinations/turbo", "label": "Turbo (free, no key)", "provider": "pollinations"},
    {"id": "fal-ai/flux/schnell", "label": "FLUX Schnell", "provider": "fal"},
    {"id": "fal-ai/flux-pro/v1.1", "label": "FLUX 1.1 Pro", "provider": "fal"},
    {"id": "fal-ai/stable-diffusion-v35-large", "label": "Stable Diffusion 3.5", "provider": "fal"},
]
# audio: whether the model renders sound itself. durations: values each fal endpoint accepts.
VIDEO_MODELS = [
    {"id": "fal-ai/ltx-2/text-to-video", "label": "LTX-2 (with audio, open weights)", "provider": "fal",
     "audio": True, "durations": ["6", "8", "10"], "aspect_ratio": False},
    {"id": "fal-ai/luma-dream-machine/ray-2", "label": "Luma Ray 2", "provider": "fal",
     "audio": False, "durations": ["5s", "9s"], "aspect_ratio": True},
    {"id": "fal-ai/kling-video/v2.1/standard/text-to-video", "label": "Kling 2.1", "provider": "fal",
     "audio": False, "durations": ["5", "10"], "aspect_ratio": True},
    {"id": "fal-ai/ltx-video", "label": "LTX Video (fast, open weights)", "provider": "fal",
     "audio": False, "durations": [], "aspect_ratio": True},
]
VIDEO_BY_ID = {m["id"]: m for m in VIDEO_MODELS}
SOUND_MODEL = "fal-ai/mmaudio-v2"  # open-source video-to-audio: adds matching sound to silent clips
SIZES = {"1:1": (1024, 1024), "4:5": (896, 1120), "9:16": (768, 1344), "16:9": (1344, 768), "1.91:1": (1200, 628)}
# Pictures meant for ads are drawn at least as big as the placement they're exported to (AD_SIZES), so the ad set
# never has to enlarge them. Multiples of 16, about 2 MP at most. Owner decision 2026-12-03: ads only (it costs
# roughly 1.5-2x per picture), everything else keeps SIZES.
AD_GEN_SIZES = {"1:1": (1088, 1088), "4:5": (1088, 1360), "9:16": (1088, 1920), "16:9": (1920, 1088), "1.91:1": (1216, 640)}
AD_WORDS = re.compile(r"\b(ads?|advert\w*|campaigns?|promo\w*|reels?|sponsored)\b", re.I)


def _fal_key(db: Session, user: User) -> str:
    """The platform's studio key (app/ai_registry.py); a user's own key only when ALLOW_USER_AI_KEYS is on."""
    from .. import ai_registry
    own = integration_secret(db, user.id, "fal").get("api_key") if ai_registry.user_keys_allowed() else ""
    return own or ai_registry.key_for("image", "fal") or ai_registry.key_for("video", "fal") or ai_registry.key_for("image_edit", "fal")


def _fal_failed(r: httpx.Response) -> HTTPException:
    """Turn fal.ai failures into messages a user can act on."""
    if r.status_code in (401, 403):
        try:
            detail = str(r.json().get("detail", ""))
        except ValueError:
            detail = r.text
        if "balance" in detail.lower() or "locked" in detail.lower():
            return HTTPException(402, "Your fal.ai account is out of credit. Add credit at fal.ai/dashboard/billing.")
        return HTTPException(400, "fal.ai rejected your API key. Reconnect it in Settings → Integrations → fal.ai.")
    if r.status_code == 422:
        return HTTPException(400, f"fal.ai couldn't use these settings: {r.text[:200]}")
    return HTTPException(502, f"fal.ai error ({r.status_code}): {r.text[:200]}")


def _public_engine(name: str) -> str:
    """The editing engine as a customer sees it (the same names as the engine picker), never a supplier or model."""
    if name.startswith("Free FLUX") or name.startswith("Free "):
        return "AIMVA quick edit (approximate)"
    if name.startswith("FLUX Fill"):
        return "AIMVA Studio edit (precise)"
    return "AIMVA Studio edit" if discreet.leaks(name) else name


def _public_label(label: str, kind: str) -> str:
    """What a customer sees as the engine name: neutral, never a supplier or model name."""
    if not label:
        return label
    if discreet.is_builtin_model(label):
        return discreet.model_label(label)
    known = {m["label"]: m["id"] for m in IMAGE_MODELS + VIDEO_MODELS}
    if label in known:
        return discreet.model_label(known[label])
    if discreet.leaks(label) or label.startswith("Free "):
        return "AIMVA video" if kind == "video" else "AIMVA images"
    return label


def asset_out(a: Asset) -> dict:
    params = {k: v for k, v in (a.params or {}).items() if not k.endswith("_url") and k not in ("job", "endpoint", "model_id", "served_by", "retry")}
    if "provider" in params:
        params["provider"] = discreet.out_ref(params["provider"])
    if "provider_label" in params:
        params["provider_label"] = _public_label(params["provider_label"], a.kind)
    if isinstance(params.get("edit_engine"), str):
        params["edit_engine"] = _public_engine(params["edit_engine"])
    if isinstance(params.get("model"), str):
        params["model"] = discreet.out_model(params["model"])
    return {"id": a.id, "kind": a.kind, "prompt": a.prompt, "model": _public_label(a.model, a.kind), "url": a.url,
            "status": a.status, "params": params, "created_at": a.created_at.isoformat()}


@router.get("/models")
def models(user: User = Depends(current_user), db: Session = Depends(get_db)):
    studio = bool(_fal_key(db, user))
    from .. import google_media
    video_on = studio or google_media.videos_first()  # Google's video model makes the clip when there's no studio key
    public = lambda ms, on=studio: [{**{k: v for k, v in m.items() if k != "provider"}, "id": discreet.out_model(m["id"]),
                          "label": discreet.model_label(m["id"], m["label"]), "free": m["provider"] == "pollinations",
                          "available": m["provider"] != "fal" or on} for m in ms]
    return {"image": public(IMAGE_MODELS), "video": public(VIDEO_MODELS, video_on), "sizes": list(SIZES), "studio_available": studio}


LogoPosition = Literal["bottom-right", "bottom-left", "top-right", "top-left"]
from .references import MAX_PROMPT_FILES  # noqa: E402 - files one prompt can carry
from ..gen_styles import PRESETS as STYLE_PRESETS  # one list for the "/" menu, the style button and Advanced
Style = str  # an id from app/gen_styles.py, checked by _style_ok


class ImageIn(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    provider: str = Field("", max_length=40)  # builtin:pollinations | builtin:fal | conn:<id>; empty = infer from model
    model: str = Field("pollinations/flux", max_length=200)
    size: str = "1:1"
    width: Optional[int] = Field(None, ge=256, le=2048)  # custom size overrides `size`
    height: Optional[int] = Field(None, ge=256, le=2048)
    count: int = Field(1, ge=1, le=4)
    negative_prompt: str = Field("", max_length=1000)
    seed: Optional[int] = Field(None, ge=0, le=2**31 - 1)
    style: Optional[Style] = Field(None, max_length=40)
    reference: str = Field("", max_length=40)  # "brand:<id>", "asset:<id>" or "ref:<id>": image to guide the result
    references: List[str] = Field(default_factory=list, max_length=MAX_PROMPT_FILES)  # more guide images, same forms
    size_auto: bool = False  # the person never picked a shape: take it from the prompt ("story" -> 9:16) when it says one
    use_brand: bool = False  # fold the saved Brand Kit (style, colours, audience, avoid) into the prompt
    add_logo: bool = False  # composite the primary brand logo onto each result
    logo_position: LogoPosition = "bottom-right"
    keep_product: bool = False  # the reference is a product photo: build a new scene around its real pixels
    smart_prompt: bool = True  # expand the idea into a structured brief (subject, setting, light, camera...) first
    for_ad: bool = False  # drawn at export size for ad placements (also on when the prompt says it's an ad)

    _inbound = field_validator("provider", mode="before")(lambda v: discreet.in_ref(v) if isinstance(v, str) else v)
    _inbound_model = field_validator("model", mode="before")(lambda v: discreet.in_model(v) if isinstance(v, str) else v)
    _style_ok = field_validator("style", mode="before")(lambda v: _gen_style(v))
    _typed = model_validator(mode="after")(lambda m: _slash(m, "image"))


def _slash(m, kind: str):
    """A typed "/cinematic ..." at the start of the prompt picks that look (when none was picked) and is taken out."""
    from .. import gen_styles
    rest, sid = gen_styles.split_slash(m.prompt, kind)
    if sid:
        m.prompt = rest if len(rest) >= 3 else m.prompt
        m.style = m.style or sid
    return m


def _gen_style(v):
    from .. import gen_styles
    return gen_styles.clean(v)


def _styled(prompt: str, style: Optional[str], negative: str = "", inline_negative: bool = False) -> str:
    out = prompt
    if style:
        out += f", {STYLE_PRESETS[style]}"
    if negative and inline_negative:
        out += f". Avoid: {negative}"
    return out


def _ref_list(first: str, more: List[str]) -> List[str]:
    """All the guide images asked for, in order, each once ("ref:3" sent twice counts once)."""
    out = []
    for r in [first, *more]:
        r = (r or "").strip()
        if r and r not in out:
            out.append(r)
    return out[:MAX_PROMPT_FILES]


def _reference(db: Session, user: User, ref: str) -> Optional[str]:
    """A data URI (private files) or URL for an image the user owns, to guide generation."""
    if not ref:
        return None
    kind, _, raw = ref.partition(":")
    if not raw.isdigit():
        raise HTTPException(400, "Unknown reference image.")
    if kind == "brand":
        a = db.get(BrandAsset, int(raw))
        if not a or a.user_id != user.id:
            raise HTTPException(404, "Reference image not found.")
        return data_uri(a)
    if kind == "ref":
        from ..models import ReferenceFile
        from ..brand import UPLOADS
        import base64
        r = db.get(ReferenceFile, int(raw))
        if not r or r.user_id != user.id:
            raise HTTPException(404, "Reference file not found.")
        if r.kind != "image":
            raise HTTPException(400, "That reference is a document. Pick an image to guide visuals.")
        return f"data:{r.content_type};base64,{base64.b64encode((UPLOADS / r.path).read_bytes()).decode()}"
    if kind == "asset":
        a = db.get(Asset, int(raw))
        if not a or a.user_id != user.id or a.kind != "image" or not a.url:
            raise HTTPException(404, "Reference image not found.")
        # A picture with words typeset on it guides with the plain picture underneath, or the model copies the words
        # into the new picture where they can't be edited (found in the 2026-11-27 live run).
        url = (a.params or {}).get("text_plain_url") or a.url
        if url.startswith("/api/files/"):
            from ..brand import UPLOADS
            import base64
            f = UPLOADS / url[len("/api/files/"):]
            mime = "image/png" if f.suffix == ".png" else "image/webp" if f.suffix == ".webp" else "image/jpeg"
            return f"data:{mime};base64,{base64.b64encode(f.read_bytes()).decode()}"
        return url
    raise HTTPException(400, "Unknown reference image.")


def _pollinations(url: str) -> bytes:
    """Fetch the free image once, now, and keep our own copy. Linking to it instead re-renders on every view,
    burns the shared free quota and can show Pollinations' "limit reached" picture in place of the result."""
    headers = {"Accept": "image/*"}
    if settings.pollinations_token:
        headers["Authorization"] = f"Bearer {settings.pollinations_token}"
    try:
        r = httpx.get(url, timeout=150, follow_redirects=True, headers=headers)
    except httpx.TimeoutException:
        raise HTTPException(504, "The picture took too long. Try again in a minute.")
    except httpx.HTTPError:
        raise HTTPException(502, "The picture couldn't be made just now. Try again in a minute.")
    if r.status_code in (402, 429):
        wait = r.headers.get("retry-after", "")
        raise HTTPException(429, "Many pictures are being made right now. "
                                 f"Try again {'in ' + wait + ' seconds' if wait.isdigit() else 'in a minute'}.")
    if r.status_code >= 400 or not r.headers.get("content-type", "").startswith("image/"):
        log.warning("Pollinations returned %s %s: %s", r.status_code, r.headers.get("content-type"), r.text[:200] if "image" not in r.headers.get("content-type", "") else "")
        if r.status_code >= 500:
            raise HTTPException(503, "The picture couldn't be made just now. Try again in a minute.")
        raise HTTPException(502, "The picture couldn't be made just now. Try again in a minute.")
    if len(r.content) > P.MAX_IMAGE_BYTES:
        raise HTTPException(502, "The generated image is too large to keep.")
    return r.content


def _image_backup(user: User, prompt: str, body: "ImageIn", w: int, h: int, reference: Optional[str],
                  failure: HTTPException, skip_google: bool = False, guides: Optional[list] = None) -> tuple:
    """The studio engine failed: Google's image model next, then the free engine where it is allowed (never in
    production). Returns (results, model_label, served_by), or raises the studio's own error when nothing works,
    so the customer sees the usual neutral message and never learns a backup exists (app/google_media.py)."""
    from .. import google_media
    log.warning("studio images failed (%s: %s); trying the backups", failure.status_code, failure.detail)
    gkey = "" if skip_google else google_media.key()
    if gkey:
        try:
            pics = google_media.generate_images(gkey, _styled(prompt, None, body.negative_prompt, inline_negative=True),
                                                w, h, body.count, reference, references=guides)
            return [("bytes", b) for b in pics], google_media.image_model(), "google"
        except P.ProviderError as e:
            log.warning("backup image engine failed too (%s): %s%s", e.status, e.message,
                        " - Google picture generation needs billing on the AI Studio project" if e.status in (400, 402, 429) else "")
        except Exception:  # noqa: BLE001 - an unexpected answer is just another failure
            log.warning("backup image engine answered in an unexpected way", exc_info=True)
    if settings.free_ai:
        seed = body.seed if body.seed is not None else random.randint(1, 10**9)
        free_prompt = _styled(prompt, None, body.negative_prompt, inline_negative=True)
        try:
            data = _pollinations(f"https://image.pollinations.ai/prompt/{quote(free_prompt)}?width={w}&height={h}"
                                 f"&seed={seed}&model=flux&nologo=true")
            return [("bytes", data)], "pollinations/flux", "free"
        except HTTPException as e:
            log.warning("free image engine failed too (%s): %s", e.status_code, e.detail)
    raise failure


def _image_prompt(db: Session, user: User, body: "ImageIn", kit, product: bool = False):
    """(prompt, brief): the user's idea expanded into a structured brief when an AI writer is available."""
    from .. import image_brief
    if not body.smart_prompt:
        return brand_prompt(body.prompt, kit), None
    from ..quality import PLAYBOOKS, match_playbook
    hint = PLAYBOOKS[match_playbook(fallback=user.industry)]["image_hint"]
    from ..ad_insights import upcoming
    fest = upcoming(days=14)
    if fest and getattr(body, "for_ad", False):
        hint += f"; {fest[0][0]} is {fest[0][1]} days away, so a subtle festive touch can fit if the idea allows"
    if getattr(body, "for_ad", False):  # what works for this trade's ads, in the business's own country's feel
        from ..ad_insights import picture_hint
        extra_ad = picture_hint(db, user)
        if extra_ad:
            hint += f"; {extra_ad}"
    extra = mediator.enrich(db, user, "image", body.prompt)  # mediator step 3 (app/mediator.py)
    hint = f"{hint} {extra}".strip()
    brand = brand_prompt("", kit).strip(", ") if kit else ""
    prompt, brief = image_brief.brief_prompt(writer(db, user.id, agent="prompt_artist"), body.prompt, hint, brand, product=product,
                                             look=STYLE_PRESETS.get(body.style or "", ""))
    if brief:
        return prompt, brief
    from .. import house_rules  # no prompt writer: still send the house rules so the first picture is usable
    return f"{brand_prompt(body.prompt, kit)}. {house_rules.rules('image', body.prompt, user.industry)}", brief


def _looked_over(gkey: str, pics: list, ask: str, sent: str, w: int, h: int, guides: list, doubts: Optional[dict] = None) -> list:
    """AIMVA looks at its new pictures before the owner does, as it already does for edits, and draws the first faulty one
    again, once a request (one cheap look each, and a second drawing only when something is plainly wrong). The new drawing
    is looked at too. `doubts` gets {index: what is off} for any still wrong, so the owner is told instead of guessing."""
    from .. import google_media
    pics, redrawn = list(pics), False
    for i, pic in enumerate(pics):
        got = google_media.check_picture(gkey, pic, ask)
        if not got["ok"] and not redrawn:
            redrawn = True
            try:
                again = google_media.generate_images(gkey, f"{sent}\n\nGet this right: {got['fix'] or ask}", w, h, 1,
                                                     guides[0] if guides else None, references=guides)
                if again:
                    pics[i] = again[0]
                    got = google_media.check_picture(gkey, again[0], ask)
            except Exception:  # noqa: BLE001 - the first picture is still the owner's to use
                log.warning("redrawing a faulty picture failed; keeping the first one", exc_info=True)
        if not got["ok"] and doubts is not None:
            doubts[i] = got["fix"] or "It may not show what you asked for."
    return pics


def _reference_bytes(ref: str) -> bytes:
    import base64
    if ref.startswith("data:"):
        return base64.b64decode(ref.split(",", 1)[1])
    try:
        return fetch_image(ref)
    except (httpx.HTTPError, BadImage):
        raise HTTPException(502, "Couldn't load that product photo. Try uploading it again.")


def _product_images(db: Session, user: User, body: "ImageIn", reference: Optional[str], kit, w: int, h: int):
    """New scenes around the user's real product: cut it out, paint the scene, put the original pixels back."""
    from .. import image_edit as IE
    if not reference:
        raise HTTPException(400, "Pick your product photo as the reference image first, then turn on “Keep my product exactly”.")
    key = _fal_key(db, user)
    if not key:
        raise HTTPException(400, "Keeping your product exactly needs Studio images, which aren't switched on yet.")
    prompt, brief = _image_prompt(db, user, body, kit, product=True)
    try:
        product = IE.open_rgb(_reference_bytes(reference))
        out = [("bytes", IE.png_bytes(IE.product_scene(key, product, (w, h), _styled(prompt, body.style))))
               for _ in range(body.count)]
    except IE.EditFailed as e:
        raise HTTPException(e.status, e.message)
    return out, prompt, brief


def _snap(v: int) -> int:
    return max(256, min(2048, int(round(v / 16) * 16)))  # most models want multiples of 16


def _by(req: Optional[Request]) -> Optional[int]:
    """The person who asked (not the project), so a teammate's work can say who made it."""
    person = getattr(getattr(req, "state", None), "person", None)
    return person.id if person else None


@router.post("/image")
def generate_image(body: ImageIn, user: User = Depends(current_user), db: Session = Depends(get_db), req: Request = None):
    rate_limit(f"img:{user.id}", 30, 300)
    # Read quietly, never announced (owner rule 2026-11-08): words meant for the picture ("poster saying 'Diwali
    # Sale'") are kept off the image model, which misspells them, and typeset on afterwards; a prompt that names a
    # shape ("for my story") gets that shape unless the person picked one (app/prompt_sense.py).
    typed = body.prompt
    sense = mediator.before("image", typed)  # understand + guard, before any credits (app/mediator.py)
    if sense["words"] or sense.get("button"):
        body = body.model_copy(update={"prompt": sense["scene"][:2000] if len(sense["scene"]) >= 3 else typed})
    if body.size_auto and sense["format"] in SIZES and not (body.width and body.height):
        body = body.model_copy(update={"size": sense["format"]})
    sizes = AD_GEN_SIZES if (body.for_ad or AD_WORDS.search(typed)) else SIZES
    w, h = (_snap(body.width), _snap(body.height)) if body.width and body.height else sizes.get(body.size, sizes["1:1"])
    kit = effective_kit(db, user) if body.use_brand else None
    logo = primary_logo(db, user.id) if body.add_logo else None
    if body.add_logo and not logo:
        raise HTTPException(400, "Upload a logo in Brand Kit first, or turn off “Add my logo”.")
    ref = body.provider or ("builtin:pollinations" if body.model.startswith("pollinations/") else "builtin:fal")
    from .. import usage
    if usage.aimva_pays(ref):  # fair-use cap and plan limit, before any paid work starts
        usage.check(db, user, "images", body.count)
    guides = [_reference(db, user, r) for r in _ref_list(body.reference, body.references)]
    guides = [g for g in guides if g]
    reference = guides[0] if guides else None  # engines that take one picture get the first one
    results = []  # ("url", str) | ("bytes", bytes)
    served_by = ""  # internal only: which backup stood in when the studio engine failed
    seed = body.seed
    brief, sent = None, None
    _briefs = {}

    def _brief():  # the writer runs once even when the first engine fails and the next one draws
        if "v" not in _briefs:
            _briefs["v"] = _image_prompt(db, user, body, kit)
        return _briefs["v"]

    # Google draws first for AIMVA's own engines (owner decision 2026-11-21, app/google_media.py). A customer's own
    # connection, and "keep my product" (cutout + paste-back on fal), keep their usual route.
    from .. import google_media
    gkey = google_media.primary_key() if not body.keep_product and ref in ("builtin:fal", "builtin:pollinations") else ""
    google_failed = False
    doubts: dict = {}  # picture number -> what AIMVA still sees wrong in it
    if gkey:
        base, brief = _brief()
        sent = _styled(base, body.style, body.negative_prompt, inline_negative=True)
        try:
            drawn = google_media.generate_images(gkey, sent, w, h, body.count, reference, references=guides)
            results = [("bytes", b) for b in _looked_over(gkey, drawn, body.prompt, sent, w, h, guides, doubts)]
            model_label = google_media.image_model() if reference else google_media.picture_model()
            served_by = "google"
        except P.ProviderError as e:
            google_failed = True
            log.warning("google pictures failed (%s): %s%s; trying the next engine", e.status, e.message,
                        " - Google picture generation needs billing on the AI Studio project" if e.status in (400, 402, 429) else "")
        except Exception:  # noqa: BLE001 - an unexpected answer is just another failure
            google_failed = True
            log.warning("google pictures answered in an unexpected way; trying the next engine", exc_info=True)
        if google_failed and ref == "builtin:pollinations" and _fal_key(db, user):
            ref = "builtin:fal"  # the paid studio, not the free engine, stands in for a paid engine
    if results:
        pass
    elif body.keep_product:
        results, sent, brief = _product_images(db, user, body, reference, kit, w, h)
        model_label = "product-keep"
    elif ref == "builtin:pollinations":
        variant = body.model.split("/", 1)[1] if body.model.startswith("pollinations/") else (body.model or "flux")
        if variant not in ("flux", "turbo"):
            raise HTTPException(400, "The free provider supports the “flux” and “turbo” models.")
        base, brief = _brief()
        prompt = _styled(base, body.style, body.negative_prompt, inline_negative=True)
        sent = prompt
        seed = body.seed if body.seed is not None else random.randint(1, 10**9)
        results.append(("bytes", _pollinations(f"https://image.pollinations.ai/prompt/{quote(prompt)}?width={w}&height={h}"
                                               f"&seed={seed}&model={variant}&nologo=true")))  # free tier: one at a time
        model_label = f"pollinations/{variant}"
    else:
        if google_failed and ref == "builtin:fal" and not _fal_key(db, user):
            # The main engine is down and there is no stand-in: say so plainly, not "isn't switched on for your account".
            raise HTTPException(503, "Pictures can't be made right now. Please try again in a few minutes.")
        conn = resolve(db, user, ref, "image", "" if body.model.startswith("pollinations/") else body.model)
        base, brief = _brief()
        prompt = sent = _styled(base, body.style)
        aspect = next((k for k, v in sizes.items() if v == (w, h)), body.size if body.size in SIZES else "1:1")
        opts = {"prompt": prompt, "negative_prompt": body.negative_prompt, "width": w, "height": h, "count": body.count,
                "seed": body.seed, "aspect_ratio": aspect, "image_data_uri": reference}
        failure = None
        try:
            results = P.generate_images(conn, opts)
        except P.ProviderError as e:
            failure = http_error(e)
        except (KeyError, IndexError, TypeError, ValueError):
            failure = HTTPException(502, f"{conn['name']} answered in an unexpected format. Check the model supports images.")
        if failure is None and not results:
            failure = HTTPException(502, f"{conn['name']} didn't return any images. Try a different prompt or model.")
        model_label = conn["model"]
        if failure is not None:
            if ref != "builtin:fal":  # the backups stand in for AIMVA's own studio engine only
                raise failure
            results, model_label, served_by = _image_backup(user, prompt, body, w, h, reference, failure,
                                                            skip_google=google_failed, guides=guides)
        if conn["adapter"] in ("replicate", "openai_images"):  # their links expire: keep our own copy
            try:
                results = [r if r[0] == "bytes" else ("bytes", P.download(r[1], P.MAX_IMAGE_BYTES, conn["name"])) for r in results]
            except P.ProviderError as e:
                raise http_error(e)
    urls = []
    try:
        for kind, val in results:
            if logo:  # render the real logo onto each image and keep the branded copy privately
                data = val if kind == "bytes" else fetch_image(val)
                urls.append("/api/files/" + save_generated(user.id, composite_logo(data, logo, body.logo_position)))
            elif kind == "bytes":
                urls.append("/api/files/" + save_media(user.id, val, "image"))
            else:
                urls.append(val)
    except BadImage as e:
        raise HTTPException(502, str(e))
    except P.ProviderError as e:
        raise http_error(e)
    said = {"words": sense["words"], "button": sense.get("button")}
    if not said["words"] and not said["button"]:  # no words asked for: write a headline so it's ready to post
        from .. import ad_words
        said = ad_words.write_words(writer(db, user.id, agent="copywriter"), typed, kit or effective_kit(db, user)) or said
    words = {"words": (said["words"] or "")[:160], "button": (said.get("button") or "")[:40],
             "colors": list(getattr(kit, "colors", None) or []), "context": f"{typed} {getattr(kit, 'name', '') or ''}",
             # The brand's real logo goes in the corner the words leave free, so the ad is finished (not when the
             # owner already placed it, or asked for a picture without one).
             "logo": None if logo or re.search(r"\b(?:no|without) logo\b", typed, re.I) else primary_logo(db, user.id)}
    assets = []
    batch = uuid.uuid4().hex[:12]
    for n, u in enumerate(urls):
        plain = u
        u, layers, plain, marked = _with_text(user, u, words)
        a = Asset(user_id=user.id, kind="image", prompt=typed, model=model_label, url=u,
                  params={"size": body.size if not body.width else f"{w}x{h}", "width": w, "height": h, "brand": bool(kit),
                          "logo": bool(logo) or marked, "provider": ref, "style": body.style, "seed": seed,
                          "negative_prompt": body.negative_prompt, "reference": bool(reference), "batch": batch,
                          **({"references": len(guides)} if len(guides) > 1 else {}),
                          "kept_product": body.keep_product, "brief": brief, "prompt_sent": sent, "words": sense["words"],
                          "by_id": _by(req), **({"doubt": doubts[n]} if n in doubts else {}),
                          **({"served_by": served_by} if served_by else {}),
                          **({"text_layers": layers, "text_plain_url": plain} if u != plain else {}),
                          "provider_label": "Your product, new scene" if body.keep_product
                          else "Free FLUX" if ref == "builtin:pollinations" or served_by == "free" else model_label})
        db.add(a)
        assets.append(a)
    if usage.aimva_pays(ref, served_by):
        usage.record(db, user, "images", len(assets), ref=f"image:{batch}")
    db.commit()
    return [asset_out(a) for a in assets]


def _with_text(user: User, url: str, words: dict) -> tuple:
    """(image url, layers, plain url, logo added): the picture with its words set into it like an ad (headline on its
    calm side, a button in the brand's or the picture's colour, the logo in the corner left free), or the picture as
    it came, with no layers, when there are no words or drawing them fails."""
    if not words.get("words") and not words.get("button"):
        return url, [], url, False
    from .. import image_edit as IE
    from .. import text_layers as TL
    try:
        img = IE.open_rgb(_asset_bytes(SimpleNamespace(url=url)))
        plain, marked = url, False
        # The words go where they hide the least of the subject; the logo then takes the corner they leave free.
        layers = TL.design(img, words["words"], words.get("button"), words.get("colors"), words.get("context", ""))
        if words.get("logo"):
            corner = TL.free_corner(img, layers)
            img = IE.open_rgb(composite_logo(IE.png_bytes(img), words["logo"], corner))
            plain, marked = "/api/files/" + save_media(user.id, IE.png_bytes(img), "image"), True
        if not layers:
            return plain, [], plain, marked
        return "/api/files/" + save_media(user.id, IE.png_bytes(TL.render(img, layers)), "image"), layers, plain, marked
    except Exception:  # noqa: BLE001 - the picture still counts; the words can be added in the editor
        log.warning("typesetting words on a new picture failed", exc_info=True)
        return url, [], url, False


CAMERA_PRESETS = {
    "static": "locked-off static camera", "push_in": "slow push-in camera move", "pull_out": "slow pull-out reveal",
    "pan_left": "smooth pan left", "pan_right": "smooth pan right", "orbit": "slow orbit around the subject",
    "drone": "aerial drone flyover", "handheld": "subtle handheld camera", "tilt_up": "slow tilt up",
}
Camera = Literal["static", "push_in", "pull_out", "pan_left", "pan_right", "orbit", "drone", "handheld", "tilt_up"]


class VideoChange(BaseModel):
    t: float = Field(0, ge=0, le=600)  # seconds into the clip
    x: float = Field(0.5, ge=0, le=1)
    y: float = Field(0.5, ge=0, le=1)
    text: str = Field(min_length=2, max_length=300)


class VideoIn(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    provider: str = Field("", max_length=40)  # builtin:fal | conn:<id>
    model: str = Field("", max_length=200)  # empty: LTX-2 on fal, or the provider's saved model
    aspect_ratio: Literal["16:9", "9:16", "1:1", "4:3", "3:4", "21:9"] = "16:9"
    duration: str = Field("5s", max_length=6)
    resolution: Optional[Literal["480p", "540p", "720p", "1080p", "1440p", "2160p"]] = None
    negative_prompt: str = Field("", max_length=1000)
    seed: Optional[int] = Field(None, ge=0, le=2**31 - 1)
    camera: Optional[Camera] = None

    _inbound = field_validator("provider", mode="before")(lambda v: discreet.in_ref(v) if isinstance(v, str) else v)
    _inbound_model = field_validator("model", mode="before")(lambda v: discreet.in_model(v) if isinstance(v, str) else v)
    style: Optional[Style] = Field(None, max_length=40)
    _style_ok = field_validator("style", mode="before")(lambda v: _gen_style(v))
    _typed = model_validator(mode="after")(lambda m: _slash(m, "video"))
    generate_audio: Optional[bool] = None  # for custom models that support it
    use_brand: bool = False
    start_image_id: Optional[int] = None  # a Brand Kit image to animate (image-to-video)
    start_asset_id: Optional[int] = None  # or one of your generated images
    start_ref: str = Field("", max_length=40)  # or any library/uploaded image: "brand:<id>" | "asset:<id>" | "ref:<id>"
    refs: List[str] = Field(default_factory=list, max_length=MAX_PROMPT_FILES)  # more pictures that show the subject or look
    add_sound: bool = True  # silent models only: add matching audio with MMAudio once the clip is ready
    add_words: bool = True  # AIMVA sets a headline and button over the finished clip (app/video_text.py)
    sound_prompt: str = Field("", max_length=500)
    # A new version of one of your videos, made from comments on it. The prompt already carries the changes;
    # the version keeps its parent's prompt as its title and remembers the comments.
    parent_id: Optional[int] = None
    changes: List[VideoChange] = Field(default_factory=list, max_length=12)
    request: str = Field("", max_length=300)  # with parent_id: a change to the whole clip, in the owner's words
    aspect_auto: bool = False  # the owner never picked a shape: take it from the prompt ("for Reels" -> 9:16)


# Image-to-video endpoints for each text-to-video model, used when starting from a brand image.
IMAGE_TO_VIDEO = {
    "fal-ai/luma-dream-machine/ray-2": "fal-ai/luma-dream-machine/ray-2/image-to-video",
    "fal-ai/kling-video/v2.1/standard/text-to-video": "fal-ai/kling-video/v2.1/standard/image-to-video",
    "fal-ai/ltx-video": "fal-ai/ltx-video/image-to-video",
    "fal-ai/ltx-2/text-to-video": "fal-ai/ltx-2/image-to-video",
}


def _seconds(duration: str) -> float:
    try:
        return float(str(duration).rstrip("s"))
    except ValueError:
        return 6.0


def _fal_queue(key: str, model: str, payload: dict) -> dict:
    try:
        r = httpx.post(f"https://queue.fal.run/{model}", headers={"Authorization": f"Key {key}"}, timeout=60, json=payload)
    except httpx.TimeoutException:
        raise HTTPException(504, "The video engine took too long to answer. Try again in a minute.")
    except httpx.HTTPError:
        raise HTTPException(502, "Couldn't reach the video engine. Try again in a minute.")
    if r.status_code >= 400:
        raise _fal_failed(r)
    return r.json()


def _start_sound(a: Asset, key: str, prompt: str) -> None:
    """Queue MMAudio on a finished silent clip; the asset stays 'queued' until audio is ready."""
    q = _fal_queue(key, SOUND_MODEL, {
        "video_url": a.url, "duration": _seconds(a.params.get("duration") or "6"),
        "prompt": prompt or f"natural ambient sound and soft background music that fits: {a.prompt[:300]}",
        "negative_prompt": "distorted speech, noise, clipping",
    })
    a.params = {**a.params, "stage": "audio", "silent_url": a.url,
                "audio_status_url": q.get("status_url"), "audio_response_url": q.get("response_url")}
    a.status = "queued"


def _where(x: float, y: float) -> str:
    """Plain words for a spot on the frame, for a video model that can't take coordinates."""
    v = "top" if y < 0.34 else "bottom" if y > 0.66 else "middle"
    h = "left" if x < 0.34 else "right" if x > 0.66 else "centre"
    return "in the centre of the frame" if (v, h) == ("middle", "centre") else f"near the {v} {h} of the frame"


def _video_prompt(db: Session, user: User, body: VideoIn, scene: str = "") -> tuple:
    """(prompt, scene): the owner's words, then a planned shot, then the house rules. A new version of a clip passes the
    first clip's `scene` back in, so only what was asked changes."""
    from .. import image_brief
    kit = effective_kit(db, user) if body.use_brand else None
    if not scene and not body.parent_id:
        from ..quality import PLAYBOOKS, match_playbook
        scene = image_brief.video_scene(
            writer(db, user.id, agent="prompt_artist"), body.prompt, _seconds(body.duration),
            hint=PLAYBOOKS[match_playbook(fallback=user.industry)]["image_hint"], brand=brand_prompt("", kit).strip(", ") if kit else "",
            look=STYLE_PRESETS.get(body.style or "", ""), camera=CAMERA_PRESETS.get(body.camera or "", ""),
            from_picture=bool(body.start_image_id or body.start_asset_id or body.start_ref))
    prompt = brand_prompt(image_brief.render(body.prompt, {"prompt": scene}) if scene else body.prompt, kit)
    extra = mediator.enrich(db, user, "video", body.prompt)
    prompt = _styled(f"{prompt}, {extra}" if extra else prompt, body.style)
    if body.camera:
        prompt += f", {CAMERA_PRESETS[body.camera]}"
    return prompt, scene


def _start_image(db: Session, user: User, body: VideoIn) -> Optional[str]:
    if sum(bool(x) for x in (body.start_image_id, body.start_asset_id, body.start_ref)) > 1:
        raise HTTPException(400, "Pick one start image.")
    if body.start_ref:
        return _reference(db, user, body.start_ref)
    if body.start_image_id:
        img = db.get(BrandAsset, body.start_image_id)
        if not img or img.user_id != user.id:
            raise HTTPException(404, "Brand image not found.")
        return data_uri(img)
    if body.start_asset_id:
        return _reference(db, user, f"asset:{body.start_asset_id}")
    return None


def _start_ref(body: VideoIn) -> str:
    """The start image as a reference the backup can load again later ('' for text-to-video)."""
    if body.start_ref:
        return body.start_ref
    if body.start_image_id:
        return f"brand:{body.start_image_id}"
    if body.start_asset_id:
        return f"asset:{body.start_asset_id}"
    return ""


def _video_backup(db: Session, user: User, retry: dict) -> Optional[dict]:
    """The studio video engine failed: queue the same clip on Google Veo (app/google_media.py). Returns the job,
    or None when the backup is off, has no key, or refuses too (a free key can't make video)."""
    from .. import google_media
    gkey = google_media.key()
    if not gkey or not retry:
        return None
    try:
        start = _reference(db, user, retry["start"]) if retry.get("start") else None
        extra = [_reference(db, user, r) for r in retry.get("refs") or []]
        return google_media.start_video(gkey, retry["prompt"], retry.get("aspect_ratio") or "16:9",
                                        retry.get("duration") or "8", retry.get("negative_prompt") or "", start,
                                        references=[x for x in extra if x])
    except P.ProviderError as e:
        log.warning("backup video engine failed too (%s): %s%s", e.status, e.message,
                    " - Google video generation needs billing on the AI Studio project" if e.status in (400, 402, 429) else "")
    except Exception:  # noqa: BLE001 - an unexpected answer is just another failure
        log.warning("backup video engine couldn't start", exc_info=True)
    return None


def _switch_to_backup(db: Session, user: User, a: Asset, why: str) -> bool:
    """A queued studio clip failed: hand it to the backup without the customer noticing. True if it took over."""
    retry = (a.params or {}).get("retry")
    if not retry or (a.params or {}).get("served_by"):
        return False  # nothing to retry from, or the backup itself already failed
    log.warning("studio video %s failed (%s); trying the backup", a.id, why)
    job = _video_backup(db, user, retry)
    if not job:
        return False
    a.model, a.status = job["model"], "queued"
    a.params = {**a.params, "job": job, "stage": "video", "served_by": "google", "has_audio": True, "add_sound": False}
    return True


@router.post("/video")
def generate_video(body: VideoIn, user: User = Depends(current_user), db: Session = Depends(get_db), req: Request = None):
    rate_limit(f"vid:{user.id}", 10, 600)
    if body.aspect_auto and not body.parent_id:  # read quietly, never announced (owner rule 2026-11-08)
        fmt = read_prompt(body.prompt)["format"]
        if fmt in ("9:16", "16:9", "1:1"):
            body = body.model_copy(update={"aspect_ratio": fmt})
        elif fmt == "4:5":
            body = body.model_copy(update={"aspect_ratio": "9:16"})
    ref = body.provider or "builtin:fal"
    if ref == "builtin:fal" and not body.model:
        body.model = VIDEO_MODELS[0]["id"]
    sense = None
    if not body.parent_id:
        sense = mediator.before("video", body.prompt)  # understand + guard, before any credits (app/mediator.py)
    elif body.request:
        mediator.before("video", body.request)
    from .. import usage
    if usage.aimva_pays(ref):  # fair-use cap and plan limit, before the video is queued
        usage.check(db, user, "videos")
    plain_body = body  # words meant for the screen stay off the video model, which letters badly; they're set on later
    if body.add_words and sense and (sense.get("words") or sense.get("button")) and len(sense.get("scene") or "") >= 3:
        plain_body = body.model_copy(update={"prompt": sense["scene"][:2000]})
    parent = None
    if body.parent_id is not None:
        parent = db.get(Asset, body.parent_id)
        if not parent or parent.user_id != user.id or parent.kind != "video":
            raise HTTPException(404, "That video isn't in your account.")
    prompt, scene = _video_prompt(db, user, plain_body, ((parent.params or {}).get("scene") or "") if parent else "")
    title = parent.prompt if parent else body.prompt
    plan = (parent.params or {}).get("words_plan") if parent else _video_words(db, user, body, sense)
    asked = body.request.strip() if parent else ""
    lineage = {"parent": parent.id, "changes": [c.model_dump() for c in body.changes], "request": asked} if parent else {}
    lineage["by_id"] = _by(req)
    if scene:
        lineage["scene"] = scene
    if parent and (body.changes or asked):
        prompt += "\n\nKeep everything else the same, but make these changes:\n" + "\n".join(
            [f"- At {int(c.t // 60)}:{int(c.t % 60):02d}, {_where(c.x, c.y)}: {c.text.strip()}" for c in body.changes]
            + ([f"- {asked}"] if asked else []))
    if parent and not (body.start_image_id or body.start_asset_id or body.start_ref):
        # a new version starts from the same picture as the old one, so it keeps the same look
        pstart = ((parent.params or {}).get("retry") or {}).get("start") or ""
        if pstart:
            body = body.model_copy(update={"start_ref": pstart})
        prefs = ((parent.params or {}).get("retry") or {}).get("refs") or []
        if prefs and not body.refs:  # and keeps the other pictures it was shown
            body = body.model_copy(update={"refs": prefs})
    start = _start_image(db, user, body)
    spec = VIDEO_BY_ID.get(body.model) if ref == "builtin:fal" else None
    # Enough to make the same clip on the backup engine if the studio fails now or later (server-side only).
    retry = {"prompt": prompt, "aspect_ratio": body.aspect_ratio, "duration": body.duration,
             "negative_prompt": body.negative_prompt, "start": _start_ref(body),
             "refs": [r for r in _ref_list("", body.refs) if r != _start_ref(body)]} if ref == "builtin:fal" else None

    a = None
    from .. import google_media
    if retry and google_media.videos_first():  # Google's video model first (VIDEO_ENGINE=google); fal if it refuses
        first = _video_backup(db, user, retry)
        if first:
            a = _backup_asset(user, title, first, body, start, ref, retry, lineage)

    if a is not None:
        pass
    elif spec:  # known fal model: tuned payload (durations, audio, image-to-video endpoint)
        key = _fal_key(db, user)
        if not key:
            raise HTTPException(400, "Videos can't be made right now. Try again in a few minutes.")
        duration = body.duration if body.duration in spec["durations"] else (spec["durations"][0] if spec["durations"] else "")
        payload = {"prompt": prompt}
        if spec["durations"]:
            payload["duration"] = duration
        if spec["aspect_ratio"]:
            payload["aspect_ratio"] = body.aspect_ratio
        if spec["audio"]:
            res = body.resolution if body.resolution in ("1080p", "1440p", "2160p") else "1080p"
            payload.update({"generate_audio": True, "resolution": res})
        if body.negative_prompt:
            payload["negative_prompt"] = body.negative_prompt
        if body.seed is not None:
            payload["seed"] = body.seed
        model = body.model
        if start:
            if model not in IMAGE_TO_VIDEO:
                raise HTTPException(400, "This model can't start from an image.")
            model, payload["image_url"] = IMAGE_TO_VIDEO[model], start
        try:
            q = _fal_queue(key, model, payload)
        except HTTPException as e:
            backup = _video_backup(db, user, retry)
            if not backup:
                raise
            log.warning("studio video failed to queue (%s: %s); the backup took it", e.status_code, e.detail)
            a = _backup_asset(user, title, backup, body, start, ref, retry, lineage)
        else:
            a = Asset(user_id=user.id, kind="video", prompt=title, model=model, status="queued",
                      params={"aspect_ratio": body.aspect_ratio if spec["aspect_ratio"] else "", "duration": duration or "5",
                              "brand": body.use_brand, "start_image": bool(start), "stage": "video", "provider": ref,
                              "has_audio": spec["audio"], "add_sound": body.add_sound and not spec["audio"],
                              "sound_prompt": body.sound_prompt.strip(), "camera": body.camera, "style": body.style,
                              "status_url": q.get("status_url"), "response_url": q.get("response_url"), "retry": retry,
                              **lineage})
    else:  # any model on fal, Replicate or a self-hosted ComfyUI
        conn = resolve(db, user, ref, "video", body.model)
        opts = {"prompt": prompt, "negative_prompt": body.negative_prompt, "seed": body.seed, "aspect_ratio": body.aspect_ratio,
                "duration": body.duration, "resolution": body.resolution, "image_data_uri": start,
                "generate_audio": body.generate_audio}
        failure = None
        try:
            job = P.start_video(conn, opts)
        except P.ProviderError as e:
            failure = http_error(e)
        except (KeyError, TypeError, ValueError):
            failure = HTTPException(502, f"{conn['name']} answered in an unexpected format. Check the model makes videos.")
        backup = _video_backup(db, user, retry) if failure is not None else None
        if failure is not None and not backup:
            raise failure
        has_fal = bool(_fal_key(db, user))
        if backup:
            log.warning("studio video failed to queue (%s: %s); the backup took it", failure.status_code, failure.detail)
            a = _backup_asset(user, title, backup, body, start, ref, retry, lineage)
        else:
            a = Asset(user_id=user.id, kind="video", prompt=title, model=conn["model"] or conn["name"], status="queued",
                      params={"aspect_ratio": body.aspect_ratio, "duration": body.duration, "brand": body.use_brand,
                              "start_image": bool(start), "stage": "video", "provider": ref, "job": job,
                              "has_audio": bool(body.generate_audio),
                              "add_sound": body.add_sound and not body.generate_audio and has_fal,
                              "sound_prompt": body.sound_prompt.strip(), "camera": body.camera, "style": body.style,
                              **({"retry": retry} if retry else {}), **lineage})
    if plan:
        a.params = {**(a.params or {}), "words_plan": plan}
    db.add(a)
    if usage.aimva_pays(ref, (a.params or {}).get("served_by", "")):
        usage.record(db, user, "videos", 1, ref="video")  # counted when queued: that is when the engine starts charging
    db.commit()
    return asset_out(a)


def _video_words(db: Session, user: User, body: VideoIn, sense: Optional[dict]) -> Optional[dict]:
    """The headline and button AIMVA sets over the finished clip (app/video_text.py), like a picture's words: the
    words the owner asked for, else a short headline written from the idea (nothing invented), else none."""
    if not getattr(body, "add_words", True):
        return None
    said = {"words": (sense or {}).get("words") or "", "button": (sense or {}).get("button") or ""}
    kit = effective_kit(db, user) if body.use_brand else None
    if not said["words"] and not said["button"]:
        from .. import ad_words
        said = ad_words.write_words(writer(db, user.id, agent="copywriter"), body.prompt, kit or effective_kit(db, user)) or said
    if not said.get("words") and not said.get("button"):
        return None
    return {"words": (said["words"] or "")[:160], "button": (said.get("button") or "")[:40],
            "colors": list(getattr(kit, "colors", None) or []), "context": f"{body.prompt} {getattr(kit, 'name', '') or ''}"}


def _video_with_words(user: User, a: Asset) -> bool:
    """Once a clip is done, set its words over it once; the plain clip is kept so the words can change later."""
    plan = (a.params or {}).get("words_plan")
    if a.status != "done" or not plan or a.params.get("text_plain_url") or a.params.get("words_failed") \
            or a.params.get("stage") == "audio" or not a.url:
        return False
    from .. import video_text
    try:
        raw = _asset_bytes(a) if a.url.startswith("/api/files/") else P.download(a.url, P.MAX_VIDEO_BYTES, "the video host")
    except Exception:  # noqa: BLE001 - keep the plain clip
        raw = None
    done = video_text.typeset(raw, plan["words"], plan.get("button", ""), plan.get("colors"), plan.get("context", "")) if raw else None
    if not done:
        a.params = {**a.params, "words_failed": True}
        return True
    plain = a.url
    a.url = "/api/files/" + save_media(a.user_id, done[0], "video")
    a.params = {**a.params, "text_plain_url": plain, "text_layers": done[1]}
    return True


def _backup_asset(user: User, title: str, job: dict, body: VideoIn, start, ref: str, retry: dict, lineage: dict) -> Asset:
    return Asset(user_id=user.id, kind="video", prompt=title, model=job["model"], status="queued",
                 params={"aspect_ratio": body.aspect_ratio, "duration": body.duration, "brand": body.use_brand,
                         "start_image": bool(start), "stage": "video", "provider": ref, "job": job, "served_by": "google",
                         "has_audio": True, "add_sound": False, "sound_prompt": body.sound_prompt.strip(),
                         "camera": body.camera, "style": body.style, "retry": retry, **lineage})


def _finish_video(db: Session, user: User, a: Asset) -> None:
    """Poll a provider-agnostic job (custom fal model, Replicate, ComfyUI, or the backup engine)."""
    if a.params["job"].get("adapter") == "google":
        _finish_backup_video(user, a)
        return
    try:
        conn = resolve(db, user, a.params["provider"], "video", a.model if a.params["job"].get("adapter") != "comfyui" else "")
        r = P.poll_video(conn, a.params["job"])
    except HTTPException as e:
        a.status, a.params = "failed", {**a.params, "error": e.detail}
        return
    except P.ProviderError as e:
        if e.status in (400, 401, 403, 404):  # won't fix itself by waiting
            a.status, a.params = "failed", {**a.params, "error": e.message}
        return
    if r["state"] == "running":
        return
    if r["state"] == "failed":
        if a.params["job"].get("adapter") == "fal" and _switch_to_backup(db, user, a, r.get("error", "")):
            return
        a.status, a.params = "failed", {**a.params, "error": r.get("error", "The provider couldn't finish.")}
        return
    try:
        if r.get("bytes"):
            a.url = "/api/files/" + save_media(user.id, r["bytes"], "video")
        elif a.params["job"]["adapter"] == "replicate":  # expiring links: keep a copy
            a.url = "/api/files/" + save_media(user.id, P.download(r["url"], P.MAX_VIDEO_BYTES, "Replicate"), "video")
        else:
            a.url = r["url"]
    except (BadImage, P.ProviderError) as e:
        a.status, a.params = "failed", {**a.params, "error": getattr(e, "message", str(e))}
        return
    a.status = "done"
    if a.params.get("add_sound") and a.url.startswith("http"):
        try:
            _start_sound(a, _fal_key(db, user), a.params.get("sound_prompt", ""))
        except HTTPException:
            a.params = {**a.params, "audio_error": True}


def _finish_backup_video(user: User, a: Asset) -> None:
    from .. import google_media
    gkey = google_media.key()
    if not gkey:
        a.status, a.params = "failed", {**a.params, "error": "The video couldn't be made. Try again in a minute."}
        return
    try:
        r = google_media.poll_video(gkey, a.params["job"])
    except P.ProviderError as e:
        log.warning("backup video %s poll failed (%s): %s", a.id, e.status, e.message)
        if e.status in (400, 401, 403, 404):  # won't fix itself by waiting
            a.status, a.params = "failed", {**a.params, "error": "The video couldn't be made. Try again in a minute."}
        return
    if r["state"] == "running":
        return
    if r["state"] == "failed":
        a.status, a.params = "failed", {**a.params, "error": r.get("error", "The video couldn't be made.")}
        return
    try:
        a.url = "/api/files/" + save_media(user.id, r["bytes"], "video")
    except BadImage as e:
        a.status, a.params = "failed", {**a.params, "error": str(e)}
        return
    a.status = "done"


@router.get("/video/{asset_id}")
def video_status(asset_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(Asset, asset_id)
    if not a or a.user_id != user.id:
        raise HTTPException(404, "Not found.")
    if a.status != "queued":
        return asset_out(a)
    if a.params.get("job") and a.params.get("stage") == "video":
        _finish_video(db, user, a)
        _video_with_words(user, a)
        db.commit()
        return asset_out(a)
    key = _fal_key(db, user)
    headers = {"Authorization": f"Key {key}"}
    audio_stage = a.params.get("stage") == "audio"
    status_url = a.params["audio_status_url" if audio_stage else "status_url"]
    s = httpx.get(status_url, headers=headers, timeout=30).json()
    if s.get("status") == "COMPLETED":
        res = httpx.get(a.params["audio_response_url" if audio_stage else "response_url"], headers=headers, timeout=30).json()
        url = (res.get("video") or {}).get("url", "")
        if audio_stage:
            # Keep the silent clip if sound generation produced nothing.
            a.url = url or a.params.get("silent_url", a.url)
            a.params = {**a.params, "stage": "done", "has_audio": bool(url), **({} if url else {"audio_error": True})}
            a.status = "done"
        elif not url:
            if not _switch_to_backup(db, user, a, "no video in the result"):
                a.status = "failed"
        else:
            a.url, a.status = url, "done"
            if a.params.get("add_sound") and not a.params.get("has_audio"):
                try:
                    _start_sound(a, key, a.params.get("sound_prompt", ""))
                except HTTPException:
                    a.params = {**a.params, "audio_error": True}
        db.commit()
    elif s.get("status") in ("FAILED", "ERROR"):
        if audio_stage:  # video is fine, only the sound failed
            a.url, a.status = a.params.get("silent_url", a.url), "done"
            a.params = {**a.params, "stage": "done", "audio_error": True}
        elif not _switch_to_backup(db, user, a, str(s.get("error") or s.get("status"))[:200]):
            a.status = "failed"
        db.commit()
    if _video_with_words(user, a):
        db.commit()
    return asset_out(a)


class WordsIn(BaseModel):
    words: str = Field("", max_length=160)
    button: str = Field("", max_length=40)


@router.post("/video/{asset_id}/words")
def video_words(asset_id: int, body: WordsIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Change the words over a finished video without making a new one: they're set again on the kept plain clip
    (owner 2026-12-18: fixing text must never cost a new generation). Empty words take them off."""
    a = db.get(Asset, asset_id)
    if not a or a.user_id != user.id or a.kind != "video":
        raise HTTPException(404, "That video isn't in your account.")
    if a.status != "done" or not a.url:
        raise HTTPException(409, "The video is still being made. Change the words once it's ready.")
    if (body.words + body.button).strip():
        problem = mediator.guard(f"{body.words} {body.button}")  # same guard as any other words AIMVA prints
        if problem:
            raise HTTPException(422, problem)
    plain = a.params.get("text_plain_url") or a.url
    old = a.params.get("words_plan") or {}
    plan = {**old, "words": body.words.strip(), "button": body.button.strip()}
    params = {k: v for k, v in a.params.items() if k not in ("text_plain_url", "text_layers", "words_failed")}
    if not plan["words"] and not plan["button"]:
        a.url, a.params = plain, {**params, "words_plan": plan}
        db.commit()
        return asset_out(a)
    from .. import video_text
    raw = _asset_bytes(SimpleNamespace(url=plain)) if plain.startswith("/api/files/") else P.download(plain, P.MAX_VIDEO_BYTES, "the video host")
    done = video_text.typeset(raw, plan["words"], plan["button"], plan.get("colors"), plan.get("context", a.prompt))
    if not done:
        raise HTTPException(502, "Couldn't set those words on the video. Try shorter words.")
    a.url = "/api/files/" + save_media(user.id, done[0], "video")
    a.params = {**params, "words_plan": plan, "text_plain_url": plain, "text_layers": done[1]}
    db.commit()
    return asset_out(a)


class SoundIn(BaseModel):
    prompt: str = Field("", max_length=500)


@router.post("/video/{asset_id}/sound")
def add_sound(asset_id: int, body: SoundIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Add matching audio (MMAudio) to an existing silent video."""
    a = db.get(Asset, asset_id)
    if not a or a.user_id != user.id or a.kind != "video":
        raise HTTPException(404, "Not found.")
    if a.status != "done" or not a.url:
        raise HTTPException(400, "Wait for the video to finish first.")
    if a.params.get("has_audio"):
        raise HTTPException(400, "This video already has sound.")
    key = _fal_key(db, user)
    if not key:
        raise HTTPException(400, "Connect fal.ai in Settings → Integrations first.")
    if not a.url.startswith("http"):
        raise HTTPException(400, "Sound can only be added to videos hosted by the provider, not self-hosted ones.")
    _start_sound(a, key, body.prompt.strip())
    db.commit()
    return asset_out(a)


@router.get("/assets")
def list_assets(kind: Optional[str] = None, user: User = Depends(current_user), db: Session = Depends(get_db),
                req: Request = None):
    """`by` names the teammate who made each one, or is null when it was the viewer."""
    q = select(Asset).where(Asset.user_id == user.id).order_by(Asset.created_at.desc()).limit(100)
    if kind:
        q = q.where(Asset.kind == kind)
    rows = list(db.scalars(q))
    me = _by(req)
    ids = {(a.params or {}).get("by_id") for a in rows} - {None, me}
    names = dict(db.execute(select(User.id, User.name).where(User.id.in_(ids))).all()) if ids else {}
    return [{**asset_out(a), "by": names.get((a.params or {}).get("by_id")) or None} for a in rows]


@router.delete("/assets/{asset_id}")
def delete_asset(asset_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    a = db.get(Asset, asset_id)
    if a and a.user_id == user.id:
        db.delete(a)
        db.commit()
    return {"ok": True}


class CopyIn(BaseModel):
    product: str = Field(min_length=2, max_length=500)
    audience: str = ""
    platform: str = "meta"
    tone: str = "confident"
    example: str = Field("", max_length=1000)  # an ad the owner likes (a competitor's, say): style only


@router.get("/ad-insights")
def ad_insights_view(competitor: str = Query("", max_length=200), user: User = Depends(current_user), db: Session = Depends(get_db)):
    """What wins leads in the owner's trade, festivals coming up, and a link to a competitor's ads in Google's library."""
    from .. import ad_insights as AI
    return {"tips": [{"tip": AI.PATTERNS[k][1], "cheaper": c} for k, c in AI.winning_patterns(db, user.industry)[:3]],
            "festivals": [{"name": n, "days": d} for n, d in AI.upcoming(days=30)],
            "trend": AI.trend_line(db, user), "link": AI.competitor_link(competitor)}


def _insight_bits(db: Session, user: User, example: str = "") -> str:
    from .. import ad_insights
    out = ad_insights.hint(db, user.industry, user=user)
    if example.strip():
        out += (f" An ad the owner likes, for style and structure only (don't copy its words, names, prices or claims): "
                f"\"{example.strip()[:800]}\".")
    return out + " " if out else ""


@router.post("/ad-copy")
def ad_copy(body: CopyIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Headline/primary text variants for ads, in the Brand Kit's voice. Gemini when configured, templates otherwise."""
    from ..brand import VOICE_HINT
    mediator.before("copy", body.product)  # understand + guard (app/mediator.py)
    kit = effective_kit(db, user)
    tone = VOICE_HINT.get(kit.voice, body.tone) if kit else body.tone
    if kit and kit.voice_notes:
        tone += f" ({kit.voice_notes[:200]})"
    audience = body.audience or (kit.audience if kit else "")
    write = writer(db, user.id, agent="copywriter")
    extra = mediator.enrich(db, user, "copy", body.product, limit=2000)
    from .. import think
    from ..brand_book import build
    book = build(db, user)
    facts = {"product": body.product, "audience": audience or "local customers",
             **{k: book[k] for k in ("name", "what", "area") if book.get(k)}}
    # The product comes first and last so trends or festivals never replace it (2026-12-17 live test: a bridal-makeup
    # brief came back as a holiday line with no body).
    variants = think.write_ads(write, body.product, facts, (
        f"Tone: {tone}. " + _insight_bits(db, user, body.example) + extra
        + " Use a festival or trend only if it fits this product. Every ad must be about the product and name it."), platform=body.platform)
    if variants:
        return {"variants": [{"headline": v["headline"][:60], "text": v["text"][:500]} for v in variants], "source": "ai"}
    p = body.product
    if kit and kit.tagline:
        p = f"{p}: {kit.tagline}" if kit.tagline.lower() not in p.lower() else p
    short = p if len(p) <= 40 else p[:38].rsplit(" ", 1)[0] + "…"
    return {"source": "template", "tone": tone, "variants": [  # plain and true: no claims the owner never made
        {"headline": f"{p} for {audience}" if audience else short, "text": f"Looking for {p[0].lower() + p[1:]}? Send your details and we'll call you back today."},
        {"headline": "Book your slot this week", "text": f"{p}. Tap to send your details and pick a time that suits you."},
        {"headline": f"Ask us about {short}"[:60], "text": "Questions about price or timing? Send your details and we'll reply on WhatsApp."},
    ]}


# ---- first-time-right helpers: prompt enhancer and ad sets ----------------------------------------
NEGATIVE = {
    "image": "text, letters, words, captions, watermark, signature, logo, blurry, low quality, distorted hands, extra fingers, "
             "deformed face, cluttered background",
    "video": "text, captions, watermark, flicker, warping, morphing faces, jitter, low quality",
}


class EnhanceIn(BaseModel):
    prompt: str = Field(min_length=3, max_length=2000)
    kind: Literal["image", "video"] = "image"
    use_brand: bool = False
    for_ad: bool = True  # leave clean space for a headline we add afterwards


def _rule_enhance(body: EnhanceIn, hint: str, kit) -> str:
    bits = [body.prompt.strip().rstrip(".")]
    bits.append(hint)
    if body.kind == "image":
        bits.append("clear single subject, professional composition, high detail, true-to-life colours")
        if body.for_ad:
            bits.append("one calm area where a short headline can sit, no text in the image")
    else:
        bits.append("smooth steady camera movement, natural motion, realistic lighting, cinematic, no on-screen text")
    return brand_prompt(", ".join(bits), kit)


@router.post("/enhance")
def enhance_prompt(body: EnhanceIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Turn a short idea into a detailed, brand-aware prompt the user can read and edit before generating."""
    from ..quality import PLAYBOOKS, match_playbook
    rate_limit(f"enhance:{user.id}", 30, 300)
    kit = effective_kit(db, user) if body.use_brand else None
    hint = PLAYBOOKS[match_playbook(fallback=user.industry)]["image_hint"]
    write = writer(db, user.id, agent="prompt_artist")
    out, source = None, "rules"
    if write:
        task = ("an image model (FLUX / Stable Diffusion)" if body.kind == "image" else "a text-to-video model (5-10 second clip)")
        brand = brand_prompt("", kit).strip(", ") if kit else ""
        text = write(
            f"Rewrite this idea as one detailed prompt for {task}. Describe subject, setting, composition, lighting, "
            f"camera/lens{', motion and camera movement' if body.kind == 'video' else ''} and mood in under 90 words. "
            f"Keep every fact from the idea; don't add brand names, people's names or numbers that aren't in it. "
            f"{'No text, letters or logos in the image. Leave clean space for a headline. ' if body.for_ad and body.kind == 'image' else 'No on-screen text. '}"
            f"Style hint for this industry: {hint}. {('Brand: ' + brand + '. ') if brand else ''}"
            f"Return only the prompt.\n\nIdea: {body.prompt}", max_tokens=400)
        if text:
            text = text.strip().strip('"').strip()
            if 10 <= len(text) <= 2000:
                out, source = text, "ai"
    if not out:
        out = _rule_enhance(body, hint, kit)[:2000]
    return {"prompt": out, "negative_prompt": NEGATIVE[body.kind], "source": source}


AD_SIZES = {"1:1": ((1080, 1080), "Feed square"), "4:5": ((1080, 1350), "Feed portrait"),
            "9:16": ((1080, 1920), "Stories & Reels"), "16:9": ((1920, 1080), "YouTube & display"),
            "1.91:1": ((1200, 628), "Link ads & Google"),
            # The Facebook Page itself (setup before any ad): no headline on these, Facebook draws its own name and
            # buttons over them. The profile picture shows as a circle; the cover is cropped to ~16:9 on phones.
            "fb-profile": ((720, 720), "Facebook profile picture"), "fb-cover": ((1640, 624), "Facebook cover")}
PAGE_SIZES = {"fb-profile", "fb-cover"}


class AdSetIn(BaseModel):
    sizes: List[Literal["1:1", "4:5", "9:16", "16:9", "1.91:1", "fb-profile", "fb-cover"]] = Field(min_length=1, max_length=7)
    headline: str = Field("", max_length=90)
    subline: str = Field("", max_length=120)
    cta: str = Field("", max_length=30)
    position: Literal["top", "bottom"] = "bottom"
    accent: str = Field("", pattern=r"^(#[0-9a-fA-F]{6})?$")
    add_logo: bool = False


def _asset_bytes(a: Asset) -> bytes:
    if a.url.startswith("/api/files/"):
        from ..brand import UPLOADS
        f = (UPLOADS / a.url[len("/api/files/"):]).resolve()
        if UPLOADS.resolve() not in f.parents or not f.is_file():
            raise HTTPException(404, "The original image file is missing.")
        return f.read_bytes()
    try:
        return P.download(a.url, P.MAX_IMAGE_BYTES, "the image host")
    except P.ProviderError as e:
        raise http_error(e)


@router.get("/ad-sizes")
def ad_sizes(user: User = Depends(current_user)):
    return [{"key": k, "width": s[0], "height": s[1], "label": label} for k, (s, label) in AD_SIZES.items()]


@router.post("/image/{asset_id}/adset")
def make_adset(asset_id: int, body: AdSetIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Every placement size from one image, with the headline and button typeset by us (always spelled right)."""
    from ..brand import render_ad
    rate_limit(f"adset:{user.id}", 20, 300)
    src = db.get(Asset, asset_id)
    if not src or src.user_id != user.id or src.kind != "image" or not src.url:
        raise HTTPException(404, "Image not found.")
    logo = primary_logo(db, user.id) if body.add_logo else None
    if body.add_logo and not logo:
        raise HTTPException(400, "Upload a logo in Brand Kit first, or turn off “Add my logo”.")
    sizes = list(dict.fromkeys(body.sizes))  # drawn by AIMVA itself, no paid engine: ad sets are free (owner 2026-12-05)
    kit = effective_kit(db, user)
    accent = body.accent or (kit.colors[0] if kit and kit.colors else "#0f282f")
    data = _asset_bytes(src)
    batch = uuid.uuid4().hex[:12]
    made = []
    try:
        for key in sizes:
            (w, h), label = AD_SIZES[key]
            if key in PAGE_SIZES:  # Facebook covers the edges of these with its own name and buttons: picture only
                out = render_ad(data, (w, h), safe_circle=key == "fb-profile")
            else:
                out = render_ad(data, (w, h), body.headline.strip(), body.subline.strip(), body.cta.strip(), body.position, accent, logo)
            a = Asset(user_id=user.id, kind="image", prompt=src.prompt, model=src.model,
                      url="/api/files/" + save_generated(user.id, out),
                      params={"size": key, "width": w, "height": h, "parent": src.id, "adset": batch, "placement": label,
                              "headline": body.headline, "cta": body.cta, "batch": batch, "provider_label": "Ad set",
                              "logo": bool(logo)})
            db.add(a)
            made.append(a)
    except (OSError, ValueError, BadImage):
        raise HTTPException(400, "That image couldn't be opened to make the ad set. Try regenerating it.")
    db.commit()
    return [asset_out(a) for a in made]


# ---- image editing: comment-to-edit, object selection, extend, background, upscale -------------------
class EditPin(BaseModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    r: float = Field(0.12, ge=0.02, le=0.5)  # circle radius, as a fraction of the shorter side
    text: str = Field(min_length=2, max_length=300)
    mode: Literal["area", "object"] = "area"  # object: select what was clicked (needs fal.ai), else the circle
    action: Literal["auto", "change", "remove"] = "auto"  # auto: decided from the text ("remove the lamp" → remove)


class EditIn(BaseModel):
    pins: List[EditPin] = Field(default_factory=list, max_length=8)
    instruction: str = Field("", max_length=500)  # a change to the whole image ("make it night"), applied after the pins
    style: str = Field("", max_length=40)  # a whole-image style preset id from /image/styles ("skeleton", "portrait")
    engine: str = Field("auto", max_length=40)  # auto | builtin:studio | builtin:free | conn:<id> (public refs)

    _inbound = field_validator("engine", mode="before")(lambda v: discreet.in_ref(v) if isinstance(v, str) else v)


def _edit_engines(db: Session, user: User) -> list:
    """Engines that can edit, best first. `precise` engines repaint only the area; the free one redraws and blends."""
    from ..models import ProviderConnection
    out = []
    if _fal_key(db, user):
        out.append({"ref": "builtin:fal", "name": "FLUX Fill (fal.ai)", "precise": True})
    from .. import ai_registry
    own_conns = ai_registry.user_keys_allowed() or (user.email or "").lower() in settings.admin_emails
    for c in ([] if not own_conns else db.scalars(select(ProviderConnection).where(ProviderConnection.user_id == user.id, ProviderConnection.kind == "image",
                                                         ProviderConnection.adapter.in_(("openai_images", "fal")))
                        .order_by(ProviderConnection.is_default.desc(), ProviderConnection.id))):
        if c.adapter == "openai_images" and "together" in (c.base_url or ""):
            continue  # Together has no /images/edits
        out.append({"ref": f"conn:{c.id}", "name": f"{c.name}{' · ' + c.model if c.model else ''}", "precise": True})
    out.append({"ref": "builtin:pollinations", "name": "Free FLUX (approximate)", "precise": False})
    return out


MAX_UPLOAD_BYTES = 20 * 1024 * 1024


@router.post("/image/upload")
async def upload_image(file: UploadFile = File(...), description: str = Form("", max_length=500),
                       user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Bring your own photo (product shot, room, person, anything) into the editor. Phone photos are turned upright
    from their EXIF data. Saved as a normal image in History, so every editing tool works on it."""
    import io
    from PIL import ImageOps
    from .. import image_edit as IE
    rate_limit(f"imgup:{user.id}", 30, 600)
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "That file is over 20 MB. Export a smaller JPG or PNG and try again.")
    malware.scan(data, user.id)
    try:
        img = Image.open(io.BytesIO(data), formats=OPENABLE)
        img.load()
        img = ImageOps.exif_transpose(img)
    except (OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(400, "That file isn't an image AIMVA can open. Use JPG, PNG or WebP (iPhone HEIC: export as JPG).")
    img = IE.open_rgb(IE.png_bytes(img.convert("RGBA") if img.mode in ("RGBA", "LA", "P") else img.convert("RGB")))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=94)
    try:
        url = "/api/files/" + save_media(user.id, buf.getvalue(), "image")
    except BadImage as e:
        raise HTTPException(400, str(e))
    a = Asset(user_id=user.id, kind="image", prompt=description.strip(), model="uploaded", url=url,
              params={"width": img.width, "height": img.height, "uploaded": True, "filename": (file.filename or "")[:120],
                      "provider_label": "Your upload"})
    db.add(a)
    db.commit()
    return asset_out(a)


@router.get("/styles")
def gen_styles_list(kind: Literal["image", "video", "page"] = "image", user: User = Depends(current_user)):
    """Looks for new pictures or videos, or motion styles for pages: the "/" menu and the style button beside the prompt box."""
    if kind == "page":
        from .. import site_motion
        return site_motion.public()
    from .. import gen_styles
    return gen_styles.public(kind)


@router.get("/image/styles")
def image_styles(user: User = Depends(current_user)):
    """Whole-image style presets for the editor's style menu and /slash commands."""
    from .. import image_styles as S
    return S.public()


@router.get("/image/edit-engines")
def edit_engines(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The editing engines, plus which extra tools work: object selection, background swap and AI upscaling need fal.ai."""
    from .. import image_edit as IE
    fal = bool(_fal_key(db, user))
    names = {"builtin:fal": "AIMVA Studio edit (precise)", "builtin:pollinations": "AIMVA quick edit (approximate)"}
    engines = [{**e, "ref": discreet.out_ref(e["ref"]), "name": names.get(e["ref"], e["name"])} for e in _edit_engines(db, user)]
    tasks = [{**t, "model": discreet.model_label(t["model"], "AIMVA Studio")} for t in IE.models()]
    from .. import backdrop
    return {"engines": engines, "select_objects": fal, "replace_background": fal or backdrop.available(), "scene_background": fal,
            "ai_upscale": fal, "models": tasks}


def _own_image(db: Session, user: User, asset_id: int) -> Asset:
    src = db.get(Asset, asset_id)
    if not src or src.user_id != user.id or src.kind != "image" or not src.url:
        raise HTTPException(404, "Image not found.")
    return src


def _pick_engine(db: Session, user: User, choice: str) -> dict:
    engines = _edit_engines(db, user)
    ref = engines[0]["ref"] if choice == "auto" else choice
    engine = next((e for e in engines if e["ref"] == ref), None)
    if not engine:
        raise HTTPException(400, "That provider can't edit images. Pick another one, or connect fal.ai for precise edits.")
    return engine


GOOGLE_EDIT_ENGINE = {"ref": "builtin:google", "name": "AIMVA Studio edit", "precise": False}


def _checker(gk: str):
    """The edit self-check (google_media.check_edit): the product looks at its own edit and redoes it once before the
    owner sees it (owner, 2026-11-30). On by default; EDIT_SELF_CHECK=false switches it off."""
    import os
    from .. import google_media
    if (os.getenv("EDIT_SELF_CHECK") or "true").lower() == "false":
        return None
    return lambda a, b, ask: google_media.check_edit(gk, a, b, ask)


def _google_spot_edit(img, pins, base_prompt: str, masks):
    """Spot edits on Google when there's no studio key (owner decision 2026-11-27: the paid key edits before the free
    engine does). None when Google isn't set up or fails, so the free engine can still try."""
    from .. import google_media
    from .. import image_edit as IE
    gk = google_media.primary_key()
    if not gk:
        return None
    try:
        return IE.google_redraw(lambda png, text: google_media.edit_image(gk, png, text), img, pins, base_prompt, masks,
                                check=_checker(gk))
    except IE.EditFailed:
        raise
    except P.ProviderError as e:
        log.warning("google spot edit failed (%s): %s; trying the free engine", e.status, e.message)
    except Exception:  # noqa: BLE001 - any failure hands the edit to the free engine
        log.warning("google spot edit failed; trying the free engine", exc_info=True)
    return None


def _google_extend(canvas, scene: str):
    """Extend to another size on Google (the grey border is painted in). None when Google isn't set up or fails."""
    from .. import google_media
    from .. import image_edit as IE
    gk = google_media.primary_key()
    if not gk:
        return None
    try:
        return IE.open_rgb(google_media.edit_image(gk, IE.jpeg_bytes(canvas), IE.EXTEND_EDIT_PROMPT.format(scene[:500])))
    except P.ProviderError as e:
        log.warning("google extend failed (%s): %s; trying the free engine", e.status, e.message)
    except Exception:  # noqa: BLE001
        log.warning("google extend failed; trying the free engine", exc_info=True)
    return None


def _free_variant(src: Asset) -> str:
    return (src.model or "").split("/", 1)[1] if (src.model or "").startswith("pollinations/") else "flux"


def _save_version(db: Session, user: User, src: Asset, img, extra: dict, label: str, metered: bool = False) -> Asset:
    from .. import image_edit as IE
    try:
        url = "/api/files/" + save_media(user.id, IE.png_bytes(img), "image")
    except BadImage as e:
        raise HTTPException(502, str(e))
    keep = {k: v for k, v in (src.params or {}).items() if k in ("size", "style", "seed", "brand", "batch")}
    a = Asset(user_id=user.id, kind="image", prompt=src.prompt, model=src.model, url=url,
              params={**keep, "width": img.size[0], "height": img.size[1], "edited_from": src.id,
                      "edit_root": (src.params or {}).get("edit_root") or src.id, "provider_label": label, **extra})
    db.add(a)
    if metered:  # an AI edit on AIMVA's engines counts as one picture (app/usage.py)
        from .. import usage
        usage.record(db, user, "images", 1, ref=f"edit:{src.id}")
    db.commit()
    return a


def _edit_error(e) -> HTTPException:
    return HTTPException(e.status if 400 <= e.status < 600 else 502, e.message)


# Whatever the owner types in the one change box works (owner, 2026-11-29: "once I know what to do I'm restricted"):
# sizes and sharpness go to the tools made for them instead of asking the picture model to redraw.
# A size word only counts when it is about the picture's format: "make it tall for Stories", "a version for YouTube",
# "9:16", "resize to square". "Make the building look tall" or "a wide beach behind" are edits of what is in it.
_SIZE_WORDS = [(r"(square|feed post|instagram post)", "1:1"), (r"(portrait feed)", "4:5"),
               (r"(stor(y|ies)(?!\s*(book|line|telling|board))|reels?|tall|status)", "9:16"),
               (r"(youtube|landscape|wide|banner)", "16:9"), (r"(link ad|google ad)", "1.91:1")]
_RATIOS = [(r"\b1\s*[:x]\s*1\b", "1:1"), (r"\b4\s*[:x]\s*5\b", "4:5"), (r"\b9\s*[:x]\s*16\b", "9:16"),
           (r"\b16\s*[:x]\s*9\b", "16:9"), (r"\b1\.91\b", "1.91:1")]
_ABOUT_FORMAT = (r"(?:\b(?:make|turn|change|convert|fit|resize|extend|crop|reformat)\s+(?:it|this|the (?:picture|image|photo|ad))\s+"
                 r"(?:(?:into|to|as|for)\s+)?(?:an?\s+|the\s+)?"
                 r"|\b(?:resize|extend|crop|reformat)\s+(?:it\s+|this\s+)?(?:(?:to|into|for|as)\s+)?(?:an?\s+|the\s+)?"
                 r"|\b(?:for|as)\s+(?:an?\s+|the\s+|my\s+)?(?:instagram\s+|insta\s+|whatsapp\s+|facebook\s+|fb\s+)?)")
_SHARP = r"\b(upscale|sharper|sharpen|higher (resolution|quality)|hd|4k|crisper|less blurry|2x|4x|bigger file)\b"


def _routed(asset_id: int, typed: str, user: User, db: Session):
    """A tool's result for a typed request it fits, or None to edit the picture as usual."""
    t = typed.lower()
    if len(t) <= 70:
        size = next((sz for pat, sz in _RATIOS if re.search(pat, t)), None) or next(
            (sz for pat, sz in _SIZE_WORDS if re.search(rf"{_ABOUT_FORMAT}{pat}\b", t)), None)
        if size:
            return extend_image(asset_id, ExtendIn(size=size), user, db)
    if re.search(_SHARP, t) and len(t) < 80:
        return upscale_image(asset_id, UpscaleIn(factor=4 if re.search(r"\b(4x|4k)\b", t) else 2), user, db)
    return None


_TEXT_WORDS = re.compile(r"\b(?:te?xt|test|words?|heading|headline|title|font|letters?|writing|spelling|line)\b", re.I)


@router.post("/image/{asset_id}/edit")
def edit_image(asset_id: int, body: EditIn, user: User = Depends(current_user), db: Session = Depends(get_db), req: Request = None):
    """Apply pinned comments to an image. Saves a new version linked to the original; the original is never changed."""
    from .. import image_edit as IE
    rate_limit(f"imgedit:{user.id}", 20, 300)
    if not body.pins and not body.style.strip() and body.instruction.strip():
        try:
            routed = _routed(asset_id, body.instruction.strip(), user, db)
        except HTTPException:
            routed = None  # a tool that can't (already that size, not switched on...): edit the picture as usual
        if routed is not None:
            return routed
    from .. import image_styles as S
    style = S.get(body.style) if body.style.strip() else None
    if body.style.strip() and not style:
        raise HTTPException(400, "That style doesn't exist. Pick one from the style menu.")
    typed = body.instruction.strip()
    from ..prompt_sense import EDIT_NUDGE, edit_ask
    asks = [edit_ask(t) for t in [p.text for p in body.pins] + ([typed] if typed and not style else [])]
    if asks and "change" not in asks:  # mashed keys or "you removed the text..?": change nothing, charge nothing
        raise HTTPException(400, EDIT_NUDGE["complaint" if "complaint" in asks else "nonsense"])
    if not body.pins and not style and len(typed) < 3:
        raise HTTPException(400, "Add a comment on the image, pick a style, or describe a change to the whole image.")
    instruction = S.instruction(style["id"], typed) if style else typed
    src = _own_image(db, user, asset_id)
    engine = _pick_engine(db, user, body.engine)
    ref = engine["ref"]
    from .. import usage
    if usage.aimva_pays(ref):
        usage.check(db, user, "images")
    pins = [IE.Pin(p.x, p.y, p.r, p.text, p.mode, p.action) for p in body.pins]
    base_prompt = src.prompt or "a photo"
    fal_key = _fal_key(db, user)
    # Words typeset by AIMVA ride on top of the picture: edit the picture without them, then put them back, so a
    # change like "add mint leaves" never loses the price or headline (found in the 2026-11-21 sample run).
    layers = (src.params or {}).get("text_layers") or []
    # A Text-tool version keeps its words-free picture under text_base_url (2026-11-30: without this fallback a comment
    # on "Add Test" redrew the words into a smudge and the text layer was lost).
    plain_url = ((src.params or {}).get("text_plain_url") or (src.params or {}).get("text_base_url")) if layers else None
    for p in body.pins:  # a comment on typed-on words ("make the test better") belongs in Text, where they stay sharp
        if _TEXT_WORDS.search(p.text) and any(abs(p.x - l.get("x", .5)) < .2 and abs(p.y - l.get("y", .5)) < .1 for l in layers):
            raise HTTPException(400, "Those words can be changed in Text, where they stay sharp. Nothing was changed.")
    try:
        img = IE.open_rgb(_asset_bytes(SimpleNamespace(url=plain_url) if plain_url else src))
        resolved = IE.resolve_masks(img, pins, IE.fal_segmenter(fal_key) if fal_key else None) if pins else []
        masks = [r["mask"] for r in resolved]
        conn = resolve(db, user, ref, "image") if ref.startswith("conn:") else None
        key = fal_key if ref == "builtin:fal" else (conn["api_key"] if conn and conn["adapter"] == "fal" else "")
        out = img
        google_used = False
        if pins:
            if key:
                out = IE.fal_fill(key, img, pins, base_prompt, masks)
            elif ref == "builtin:pollinations":
                out = _google_spot_edit(img, pins, base_prompt, masks)
                google_used = out is not None
                if out is None:
                    out = IE.free_redraw(_pollinations, img, pins, base_prompt, (src.params or {}).get("seed"), _free_variant(src), masks)
            else:
                out = IE.openai_edit(conn, img, pins, base_prompt, masks)
        google_done = False
        if instruction and ref in ("builtin:fal", "builtin:pollinations"):
            # Whole-image sentence: Google's image model first (owner decision 2026-11-21), fal Kontext if it fails.
            from .. import google_media
            gk = google_media.primary_key()
            if gk:
                try:
                    base, sent = out, IE.jpeg_bytes(out)
                    out = IE.checked(lambda text: IE._fit(IE.open_rgb(google_media.edit_image(gk, sent, text)), base.size),
                                     base, instruction, instruction, _checker(gk))
                    google_done = google_used = True
                except IE.EditFailed:
                    raise
                except P.ProviderError as e:
                    log.warning("google whole-image edit failed (%s): %s; trying the usual engine", e.status, e.message)
                except Exception:  # noqa: BLE001 - any failure hands the edit to the usual engine
                    log.warning("google whole-image edit failed; trying the usual engine", exc_info=True)
        if instruction and not google_done:
            if key:
                out = IE.instruct(key, out, instruction)
            elif ref == "builtin:pollinations":
                prompt = f"{base_prompt.strip().rstrip('.')}. {instruction}"
                out = IE.open_rgb(_pollinations(IE.free_url(prompt, *out.size, (src.params or {}).get("seed"), _free_variant(src))))
                out = out.resize(img.size) if out.size != img.size else out
            else:
                whole = Image.new("L", out.size, 255)
                out = IE.openai_edit(conn, out, [], "", [whole], prompt=instruction)
    except IE.EditFailed as e:
        raise _edit_error(e)
    edits = [{**p.model_dump(), "action": pin.does, "selected": r["selected"]} for p, pin, r in zip(body.pins, pins, resolved)]
    words = {}
    if plain_url:
        from .. import text_layers as TL
        try:
            words = {"text_layers": layers, "text_plain_url": "/api/files/" + save_media(user.id, IE.png_bytes(out), "image")}
        except BadImage as e:
            raise HTTPException(502, str(e))
        out = TL.render(out, layers)
    if google_used and ref == "builtin:pollinations" and not (pins and key):
        engine = GOOGLE_EDIT_ENGINE  # the label says who really did the work, never the free engine that stood by
    a = _save_version(db, user, src, out, {**words, "edits": edits, "instruction": typed, "restyle": style["name"] if style else None,
                                           "edit_engine": engine["name"],
                                           "edit_precise": engine["precise"], "edit_kind": "style" if style and not pins else "comments",
                                           "by_id": _by(req)},
                       f"{style['name']} style" if style and not pins else f"Edited · {engine['name']}",
                       metered=usage.aimva_pays(ref))
    return asset_out(a)


class TextLayerIn(BaseModel):
    text: str = Field("", max_length=160)
    x: float = Field(0.5, ge=0, le=1)
    y: float = Field(0.5, ge=0, le=1)
    size: float = Field(0.06, ge=0.02, le=0.2)  # letter height as a share of the image width
    color: str = Field("#ffffff", pattern=r"^#[0-9a-fA-F]{6}$")
    weight: Literal["regular", "bold", "black"] = "bold"
    bg: Literal["none", "band", "pill"] = "none"
    align: Literal["left", "center", "right"] = "center"
    scrim: float = Field(0, ge=0, le=0.75)  # a soft gradient from the nearest edge, over this share of the height
    accent: Optional[str] = Field(None, pattern=r"^#[0-9a-fA-F]{6}$")  # prices and "free" in this colour
    face: Literal["clean", "elegant", "strong", "friendly", "hand"] = "clean"  # typeface (app/text_layers.py FACES)


class TextIn(BaseModel):
    layers: List[TextLayerIn] = Field(default_factory=list, max_length=8)


@router.post("/image/{asset_id}/text")
def set_text(asset_id: int, body: TextIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Typeset headlines, prices and buttons on the image ourselves, so they're always spelled right (any Indian script
    too). Text is drawn on the image underneath the last text version, so editing it again replaces the old text."""
    from .. import image_edit as IE
    from .. import text_layers as TL
    rate_limit(f"imgedit:{user.id}", 40, 300)
    src = _own_image(db, user, asset_id)
    base_id = (src.params or {}).get("text_base")
    base = db.get(Asset, base_id) if base_id else None
    if not base or base.user_id != user.id or base.kind != "image" or not base.url:
        base = src
    layers = [l.model_dump() for l in body.layers if l.text.strip()]
    plain = (base.params or {}).get("text_plain_url")  # a new picture made with its words already on
    try:
        out = TL.render(IE.open_rgb(_asset_bytes(SimpleNamespace(url=plain) if plain else base)), layers)
    except IE.EditFailed as e:
        raise _edit_error(e)
    label = f"Text · {layers[0]['text'][:24]}" if layers else "Text removed"
    a = _save_version(db, user, src, out, {"text_layers": layers, "text_base": base.id, "text_base_url": base.url,
                                           "text_plain_url": plain or base.url, "edit_kind": "text",
                                           "edit_engine": "AIMVA text", "edit_precise": True}, label)
    return asset_out(a)


def _plain_picture(src: Asset):
    """(the picture without AIMVA's typed-on words, those words). Words ride on top and are put back after any change."""
    layers = (src.params or {}).get("text_layers") or []
    plain = ((src.params or {}).get("text_plain_url") or (src.params or {}).get("text_base_url")) if layers else None
    return (SimpleNamespace(url=plain) if plain else src), layers


class LiftIn(BaseModel):
    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)


@router.post("/image/{asset_id}/lift")
def lift_piece(asset_id: int, body: LiftIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Pick up the thing tapped at (x, y): its cut-out, and the picture with the gap it leaves painted in. Nothing is saved
    as a version until it's placed (POST /place). Counts as one picture: painting the gap is AI work."""
    from .. import google_media
    from .. import image_edit as IE
    from .. import pieces as PC
    from .. import usage
    rate_limit(f"imgedit:{user.id}", 20, 300)
    src = _own_image(db, user, asset_id)
    fal_key, gk = _fal_key(db, user), google_media.primary_key()
    if not fal_key and not gk:
        raise HTTPException(400, "Moving parts of a picture isn't switched on yet. You can still edit it with comments.")
    usage.check(db, user, "images")
    base, _ = _plain_picture(src)
    label = ""
    try:
        img = IE.open_rgb(_asset_bytes(base))
        tap = IE.Pin(body.x, body.y, 0.12, "", "object", "remove")
        mask = IE.fal_segmenter(fal_key)(img, tap) if fal_key else None
        if mask is None and gk:
            seg = google_media.segment(gk, IE.png_bytes(img), body.x, body.y)
            if seg:
                label = seg["label"]
                mask = PC.full_mask(img.size, seg["box"], seg["mask"])
        if mask is not None:
            mask = PC.checked(mask)
        gap = PC.gap_mask(mask) if mask is not None else IE.circle_mask(img.size, tap)
        what = f"the {label}" if label else "the object here"
        pin = IE.Pin(body.x, body.y, 0.12, f"take {what} out completely", "object", "remove")
        if fal_key:
            plate = IE.blend(img, IE.erase(fal_key, img, gap), [gap])
        else:
            plate = _google_spot_edit(img, [pin], src.prompt or "a photo", [gap])
            if plate is None:
                raise IE.EditFailed("Couldn't pick that up just now, so nothing was changed. Try again in a minute.", 502)
        if mask is None:  # no selection: what got painted out near the tap is the piece
            mask = PC.checked(PC.changed_near(img, plate, IE.grow(IE.circle_mask(img.size, tap), min(img.size) // 8)))
        if not PC.gap_filled(img, plate, mask):  # self-check: moving it now would leave a copy behind
            raise IE.EditFailed("Couldn't lift that cleanly, so nothing was changed. Try tapping the middle of it.", 422)
        piece, box = PC.cut(img, mask)
    except IE.EditFailed as e:
        raise _edit_error(e)
    try:
        piece_url = "/api/files/" + save_media(user.id, IE.png_bytes(piece), "image")
        plate_url = "/api/files/" + save_media(user.id, IE.png_bytes(plate), "image")
    except BadImage as e:
        raise HTTPException(502, str(e))
    usage.record(db, user, "images", 1, ref=f"lift:{src.id}")
    db.commit()
    return {"piece": piece_url, "plate": plate_url, "box": box, "label": label}


_PIECE_URL = r"^/api/files/\d+/generated/[0-9a-f]{32}\.png$"


class PlaceIn(BaseModel):
    piece: str = Field(pattern=_PIECE_URL)
    plate: str = Field(pattern=_PIECE_URL)
    x: float = Field(ge=-1, le=1)  # top-left corner, as shares of the picture
    y: float = Field(ge=-1, le=1)
    w: float = Field(gt=0, le=2)
    h: float = Field(gt=0, le=2)
    flip: bool = False
    keep: bool = True  # False: leave it out (the gap stays painted in)
    label: str = Field("", max_length=40)


@router.post("/image/{asset_id}/place")
def place_piece(asset_id: int, body: PlaceIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Put a picked-up piece back where the owner dropped it, at the size they chose. Plain compositing: instant, free,
    and the rest of the picture is exactly the plate. Typed-on words go back on top."""
    from .. import image_edit as IE
    from .. import pieces as PC
    from .. import text_layers as TL
    rate_limit(f"imgedit:{user.id}", 40, 300)
    src = _own_image(db, user, asset_id)
    mine = f"/api/files/{user.id}/"
    if not (body.piece.startswith(mine) and body.plate.startswith(mine)):
        raise HTTPException(404, "Pick it up again: that piece has gone.")
    if body.keep:  # self-check: at least a fifth of it must stay on the picture, or it's lost off the edge
        seen_w = max(0.0, min(1.0, body.x + body.w) - max(0.0, body.x))
        seen_h = max(0.0, min(1.0, body.y + body.h) - max(0.0, body.y))
        if seen_w * seen_h < 0.2 * body.w * body.h:
            raise HTTPException(422, "It's almost off the picture. Drag it back in a little, or choose Leave it out.")
    try:
        plate = IE.open_rgb(_asset_bytes(SimpleNamespace(url=body.plate)))
        out = plate
        if body.keep:
            from PIL import Image as _I
            import io as _io
            piece = _I.open(_io.BytesIO(_asset_bytes(SimpleNamespace(url=body.piece))))
            piece.load()
            out = PC.place(plate, piece, [body.x, body.y, body.w, body.h], body.flip)
    except (OSError, ValueError):
        raise HTTPException(404, "Pick it up again: that piece couldn't be opened.")
    except IE.EditFailed as e:
        raise _edit_error(e)
    _, layers = _plain_picture(src)
    words = {}
    if layers:
        try:
            words = {"text_layers": layers, "text_plain_url": "/api/files/" + save_media(user.id, IE.png_bytes(out), "image")}
        except BadImage as e:
            raise HTTPException(502, str(e))
        out = TL.render(out, layers)
    name = body.label.strip() or "piece"
    a = _save_version(db, user, src, out, {**words, "edit_kind": "pieces", "edit_engine": "AIMVA layers", "edit_precise": True},
                      f"Moved · {name}" if body.keep else f"Removed · {name}")
    return asset_out(a)


class ExtendIn(BaseModel):
    size: Literal["1:1", "4:5", "9:16", "16:9", "1.91:1", "fb-profile", "fb-cover"]
    engine: str = Field("auto", max_length=40)

    _inbound = field_validator("engine", mode="before")(lambda v: discreet.in_ref(v) if isinstance(v, str) else v)


@router.post("/image/{asset_id}/extend")
def extend_image(asset_id: int, body: ExtendIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Make another placement size by painting in the missing edges instead of cropping. The original stays untouched."""
    from .. import image_edit as IE
    rate_limit(f"imgedit:{user.id}", 20, 300)
    src = _own_image(db, user, asset_id)
    engine = _pick_engine(db, user, body.engine)
    from .. import usage
    metered = usage.aimva_pays(engine["ref"])
    if metered:
        usage.check(db, user, "images")
    (tw, th), label = AD_SIZES[body.size]
    try:
        img = IE.open_rgb(_asset_bytes(src))
        if abs(img.width / img.height - tw / th) < 0.02:
            raise HTTPException(400, f"This image is already {body.size}.")
        canvas, new_area, _ = IE.extend_canvas(img, tw / th)
        prompt = IE.EXTEND_PROMPT.format((src.prompt or "the scene")[:500])
        if engine["ref"] == "builtin:fal":
            gen = IE.fill(_fal_key(db, user), canvas, new_area, prompt)
        elif engine["ref"] == "builtin:pollinations":
            gen = _google_extend(canvas, src.prompt or "the scene")
            if gen is None:
                gen = IE.open_rgb(_pollinations(IE.free_url(prompt, *canvas.size, (src.params or {}).get("seed"), _free_variant(src))))
            else:
                engine = GOOGLE_EDIT_ENGINE
        else:
            conn = resolve(db, user, engine["ref"], "image")
            gen = (IE.fill(conn["api_key"], canvas, new_area, prompt) if conn["adapter"] == "fal"
                   else IE.openai_edit(conn, canvas, [], "", [new_area], prompt=prompt))
        out = IE.finish_extend(canvas, gen, new_area)
    except IE.EditFailed as e:
        raise _edit_error(e)
    a = _save_version(db, user, src, out, {"size": body.size, "extended_for": label, "edit_kind": "extend",
                                           "edit_engine": engine["name"], "edit_precise": engine["precise"]},
                      f"Extended to {body.size} · {engine['name']}", metered=metered)
    return asset_out(a)


class BackgroundIn(BaseModel):
    prompt: str = Field(min_length=3, max_length=500)


@router.post("/image/{asset_id}/background")
def replace_background(asset_id: int, body: BackgroundIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Keep the main subject exactly and paint a new background around it (fal.ai: cut-out + FLUX Fill)."""
    from PIL import ImageOps

    from .. import image_edit as IE
    rate_limit(f"imgedit:{user.id}", 20, 300)
    src = _own_image(db, user, asset_id)
    key = _fal_key(db, user)
    from .. import backdrop
    if backdrop.CLEAN.search(body.prompt) and backdrop.available():
        # A clean backdrop in the brand's colours, cut out on our own server: free, no studio key needed.
        try:
            kit = effective_kit(db, user)
            out = backdrop.clean_backdrop(IE.open_rgb(_asset_bytes(src)), list(getattr(kit, "colors", None) or []))
        except IE.EditFailed as e:
            raise _edit_error(e)
        except Exception:  # noqa: BLE001
            log.warning("local background removal failed", exc_info=True)
            raise HTTPException(502, "Couldn't separate the subject from the background. Try another picture.")
        a = _save_version(db, user, src, out, {"edit_kind": "background", "background": body.prompt, "edit_engine": "AIMVA cut-out",
                                               "edit_precise": True}, "Clean backdrop")
        return asset_out(a)
    if not key:
        raise HTTPException(400, "Painting a new scene behind the subject isn't switched on yet. Try “clean backdrop”.")
    from .. import usage
    usage.check(db, user, "images")
    try:
        img = IE.open_rgb(_asset_bytes(src))
        subject = IE.fal_subject_mask(key, img)
        background = ImageOps.invert(subject)
        gen = IE.fill(key, img, background, f"{body.prompt.strip()}. Natural lighting that matches the subject, realistic shadows.")
        out = IE.blend(img, gen, [background])
    except IE.EditFailed as e:
        raise _edit_error(e)
    a = _save_version(db, user, src, out, {"edit_kind": "background", "background": body.prompt, "edit_engine": "fal.ai",
                                           "edit_precise": True}, "New background · fal.ai", metered=True)
    return asset_out(a)


class UpscaleIn(BaseModel):
    factor: Literal[2, 4] = 2


@router.post("/image/{asset_id}/upscale")
def upscale_image(asset_id: int, body: UpscaleIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Bigger, sharper copy: AI upscaling with fal.ai, or a basic high-quality resize without a key (labelled as such)."""
    from .. import image_edit as IE
    rate_limit(f"imgedit:{user.id}", 20, 300)
    src = _own_image(db, user, asset_id)
    key = _fal_key(db, user)
    if key:
        from .. import usage
        usage.check(db, user, "images")
    try:
        img = IE.open_rgb(_asset_bytes(src), max_side=IE.MAX_UPSCALED_SIDE)
        out = IE.fal_upscale(key, img, body.factor) if key else IE.basic_upscale(img, body.factor)
    except IE.EditFailed as e:
        raise _edit_error(e)
    name = "AI upscale (fal.ai)" if key else "Basic upscale"
    a = _save_version(db, user, src, out, {"edit_kind": "upscale", "edit_engine": name, "edit_precise": bool(key)},
                      f"{out.size[0]}×{out.size[1]} · {name}", metered=bool(key))
    return asset_out(a)
