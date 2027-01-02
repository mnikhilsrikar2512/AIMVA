"""Ad image briefs: turn the owner's short sentence into an image prompt that sells, before it reaches the model.

Owner rule (2026-11-21): no fixed structure. What matters is what makes an ad work on Instagram, Facebook, WhatsApp
or Google: what is being sold is the hero, the customer can see why they'd want it, one clear focal point that stops
the scroll on a phone. The AI writer answers in free prose, shaped by the idea, and we always put the owner's own
words first. Older writers that still answer with the field set (subject, setting, ...) keep working. If no writer is
available, or it answers with something we can't use, the owner's prompt goes through unchanged.
"""
import json
import re
from typing import Callable, Optional, Tuple

FIELDS = ("subject", "setting", "composition", "lighting", "camera", "colours", "mood")  # older writers' answer shape
MAX_FIELD = 220
MAX_PROSE = 1200
MIN_PROSE = 40  # anything shorter adds nothing to the idea

# Owner rule (2027-01-02): a generation is exactly what was asked for, never something near it.
EXACT = ("Be exact about what is shown: the activity, product, dish or service named in the idea is what is seen, shown by the "
         "things only it has, so a stranger could name it from the picture alone. Never swap it for something near it or more "
         "general (kickboxing is gloves, pads and a kick landing, not someone on gym machines; a root canal is not a smile "
         "portrait). If advice about the business or the brand pulls towards something else, the idea wins. ")

SYSTEM = ("You write the picture for a small business's ad that will run on Instagram, Facebook, WhatsApp or Google. "
          "Answer with one JSON object only, no prose around it: {\"customer\": \"who must stop scrolling, and what they "
          "want or worry about\", \"ideas\": [\"three different pictures that would stop them, a few words each\"], "
          "\"prompt\": \"...\"}. Pick the idea a stranger would understand in one second and that only this business "
          "could use, not the first stock-photo idea, and write the prompt for that one. " + EXACT +
          "The prompt is one natural paragraph for an image model, shaped by the idea, not by a template: "
          "say only what helps this ad sell. What matters most: what is being sold is the hero and instantly "
          "recognisable; show it the way the customer wants it (in use, the result, the moment it's enjoyed); "
          "one clear focal point that stops the scroll on a small phone screen; a look that suits the business "
          "and, when the idea is local, feels real to Indian customers without clichés. Think like a photographer: name the "
          "shot (close-up, overhead, eye level), where the light comes from and one or two real textures or small "
          "true-to-life details. Say what is there, not what isn't. Keep every fact from the idea. Don't invent brand names, "
          "people's names, prices, offers or other numbers. Never ask for text, letters, words or logos inside the "
          "image: those are added afterwards.")


def _ask(idea: str, hint: str, brand: str, for_ad: bool, product: bool, look: str = "") -> str:
    bits = [f"Idea: {idea.strip()}"]
    if look:
        bits.append(f"The owner picked this look; the whole picture must be in it, don't describe another one: {look}")
    if product:
        bits.append("A real product photo will be placed in the picture afterwards, unchanged. Describe only the "
                    "scene around it: what it stands on, the background, props and light. Refer to it as 'the "
                    "product'; don't describe or change the product itself.")
    if for_ad:
        bits.append("Keep the subject and its props off one edge: leave the top third, the bottom third or one side of "
                    "the frame as plain, soft background with nothing important in it, where a short headline will sit later.")
    if hint:
        bits.append(f"What tends to work for this kind of business (use only if it fits): {hint}")
    if brand:
        bits.append(f"Brand: {brand}")
    return "\n".join(bits)


def parse(text: Optional[str]) -> Optional[dict]:
    """The writer's brief, or None if it isn't usable: {"prompt": prose} or the older field set."""
    if not text:
        return None
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    prose = data.get("prompt")
    if isinstance(prose, str):
        prose = re.sub(r"\s+", " ", prose).strip()
        if len(prose) >= MIN_PROSE:
            return {"prompt": prose[:MAX_PROSE]}
    out = {}
    for f in FIELDS:
        v = data.get(f)
        if isinstance(v, str) and v.strip():
            out[f] = re.sub(r"\s+", " ", v).strip().rstrip(".")[:MAX_FIELD]
    return out if len(out) >= 3 else None  # fewer than three fields isn't worth sending


