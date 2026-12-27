"""Turn an owner's rough message into words a customer can read (owner, 2026-12-23: "they don't even know how to draft a
proper message"). "coching for 10th class maths scince" becomes a clean line for the page, two short headlines for the
pictures, names to pick from, and services to tick. What the AI adds beyond the message is only ever a suggestion the
owner taps; nothing it guesses is published as a fact.
"""
import json
import re

# What an owner taps when the message doesn't say what the business is. Keys are also the default photo sets.
TRADES = {"beauty": "Salon or beauty parlour", "food": "Food, tiffins or restaurant", "bakery": "Cakes and bakery",
          "fashion": "Clothes, sarees or tailoring", "shop": "Shop or grocery", "education": "Tuition or classes", "clinic": "Clinic or health",
          "fitness": "Gym or yoga", "repairs": "Repairs and home services", "realestate": "Property", "other": "Something else"}
CTA = {"food": "Order now", "bakery": "Order now", "fashion": "Visit us", "shop": "Visit us", "education": "Join now", "realestate": "Enquire now",
       "repairs": "Call now", "other": "Contact us"}
# Brand colours to start from, per trade, for an owner with no logo or colours yet (main, then accent).
COLOURS = {"shop": ["#a81d17", "#ffcf2e"], "beauty": ["#9d2463", "#f2b8a0"], "food": ["#7a1f2b", "#f2a900"], "bakery": ["#8a3b52", "#f4b6a6"], "fashion": ["#a3123f", "#f5b82e"],
           "education": ["#1f2e78", "#ffd84d"], "clinic": ["#0f6f68", "#f4a65d"], "fitness": ["#1b1f2a", "#ff5a36"],
           "repairs": ["#123fa8", "#ff7a1a"], "realestate": ["#1f4d3a", "#d9a441"], "other": ["#1e3a8a", "#f59e0b"]}
# Other pairs for the same trade: with only one, every salon that signs up would be the same pink.
COLOURS_MORE = {"shop": [["#14602f", "#ffd43b"], ["#173f8f", "#ff9d2e"], ["#7a1f5c", "#ffb8c9"], ["#0e4f52", "#ff7f5c"], ["#1b1b1f", "#ff5a4f"], ["#0a4aa8", "#8fe0f5"]], "beauty": [["#1f4d3a", "#f2c1c9"], ["#5b2a6e", "#f0c27b"], ["#b3264a", "#ffd9a8"], ["#0f4c5c", "#f6a58c"], ["#1c1c20", "#ff9fb2"], ["#8a2f1d", "#f7cfa1"]], "food": [["#1f6b2e", "#ffc83d"], ["#b0350f", "#ffd34d"], ["#0f4f4a", "#ff9f45"], ["#1c1c1f", "#ffb52e"], ["#8b1a3a", "#a8dba0"], ["#24407a", "#ff8a4c"]],
                "bakery": [["#5c2f22", "#ffc794"], ["#17675c", "#ffb9c6"], ["#b32650", "#ffe08a"], ["#2b3f8c", "#ffb3c7"], ["#6a2c7a", "#ffd166"], ["#a33a1a", "#bfe6dc"]], "fashion": [["#0b4d78", "#f7a823"], ["#0f5a3c", "#f4a7b9"], ["#4b1d6b", "#ff9b54"], ["#1c1c20", "#e8b7a0"], ["#7d1128", "#9fd3c7"], ["#12355b", "#e85d75"]],
                "education": [["#0f5257", "#ffb703"], ["#5a2a83", "#ffd166"], ["#1f5c33", "#ffe066"], ["#a32638", "#ffd08a"], ["#123f8c", "#ff9a6b"], ["#1d1f24", "#7fe0b0"]], "clinic": [["#1d4e89", "#7fd1c7"], ["#2c6b47", "#f7cf5c"], ["#0b5c78", "#ffb59a"], ["#4a3a8c", "#9fe0d0"], ["#8a2f57", "#ffd0bd"], ["#16406b", "#ffd166"]],
                "fitness": [["#14213d", "#fca311"], ["#0b4a6b", "#ff7a45"], ["#a31621", "#ffd23f"], ["#134e3a", "#b9f04a"], ["#3d1f7a", "#ff8fb1"], ["#1a1a1d", "#3fd0e0"]], "repairs": [["#0a5a6b", "#ffb020"], ["#22307a", "#ff5c39"], ["#1e5631", "#ffd23f"], ["#1d1f24", "#45c4f0"], ["#8c1c13", "#f7c59f"], ["#0d3b66", "#f4d35e"]],
                "realestate": [["#14305c", "#e3b24a"], ["#6b3a22", "#f0c48a"], ["#0f4f57", "#ffae7a"], ["#7a1f33", "#f0c9a0"], ["#2a2a30", "#e8a15c"], ["#23568c", "#ffd37a"]], "other": [["#0f766e", "#fbbf24"], ["#7c2d12", "#fdba74"]]}


