"""Google picture engine (main) and video engine (backup). Server-side only.

Owner decision (2026-11-21, replaces 2026-11-15 for pictures): Google makes pictures and whole-image edits first,
because Imagen 4 Fast (~Rs 1.8) and the Gemini image model are cheaper than fal's finished-picture models. fal stays
the main VIDEO engine, because Veo costs more per second than fal's LTX-2.

Order for pictures:  Google (Gemini Lite image model, or Imagen if configured)  ->  fal  ->  free engine
                     (free only where FREE_AI is on; off in production). Set PICTURE_ENGINE=fal to go back to fal first.
Order for edits:     whole-image sentence: Google Gemini image model -> fal Kontext. Spot edits, eraser, cutout,
                     "keep my product" and upscale stay on fal (they need masks, which Google's model doesn't take).
Order for video:     fal  ->  Google Veo

Google is not used when fal isn't set up at all: that is a setup gap, not a failure, and silently paying Google for
every picture would break the "doesn't cost more" rule.

Google image and video generation needs billing on the Google AI Studio project. A free key gets refused (quota 0
or "billed users only"); that refusal is an ordinary failure here, so the caller moves on to the next step or shows
its usual neutral message. Nothing in this module ever reaches the browser: no key, no model name, no "Google".

Settings (backend/.env):
  PICTURE_ENGINE         google (default) / fal - which engine makes pictures and whole-image edits first
  VIDEO_ENGINE           google (default) / fal - which engine makes videos first; the other is the backup
  GOOGLE_PICTURE_MODEL   default gemini-nano-banana-2.1 (pictures from words only; imagen-* also works)
  GOOGLE_MEDIA_FALLBACK  true (default) / false - switch Google off as the backup (video, and pictures when fal is first)
  GOOGLE_MEDIA_API_KEY   optional; defaults to the platform Gemini key (GEMINI_API_KEY or TEXT_/AI_ gemini key)
  GOOGLE_IMAGE_MODEL     default gemini-nano-banana-2.1 (with a reference picture, and for edits)
  GOOGLE_IMAGE_BACKUP_MODEL default gemini-3.1-flash-lite-image - tried once when the main image model fails
  GOOGLE_VIDEO_MODEL     default gemini-omni-1.2-flash (gemini-omni-* uses the Interactions API; veo-* still works)
  PICTURE_SELF_CHECK     true (default) / false - look at each new picture and redraw one plainly faulty one per request
  GOOGLE_VIDEO_RESOLUTION default 720p (cheapest)
"""
import base64
import logging
import os
import re
from typing import Optional

import httpx

from . import providers as P

log = logging.getLogger(__name__)

API = "https://generativelanguage.googleapis.com/v1beta"
NAME = "the Google engine"  # what ProviderError messages say; they are logged, never shown to customers
# Nano Banana 2.1 (newest Nano Banana; listed and live-tested on the platform key 2026-12-01). Used with a reference
# picture, for edits, and from words only. The Lite image model is the same-key backup before fal.
DEFAULT_IMAGE_MODEL = "gemini-nano-banana-2.1"
DEFAULT_PICTURE_MODEL = "gemini-nano-banana-2.1"
DEFAULT_IMAGE_BACKUP_MODEL = "gemini-3.1-flash-lite-image"
IMAGEN_ASPECTS = ("1:1", "3:4", "4:3", "9:16", "16:9")
# Gemini Omni 1.2 Flash via the Interactions API (live-tested on the platform key 2026-12-01: 4 s 720p clip in ~25 s,
# returned inline). veo-* models still go through predictLongRunning if GOOGLE_VIDEO_MODEL is set to one.
DEFAULT_VIDEO_MODEL = "gemini-omni-1.2-flash"
_INTERACTION_RE = re.compile(r"^[A-Za-z0-9_-]{8,400}$")
IMAGE_ASPECTS = ("1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9")
_OPERATION_RE = re.compile(r"^models/[A-Za-z0-9._-]+/operations/[A-Za-z0-9._-]+$")
MAX_IMAGES = 4


def _env(name: str, default: str = "") -> str:
    return (os.getenv(name) or "").strip() or default


def enabled() -> bool:
    return _env("GOOGLE_MEDIA_FALLBACK", "true").lower() not in ("false", "0", "no", "off")


