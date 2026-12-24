"""How AIMVA thinks before it shows ad words: understand, draft, criticise, fix (owner, 2026-12-24).

Before this, an ad was one quick answer from the writer. The owner's own sentence never reached it ("make it funny, for
college students" was lost), and nobody read the result. Now, for every ad:
  1. understand  the writer first says what the owner wants and who will read the ad, then writes several ads, each built
                 on a different reason to care (small rewordings of one ad don't count as different ads)
  2. check       plain code looks for faults: made-up numbers, refused claims, worn-out phrases, too long, wrong script
  3. criticise   a second, short AI call reads the drafts as a strict editor with those faults listed, fixes them and
                 puts the strongest first
  4. gate        plain code checks again. An ad with a made-up number or a refused claim is never shown: the caller's
                 built-in words are used instead
That is one more small text call per ad than before. If the second call fails, the best checked draft is used.
"""
import json
import re
from typing import Callable, List, Optional

HEADLINE = 40
TEXT = 300
OPENING = 125  # characters a phone reader should need before the point is made

# Words that make an ad sound like every other ad (and like a machine wrote it).
WORN = re.compile(r"\b(?:unlock|elevate|unleash|embark|delve|seamless(?:ly)?|game[- ]chang\w+|world[- ]class|cutting[- ]edge|"
                  r"state[- ]of[- ]the[- ]art|one[- ]stop (?:shop|solution)|look no further|like never before|take .{1,30} to the "
                  r"next level|experience the (?:difference|magic)|your (?:perfect|ultimate) \w+ awaits|say goodbye to|"
                  r"in today'?s (?:fast[- ]paced )?world|best[- ]in[- ]class|unparalleled|transform your (?:life|journey))\b", re.I)

BAR = ("A good ad: the first line alone makes the right customer stop, because it names something they want or worry about; "
       "it is about one thing; it uses the most specific fact given (the dish, the area, the price, the timing) instead of "
       "praise; it sounds like the shop owner talking, not an advert; it could not be used by a competitor by changing the "
       "name; and it ends with one easy next step.")

SYSTEM = ("You write ads for small local businesses that run on Instagram, Facebook and Google. Owners type fast, with typos, "
          "in English, Hinglish or an Indian language: work out what they mean. " + BAR + " Use only the facts given. Never "
          "invent a number, price, discount, date, award, review or claim. Answer with JSON only.")

EDITOR = ("You are a strict ad editor for small local businesses. You decide what runs with the owner's money. " + BAR + " Keep "
          "what is good, rewrite what is weak, and never add a fact, number, price, date or claim that isn't in the facts. "
          "Answer with JSON only.")


def unbacked(text: str, source: str) -> Optional[str]:
    """The first price, percentage, time or count in text that the source never gave."""
    from .lead_reply import unbacked_number
    return unbacked_number(text, source)


def _script(text: str) -> str:
    from .text_layers import script_of
    return next((s for s in map(script_of, (text or "").split()) if s), "")


def serious(ad: dict, source: str) -> List[str]:
    """Faults that must never reach a customer."""
    from .mediator import problems
    words = f"{ad['headline']}\n{ad['text']}"
    out = []
    made_up = unbacked(words, source)
    if made_up:
        out.append(f"“{made_up}” is not in the facts")
    out += [f"“{p}” is a claim ad platforms reject" for p in problems(words)[:3]]
    return out


def faults(ad: dict, source: str, script: str = "") -> List[str]:
    """Everything wrong with an ad that plain code can see, serious faults first."""
    words = f"{ad['headline']}\n{ad['text']}"
    out = serious(ad, source)
    if script and _script(words) != script:
        out.append("it isn't in the owner's own language and script")
    if len(ad["headline"]) > HEADLINE:
        out.append(f"the headline is over {HEADLINE} characters")
    if len(ad["text"]) > TEXT:
        out.append(f"the text is over {TEXT} characters")
    if len(re.split(r"(?<=[.!?।])\s|\n", ad["text"], maxsplit=1)[0]) > OPENING:
        out.append("the first sentence is too long to read at a glance")
    out += [f"“{w}” is a worn-out phrase" for w in list(dict.fromkeys(m.group(0) for m in WORN.finditer(words)))[:3]]
    if "!" in words:
        out.append("it uses an exclamation mark")
    return out