def colours(trade: str, seed: int) -> list:
    """This business's starting colours: always the same for one owner, so the page, cover and posts match."""
    pairs = [COLOURS[trade], *COLOURS_MORE.get(trade, [])] if trade in COLOURS else []
    return pairs[seed % len(pairs)] if pairs else []


# The fixed words on the pictures, in the script the owner wrote in.
CARD = {"Telugu": ("మేము చేసేవి", "కాల్ లేదా WhatsApp చేయండి"), "Devanagari": ("हम क्या करते हैं", "कॉल या WhatsApp करें"),
        "Tamil": ("நாங்கள் செய்பவை", "அழைக்கவும் அல்லது WhatsApp செய்யவும்")}
# The page's button and form title in that script.
CONTACT = {"Telugu": ("సంప్రదించండి", "మాకు సందేశం పంపండి"), "Devanagari": ("संपर्क करें", "हमें संदेश भेजें"),
           "Tamil": ("தொடர்பு கொள்ளவும்", "எங்களுக்குச் செய்தி அனுப்புங்கள்")}
# When the AI can't answer: what the owner's rough words point to, and correct plain words for it. First match wins.
# (trade, words to look for, label, offer, two headlines, services to tick)
RULES = [
    ("clinic", r"\bdant|dent[ai]|teeth|tooth|\bbraces\b|\broot canal|\bimplants?\b", "Dental Clinic", "Dental care for the whole family", ("Dental care near you", "Book your dental visit"), "Check-up, Cleaning, Fillings, Root canal, Braces"),
    ("repairs", r"\ba\.?c\b|air ?con|fridge|refrig|washing machine", "AC and Appliance Repair", "AC and appliance repair at your home", ("AC not cooling well?", "Repairs at your home"), "AC service, AC repair, AC installation, Fridge repair, Washing machine repair"),
    ("repairs", r"plumb|pipe|leak|bathroom|tap repair", "Plumbing Services", "Plumbing, leak repair and bathroom fitting", ("Pipe leaking at home?", "Plumbing work for your home"), "Leak repair, Pipe fitting, Bathroom fitting, Tap repair, Water tank work"),
    ("repairs", r"electric|wiring", "Electrical Services", "Electrical repairs and wiring for homes and shops", ("Need an electrician?", "Wiring and repairs at home"), "Wiring, Fan fitting, Light fitting, Switch repair, Inverter fitting"),
    ("repairs", r"(?:sofa|chair|cushion|mattress|furniture)s?\b.*(?:repair|cover|cloth|foam|cushion|clean)|(?:repair|cover|clean)\w*\b.*\b(?:sofa|cushion|mattress)|upholst",
     "Sofa Repair", "Sofa repair, new covers and cushions", ("Old sofa? Make it new", "New covers for your sofa"), "Sofa repair, New sofa covers, Cushions, Foam change, Chair repair, Sofa cleaning"),
    ("repairs", r"carpent|furniture (?:work|making)|wood ?work", "Carpenter", "Carpentry and furniture work for homes and shops", ("Need a carpenter?", "Furniture made for your home"), "Furniture making, Door repair, Wardrobes, Kitchen cabinets, Bed and table repair"),
    ("repairs", r"\bpaint(?:er|ing)", "Painting Services", "Painting for homes and shops", ("Time to paint your home?", "Painting for homes and shops"), "Wall painting, Exterior painting, Texture painting, Door and window painting"),
    ("repairs", r"pest", "Pest Control", "Pest control for homes and shops", ("Pests at home?", "Pest control for your home"), "Cockroach control, Termite control, Ant control, Mosquito control"),
    ("repairs", r"(?:mobile|phone|laptop|computer)s?\b.*repair|repair\w*\b.*\b(?:mobile|laptop|computer)", "Phone and Laptop Repair", "Phone and laptop repair", ("Phone not working?", "Get your phone repaired"), "Screen change, Battery change, Charging problem, Laptop repair, Software problem"),
    ("repairs", r"(?:car|bike|two ?wheeler|scooter)s?\b.*(?:repair|servic|wash)|mechanic|garage", "Vehicle Repair", "Bike and car repair and servicing", ("Bike or car giving trouble?", "Service for your vehicle"), "Bike service, Car service, Oil change, Brake repair, Puncture repair"),
    ("repairs", r"repair|carpent|painter|pest control|mechanic", "Repair Services", "Repairs and home services", ("Something need fixing?", "Repairs for your home"), "Repairs, Installation, Servicing, Home visits"),
    ("beauty", r"me[ha]+n?di|henna|मेहंदी|మెహందీ", "Mehndi Artist", "Mehndi designs for weddings and functions", ("Mehndi for your big day", "Mehndi designs for every function"), "Bridal mehndi, Arabic mehndi, Party mehndi, Function bookings"),
    ("beauty", r"parl|salon|saloon|beauty|makeup|make up|\bspa\b|hair", "Beauty Parlour", "Beauty and hair care services", ("Look good, feel good", "Book your beauty visit"), "Facial, Threading, Waxing, Haircut, Hair spa, Bridal makeup"),
    ("fitness", r"yoga", "Yoga Classes", "Yoga classes for all levels", ("Start your yoga practice", "Yoga classes near you"), "Beginner yoga, Morning batch, Evening batch, Online classes"),
    ("fitness", r"\bgym|fitness|zumba|crossfit", "Fitness Centre", "Gym and fitness training", ("Start your fitness journey", "Train at a gym near you"), "Weight training, Cardio, Personal training, Zumba"),
    ("education", r"driving", "Driving School", "Driving lessons for beginners", ("Learn to drive", "Start your driving lessons"), "Car driving, Bike driving, Ladies batch, Licence help"),
    ("education", r"coa?ch|tut?i|tution|class(?:es)?\b|teach|academy|institute|school", "Coaching Classes", "Coaching and tuition for students", ("Learn with regular classes", "Join our coaching classes"), "Maths, Science, English, Exam preparation, Home tuition"),
    ("bakery", r"\bcak|baker|pastr|cupcake|केक|కేక్", "Homemade Cakes", "Cakes made to order for birthdays and celebrations", ("Cakes for your celebration", "Order your birthday cake"), "Birthday cakes, Custom cakes, Cupcakes, Eggless cakes"),
    ("food", r"pickle|a?cha+r\b|pacchadi|अचार|పచ్చడి", "Homemade Pickles", "Homemade pickles made to order", ("Homemade taste, every meal", "Order homemade pickles"), "Mango pickle, Lemon pickle, Mixed pickle, Garlic pickle"),
    ("food", r"tiff?in|idl[iy]|dosa", "Tiffin Centre", "Fresh idli, dosa and South Indian tiffins", ("Hot tiffins, made fresh", "Idli and dosa near you"), "Idli, Dosa, Vada, Puri, Upma"),
    ("food", r"bir[iy]+ani", "Biryani Centre", "Biryani, made fresh", ("Hot biryani, made fresh", "Order your biryani"), "Chicken biryani, Mutton biryani, Veg biryani, Starters, Party orders"),
    ("food", r"restaurant|cater|\bfood|dhaba|cafe|hotel|mess\b|sweets", "Food and Catering", "Fresh food for every meal", ("Good food, made fresh", "Order your next meal"), "Dine in, Takeaway, Home delivery, Party orders"),
    ("shop", r"kir[ai]+na|grocer|general store|provision|super ?market", "Grocery Store", "Groceries and daily needs", ("Daily needs, near you", "Groceries for your home"), "Rice and dal, Oils, Snacks, Household items, Home delivery"),
    ("fashion", r"sar[ei]+s?\b|चीर|साड़|చీర", "Saree Shop", "Sarees for every occasion", ("Sarees for every occasion", "Find your next saree"), "Silk sarees, Cotton sarees, Wedding sarees, Daily wear sarees"),
    ("fashion", r"tailor|stit?ch|\balter", "Tailoring Shop", "Tailoring and alterations", ("Clothes that fit you well", "Get it stitched to fit"), "Blouse stitching, Dress stitching, Alterations, Lehenga stitching, Uniforms, Saree fall and pico"),
    ("fashion", r"cloth|tailor|boutique|dress|kurti|fashion|stitch", "Clothing and Tailoring", "Clothes and tailoring", ("Clothes for every occasion", "Find your next outfit"), "Readymade clothes, Sarees, Tailoring, Alterations, Blouse stitching"),
    ("fashion", r"jeans|t ?-?shirts?|\bshirts?|garment|lehen?ga", "Clothes Shop", "Clothes for every occasion", ("Find your next outfit", "New clothes, near you"), "Jeans, T-shirts, Shirts, Dresses, Kids clothes"),
    ("other", r"photogra|videogra|photo ?shoot", "Photography", "Photography for weddings and events", ("Keep the day for ever", "Book your photo shoot"), "Wedding photos, Pre-wedding shoot, Birthday photos, Baby photos, Video, Albums"),
    ("other", r"travels|\bcabs?\b|\btaxi|\btours?\b|car rental", "Travels", "Cars and trips with a driver", ("Planning a trip?", "Book your car"), "Airport drop, Outstation trips, Temple tours, Wedding trips, Tempo traveller"),
    ("other", r"decorat|event|balloon|shamiyana|tent house", "Event Decoration", "Decoration for weddings and functions", ("Decoration for your big day", "Planning a function?"), "Wedding decoration, Birthday decoration, Flower decoration, Balloon decoration, Stage setup"),
    ("other", r"interior|modular kitchen|false ceiling", "Interior Work", "Interior work for homes and offices", ("Planning your new home?", "Interiors for your home"), "Modular kitchen, Wardrobes, False ceiling, Living room, Office interiors"),
    ("shop", r"mutton|chicken|\bfish|\bmeat", "Meat Shop", "Fresh meat, cut to order", ("Fresh meat, cut to order", "Order for today"), "Chicken, Mutton, Fish, Eggs, Home delivery"),
    ("shop", r"furniture|sofa set", "Furniture Shop", "Furniture for your home", ("Furniture for your home", "Find your next sofa"), "Sofa sets, Beds, Dining tables, Wardrobes, Chairs"),
    ("realestate", r"\bflats?\b|apartment|plots?\b|villa|real ?estate|property|2 ?bhk|3 ?bhk", "Property Sales", "Homes and property for sale", ("Looking for a new home?", "See homes for sale"), "Flats, Plots, Villas, Site visits"),
    ("clinic", r"clinic|doctor|hospital|physio|health", "Health Clinic", "Clinic and health care", ("Care for your family", "Book a clinic visit"), "Consultation, Check-up, Follow-up visits"),
]
# What to type in Facebook's and Instagram's category box: a word to search by, and the owner taps the closest match.
CATEGORY = {"beauty": "Beauty salon", "food": "Restaurant", "bakery": "Bakery", "fashion": "Clothing store", "shop": "Shopping", "education": "Tutor", "clinic": "Medical",
            "fitness": "Gym", "repairs": "Home improvement", "realestate": "Real estate"}