def _platform_key() -> str:
    own = _env("GOOGLE_MEDIA_API_KEY")
    if own:
        return own
    from . import ai_registry
    return ai_registry.key_for("text", "gemini")


def key() -> str:
    """The platform's Google key for the backup, or '' when the backup is off or no key is set."""
    return _platform_key() if enabled() else ""


def pictures_first() -> bool:
    return _env("PICTURE_ENGINE", "google").lower() == "google"


def videos_first() -> bool:
    """VIDEO_ENGINE=google (default since 2026-12-01, owner: video on Gemini Omni Flash) tries Google before fal."""
    return _env("VIDEO_ENGINE", "google").lower() == "google" and bool(key())


def primary_key() -> str:
    """The Google key when Google makes pictures first (PICTURE_ENGINE=google), else ''."""
    return _platform_key() if pictures_first() else ""


def picture_model() -> str:
    return _env("GOOGLE_PICTURE_MODEL", DEFAULT_PICTURE_MODEL)


def image_model() -> str:
    return _env("GOOGLE_IMAGE_MODEL", DEFAULT_IMAGE_MODEL)


def image_backup_model() -> str:
    return _env("GOOGLE_IMAGE_BACKUP_MODEL", DEFAULT_IMAGE_BACKUP_MODEL)


def video_model() -> str:
    return _env("GOOGLE_VIDEO_MODEL", DEFAULT_VIDEO_MODEL)


def _headers(k: str) -> dict:
    # Header, never ?key=: a key in the URL ends up in access logs and httpx's request log.
    return {"x-goog-api-key": k}


def _post(path: str, k: str, body: dict, timeout: int) -> dict:
    return P._request("POST", f"{API}/{path}", NAME, headers=_headers(k), json=body, timeout=timeout).json()


def _split_data_uri(uri: str) -> tuple:
    """(mime, base64 text) from a data: URI, or fetch an http(s) image and encode it."""
    if uri.startswith("data:"):
        head, _, data = uri.partition(",")
        mime = head[5:].split(";", 1)[0] or "image/png"
        return mime, data
    from .brand import fetch_image
    raw = fetch_image(uri)
    mime = "image/png" if raw[:8] == b"\x89PNG\r\n\x1a\n" else "image/webp" if raw[8:12] == b"WEBP" else "image/jpeg"
    return mime, base64.b64encode(raw).decode()


def closest_aspect(w: int, h: int, allowed=IMAGE_ASPECTS) -> str:
    target = w / max(h, 1)
    def ratio(a):
        x, y = a.split(":")
        return float(x) / float(y)
    return min(allowed, key=lambda a: abs(ratio(a) - target))


# ---- pictures ---------------------------------------------------------------------------------------------------
def max_image_refs(model: str) -> int:
    """How many guide pictures the image model takes in one request (Google's spec: 14 for the 3.x image models,
    3 for the first one). Extra pictures are left out quietly; the owner never sees a limit message."""
    over = _env("GOOGLE_IMAGE_MAX_REFS")
    if over.isdigit() and int(over) > 0:
        return int(over)
    return 3 if "2.5" in (model or "") else 14


def max_video_refs() -> int:
    """Pictures besides the opening frame that the video model is shown (kept small: each one adds upload time)."""
    over = _env("GOOGLE_VIDEO_MAX_REFS")
    return int(over) if over.isdigit() else 3


def generate_images(k: str, prompt: str, width: int, height: int, count: int = 1,
                    reference: Optional[str] = None, references: Optional[list] = None) -> list:
    """List of PNG/JPEG bytes: Imagen from words alone, the Gemini image model when there are reference pictures
    (`references`, or the single `reference`). Raises P.ProviderError on any failure, including a free key that
    can't make pictures."""
    refs = [r for r in (references or ([reference] if reference else [])) if r]
    if not refs:
        if picture_model().startswith("imagen"):
            return imagen_images(k, prompt, width, height, count)
        return gemini_images(k, prompt, width, height, count, model=picture_model())
    return gemini_images(k, prompt, width, height, count, references=refs, as_guide=True)