def _json(out: Optional[str]):
    """The JSON in an answer, whichever of an object or a list the writer chose. None when there is none."""
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", (out or "").strip())
    for pattern in (r"^\s*\[.*\]", r"\{.*\}", r"\[.*\]"):
        m = re.search(pattern, text, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except ValueError:
                continue
    return None


def read_ads(out: Optional[str]) -> List[dict]:
    """[{"headline", "text"}] from an answer: {"ads": [...]}, a bare list, one ad, or old "Headline: / Text:" lines."""
    data = _json(out)
    if isinstance(data, dict):
        data = data["ads"] if isinstance(data.get("ads"), list) else [data]
    rows = data if isinstance(data, list) else []
    ads = [{"headline": " ".join(r["headline"].split()), "text": r["text"].strip()} for r in rows
           if isinstance(r, dict) and isinstance(r.get("headline"), str) and isinstance(r.get("text"), str)]
    if not ads:
        clean = re.sub(r"\*+", "", out or "")
        ads = [{"headline": h.strip(), "text": " ".join(t.split())} for h, t in re.findall(
            r"Headline\s*:\s*(.+?)\s*\n\s*(?:Text|Body|Primary text)\s*:\s*(.+?)(?=\n\s*\n\s*Headline|\Z)", clean, re.S | re.I)]
    return [a for a in ads if a["headline"] and a["text"]]  # a headline with no body isn't an ad


def _brief(ask: str, facts: dict, rules: str) -> str:
    return "\n".join(x for x in (
        f"What the owner typed: {ask.strip()[:1000]}" if ask.strip() else "",
        f"Facts (the only ones you may use): {json.dumps(facts, ensure_ascii=False)}",
        f"House rules: {rules.strip()}" if rules.strip() else "") if x)


def write_ads(write: Optional[Callable[..., Optional[str]]], ask: str, facts: dict, rules: str = "", count: int = 3,
              platform: str = "Meta") -> List[dict]:
    """Up to `count` checked ads, strongest first, or [] when there's no writer or nothing safe came back."""
    if not write:
        return []
    source = f"{ask} {json.dumps(facts, ensure_ascii=False)}"  # house rules carry tips and old ads: never a source of facts
    offer = str(facts.get("offer") or facts.get("product") or "")
    from .made import langs_in
    script = "" if langs_in(ask) else _script(offer)  # "write it in Hindi" beats the language the offer is in
    brief = _brief(ask, facts, rules)
    shape = f'{{"headline": max {HEADLINE} characters, "text": 1 to 3 short sentences, max {TEXT} characters}}'
    drafts = read_ads(write(
        f"{brief}\n\nFirst decide what the owner wants from this ad (tone, language, who it's for, the one thing to push; "
        "leave budgets, places to show it and other settings out of the words) and who will read it and what they want or "
        f"worry about. Then write {count} {platform} ads, each built on a different reason to care, not the same idea "
        "reworded. Write in the language and script of the offer unless the owner asked for another. No exclamation marks. "
        "Name a festival only if the facts or the owner do.\n"
        f'Return {{"owner_wants": one sentence, "reader": one sentence, "ads": [{count} of {shape}]}}', SYSTEM, 1400))
    if not drafts:
        return []
    notes = [{**d, "problems": faults(d, source, script)} for d in drafts]
    edited = read_ads(write(
        f"{brief}\n\nDrafts, with problems already found: {json.dumps(notes, ensure_ascii=False)}\n\n"
        "Read each as the customer scrolling past. Fix every listed problem and anything else below the bar, keep them "
        "different from each other, and put the one most likely to bring a real enquiry first. "
        f'Return {{"ads": [{len(drafts)} of {shape}]}}', EDITOR, 1400))
    # The editor's order and wording first; the drafts stand in when the edit is missing or made things worse.
    safe = [a for a in edited + drafts if not serious(a, source)]
    clean = [a for a in safe if not faults(a, source, script)]
    out, seen = [], set()
    for ad in clean + [a for a in safe if a not in clean and (a in edited or not clean)]:
        key = re.sub(r"\W+", "", ad["headline"].lower())
        if key in seen:
            continue
        seen.add(key)
        out.append(ad)
    return out[:count]