_CATEGORY = [(r"dent|teeth", "Dentist"), (r"plumb|pipe", "Plumbing"), (r"electrician|wiring", "Electrician"), (r"yoga", "Yoga studio"),
             (r"grocer|kirana|daily needs", "Grocery store"), (r"mehndi|henna", "Beauty"), (r"tailor", "Tailor")]
INDUSTRY = {"beauty": "beauty", "education": "education", "clinic": "healthcare", "realestate": "real_estate",
            "repairs": "services", "fitness": "services", "fashion": "retail", "shop": "retail"}

ASK = """A small business owner in India typed this about their business. It may be misspelt, half a sentence, or in Hindi, \
Telugu, Tamil or a mix written in English letters: {idea}

Answer ONLY JSON. Write "offer", "label", "said", "services" and "hooks" in simple, correct English, unless they typed in an \
Indian script: then write those five in that same language and script.
{{"clear": true if you can tell what they sell or do, else false,
"trade": one of {trades},
"offer": what they offer, as one natural phrase a customer would read, 4 to 14 words, no full stop, starting with a capital. Fix spelling and grammar. Name the place only if it is not already clear \
from a city or area, which is shown separately. Keep every \
real detail they gave (who it is for, place, offer, price). Never add a claim, number, price or discount they didn't give, nor praise they didn't use (quality, best, complete, exclusive, delicious),
"label": 2 to 4 word plain description usable where a business name goes, like "Ladies Home Parlour",
"names": 3 short, tasteful business names they could choose, fitting the trade and Indian customers, no famous brands,
"said": services or products they themselves named, corrected, 1 to 4 words each, else [],
"services": 6 services or products this kind of business commonly has, 1 to 4 words each, including the ones in "said",
"handle": a short Instagram username for them in English letters, lowercase, no spaces,
"hooks": 2 different headlines for a poster, 3 to 6 words each, about what the customer gets. Specific to this business, no \
invented facts, numbers or superlatives, no exclamation marks}}"""


