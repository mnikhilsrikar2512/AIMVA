"""Language versions of what the owner made: a page or an ad in Telugu, Hindi, Tamil... (owner, 2026-12-03).

The AI writer translates every visible piece of text in one go, as a JSON list in and out, so the page's design,
links, form and tracking are untouched. Names, numbers, prices, phone numbers and links stay exactly as they are."""
import json
import re
from typing import List, Optional

from lxml import html as LH

LANGUAGES = {"te-IN": "Telugu", "hi-IN": "Hindi", "ta-IN": "Tamil", "kn-IN": "Kannada", "ml-IN": "Malayalam",
             "mr-IN": "Marathi", "bn-IN": "Bengali", "gu-IN": "Gujarati", "pa-IN": "Punjabi", "od-IN": "Odia", "en-IN": "English"}
SKIP_TAGS = {"script", "style", "noscript", "code", "pre", "svg", "path", "title", "template"}
ATTRS = ("placeholder", "alt", "aria-label", "title")
_HAS_WORDS = re.compile(r"[^\W\d_]{2,}", re.U)


def translate_texts(write, texts: List[str], language: str) -> Optional[List[str]]:
    """The same list, translated, or None when the writer is unavailable or answers badly."""
    if not texts:
        return []
    name = LANGUAGES.get(language, language)
    out: List[str] = []
    for i in range(0, len(texts), 60):  # keep each request a manageable size
        chunk = texts[i:i + 60]
        raw = write(
            f"Translate each string in this JSON list into natural, everyday {name} for a local business's customers "
            "(the way people really speak; common English words like 'WhatsApp' or 'online' may stay). Keep business "
            "names, people's names, numbers, prices (₹), phone numbers, emails and links exactly as they are. Return only "
            f"a JSON list with exactly {len(chunk)} strings, in the same order.\n" + json.dumps(chunk, ensure_ascii=False),
            "You translate website and ad text. Reply with the JSON list only.", 4000) if write else None
        m = re.search(r"\[[\s\S]*\]", raw or "")
        try:
            got = json.loads(m.group(0)) if m else None
        except ValueError:
            got = None
        if not isinstance(got, list) or len(got) != len(chunk) or not all(isinstance(x, str) for x in got):
            return None
        out += got
    return out


def translate_html(write, page: str, language: str) -> Optional[str]:
    """The page with its visible text (and placeholders, alt text) translated; markup, styles and scripts untouched."""
    doc = LH.document_fromstring(page)
    slots = []  # (element, "text" | "tail" | attribute name)
    for el in doc.iter():
        if not isinstance(el.tag, str):
            continue
        tag = el.tag.lower()
        if tag not in SKIP_TAGS and el.text and _HAS_WORDS.search(el.text):
            slots.append((el, "text"))
        parent = el.getparent()
        if el.tail and _HAS_WORDS.search(el.tail) and not (parent is not None and isinstance(parent.tag, str) and parent.tag.lower() in SKIP_TAGS):
            slots.append((el, "tail"))
        for a in ATTRS:
            v = el.get(a)
            if v and _HAS_WORDS.search(v) and tag not in SKIP_TAGS:
                slots.append((el, a))
    texts = [(getattr(el, kind) if kind in ("text", "tail") else el.get(kind)) for el, kind in slots]
    done = translate_texts(write, [t.strip() for t in texts], language)
    if done is None:
        return None
    for (el, kind), before, after in zip(slots, texts, done):
        lead, trail = before[:len(before) - len(before.lstrip())], before[len(before.rstrip()):]
        value = lead + after + trail
        if kind == "text":
            el.text = value
        elif kind == "tail":
            el.tail = value
        else:
            el.set(kind, value)
    html_el = doc if doc.tag == "html" else doc.getroottree().getroot()
    if html_el.tag == "html":
        html_el.set("lang", language.split("-")[0])
    return "<!DOCTYPE html>\n" + LH.tostring(doc, encoding="unicode", method="html")