def render(idea: str, brief: dict) -> str:
    """The prompt we send: the owner's words first, then the writer's picture."""
    words = idea.strip().rstrip(".")
    if "prompt" in brief:
        prose = brief["prompt"].strip()
        if prose.lower().startswith(words.lower()):  # the writer already opened with the owner's words
            return prose if prose.endswith(".") else prose + "."
        return f"{words}. {prose}" + ("" if prose.endswith(".") else ".")
    labels = {"subject": "", "setting": "Setting", "composition": "Composition", "lighting": "Lighting",
              "camera": "Camera", "colours": "Colours", "mood": "Mood"}
    parts = [idea.strip().rstrip(".")]
    for f in FIELDS:
        if f in brief:
            parts.append(f"{labels[f]}: {brief[f]}" if labels[f] else brief[f])
    return ". ".join(parts) + "."


def brief_prompt(write: Optional[Callable[..., Optional[str]]], idea: str, hint: str = "", brand: str = "",
                 for_ad: bool = False, product: bool = False, limit: int = 2000, look: str = "") -> Tuple[str, Optional[dict]]:
    """(prompt to send, brief or None). Falls back to the idea itself whenever the writer can't help."""
    if not write:
        return idea, None
    brief = parse(write(_ask(idea, hint, brand, for_ad, product, look), system=SYSTEM, max_tokens=900))
    if not brief:
        return idea, None
    return render(idea, brief)[:limit], brief


# ---- video: the shot, planned before the paid clip is made ------------------------------------------------------
VIDEO_SYSTEM = (
    "You direct short vertical and wide video ads for small local businesses. The owner gives a rough sentence, often with "
    "typos; work out what they mean. " + EXACT + "Answer with one JSON object only: {\"viewer\": \"who must stop scrolling, and what they "
    "want\", \"prompt\": \"...\"}. The prompt is one natural paragraph for a video model, under 120 words, describing one "
    "continuous shot that fits the length: the shot size and one camera move; the subject, with a few exact visual details; "
    "one clear action with a beginning and an end; the place; the light and mood; and the sound (\"Ambient sound: ...\", and "
    "light music if it suits). The most eye-catching moment happens in the first second and the last second is a calm, full "
    "view of what is being sold. Say what is seen, not what isn't. Movements are simple and physically real. Keep every fact "
    "from the idea and any spoken line exactly as given; if no line is given, nobody speaks. Don't invent brand names, "
    "people's names, prices, offers or numbers, and never ask for writing, captions or logos: those are added afterwards.")


def video_scene(write: Optional[Callable[..., Optional[str]]], idea: str, seconds: float = 8, hint: str = "", brand: str = "",
                look: str = "", camera: str = "", from_picture: bool = False) -> str:
    """The planned shot for a clip, or "" when there's no writer or nothing usable (the owner's words then go as they are)."""
    if not write:
        return ""
    bits = [f"Idea: {idea.strip()}", f"Length: {seconds:g} seconds"]
    if from_picture:
        bits.append("The clip starts from a picture the owner chose, which you can't see. Describe only how it comes to life: "
                    "the movement, camera and sound. Don't describe or change what is in it.")
    if look:
        bits.append(f"The owner picked this look; keep to it: {look}")
    if camera:
        bits.append(f"The owner picked this camera move; use it: {camera}")
    if hint:
        bits.append(f"What tends to suit this kind of business (use only if it fits): {hint}")
    if brand:
        bits.append(f"Brand: {brand}")
    return (parse(write("\n".join(bits), system=VIDEO_SYSTEM, max_tokens=700)) or {}).get("prompt", "")