def _line(v, n: int) -> str:
    v = " ".join(str(v).split()).strip(" .\"'") if isinstance(v, (str, int)) else ""
    return v if len(v) <= n else ""  # too long means it didn't follow the ask; a cut-off line is worse than none


def _lines(v, n: int, most: int) -> list:
    out = [_line(x, n) for x in v] if isinstance(v, list) else []
    return list(dict.fromkeys(x for x in out if x))[:most]


def cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def tidy_name(name: str) -> str:
    """"sri balaji tiffins" -> "Sri Balaji Tiffins". A name with any capital is already how they want it."""
    return " ".join(cap(w) for w in name.split()) if name == name.lower() else name


def category(trade: str, words: str) -> str:
    return next((c for pat, c in _CATEGORY if re.search(pat, words, re.I)), CATEGORY.get(trade, "Local business"))


_COMMON = {"repair", "service", "home", "shop", "work", "class", "party", "order", "daily", "wear", "item", "change", "control", "problem", "fitting", "new", "and",
           "making", "care", "online", "training", "design", "delivery", "booking", "visit", "clothe", "for", "trip"}


def _named(text: str, services: str) -> list:
    """The trade's services the owner named themselves: every word of it, or the word that sets it apart ("covers", "fridge")."""
    words = lambda s: {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", s.lower())}  # noqa: E731
    typed, every = words(text), [(s, words(s)) for s in services.split(", ") if s]
    return [s for s, mine in every
            if mine <= typed or any(w in typed and w not in _COMMON and sum(w in other for _, other in every) == 1 for w in mine)]


# Talking to us, not describing the business ("I am bored. also my brother runs a gym"): never printed as it is.
_CHAT = re.compile(r"[.?!]\s|^(?:i|i'm|my|what|how|why|can|could|please|hi|hello|hey)\b", re.I)


def by_rules(idea: str) -> dict:
    """The same answer as `understand` without the AI: correct words for the trade, never the rough message itself.
    Words that already read well, or are in an Indian script, are kept. Nothing found: "clear" is False, so the trade is asked."""
    from .text_layers import script_of
    text = " ".join(idea.split())
    row = next((r for r in RULES if re.search(r[1], text, re.I)), None)
    tapped = next((k for k, v in TRADES.items() if text.startswith(v + ". ")), "")
    own = _line(re.sub(r"\+?\d[\d \-]{8,}\d", "", text[len(TRADES[tapped]) + 2:] if tapped else text), 130)
    native = any(script_of(w) for w in own.split())
    if not row and not tapped:
        return {"clear": False}
    trade, _, label, offer, hooks, services = row or (
        tapped, "", "Local Business", "Products and services for you", ("Here to help you", "Get in touch with us"), "")
    handle = re.sub(r"[^a-z]", "", label.lower())
    if native:  # correct already, in their own language: English beside it would look broken
        label, offer, hooks, services = _line(own, 40), own, (_line(own, 48),), ""
    elif text[:1].isupper() and not tapped and 3 <= len(own.split()) <= 14 and not _CHAT.search(own):
        offer, hooks = own, (hooks if len(own) > 48 else (own, hooks[1]))
    return {"clear": True, "trade": tapped if tapped not in ("", "other") else trade, "offer": offer, "label": label, "names": [], "said": _named(own, services),
            "suggested": [x for x in services.split(", ") if x], "hooks": list(hooks), "handle": handle, "rules": True}


def understand(write, idea: str) -> dict:
    """What they sell in clean words. Without the AI, or when it doesn't answer properly, `by_rules` does it."""
    if not idea.strip():
        return {}
    for _ in range(2 if write else 0):  # one slow or broken answer shouldn't put the raw message on the owner's page
        raw = write(ASK.format(idea=json.dumps(idea[:4000], ensure_ascii=False), trades=list(TRADES)), max_tokens=900) or ""
        m = re.search(r"\{.*\}", raw, re.S)
        try:
            got = json.loads(m.group(0)) if m else {}
        except ValueError:
            continue
        if not isinstance(got, dict) or "clear" not in got:
            continue
        if got["clear"] is not True:
            return {"clear": False}
        trade = got.get("trade") if got.get("trade") in TRADES else "other"
        out = {"clear": True, "trade": trade, "offer": cap(_line(got.get("offer"), 130)), "label": _line(got.get("label"), 40),
               "names": _lines(got.get("names"), 40, 3), "said": [cap(x) for x in _lines(got.get("said"), 40, 6)],
               "suggested": [cap(x) for x in _lines(got.get("services"), 40, 8)], "hooks": _lines(got.get("hooks"), 48, 2),
               "handle": re.sub(r"[^a-z0-9._]", "", str(got.get("handle") or "").lower())[:30]}
        if out["offer"] and _numbers(out["offer"] + " ".join(out["hooks"])) <= _numbers(idea):
            return out
    return by_rules(idea)


def _numbers(text: str) -> set:
    """Every price, discount or count must be one the owner typed."""
    return set(re.findall(r"\d+", text.replace(",", "")))