def imagen_images(k: str, prompt: str, width: int, height: int, count: int = 1) -> list:
    """Imagen makes up to 4 pictures in one call."""
    model = picture_model()
    body = {"instances": [{"prompt": prompt}],
            "parameters": {"sampleCount": max(1, min(count, MAX_IMAGES)),
                           "aspectRatio": closest_aspect(width, height, IMAGEN_ASPECTS)}}
    data = _post(f"models/{model}:predict", k, body, timeout=150)
    got = [p.get("bytesBase64Encoded") for p in (data.get("predictions") or []) if isinstance(p, dict)]
    got = [g for g in got if g]
    if not got:
        reason = next((p.get("raiFilteredReason") for p in (data.get("predictions") or []) if isinstance(p, dict)
                       and p.get("raiFilteredReason")), "")
        raise P.ProviderError(f"{NAME} returned no picture ({reason or 'empty answer'}).", 502)
    return [base64.b64decode(g) for g in got]


def _mime(data: bytes) -> str:
    return "image/jpeg" if data[:3] == b"\xff\xd8\xff" else "image/webp" if data[8:12] == b"WEBP" else "image/png"


def edit_image(k: str, image_png: bytes, instruction: str) -> bytes:
    """A whole-image change from a sentence ("make it night"). Returns the edited picture's bytes. Takes PNG or JPEG."""
    uri = f"data:{_mime(image_png)};base64," + base64.b64encode(image_png).decode()
    from PIL import Image
    import io
    w, h = Image.open(io.BytesIO(image_png)).size
    return gemini_images(k, instruction.strip(), w, h, 1, uri)[0]


def check_edit(k: str, before_png: bytes, after_png: bytes, ask: str) -> dict:
    """Look at an edit before the owner does: {"ok": bool, "fix": "what to do differently"}. A cheap text-model call.
    Any failure counts as ok, so a checker hiccup never blocks an edit."""
    import json as _json
    model = _env("GEMINI_MODEL", "gemini-3.5-flash")
    q = ("Picture 1 is before, picture 2 is after an edit. The owner asked: \"" + ask[:400] + "\". Owners type loosely "
         "(typos, vague words); read what they most likely meant. Vague words like 'nice' or 'better' mean improve what is "
         "there (light, colour, clarity), not add new objects or decorations. Answer ONLY JSON: {\"ok\": true|false, "
         "\"fix\": \"one short instruction for a better attempt, or empty\"}. ok is false if the ask was not fully done "
         "(for example only part of the object changed), if something unasked was added, or if other parts changed or "
         "got blurred or words got damaged.")
    parts = [{"text": q}, {"inlineData": {"mimeType": _mime(before_png), "data": base64.b64encode(before_png).decode()}},
             {"inlineData": {"mimeType": _mime(after_png), "data": base64.b64encode(after_png).decode()}}]
    try:
        data = _post(f"models/{model}:generateContent", k, {"contents": [{"role": "user", "parts": parts}],
                     "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}, timeout=60)
        text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
        got = _json.loads(text)
        return {"ok": bool(got.get("ok", True)), "fix": str(got.get("fix") or "")[:300]}
    except Exception:  # noqa: BLE001
        log.warning("edit check failed; showing the edit", exc_info=True)
        return {"ok": True, "fix": ""}


def check_picture(k: str, picture: bytes, ask: str) -> dict:
    """Look at a new picture before the owner does: {"ok": bool, "fix": "what to get right"}. The same cheap call as
    check_edit; any failure counts as ok. PICTURE_SELF_CHECK=false switches it off."""
    if _env("PICTURE_SELF_CHECK", "true").lower() == "false":
        return {"ok": True, "fix": ""}
    import json as _json
    model = _env("GEMINI_MODEL", "gemini-3.5-flash")
    q = ("This picture was made for a small business's ad. The owner asked for: \"" + ask[:600] + "\". Answer ONLY JSON: "
         "{\"ok\": true|false, \"fix\": \"one short instruction for the next attempt, saying what should be seen, or empty\"}. "
         "ok is false only for a fault a customer would notice at once: the exact activity, product or service asked for isn't "
         "what is seen, or is swapped for something near it or more general (asked for kickboxing, shows gym machines); broken hands, faces, limbs or objects; stray or garbled writing, a watermark or a made-up logo; a frame, "
         "blank panel or collage nobody asked for. Taste, mood and small details are fine: say ok.")
    parts = [{"text": q}, {"inlineData": {"mimeType": _mime(picture), "data": base64.b64encode(picture).decode()}}]
    try:
        data = _post(f"models/{model}:generateContent", k, {"contents": [{"role": "user", "parts": parts}],
                     "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}, timeout=30)
        got = _json.loads("".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"]))
        return {"ok": bool(got.get("ok", True)), "fix": str(got.get("fix") or "")[:300]}
    except Exception:  # noqa: BLE001
        log.warning("picture check failed; showing the picture", exc_info=True)
        return {"ok": True, "fix": ""}


def segment(k: str, png: bytes, x: float, y: float) -> Optional[dict]:
    """The one thing the owner tapped at (x, y, 0..1), as {"box": [x0, y0, x1, y1] 0..1, "mask": PNG bytes of the box,
    "label": str}. A cheap text-model call that returns a mask; None when it can't tell, so the caller can fall back."""
    import json as _json
    model = _env("GEMINI_MODEL", "gemini-3.5-flash")
    q = (f"Segment the single whole object at the point x={x * 1000:.0f}, y={y * 1000:.0f} (0-1000 scale, x from the left, "
         "y from the top): the whole person, product, logo, block of words or piece of furniture there, not a small part of "
         "it. If the point is on plain background (sky, wall, floor), segment nothing. Answer ONLY a JSON list with at most "
         "one item: {\"box_2d\": [y0, x0, y1, x1], \"mask\": \"<png data uri>\", \"label\": \"short name\"}.")
    parts = [{"text": q}, {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(png).decode()}}]
    try:
        data = _post(f"models/{model}:generateContent", k, {"contents": [{"role": "user", "parts": parts}],
                     "generationConfig": {"responseMimeType": "application/json", "temperature": 0,
                                          "thinkingConfig": {"thinkingBudget": 0}}}, timeout=60)
        text = "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"])
        got = _json.loads(text)
        item = (got[0] if isinstance(got, list) and got else got if isinstance(got, dict) else None)
        if not item or not item.get("box_2d"):
            return None
        y0, x0, y1, x1 = [max(0.0, min(1.0, float(v) / 1000)) for v in item["box_2d"]]
        if x1 - x0 < 0.01 or y1 - y0 < 0.01:
            return None
        mask = item.get("mask") or ""
        raw = base64.b64decode(mask.partition(",")[2] or mask) if mask else b""
        return {"box": [x0, y0, x1, y1], "mask": raw or None, "label": str(item.get("label") or "")[:40]}
    except Exception:  # noqa: BLE001 - no selection; the caller falls back
        log.warning("segment failed", exc_info=True)
        return None


REFERENCE_RULE = ("Use the attached picture only as a guide for the subject, style, colours and composition. "
                  "Do not copy any words, letters, numbers, prices, logos or watermarks from it, and add no text of your own.")
REFERENCES_RULE = ("Use the attached pictures only as a guide: together they show the subject, products, people, style, "
                   "colours and composition to bring into one new picture. Do not copy any words, letters, numbers, "
                   "prices, logos or watermarks from them, and add no text of your own.")


def gemini_images(k: str, prompt: str, width: int, height: int, count: int = 1,
                  reference: Optional[str] = None, model: Optional[str] = None, as_guide: bool = False,
                  references: Optional[list] = None) -> list:
    """The Gemini image model makes one picture per call, so `count` calls (capped). `as_guide`: the references are
    inspiration for a new picture (not the picture being edited), so their writing is not copied. `references`: many
    guide pictures, cut to what the model takes."""
    model = model or image_model()
    parts = [{"text": prompt}]
    refs = [r for r in (references or ([reference] if reference else [])) if r][:max_image_refs(model)]
    for ref in refs:
        try:
            mime, data = _split_data_uri(ref)
        except Exception:  # noqa: BLE001 - a missing reference shouldn't stop the picture; draw from the rest
            log.warning("image engine: couldn't load a reference image", exc_info=True)
            continue
        parts.append({"inlineData": {"mimeType": mime, "data": data}})
    if as_guide and len(parts) > 1:
        # A reference guides the look; its writing must not come along (2026-11-27 live run: a poster's words
        # were copied into the new picture, where nobody can edit them). AIMVA typesets any words afterwards.
        parts[0] = {"text": f"{prompt}\n\n{REFERENCE_RULE if len(parts) == 2 else REFERENCES_RULE}"}
    body = {"contents": [{"role": "user", "parts": parts}],
            "generationConfig": {"responseModalities": ["IMAGE"],
                                 "imageConfig": {"aspectRatio": closest_aspect(width, height)}}}
    out = []
    for _ in range(max(1, min(count, MAX_IMAGES))):
        try:
            data = _post(f"models/{model}:generateContent", k, body, timeout=150)
        except P.ProviderError:
            backup = image_backup_model()
            if not backup or backup == model:
                raise
            log.warning("image model %s failed; trying %s", model, backup)
            model = backup
            del parts[1 + max_image_refs(model):]  # the stand-in may take fewer guide pictures
            data = _post(f"models/{model}:generateContent", k, body, timeout=150)
        try:
            got = [p["inlineData"]["data"] for c in data.get("candidates", []) for p in (c.get("content") or {}).get("parts", [])
                   if (p.get("inlineData") or {}).get("data")]
        except (TypeError, AttributeError):
            got = []
        if not got:
            if out:  # keep what we have rather than throw away paid pictures
                break
            reason = (data.get("promptFeedback") or {}).get("blockReason") or \
                ((data.get("candidates") or [{}])[0].get("finishReason"))
            raise P.ProviderError(f"{NAME} returned no picture ({reason or 'empty answer'}).", 502)
        out.extend(base64.b64decode(g) for g in got[:1])
    return out


# ---- video ------------------------------------------------------------------------------------------------------
def _veo_seconds(duration) -> int:
    try:
        s = float(str(duration or "8").rstrip("s"))
    except ValueError:
        s = 8.0
    return 4 if s <= 4 else 6 if s <= 6 else 8


def _veo_aspect(aspect: str) -> str:
    return "9:16" if aspect in ("9:16", "3:4", "4:5") else "16:9"  # Veo makes only these two


def start_video(k: str, prompt: str, aspect_ratio: str = "16:9", duration="8", negative_prompt: str = "",
                start_image: Optional[str] = None, references: Optional[list] = None) -> dict:
    """Queue a clip (it renders its own sound). Returns the job stored on the asset. `references`: more pictures
    showing the subject or look (Omni only; Veo takes just the opening frame)."""
    model = video_model()
    if model.startswith("gemini-omni"):
        return _start_omni(k, model, prompt, aspect_ratio, duration, negative_prompt, start_image, references)
    instance = {"prompt": prompt}
    if start_image:
        mime, data = _split_data_uri(start_image)
        instance["image"] = {"bytesBase64Encoded": data, "mimeType": mime}
    params = {"aspectRatio": _veo_aspect(aspect_ratio), "durationSeconds": _veo_seconds(duration),
              "resolution": _env("GOOGLE_VIDEO_RESOLUTION", "720p")}
    if negative_prompt:
        params["negativePrompt"] = negative_prompt
    data = _post(f"models/{model}:predictLongRunning", k, {"instances": [instance], "parameters": params}, timeout=60)
    name = str(data.get("name") or "")
    if not _OPERATION_RE.match(name):
        raise P.ProviderError(f"{NAME} didn't queue the video.", 502)
    return {"adapter": "google", "operation": name, "model": model}


def _start_omni(k: str, model: str, prompt: str, aspect_ratio: str, duration, negative_prompt: str,
                start_image: Optional[str], references: Optional[list] = None) -> dict:
    """Omni takes shape and length from the words. Checked live 2026-12-01: video_config takes no fields, and
    image_config.aspect_ratio makes the job fail; "Vertical 9:16 video, 6 seconds long." gave 720x1280, 6.0 s."""
    aspect = _veo_aspect(aspect_ratio)
    shape = "Vertical 9:16 video" if aspect == "9:16" else "Horizontal 16:9 video"
    text = f"{prompt.strip()}\n\n{shape}, {_veo_seconds(duration)} seconds long."
    if negative_prompt:
        text += f" Avoid: {negative_prompt.strip()}."
    parts = [{"type": "text", "text": text}]
    if start_image:
        mime, data = _split_data_uri(start_image)
        parts[0]["text"] = "Animate this picture as the opening frame. " + parts[0]["text"]
        parts.append({"type": "image", "data": data, "mime_type": mime})
    extra = 0
    for ref in [r for r in (references or []) if r][:max_video_refs()]:
        try:
            mime, data = _split_data_uri(ref)
        except Exception:  # noqa: BLE001 - one unreadable picture shouldn't stop the clip
            log.warning("video engine: couldn't load a reference image", exc_info=True)
            continue
        parts.append({"type": "image", "data": data, "mime_type": mime})
        extra += 1
    if extra:
        parts[0]["text"] += (" The other attached pictures show the subject, products, people and look to keep; "
                             "do not copy any words or logos from them." if start_image else
                             " The attached pictures show the subject, products, people and look to use; "
                             "do not copy any words or logos from them.")
    body = {"model": model, "background": True, "response_modalities": ["video"], "input": parts}
    data = _post("interactions", k, body, timeout=60)
    iid = str(data.get("id") or "")
    if not _INTERACTION_RE.match(iid):
        raise P.ProviderError(f"{NAME} didn't queue the video.", 502)
    return {"adapter": "google", "interaction": iid, "model": model}


def _poll_omni(k: str, iid: str) -> dict:
    if not _INTERACTION_RE.match(iid):
        return {"state": "failed", "error": "The video job is missing."}
    it = P._request("GET", f"{API}/interactions/{iid}", NAME, headers=_headers(k), timeout=60).json()
    status = it.get("status")
    if status in ("in_progress", "queued", None) and not it.get("error"):
        return {"state": "running"}
    vids = [c for st in (it.get("steps") or []) if isinstance(st, dict) and st.get("type") == "model_output"
            for c in (st.get("content") or []) if isinstance(c, dict) and c.get("type") == "video"]
    if status != "completed" or not vids:
        log.warning("video engine failed: %s %s", status, str(it.get("error") or "")[:300])
        return {"state": "failed", "error": "The video couldn't be made from this prompt. Try different words."}
    v = vids[0]
    if v.get("data"):
        raw = base64.b64decode(v["data"])
        if len(raw) > P.MAX_VIDEO_BYTES:
            return {"state": "failed", "error": "The video couldn't be made. Try again in a minute."}
        return {"state": "done", "bytes": raw}
    if v.get("uri"):
        return {"state": "done", "bytes": _download(k, v["uri"])}
    return {"state": "failed", "error": "The video couldn't be made. Try again in a minute."}


def poll_video(k: str, job: dict) -> dict:
    """{'state': 'running'|'done'|'failed', 'bytes'?: bytes, 'error'?: str}. Google's links need the key, so the
    clip is downloaded here and kept as our own copy."""
    if job.get("interaction"):
        return _poll_omni(k, str(job["interaction"]))
    name = str(job.get("operation") or "")
    if not _OPERATION_RE.match(name):
        return {"state": "failed", "error": "The video job is missing."}
    op = P._request("GET", f"{API}/{name}", NAME, headers=_headers(k), timeout=30).json()
    if not op.get("done"):
        return {"state": "running"}
    if op.get("error"):
        log.warning("backup video engine failed: %s", str(op["error"])[:300])
        return {"state": "failed", "error": "The video couldn't be made. Try again in a minute."}
    resp = (op.get("response") or {}).get("generateVideoResponse") or {}
    samples = resp.get("generatedSamples") or []
    uri = ((samples[0] if samples else {}).get("video") or {}).get("uri", "")
    if not uri:
        log.warning("backup video engine returned no clip: %s", str(resp.get("raiMediaFilteredReasons") or resp)[:300])
        return {"state": "failed", "error": "The video couldn't be made from this prompt. Try different words."}
    return {"state": "done", "bytes": _download(k, uri)}


def _download(k: str, uri: str) -> bytes:
    """The first hop carries the key and must be Google's API host; any redirect is fetched without the key."""
    if not uri.startswith(API.rsplit("/", 1)[0] + "/"):
        raise P.ProviderError(f"{NAME} returned a file link that isn't allowed.", 502)
    try:
        with httpx.stream("GET", uri, headers=_headers(k), timeout=180, follow_redirects=False) as r:
            if r.is_redirect and r.next_request:
                nxt = str(r.next_request.url)
            elif r.status_code >= 400:
                raise P.ProviderError(f"Couldn't download the result from {NAME} ({r.status_code}).", 502)
            else:
                buf = bytearray()
                for chunk in r.iter_bytes():
                    buf.extend(chunk)
                    if len(buf) > P.MAX_VIDEO_BYTES:
                        raise P.ProviderError("The generated file is too large to keep.", 502)
                return bytes(buf)
    except httpx.HTTPError:
        raise P.ProviderError(f"Couldn't download the result from {NAME}.", 502)
    return P.download(nxt, P.MAX_VIDEO_BYTES, NAME)
