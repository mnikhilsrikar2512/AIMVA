"""Pages drawn for one kind of shop, not one formula recoloured (owner, 2026-12-24: "the colour palette usage is not
right ... not making me feel like AIMVA is putting any effort to build the website", then "every 5 websites in 10 look alike").

Rules every page here keeps:
- three colours with fixed jobs: `ink` is the shop's colour, `mark` the contrast, white the ground. No tinted band per section.
- services are shown once; a photo or a drawing sits with them. No stand-in icons, no filler "how it works".
- the form opens with the question this shop would ask first; the ticks go into the message the owner receives.

Two shops of one trade must not look alike: a page is a scheme "trade:structure/lettering/ornament", and pick() gives a new
page the first scheme no recent page of that trade has. The scheme is saved in the brief, so edits keep it.

One thing moves on each page (owner, 2026-12-24: "balance all of them ... keep everything in perfect proportions"): the part its
structure is about, once. The rest stays still except where the visitor taps. An animation style the owner asked for replaces it.
"""
import html as H
import re
from urllib.parse import quote

E = H.escape

# cover, fan, doors and counter take a layout idea each from sites the owner liked (2026-12-24: Raw Mango and Sweetgreen's full-screen
# photo, Brilliant's fanned cards, Lakme Salon's tall panels, Vedantu's tiles over the banner). The code, words and pictures are ours.
STRUCTURES = ["split", "ask", "fan", "stage", "rail", "doors", "poster", "mosaic", "cover", "index", "card", "counter"]
_NEEDS_PHOTO = {"stage", "card", "cover"}
# Lettering: fonts to load, display face, body face, heading weight, size factor (wide faces need less), corner radius.
_TYPE = {
    "fashion": [("Marcellus&family=Figtree:wght@400;500;600", "'Marcellus'", "'Figtree'", 400, 1, "0px"),
                ("Rozha+One&family=Hind:wght@400;500;600", "'Rozha One'", "'Hind'", 400, 1.02, "4px"),
                ("Syne:wght@700;800&family=Figtree:wght@400;500;600", "'Syne'", "'Figtree'", 700, .84, "20px")],
    "repairs": [("Archivo:wght@700;800&family=IBM+Plex+Sans:wght@400;500;600", "'Archivo'", "'IBM Plex Sans'", 800, .96, "6px"),
                ("Big+Shoulders+Display:wght@800&family=Barlow:wght@400;500;600", "'Big Shoulders Display'", "'Barlow'", 800, 1.28, "0px"),
                ("Zilla+Slab:wght@700&family=Hind:wght@400;500;600", "'Zilla Slab'", "'Hind'", 700, 1.04, "16px")],
    "shop": [("Baloo+2:wght@600;800&family=Mukta:wght@400;500;600", "'Baloo 2'", "'Mukta'", 800, 1, "10px"),
             ("Bungee&family=Hind:wght@400;500;600", "'Bungee'", "'Hind'", 400, .7, "0px"),
             ("Lilita+One&family=Nunito+Sans:wght@400;600;700", "'Lilita One'", "'Nunito Sans'", 400, 1.04, "22px")],
    "food": [("Yatra+One&family=Mukta:wght@400;500;600", "'Yatra One'", "'Mukta'", 400, 1, "4px"),
             ("Abril+Fatface&family=Hind:wght@400;500;600", "'Abril Fatface'", "'Hind'", 400, .98, "0px"),
             ("Bree+Serif&family=Nunito+Sans:wght@400;600;700", "'Bree Serif'", "'Nunito Sans'", 400, 1, "18px")],
    "bakery": [("Fredoka:wght@600&family=Nunito+Sans:wght@400;600;700", "'Fredoka'", "'Nunito Sans'", 600, 1, "26px"),
               ("Gloock&family=Figtree:wght@400;500;600", "'Gloock'", "'Figtree'", 400, .96, "6px"),
               ("Grandstander:wght@700&family=Mukta:wght@400;500;600", "'Grandstander'", "'Mukta'", 700, .98, "16px")],
    "beauty": [("Italiana&family=Figtree:wght@400;500;600", "'Italiana'", "'Figtree'", 400, 1.12, "0px"),
               ("Bodoni+Moda:opsz,wght@6..96,600&family=Jost:wght@400;500;600", "'Bodoni Moda'", "'Jost'", 600, .94, "30px"),
               ("Unbounded:wght@500&family=Figtree:wght@400;500;600", "'Unbounded'", "'Figtree'", 500, .7, "14px")],
    "fitness": [("Anton&family=Barlow:wght@400;500;600", "'Anton'", "'Barlow'", 400, 1.04, "0px"),
                ("Saira+Condensed:wght@800&family=Barlow:wght@400;500;600", "'Saira Condensed'", "'Barlow'", 800, 1.14, "4px"),
                ("Russo+One&family=Hind:wght@400;500;600", "'Russo One'", "'Hind'", 400, .8, "12px")],
    "clinic": [("Outfit:wght@600&family=Figtree:wght@400;500;600", "'Outfit'", "'Figtree'", 600, .92, "24px"),
               ("Lora:wght@600&family=Source+Sans+3:wght@400;500;600", "'Lora'", "'Source Sans 3'", 600, .9, "6px"),
               ("Quicksand:wght@700&family=Nunito+Sans:wght@400;600;700", "'Quicksand'", "'Nunito Sans'", 700, .92, "14px")],
    "education": [("Bricolage+Grotesque:wght@700&family=Hind:wght@400;500;600", "'Bricolage Grotesque'", "'Hind'", 700, .94, "8px"),
                  ("Patrick+Hand&family=Mukta:wght@400;500;600", "'Patrick Hand'", "'Mukta'", 400, 1.2, "18px"),
                  ("Fraunces:wght@700&family=Figtree:wght@400;500;600", "'Fraunces'", "'Figtree'", 700, .92, "0px")],
    "realestate": [("Cormorant+Garamond:wght@600&family=Figtree:wght@400;500;600", "'Cormorant Garamond'", "'Figtree'", 600, 1.1, "0px"),
                   ("Josefin+Sans:wght@600&family=Hind:wght@400;500;600", "'Josefin Sans'", "'Hind'", 600, .96, "4px"),
                   ("Cinzel:wght@600&family=Karla:wght@400;500;600", "'Cinzel'", "'Karla'", 600, .78, "12px")],
}
_ORNAMENT = {"fashion": ["temple", "check", "wave"], "repairs": ["hazard", "rule", "check"], "shop": ["awning", "bunting", "check"],
             "food": ["leaf", "check", "kolam"], "bakery": ["drip", "sprinkle", "bunting"], "beauty": ["arch", "petal", "wave"],
             "fitness": ["chevron", "lanes", "hazard"], "clinic": ["plus", "rule", "wave"], "education": ["zigzag", "beads", "ruled"],
             "realestate": ["skyline", "brick", "rule"]}
_ORDER = {"fashion": "cover", "repairs": "ask", "shop": "poster", "food": "cover", "bakery": "card", "beauty": "doors", "fitness": "split", "clinic": "counter", "education": "fan", "realestate": "rail"}  # which structure a trade starts from


def schemes(trade: str, photo: bool) -> list:
    """Every scheme for a trade; neighbours share neither structure, lettering nor ornament."""
    n = STRUCTURES.index(_ORDER[trade])
    st = [s for s in STRUCTURES[n:] + STRUCTURES[:n] if photo or s not in _NEEDS_PHOTO]
    out = []
    for i in range(len(st) * 3):
        turn = i // len(st)  # the second time a structure comes round it wears other lettering and another ornament
        k = i % len(st)
        out.append(f"{trade}:{st[k]}/{(i + turn * (len(st) % 3 == 0)) % 3}/{(k + turn * 2 + k // 3) % 3}")
    return out


def pick(trade: str, recent: list, photo: bool) -> str:
    """The first scheme no recent page of this trade has; `recent` is newest first."""
    every = schemes(trade, photo)
    used = [r for r in recent if r in every][:len(every) - 1]
    return next(x for x in every if x not in used)


# ask: the form's question. options: ticks ([] = the business's own services). lead: words before the ticks in the message.
TRADES = {
    "fashion": {"cta": "Ask what's in stock", "lede": "Come and see them, or tell us what you are looking for first.",
                "offer": "What you will find", "ask": "What are you shopping for?", "lead": "Shopping for",
                "options": ["A wedding", "A festival", "A gift", "Office wear", "Every day"], "send": "Send", "ticks": "chip"},
    "repairs": {"cta": "Tell us the problem", "lede": "Tell us what is wrong and we will call you back.",
                "offer": "What we fix", "ask": "What is the problem?", "lead": "Problem", "options": [], "send": "Request a call", "ticks": "box"},
    "shop": {"cta": "Make your list", "lede": "Tick what you need and send us the list.",
             "offer": "In the shop", "ask": "Your list", "lead": "I need", "options": [], "send": "Send my list", "ticks": "line"},
    "food": {"cta": "Start your order", "lede": "Tell us what you would like and we will call you back.",
             "offer": "What we make", "ask": "What would you like?", "lead": "I would like", "options": [], "send": "Send my order", "ticks": "line"},
    "bakery": {"cta": "Plan your cake", "lede": "Tell us about the day and we will call you back.",
               "offer": "What we bake", "ask": "What is the occasion?", "lead": "Occasion",
               "options": ["Birthday", "Wedding", "Anniversary", "Baby shower", "Office party", "Something else"], "send": "Ask for a price", "ticks": "chip"},
    "beauty": {"cta": "Ask for a time", "lede": "Pick what you would like and we will call you with a time.",
               "offer": "What we do", "ask": "What would you like done?", "lead": "I would like", "options": [], "send": "Ask for a time", "ticks": "chip"},
    "fitness": {"cta": "Ask about joining", "lede": "Tell us your goal and we will call you back.",
                "offer": "Train with us", "ask": "What is your goal?", "lead": "My goal",
                "options": ["Get stronger", "Get fitter", "Lose weight", "Learn the basics", "Start again after a break", "Train for a sport"],
                "send": "Request a call", "ticks": "box"},
    "clinic": {"cta": "Ask for an appointment", "lede": "Tell us what the visit is for and we will call you with a time.",
               "offer": "What we do", "ask": "What is the visit for?", "lead": "Visit for", "options": [], "send": "Ask for an appointment", "ticks": "line"},
    "education": {"cta": "Ask about classes", "lede": "Tell us what you want to learn and we will call you back.",
                  "offer": "What we teach", "ask": "What would you like to learn?", "lead": "Interested in", "options": [], "send": "Request a call", "ticks": "box"},
    "realestate": {"cta": "Ask what's available", "lede": "Tell us what you are looking for and we will call you back.",
                   "offer": "What we offer", "ask": "What are you looking for?", "lead": "Looking for", "options": [], "send": "Request a call", "ticks": "box"},
}
_YOGA = ["Move more easily", "Feel calmer", "Get stronger", "Learn the basics", "Start again after a break"]
# Which sample photos suit the business, best first; the usual order is hero, then the three others.
_LEAD = [("fitness", r"yoga", [2]), ("fitness", r"", [1, 3, 0]), ("beauty", r"me[ha]+n?di|henna|bridal|makeup", [2, 1]), ("food", r"restaurant|cater|biryani|dine", [2, 1, 0, 3]),
         ("food", r"pickle", [3])]
_PROBLEMS = [  # what goes wrong, by what the business says it repairs: questions for the visitor, not claims
    (r"\bac\b|air ?con|cooling", ["Not cooling", "Water leaking", "Making a noise", "Won't switch on", "Due for service", "New installation"]),
    (r"plumb|pipe|leak|\btap\b|bathroom", ["Tap or pipe leaking", "Blocked drain", "No water", "Low water pressure", "New fitting"]),
    (r"electric|wiring|\bfan\b|switch", ["No power", "Switch or socket not working", "Fan not working", "New wiring", "Light fitting"]),
]
_DRAW = {  # simple drawings of what is on the shelf, in the page's own colours
    "sack": '<path class="b" d="M26 44c-8 18-10 46-4 66h76c6-20 4-48-4-66z"/><path class="a" d="M30 44c10-6 50-6 60 0l-8-16c-10 5-34 5-44 0z"/><path class="w" d="M38 62h44v28H38z"/>',
    "bottle": '<path class="a" d="M50 12h20v14H50z"/><path class="b" d="M48 28h24v10c12 6 16 14 16 26v46H32V64c0-12 4-20 16-26z"/><path class="w" d="M42 66h36v28H42z"/>',
    "packet": '<path class="b" d="M28 22h64l-4 10 4 10v68H28V42l4-10z"/><path class="a" d="M40 52h40v32H40z"/><path class="w" d="M34 28h52v5H34z"/>',
    "soap": '<path class="b" d="M20 58h80v52H20z"/><path class="a" d="M20 58l12-16h80l-12 16z"/><path class="w" d="M34 72h52v16H34z"/>',
    "jar": '<path class="a" d="M36 18h48v14H36z"/><path class="b" d="M32 36h56c6 6 6 12 6 20v54H26V56c0-8 0-14 6-20z"/><path class="w" d="M38 60h44v28H38z"/>',
}
_SHELF = [("sack", r"rice|dal|atta|flour|grain|pulse|sugar"), ("bottle", r"oil|juice|drink|milk|ghee|shampoo"),
          ("packet", r"snack|biscuit|chip|noodle|tea|coffee|masala|spice"), ("soap", r"soap|household|clean|detergent|toilet")]
_DRAW |= {  # homes and land, drawn so nobody takes them for a photo of something on sale
    "house": '<path class="b" d="M20 54h80v56H20z"/><path class="a" d="M8 58L60 14l52 44z"/><path class="w" d="M50 76h20v34H50zM28 70h14v14H28zM78 70h14v14H78z"/>',
    "tower": '<path class="b" d="M28 14h64v96H28z"/><path class="a" d="M22 8h76v10H22z"/><path class="w" d="M36 28h12v12H36zM54 28h12v12H54zM72 28h12v12H72zM36 48h12v12H36zM54 48h12v12H54zM72 48h12v12H72zM36 68h12v12H36zM54 68h12v12H54zM72 68h12v12H72zM52 90h16v20H52z"/>',
    "villa": '<path class="b" d="M10 62h100v48H10zM40 34h60v30H40z"/><path class="a" d="M4 56h36v9H4zM32 26h76v10H32z"/><path class="w" d="M18 74h26v36H18zM54 74h44v18H54zM50 42h16v14H50zM76 42h16v14H76z"/>',
    "plot": '<path class="b" d="M38 52h130l28 56H8z"/><path class="w" d="M52 62h104l16 36H34zM56 66l-15 28h124l-13-28z" fill-rule="evenodd"/><path class="a" d="M42 22h6v36h-6zM158 22h6v36h-6zM10 66h7v40h-7zM187 66h7v40h-7zM78 26h44v22H78zM97 48h6v32h-6z"/>',
    "pin": '<path class="b" d="M20 92c30-16 60 14 90-2s46-10 70 0v18H20z"/><path class="a" d="M100 4c-20 0-34 14-34 33 0 24 34 57 34 57s34-33 34-57c0-19-14-33-34-33z"/><circle class="w" cx="100" cy="37" r="13"/>',
    "key": '<path class="a" d="M62 28a28 28 0 1026 40h36v18h16V68h14v14h16V54H88a28 28 0 00-26-26z"/><circle class="w" cx="58" cy="56" r="10"/>',
}
_HOMES = [("tower", r"flat|apartment|bhk|tower"), ("villa", r"villa|duplex|bungalow"), ("plot", r"plot|land|acre|farm|layout"), ("pin", r"visit|location|site"), ("house", r"house|home|independent")]
_WIDE = {"plot", "pin", "key"}  # drawn once, across the whole space
_DRAWN = {"shop", "realestate"}  # trades with drawings of what they sell


def _drawing(name: str, trade: str = "shop") -> str:
    kind = next((k for k, pat in (_HOMES if trade == "realestate" else _SHELF) if re.search(pat, name, re.I)), "key" if trade == "realestate" else "jar")
    d = _DRAW[kind]  # three together, so the shelf looks stocked
    if kind in _WIDE:
        return f'<svg viewBox="0 0 200 110" preserveAspectRatio="xMidYMax meet" aria-hidden="true">{d}</svg>'
    return (f'<svg viewBox="0 0 200 110" preserveAspectRatio="xMidYMax meet" aria-hidden="true"><g transform="translate(-4 27.5) scale(.75)">{d}</g>'
            f'<g transform="translate(114 27.5) scale(.75)">{d}</g><g class="front" transform="translate(40 0)">{d}</g></svg>')


# The second thing this trade needs to know before it can answer: (question, words before it in the message, options).
_WHEN = {
    "fashion": ("When do you need it?", "Needed", ["This week", "This month", "Just looking"]),
    "repairs": ("When do you need it done?", "When", ["Today", "Tomorrow", "Later this week"]),
    "shop": ("When do you need it?", "When", ["Today", "Tomorrow", "This week"]),
    "food": ("When is it for?", "For", ["Today", "Tomorrow", "A function"]),
    "bakery": ("When is the day?", "The day is", ["This week", "Next week", "Later"]),
    "beauty": ("What time suits you?", "Time that suits", ["Morning", "Afternoon", "Evening", "Weekend"]),
    "fitness": ("When would you train?", "Would train in the", ["Early morning", "Daytime", "Evening"]),
    "clinic": ("What time suits you?", "Time that suits", ["Morning", "Afternoon", "Evening"]),
    "education": ("Who is it for?", "For", ["My child", "Myself"]),
    "realestate": ("When would you like to visit?", "Would visit", ["On a weekday", "At the weekend", "Not yet"]),
}
# What a service is, for a visitor who doesn't know the word: true of the thing anywhere, never a claim about this shop.
# Used only when the page's writer gave no line of its own.
_SAY = {k: [(re.compile(rf"\b(?:{pat})", re.I), line) for pat, line in v] for k, v in {
    "food": [("idl[iy]", "Soft steamed rice cakes, eaten with chutney and sambar."), ("dosa", "A thin, crisp pancake of rice and lentil batter."), ("vada", "Lentil batter fried crisp outside, soft inside."),
             ("(?:filter )?coffee", "Strong decoction with hot milk, poured to a froth."), ("tea|chai", "Boiled with milk, hot by the glass."), ("lemon rice", "Rice tossed with lemon, peanuts and curry leaves."),
             ("biryani", "Rice and masala cooked together in one pot."), ("(?:\\w+ )?(?:meals|thali)", "Rice with curries, dal and sides on one plate."), ("poori|puri", "Puffed, deep-fried bread with a potato curry."),
             ("pongal|upma", "A warm, soft breakfast with ghee and pepper."), ("cater|function|bulk", "Tell us the date and how many people."), ("pickle", "Tell us which one and how much."), ("sweets?", "By the piece or by the box.")],
    "bakery": [("birthday", "Tell us the name, the age and the flavour."), ("wedding|anniversary", "Tell us the date and how many guests."), ("cup ?cakes?", "Small cakes, one for each guest."), ("eggless", "Baked without any egg."),
               ("cookie|biscuit", "Baked in batches, by the box."), ("bread|bun", "Loaves and buns."), ("photo", "Your picture printed on the cake.")],
    "beauty": [("hair ?cut", "Wash, cut and finish."), ("facial|clean", "Cleansing, massage and a mask for the face."), ("hair colou?r|highlight", "All over, or only the roots."), ("bridal", "Make-up and hair for the wedding day."),
               ("make ?up", "For a function, a shoot or a party."), ("me[ha]*ndi|henna", "Patterns drawn by hand on hands and feet."), ("thread|wax", "Quick and neat, face or full arms and legs."), ("manicure|pedicure|nail", "Hands and feet, shaped and polished."), ("spa|massage", "Oil, steam and time to rest.")],
    "clinic": [("(?:teeth )?(?:clean|scaling)", "Removes the hard deposits that brushing leaves behind."), ("brace|align", "Moves crooked teeth into line over some months."), ("root canal", "Treats an infected tooth so that it can stay."), ("filling", "Closes a cavity so the tooth can bite again."),
               ("implant", "A fixed replacement for a missing tooth."), ("check|consult", "A look, a talk and what to do next."), ("fever|cold|cough", "Tell us since when, and any medicine taken."), ("vaccin", "Bring the vaccination card along."), ("physio", "Exercises and hands-on treatment for pain and movement."), ("child|kid", "Check-ups and care for young teeth."), ("whiten", "Lifts stains from the surface of the teeth.")],
    "repairs": [("ac service|(?:ac )?servic", "Filters and coils cleaned, cooling checked."), ("ac repair", "Not cooling, leaking or noisy: tell us which."), ("gas", "Refilled when the cooling gas has run low."), ("ac install|install", "A new unit put up, or an old one moved."), ("fridge|refrig", "Not cooling, or ice building up inside."),
                ("washing", "Not draining, not spinning or leaking."), ("plumb|pipe|tap|leak", "Drips, blocked drains and new fittings."), ("electric|wiring", "Switches, wiring, lights and fans.")],
    "fitness": [("weight|strength", "Barbells, dumbbells and machines."), ("personal", "One trainer working with you alone."), ("group|zumba|aerobic|dance", "Everyone moving together, to music."), ("yoga", "Postures, breathing and rest."), ("cardio", "Running, rowing and cycling machines."), ("cross ?fit|functional", "Short, hard sessions with changing exercises.")],
    "education": [("math", "Sums worked out step by step, then practised."), ("science", "Ideas first, then the problems."), ("physics", "Motion, light and electricity, worked through with problems."), ("chemistry", "Reactions and equations, one idea at a time."), ("biology", "Diagrams, terms and how living things work."), ("english", "Reading, writing, grammar and speaking."), ("hindi|telugu|tamil|kannada", "Reading, writing and grammar."), ("computer|coding", "Learning by making small programs."), ("spoken", "Practice in speaking, out loud.")],
    "fashion": [("silk", "For weddings, festivals and gifts."), ("cotton", "Light and easy for every day."), ("bridal|wedding", "For the bride and her family."), ("kurti", "Easy wear for work and home."), ("lehenga", "Full skirts for functions."), ("blouse", "Stitched to your measurements."), ("alter|fitting", "Made to fit, longer or shorter."), ("fancy|party|designer", "For parties and functions.")],
    "realestate": [("\\d.*bhk|flat|apartment", "Tell us the size and budget you have in mind."), ("villa|house|duplex", "A house of your own: tell us how many rooms."), ("plot|land", "Land to build on: tell us the size you want."), ("rent|lease", "Tell us the area, the rent and the date.")],
    "shop": [("rice|dal|atta|grain", "By the kilo or the bag."), ("oil", "Pouches, bottles and tins."), ("snack|biscuit", "For tea time and tiffin boxes."), ("soap|clean|household", "For the bath, the kitchen and the wash."), ("milk|dairy|curd", "For the morning."), ("vegetable|fruit", "By the kilo."), ("masala|spice", "Whole and ground.")],
}.items()}
# Which sample photo shows which service; a service gets a photo only when it is really in the picture.
_PICTURED = {"food-g1": r"coffee|tea\b|chai", "food-hero": r"dosa|vada", "food-g3": r"idl[iy]|upma|pongal|breakfast", "beauty-g2": r"bridal|make ?up", "beauty-g1": r"facial|spa|massage|head|hair oil",
             "beauty-g3": r"hair", "beauty-hero": r"hair ?cut|men", "bakery-g1": r"birthday", "bakery-hero": r"cake", "clinic-g3": r"kid|child|clean|check", "clinic-hero": r"root|filling|braces|dent", "clinic-g1": r"braces|clean|check|whiten",
             "clinic-g2": r"consult", "education-g1": r"home|one|english|writing", "education-hero": r"math|physics|science", "education-g2": r"test|exam|english", "fitness-g1": r"personal|trainer", "fitness-g2": r"yoga|stretch",
             "fitness-g3": r"weight|strength|cardio|gym", "fitness-hero": r"group|zumba|dance|class|aerobic", "repairs-hero": r"\bac\b|air ?con", "repairs-g1": r"washing|fridge|repair", "fashion-hero": r"silk|bridal|wedding", "fashion-g1": r"cotton|saree"}


def _say(trade: str, name: str) -> str:
    return next((line for pat, line in _SAY.get(trade, []) if pat.search(name)), "")


def _facts(b, preset: str, ground: str) -> str:
    """What only this shop can say: the owner's own words, timings, price, approvals, distances and how to find it.
    A fact the owner did not give has no row; with nothing to tell, there is no section."""
    said = [x.strip() for x in re.split(r"(?<=[.!?])\s+", b.about.strip()) if x.strip()] if "about" in b.sections else []
    hours = [x for x in said if re.match(r"(?:we are |we're )?(?:open|closed|timings?|hours)\b|.{0,24}\b(?:batches|classes|hours|timings?)\b.*\d\s*(?:am|pm)", x, re.I)]
    said = [x for x in said if x not in hours]
    rows = [("Price", f"From {b.price_from}" + (f" ({b.price_note})" if b.price_note else ""))] if b.price_from else []
    rows += [(x.label or "At a glance", x.value) for x in b.stats] + [(x.name, ", ".join(y for y in (x.area, x.details, x.price) if y)) for x in b.configurations if x.area or x.details or x.price]
    rows += [("Timings", " ".join(hours))] if hours else []
    rows += [("Approvals", b.approvals)] if b.approvals else []
    rows += [(x.place, x.time) for x in b.distances if x.time][:6]
    more = [x for x in (*b.chips, *b.amenities) if x.strip()][:12]
    rows += [("Also", ", ".join(more))] if more else []
    out = "".join(f"<div{' class=k-price' if k == 'Price' else ''}><dt>{E(k)}</dt><dd>{E(v)}</dd></div>" for k, v in rows)
    spot = b.address or b.location_line
    if spot and (said or rows):
        link = b.map_url if b.map_url.startswith("https://") else "https://www.google.com/maps/search/?api=1&query=" + quote(f"{b.business}, {spot}" if b.address else spot)
        out += f'<div><dt>Where</dt><dd>{E(spot)}<br><a href="{E(link)}" target="_blank" rel="noopener">Open in Maps</a></dd></div>'
    if b.shows_phone and (said or rows):
        out += f'<div><dt>Phone</dt><dd><a href="tel:{E(b.phone)}">{E(b.phone)}</a></dd></div>'
    if not (said or rows):
        return ""
    lead = said[0] if said and len(said[0]) <= 110 else f"About {b.business}"
    rest = " ".join(said[1:] if lead != f"About {b.business}" else said)
    words = f'<div class="k-words"><h2>{E(lead.rstrip("."))}</h2>{f"<p>{E(rest)}</p>" if rest else ""}</div>'
    return f'<section class="k-sec k-facts {ground}" data-aimva-section="about"><div class="wrap">{words}{f"<dl>{out}</dl>" if out else ""}</div></section>'


# A tailor stitches; "what's in stock" and "what are you shopping for" are for a shop.
_TAILOR = {"cta": "Ask for a price", "lede": "Tell us what you want stitched and we will call you back.", "offer": "What we stitch",
           "ask": "What would you like stitched?", "lead": "I would like", "options": [], "send": "Request a call", "ticks": "chip"}


def _trade(b, preset: str) -> dict:
    words = f"{b.offer} {b.business}"
    tailor = preset == "fashion" and re.search(r"tailor|stitch|alteration", words, re.I) and not re.search(r"saree|readymade|clothes", words, re.I)
    return _TAILOR if tailor else TRADES[preset]


def _options(trade: str, b, feats: list) -> list:
    if trade == "fitness" and re.search(r"yoga", " ".join([*feats, b.offer, b.business]), re.I) and not re.search(r"\bgym", b.business + b.offer, re.I):
        return _YOGA
    if _trade(b, trade)["options"]:
        return _trade(b, trade)["options"]
    if trade == "repairs":
        text = " ".join([*feats, b.offer, b.business]).lower()
        hits = [(m.start(), o) for pat, o in _PROBLEMS if (m := re.search(pat, text))]
        if hits:
            return min(hits)[1]
    return [*feats, "Not sure yet"] if trade == "clinic" and feats else feats


def top_label(b, preset: str) -> str:
    from .plain_words import CTA
    return _trade(b, preset)["cta"] if b.cta in (CTA.get(preset, "Book now"), type(b).model_fields["cta"].default) else b.cta  # nobody chose those


def whatsapp_of(b) -> str:
    """The number for WhatsApp: its own, else the one given at sign-up to "Can customers call or WhatsApp you on a number?"."""
    n = re.sub(r"\D", "", b.whatsapp or (b.phone if b.shows_phone else "")).lstrip("0")
    return "91" + n if re.fullmatch(r"[6-9]\d{9}", n) else n if len(n) >= 11 else ""


def can(preset: str, lang: str) -> bool:
    # shortcut: the ready questions are in English, so other languages keep the usual page until these are translated.
    return preset in TRADES and lang == "en"


def fits(b, preset: str, lang: str) -> bool:
    return can(preset, lang) and bool(re.fullmatch(rf"{preset}:(?:{'|'.join(STRUCTURES)})/[0-2]/[0-2]", b.drawn))


def fonts(b, preset: str) -> dict:
    """The lettering of this page's scheme, in the shape of a Studio preset."""
    f = _TYPE[preset][int(b.drawn.split("/")[1])]
    return {"fonts": f[0], "display": f[1], "body": f[2]}


def render(b, preset: str, c: dict, media: dict, fields: str, second: str, extra: str, own_words: bool, brand: str) -> tuple:
    """(main html, css) for a trade drawn here. `extra` is the proof, prices, reviews and questions the owner gave."""
    t = _trade(b, preset)
    structure, face, orn = b.drawn.split(":")[1].split("/")
    _, _, _, weight, size, radius = _TYPE[preset][int(face)]
    feats = [f["title"] for f in c.get("features", [])]
    if not feats and structure in ("doors", "counter"):  # both are made of the services
        structure = "split"
    if structure == "fan" and preset not in _DRAWN and not (media.get("hero") or media.get("gallery")):  # no pictures to hold out
        structure = "index"
    texts = {f["title"]: f.get("text") or _say(preset, f["title"]) for f in c.get("features", [])}
    if "Request a call back" in second:  # it led to the same form as the first button: show what they sell instead
        second = f'<a class="btn ghost" href="#offer">{E(t["offer"])}</a>' if feats and structure not in ("doors", "counter", "index", "mosaic") else ""
    cta, pics = top_label(b, preset), [x for x in [media.get("hero") or "", *(media.get("gallery") or [])] if x]
    own_photos = bool(b.hero_image or b.gallery) and len(pics) >= 4
    wa = whatsapp_of(b)
    chat = (f'<a class="btn ghost wide k-wa" href="https://wa.me/{wa}?text={quote("Hi " + b.business + ".")}" data-hi="{E("Hi " + b.business + ". ")}" target="_blank" rel="noopener">'
            'Send on WhatsApp instead</a>') if wa else ""

    def img(i: int, extra: str = "") -> str:
        """The i-th photo; with none, the shelf is drawn instead (or nothing is shown)."""
        if i < len(pics):
            return f'<img class="k-img" src="{E(pics[i])}" alt="{E(b.business)}" {extra or 'loading="lazy"'} decoding="async">'
        if preset in _DRAWN and not pics and feats:
            return f'<div class="k-img k-stock on-white" aria-hidden="true">{"".join(_drawing(f, preset) for f in (feats * 2)[i * 2:i * 2 + 2])}</div>'
        return ""

    first = 'fetchpriority="high"'
    where = f'<p class="k-where">{E(b.location_line)}</p>' if b.location_line else ""
    if preset == "fashion" and face == "1" and not b.hero_image:
        pics = pics[1:2] + pics[:1] + pics[2:]  # the sample photos are the same for every shop of a trade: some lead with the other one
    elif not own_photos and not b.hero_image and len(pics) == 4:
        about = " ".join([b.business, b.offer, *feats]).lower()
        order = next((o for tr, pat, o in _LEAD if tr == preset and re.search(pat, about) and (pat or face == "1")), None)
        if preset == "clinic" and not re.search(r"dent|teeth|tooth|braces", about):
            order = [2]  # the other samples are a dentist's
        pics = [pics[i] for i in order] if order else [pics[int(face)], *(x for i, x in enumerate(pics) if i != int(face))]
    pictured = {}  # service: its photo, taken from the ones the layout doesn't lead with
    if structure in ("ask", "poster", "cover", "rail") and not own_photos and not b.hero_image:
        from .site_stock import name_of
        shows = lambda x: next((f for f in feats if f not in pictured and (pat := _PICTURED.get(name_of(x))) and re.search(pat, f, re.I)), None)  # noqa: E731
        spare = [] if preset == "clinic" else [x for x in [media.get("hero") or "", *(media.get("gallery") or [])] if x and x not in pics]
        for x in spare + pics[:0:-1]:
            if (x in spare or len(pics) > 2) and (f := shows(x)):
                pictured[f] = x
                if x in pics:
                    pics.remove(x)
    fit = min(1.0, 11 / max((len(w) for w in c["headline"].split()), default=1)) * (1 if len(c["headline"]) <= 36 else .8)
    copy = (f'{where}<h1 style="--fit:{fit:.2f}">{E(c["headline"])}</h1><p class="k-lede">{E(c["subheadline"] if own_words else t["lede"])}</p>')
    act = f'<div class="actions"><a class="btn" href="#contact">{E(cta)}</a>{second}</div>'
    tick = lambda o: f'<label class="k-tick"><input type="checkbox" value="{E(o)}"><span>{E(o)}</span></label>'  # noqa: E731
    pad = {"food": "count", "shop": "much"}.get(preset, "")  # an order has numbers in it, a grocery list has weights
    if pad == "count":
        ticks = "".join(f'<div class="k-qty" role="group" aria-label="{E(o)}" data-name="{E(o)}"><span>{E(o)}</span><button type="button" data-by="-1" aria-label="One less">&minus;</button>'
                        '<output aria-live="polite">0</output><button type="button" data-by="1" aria-label="One more">+</button></div>' for o in _options(preset, b, feats))
    else:
        ticks = "".join(f'<div class="k-amt">{tick(o)}<input class="k-much" maxlength="30" placeholder="How much?" aria-label="How much: {E(o)}"></div>' if pad else tick(o) for o in _options(preset, b, feats))
    q, before_it, choices = _WHEN[preset]
    # form="k-none" keeps the choice out of the fields sent with the form: the script writes it into the message
    when = (f'<fieldset class="k-when" data-lead="{E(before_it)}"><legend>{E(q)}</legend><div>'
            + "".join(f'<label><input type="radio" name="k-when" form="k-none" value="{E(o)}"><span>{E(o)}</span></label>' for o in choices) + "</div></fieldset>")
    message = "" if "message" in b.form_fields else '<input type="hidden" name="message">'

    def form(kind: str, before: str = "") -> str:
        return (f'<form data-aimva-lead class="k-form {kind}" data-lead="{E(t["lead"])}"><div class="k-left">{before}'
                + (f'<fieldset class="k-ask t-{"line" if kind == "slip" else t["ticks"]}"><legend>{E(t["ask"])}</legend><div class="k-ticks{" k-pad" if pad else ""}">{ticks}</div></fieldset>' if ticks else
                   f'<h2>{E(t["ask"])}</h2>') + when + '</div>'
                f'<div class="k-fields">{fields}{message}<button class="btn wide" type="submit" data-label="{E(cta)}">{E(t["send"])}</button>{chat}'
                '<p class="small">We only use your details to reply to you.</p></div></form>')

    def book(ground: str, kind: str = "two") -> str:
        return f'<section class="k-sec {ground}" id="contact" data-aimva-section="form"><div class="wrap">{form(kind)}</div></section>'

    draw = preset in _DRAWN and (bool(pics) or structure not in ("split", "mosaic", "rail"))  # those show the drawings beside the list
    shot = lambda f: f'<img src="{E(pictured[f])}" alt="" loading="lazy" decoding="async">' if f in pictured else ""  # noqa: E731
    names = "".join(f'<li>{_drawing(f, preset) if draw else shot(f)}<h3>{E(f)}</h3>{f"<p>{E(texts[f])}</p>" if texts[f] else ""}</li>' for f in feats)

    def offer(kind: str) -> str:
        if kind == "cols" and feats and not draw:  # what they do, each on a panel of its own that leads to the question
            panels = "".join(f'<li class="{"on-deep has-pic" if f in pictured else ("on-ink", "on-mark", "on-deep")[i % 3]}">{shot(f)}<h3>{E(f)}</h3>{f"<p>{E(texts[f])}</p>" if texts[f] else ""}'
                             f'<a href="#contact" data-pick="{E(f)}" aria-label="Ask about {E(f)}">Ask about this</a></li>' for i, f in enumerate(feats))
            return f'<div class="k-list l-panels" id="offer"><h2>{E(t["offer"])}</h2><ul>{panels}</ul></div>'
        kind = "trio" if kind == "run" and not draw and all(texts[f] for f in feats) else kind
        return f'<div class="k-list l-{kind}{" drawn" if draw else ""}" id="offer"><h2>{E(t["offer"])}</h2><ul>{names}</ul></div>' if feats else ""

    line, flip = f'<div class="k-orn o-{_ORNAMENT[preset][int(orn)]}" aria-hidden="true"></div>', f'<div class="k-orn flip o-{_ORNAMENT[preset][int(orn)]}" aria-hidden="true"></div>'
    extra = f'<div class="k-extra">{extra}</div>' if extra else ""
    hero = lambda cls, inside: f'<section class="k-hero {cls}" data-aimva-section="hero">{inside}</section>'  # noqa: E731
    sec = lambda cls, inside: f'<section class="k-sec {cls}" data-aimva-section="features">{inside}</section>' if inside else ""  # noqa: E731
    more = "" if own_photos else img(2) + img(3) if pics else ""
    wall = ('<section class="k-wall" data-aimva-section="gallery" aria-label="Photos" tabindex="0">'
            + "".join(f'<button type="button" aria-label="Open photo {n}"><img src="{E(x)}" alt="{E(b.business)}, photo {n}" loading="lazy" decoding="async"></button>'
                      for n, x in enumerate(pics[2:] if len(pics) > 5 else pics, 1)) + "</section>") if own_photos else ""
    facts = _facts(b, preset, "on-deep" if structure in ("fan", "stage", "doors", "counter", "mosaic") else "on-white")
    extra = wall + facts + extra
    ask_about = lambda f: f'<a class="btn" href="#contact" data-pick="{E(f)}" aria-label="Ask about {E(f)}">Ask about this</a>'  # noqa: E731
    if structure == "cover":  # the photo fills the screen; the page slides up over it
        from .site_stock import name_of
        if pics and name_of(pics[0]) == "food-hero":
            first += ' style="transform:scaleX(-1)"'  # the dish lies where the words go: turned round, it shows
        main = (hero("k-cover", f'{img(0, first)}<div class="on-deep k-foot"><div class="wrap">{copy}{act}</div></div>') + '<div class="k-over-it">'
                + sec("on-white", f'<div class="wrap k-side">{offer("rows")}</div>') + (f'<div class="k-wide">{img(1)}</div>' if pics[1:] else "") + extra + line + book("on-ink")
                + (f'<div class="k-band">{more}</div>' if more else "") + "</div>")
        more = ""
    elif structure == "fan":  # pictures held out like a hand of cards
        cards = [f'<img src="{E(x)}" alt="{E(b.business)}" decoding="async">' for x in pics[:5]] or [f'<div class="on-white k-stock">{_drawing(f, preset)}</div>' for f in feats[:4] if draw]
        names = re.sub(r"<svg.*?</svg>", "", names) if not pics else names  # the cards show the drawings already
        if len(cards) == 2:
            cards.append(f'<div class="on-mark">{line}{line}{line}</div>')
        cards = cards[1::2][::-1] + cards[::2]  # the best picture in the middle
        mid = (len(cards) - 1) / 2
        fan = "".join(f'<div class="k-card" style="--n:{i - mid:g};--d:{abs(i - mid):g}">{x}</div>' for i, x in enumerate(cards))
        main = (hero("on-ink center", f'<div class="wrap">{copy}{act}</div>' + (f'<div class="k-fan">{fan}</div>' if fan else ""))
                + sec("on-white center", f'<div class="wrap">{offer("run")}</div>') + extra + line + book("on-mark"))
        more = ""
    elif structure == "doors":  # every service is a door; one stands open
        doors = "".join(f'<label class="k-door {("on-mark", "on-ink", "on-deep")[i % 3]}"><input type="radio" name="door"{" checked" if i == 0 else ""}><h3>{E(f)}</h3>'
                        f'<div class="k-in">{_drawing(f, preset) if draw else ""}{f"<p>{E(texts[f])}</p>" if texts[f] else ""}{ask_about(f)}</div></label>' for i, f in enumerate(feats[:6]))
        main = (hero("on-white k-lobby", f'<div class="wrap">{copy}{act}</div>') + f'<section class="k-doors" data-aimva-section="features" aria-label="{E(t["offer"])}">{img(0, first) if pics else ""}{doors}</section>'
                + (f'<div class="k-wide">{img(1)}</div>' if pics[1:] else "") + extra + line + book("on-white"))
    elif structure == "counter":  # the services laid out on a counter in front of the sign
        tiles = "".join(f'<a class="k-tile" href="#contact" data-pick="{E(f)}">{_drawing(f, preset) if draw else ""}<h3>{E(f)}</h3>{f"<p>{E(texts[f])}</p>" if texts[f] else ""}<span>Ask about this</span></a>' for f in feats[:8])
        main = (hero("on-ink half k-sign-front", f'<div class="k-copy">{copy}{act}</div>{img(0, first) if pics else ""}') + f'<section class="wrap k-tiles" data-aimva-section="features" aria-label="{E(t["offer"])}">{tiles}</section>'
                + (f'<div class="k-wide">{img(1)}</div>' if pics[1:] else "") + extra + book("on-white") + line)
    elif structure == "split":  # half colour, half photo; then the other way round
        main = (hero("on-ink half", f'<div class="k-copy">{copy}{act}</div>{img(0, first)}') + line
                + sec("on-white half swap", img(1) + offer("big")) + extra + book("on-ink") + flip)
    elif structure == "ask":  # the question is the page; the shop's name and offer sit above it
        main = (f'<section class="k-hero k-sec on-ink" id="contact" data-aimva-section="hero"><div class="wrap">{form("two", copy)}</div></section>' + line
                + (f'<div class="k-band">{img(0, first)}{img(1)}</div>' if pics else "") + sec("on-white", f'<div class="wrap">{offer("cols")}</div>') + extra)
    elif structure == "stage":  # quiet and centred; the photo is the event
        main = (hero("on-white center", f'<div class="wrap">{copy}{act}</div>') + line + f'<div class="k-wide">{img(0, first)}</div>' + flip
                + sec("on-white center", f'<div class="wrap">{offer("run")}</div>') + extra + book("on-mark"))
    elif structure == "rail":  # the shop's sign stays at the side while the page moves
        main = (f'<div class="k-rail"><aside class="on-ink"><div class="k-stick">{brand}{line}{copy}{act}</div></aside><div class="k-page">{img(0, first)}'
                + sec("on-white", offer("rows")) + img(1) + extra + f'<section class="k-sec on-white" id="contact" data-aimva-section="form">{form("one")}</section></div></div>')
    elif structure == "poster":  # a painted sign with the order slip pinned to it
        main = (hero("on-mark", f'{line}<div class="wrap k-pin"><div class="k-copy">{copy}{act}</div><div class="k-slip" id="contact">{form("slip")}</div></div>')
                + sec("on-white", f'<div class="wrap">{offer("cols")}</div>') + (f'<div class="k-band">{img(0)}{img(1)}</div>' if pics else "") + extra)
    elif structure == "mosaic":  # everything at once, like a shop window
        main = (hero("k-mosaic", f'<div class="on-ink m-copy">{copy}{act}</div>{img(0, first)}<div class="on-mark m-list">{offer("plain")}</div>{img(1)}')
                + extra + line + book("on-white"))
    elif structure == "index":  # what they sell is the headline, in the largest letters
        main = (hero("on-deep k-index", f'<div class="wrap"><div class="k-copy">{copy}{act}</div>{img(0, first)}{offer("giant")}</div>') + line + extra
                + (f'<div class="k-wide">{img(1)}</div>' if pics[1:] else "") + book("on-white"))
    else:  # "card": the photo fills the screen and a sign hangs over its edge
        main = (hero("k-over", f'{img(0, first)}<div class="on-mark k-sign">{copy}{act}</div>') + sec("on-white center", f'<div class="wrap">{offer("run")}</div>') + line
                + extra + f'<section class="on-ink half" id="contact" data-aimva-section="form">{img(1)}<div class="k-copy">{form("one")}</div></section>')
    main += f'<div class="k-band">{more}</div>' if more else ""
    css = f":root{{--kw:{weight};--ks:{size};--kr:{radius}}}" + _CSS
    own = " own" if b.motion == "calm" else ""
    return f'<div class="k p-{preset} s-{structure if structure != "card" else "over"}{own}">{main}</div>' + _SCRIPT, css


# The ticks become the first line of the message; anything the visitor typed stays.
_SCRIPT = """<script>(function(){var f=document.querySelector('form[data-lead]');if(!f)return;var m=f.querySelector('[name=message]'),last='';
function all(q){return [].slice.call(f.querySelectorAll(q))}
function put(){var on=all('.k-ticks .k-tick input:checked').map(function(x){var h=x.closest('.k-amt'),n=h&&h.querySelector('.k-much').value.trim();return x.value+(n?' ('+n+')':'')})
.concat(all('.k-qty').filter(function(x){return +x.querySelector('output').textContent}).map(function(x){return x.dataset.name+' x '+x.querySelector('output').textContent})),
w=f.querySelector('.k-when input:checked'),v=(on.length?f.dataset.lead+': '+on.join(', ')+'. ':'')+(w?w.closest('.k-when').dataset.lead+': '+w.value+'. ':'');
m.value=v+(last&&m.value.indexOf(last)===0?m.value.slice(last.length):m.value);last=v;wa()}
function more(q,by){var o=q.querySelector('output');o.textContent=Math.max(0,Math.min(99,+o.textContent+by));q.classList.toggle('on',+o.textContent>0);put()}
f.addEventListener('change',function(e){if(e.target.closest('.k-ticks,.k-when'))put()});
f.addEventListener('input',function(e){if(!e.target.classList.contains('k-much'))return;if(e.target.value.trim())e.target.parentNode.querySelector('.k-tick input').checked=true;put()});
f.addEventListener('click',function(e){var b=e.target.closest('[data-by]');if(b)more(b.parentNode,+b.dataset.by)});
function wa(){var w=f.querySelector('.k-wa');if(w)w.href=w.href.split('?')[0]+'?text='+encodeURIComponent(w.dataset.hi+m.value)}
m.addEventListener('input',wa);
document.addEventListener('click',function(e){var a=e.target.closest('[data-pick]');if(!a)return;var n=a.dataset.pick,t=all('.k-tick input').filter(function(x){return x.value===n})[0],q=all('.k-qty').filter(function(x){return x.dataset.name===n})[0];
if(q){if(!q.classList.contains('on'))more(q,1);return}
if(t){if(!t.checked){t.checked=true;t.dispatchEvent(new Event('change',{bubbles:true}))}}else if(m.value.indexOf(n)<0){m.value+='Asking about: '+n+'. ';wa()}})})();
(function(){var w=document.querySelector('.k-wall');if(!w||!window.HTMLDialogElement)return;var d=document.createElement('dialog');d.className='k-zoom';d.setAttribute('aria-label','Photo');
d.innerHTML='<button type="button" aria-label="Close photo">&times;</button>';var big=new Image(),from=null;document.body.appendChild(d);
function go(f){document.startViewTransition&&!matchMedia('(prefers-reduced-motion:reduce)').matches?document.startViewTransition(f):f()}
w.addEventListener('click',function(e){var b=e.target.closest('button');if(!b)return;from=b.firstChild;from.style.viewTransitionName='k-photo';
go(function(){from.style.viewTransitionName='';big.src=from.src;big.alt=from.alt;d.prepend(big);big.style.viewTransitionName='k-photo';d.showModal()})});
function shut(e){if(e)e.preventDefault();go(function(){big.style.viewTransitionName='';if(from)from.style.viewTransitionName='k-photo';d.close();setTimeout(function(){if(from)from.style.viewTransitionName=''},400)})}
d.addEventListener('click',shut);d.addEventListener('cancel',shut)})();
(function(){var k=document.querySelector('.k.own');if(!k||!window.IntersectionObserver||matchMedia('(prefers-reduced-motion:reduce)').matches)return;
k.classList.add('mv');var o=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){e.target.classList.add('go');o.unobserve(e.target)}})},{threshold:.2});
[].forEach.call(k.querySelectorAll('.k-orn,.k-wide,.t-chip,.t-box,.t-line,.k-slip,.k-mosaic,.l-giant,.k-sign,.k-fan,.k-doors,.k-tiles'),function(e){o.observe(e)})})()</script>"""

_svg = lambda w, h, body: f"url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}'%3E{body}%3C/svg%3E\")"  # noqa: E731
_TEMPLE = _svg(48, 56, "%3Cpath d='M0 0h48v5H0zM0 10h48v2H0zM24 54L4 20h40zM24 44l10-18H14z' fill-rule='evenodd'/%3E%3Ccircle cx='0' cy='40' r='4'/%3E%3Ccircle cx='48' cy='40' r='4'/%3E")
_WAVE = _svg(60, 40, "%3Cpath d='M0 20q15-22 30 0t30 0M0 34q15-22 30 0t30 0' fill='none' stroke='%23000' stroke-width='4'/%3E")
_LEAF = _svg(64, 56, "%3Cpath d='M4 28C14 8 40 6 60 28 40 50 14 48 4 28zM10 26.5h40v3H10z' fill-rule='evenodd'/%3E")
_KOLAM = _svg(56, 56, "%3Cpath d='M28 6l22 22-22 22L6 28zM28 14L14 28l14 14 14-14z' fill-rule='evenodd'/%3E%3Ccircle cx='28' cy='28' r='5'/%3E%3Ccircle cx='0' cy='28' r='4'/%3E%3Ccircle cx='56' cy='28' r='4'/%3E")
_DRIP = _svg(180, 64, "%3Cpath d='M0 0h180v18c0 9-14 9-14 0 0-8-14-8-14 0v26c0 12-18 12-18 0V26c0-9-14-9-14 0v6c0 10-16 10-16 0v-8c0-8-14-8-14 0v28c0 12-20 12-20 0V28c0-9-14-9-14 0v10c0 10-16 10-16 0V20c0-8-14-8-14 0 c0 12-14 12-14 0 0-6-12-8-12-2z'/%3E")
_SPRINKLE = _svg(120, 56, "%3Cg stroke='%23000' stroke-width='7' stroke-linecap='round'%3E%3Cpath d='M12 14l12 6M44 38l6-12M66 12h13M98 20l6 12M22 44l12-4M78 42l11 5M112 46l2-1'/%3E%3C/g%3E")
_ARCH = _svg(48, 56, "%3Cpath d='M4 56V26a20 20 0 0140 0v30h-6V26a14 14 0 00-28 0v30zM18 56V28a6 6 0 0112 0v28z'/%3E")
_PETAL = _svg(64, 56, "%3Cg transform='translate(32 28)'%3E%3Cellipse cy='-13' rx='6' ry='11'/%3E%3Cellipse cy='13' rx='6' ry='11'/%3E%3Cellipse cx='-13' rx='11' ry='6'/%3E%3Cellipse cx='13' rx='11' ry='6'/%3E%3C/g%3E%3Ccircle cx='0' cy='28' r='4'/%3E%3Ccircle cx='64' cy='28' r='4'/%3E")
_CHEVRON = _svg(44, 40, "%3Cpath d='M0 0h18l20 20-20 20H0l20-20z'/%3E")
_PLUS = _svg(48, 48, "%3Cpath d='M20 12h8v8h8v8h-8v8h-8v-8h-8v-8h8z'/%3E")
_ZIGZAG = _svg(40, 40, "%3Cpath d='M0 0h40L20 34z'/%3E")
_BEADS = _svg(150, 48, "%3Cpath d='M0 22h150v4H0z'/%3E%3Cg%3E%3Crect x='6' y='8' width='18' height='32' rx='9'/%3E%3Crect x='27' y='8' width='18' height='32' rx='9'/%3E%3Crect x='48' y='8' width='18' height='32' rx='9'/%3E%3Crect x='104' y='8' width='18' height='32' rx='9'/%3E%3C/g%3E")
_SKYLINE = _svg(260, 64, "%3Cpath d='M0 64V34h28V18h30v46h10V8h34v56h10V28l20-14 20 14v36h12V22h26v42h12V4h22v60h12V38h24v26z'/%3E")
_BRICK = _svg(64, 40, "%3Cpath d='M0 2h30v16H0zM34 2h30v16H34zM0 22h14v16H0zM18 22h30v16H18zM52 22h12v16H52z'/%3E")
_masks = {"leaf": (_LEAF, 56), "kolam": (_KOLAM, 56), "drip": (_DRIP, 64), "sprinkle": (_SPRINKLE, 56), "arch": (_ARCH, 56), "petal": (_PETAL, 56), "chevron": (_CHEVRON, 40),
          "plus": (_PLUS, 48), "zigzag": (_ZIGZAG, 40), "beads": (_BEADS, 48), "skyline": (_SKYLINE, 64), "brick": (_BRICK, 40)}
_CSS = ("""
body{background:#fff}header.top{background:#fff}.k h1,.k h2,.k h3,.k legend{font-family:var(--kd);font-weight:var(--kw);letter-spacing:-.01em;color:var(--h)}
.k,.k *{min-width:0}.k-img{display:block;width:100%;height:100%;object-fit:cover}
.on-ink,.on-deep{background:var(--ink);color:#fff;--h:#fff;--ln:rgba(255,255,255,.55);--cb:var(--mark);--co:var(--onmark);--bb:var(--mark);--bt:var(--onmark)}.on-deep{background:var(--ink2);--h:var(--mark)}
.on-mark{background:var(--mark);color:var(--onmark);--h:var(--sign);--ln:currentColor;--cb:var(--ink);--co:#fff;--bb:var(--ink);--bt:#fff}
.on-white,.k-fields,.k-slip{background:#fff;color:var(--text);--h:var(--ink);--ln:var(--ink);--cb:var(--ink);--co:#fff;--bb:var(--ink);--bt:#fff}
.k .btn{background:var(--bb);border-color:var(--bb);color:var(--bt);border-radius:var(--kr)!important}.k .btn.ghost{background:none;color:inherit;border-color:var(--ln)}
.k h1{font-size:clamp(2.7rem,calc(6.2vw*var(--ks)*var(--fit)),calc(6.4rem*var(--ks)));line-height:1;max-width:14ch}.k-where{font-weight:600;margin-bottom:16px}
.k-lede{font-size:clamp(1.12rem,1.5vw,1.3rem);max-width:36ch;margin:22px 0 32px}.k-sec{padding:clamp(64px,8vw,112px) 0}.center{text-align:center}.center h1,.center .k-lede{margin-inline:auto}
.k-copy{align-self:center;padding:72px clamp(24px,5vw,80px)}
.k form.k-form{background:none!important;border:0!important;box-shadow:none!important;padding:0!important;border-radius:0!important}
.k-ask{border:0}.k-ask legend{padding:0;line-height:1.05;font-size:clamp(2.1rem,calc(4vw*var(--ks)),calc(3.5rem*var(--ks)));margin-bottom:30px}
.k-tick{position:relative;cursor:pointer;display:block}.k-tick input{position:absolute;opacity:0;width:100%;height:100%;inset:0;cursor:pointer}
.k-tick span{display:flex;align-items:center;min-height:52px;font-weight:600;font-size:1.08rem;line-height:1.25}.k-tick input:focus-visible+span{outline:3px solid var(--cb);outline-offset:3px}
.t-chip .k-ticks{display:flex;flex-wrap:wrap;gap:12px}.t-chip span{min-height:60px;font-size:1.2rem;padding:12px 28px;border:1.5px solid var(--ln);border-radius:var(--kr)}
.t-box .k-ticks{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}.t-box span{min-height:108px;font-size:1.15rem;padding:14px 20px;border:1.5px solid var(--ln);border-radius:var(--kr)}
.t-chip input:checked+span,.t-box input:checked+span{background:var(--cb);border-color:var(--cb);color:var(--co)}
.t-line span{gap:14px;border-bottom:1.5px dashed var(--ln)}.t-line span::before{content:"";width:22px;height:22px;flex:none;border:2px solid currentColor;border-radius:5px}
.t-line input:checked+span::before{background:var(--cb) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 18 18'%3E%3Cpath d='M4 9.5l3.2 3.2L14 5.5' fill='none' stroke='COLOUR' stroke-width='2.6'/%3E%3C/svg%3E") center/18px no-repeat;border-color:var(--cb)}
.k-form.two{display:grid;grid-template-columns:minmax(0,1.15fr) minmax(320px,.85fr);column-gap:clamp(32px,6vw,88px);align-items:start;grid-template-rows:auto 1fr}
.two>*{grid-column:2}.two>.k-left{grid-column:1;grid-row:1/span 2}.two>.k-fields~*{margin-top:14px!important}
.two>.k-left{align-self:center}.k-fields{display:grid;grid-template-columns:1fr 1fr;column-gap:14px;align-content:start}.k-fields>*{grid-column:1/-1}.k-fields>.fld:nth-child(1),.k-fields>.fld:nth-child(2){grid-column:auto}
.two .k-fields,.on-ink .one .k-fields{padding:32px;border-radius:var(--kr)}.on-white .two .k-fields{border:2px solid var(--ink)}.one .k-left{margin-bottom:32px}
.half{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr)}.half>.k-img{max-height:820px;min-height:480px}.half.k-sec{padding:0}.k-hero.half{min-height:min(80vh,700px)}
.half>.k-copy:first-child{padding-left:max(20px,calc((100vw - 1180px)/2))}.half>.k-img+div{align-self:center;padding:64px max(20px,calc((100vw - 1180px)/2)) 64px clamp(24px,6vw,88px)}.half>:only-child{grid-column:1/-1;padding-inline:max(20px,calc((100vw - 1180px)/2))}
.k-list ul{list-style:none}.k-list h2{font-size:clamp(2rem,calc(3.2vw*var(--ks)),calc(2.9rem*var(--ks)));line-height:1.1;margin-bottom:28px}.k-list p{opacity:.8}
.l-big h2,.l-run h2,.l-giant h2,.l-plain h2{font:600 1.1rem var(--kb),sans-serif;letter-spacing:0;color:inherit;opacity:.8;margin-bottom:18px}
.l-big h3{font-size:clamp(1.9rem,calc(3.6vw*var(--ks)),calc(3.3rem*var(--ks)));line-height:1.25}.l-plain h3{font-size:clamp(1.6rem,calc(2.9vw*var(--ks)),calc(2.6rem*var(--ks)));line-height:1.25}
.l-cols ul{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:40px 0}.l-cols li{border-top:3px solid var(--ink);padding:18px 16px 0 0}.l-cols h3{font-size:calc(1.9rem*var(--ks));line-height:1.15}
.l-run ul{display:flex;flex-wrap:wrap;justify-content:center;gap:4px 40px}.l-run h3{font-size:clamp(1.8rem,calc(3.8vw*var(--ks)),calc(3.6rem*var(--ks)));line-height:1.2}
.l-rows li{border-top:1.5px solid var(--ink);padding:18px 0;display:flex;justify-content:space-between;gap:24px;align-items:baseline}.l-rows h3{font-size:calc(1.7rem*var(--ks))}
.l-giant h3{font-size:clamp(2.4rem,calc(8vw*var(--ks)),calc(7.4rem*var(--ks)));line-height:1.04;color:#fff}.l-giant p{margin:4px 0 14px}
.drawn svg{width:min(250px,92%);display:block;margin:0 auto}.drawn.l-cols li{text-align:center;padding:0 0 0;border:0}.drawn.l-cols h3{border-top:12px solid var(--ink);padding:16px 6px 0;color:var(--text)}
.drawn .a,.k-stock .a{fill:var(--mark)}.drawn .b,.k-stock .b{fill:var(--ink)}.drawn .w,.k-stock .w{fill:#fff}.drawn .front path,.k-stock .front path{stroke:#fff;stroke-width:3;paint-order:stroke}
.on-deep .drawn svg{display:none}.drawn.l-run svg{height:110px}.k-stock{display:grid;grid-template-columns:1fr;grid-auto-rows:minmax(0,1fr);gap:7%;padding:7%;min-height:300px}.k-stock svg{width:min(380px,96%);height:100%;margin:0 auto;border-bottom:12px solid var(--ink)}
.k-band{display:grid;grid-auto-flow:column;grid-auto-columns:minmax(0,1fr)}.k-band .k-img{height:clamp(260px,38vw,520px)}.k-wide .k-img{height:clamp(300px,52vw,680px);object-position:50% 35%}
.k-wa{margin-top:10px}.k-wa::before{content:"";width:20px;height:20px;background:#25d366;border-radius:50% 50% 50% 4px}
.k-wall{display:flex;gap:16px;overflow-x:auto;scroll-snap-type:x mandatory;padding:clamp(40px,5vw,72px) max(20px,calc((100vw - 1180px)/2));scrollbar-width:thin;scrollbar-color:var(--ink) transparent;background:#fff}
.k-wall button{flex:0 0 min(74vw,420px);aspect-ratio:3/4;padding:0;border:0;background:none;scroll-snap-align:center;cursor:zoom-in;overflow:hidden;border-radius:var(--kr)}.k-wall img{width:100%;height:100%;object-fit:cover;display:block}
.k-wall:focus-visible,.k-wall button:focus-visible{outline:3px solid var(--ink);outline-offset:3px}
.k-zoom{border:0;padding:0;background:none;max-width:none;max-height:none;margin:auto}.k-zoom::backdrop{background:rgba(0,0,0,.86)}.k-zoom img{width:auto;height:min(90vh,125vw);max-width:94vw;object-fit:contain;display:block;opacity:1}.k-zoom button{position:fixed;top:16px;right:16px;width:48px;height:48px;border-radius:50%;border:0;background:#fff;color:#111;font-size:1.7rem;line-height:1;cursor:pointer}
@media(prefers-reduced-motion:no-preference){@supports(animation-timeline:view()){.k-wall button{animation:k-near linear both;animation-timeline:view(inline)}@keyframes k-near{0%,100%{transform:scale(.92)}50%{transform:none}}}}
.k-orn{height:56px;background:var(--ink);position:relative;overflow:hidden}.k-orn::after{content:"";position:absolute;inset:0;background:var(--mark)}.k-orn.flip{transform:scaleY(-1)}
.o-temple::after{-webkit-mask:TEMPLE 50% 0 repeat-x;mask:TEMPLE 50% 0 repeat-x}.o-wave::after{-webkit-mask:WAVE 50% 8px repeat-x;mask:WAVE 50% 8px repeat-x}
.o-check{height:40px}.o-check::after{background:conic-gradient(var(--mark) 25%,transparent 0 50%,var(--mark) 0 75%,transparent 0) 0 0/40px 40px}
.o-hazard{height:28px}.o-hazard::after{background:repeating-linear-gradient(-55deg,var(--mark) 0 24px,transparent 24px 48px)}.o-rule{height:14px}.o-rule::after{top:7px}
.o-awning{height:64px;background:none}.o-awning::after{background:repeating-linear-gradient(90deg,var(--ink) 0 64px,#fff 64px 128px);
--s:radial-gradient(circle at 32px 32px,#000 31.5px,transparent 32px) 0 0/64px 64px repeat-x,linear-gradient(#000,#000) 0 0/100% 32px no-repeat;-webkit-mask:var(--s);mask:var(--s)}
.o-bunting{height:52px;background:none}.o-bunting::after{background:linear-gradient(90deg,var(--ink) 50%,var(--pop) 0) 0 0/96px 100%;-webkit-mask:conic-gradient(from -30deg at 50% 100%,#000 60deg,transparent 0) 0 0/48px 46px repeat-x;mask:conic-gradient(from -30deg at 50% 100%,#000 60deg,transparent 0) 0 0/48px 46px repeat-x}
.on-white+.o-awning,.on-white+.o-bunting,.k-hero+.o-awning,.k-hero+.o-bunting{background:#fff}
.s-ask>.k-hero h1{font-size:clamp(1.7rem,calc(2.5vw*var(--ks)),calc(2.3rem*var(--ks)));max-width:26ch;color:#fff}.s-ask>.k-hero .k-lede{margin:12px 0 48px;font-size:1.08rem}.s-ask>.k-hero legend{font-size:clamp(2.6rem,calc(6.4vw*var(--ks)),calc(6rem*var(--ks)));color:var(--mark)}
.s-stage .k-hero{padding:88px 0 72px}.s-stage h1{max-width:16ch}.s-stage .actions{justify-content:center}
.k-rail{display:grid;grid-template-columns:minmax(330px,31vw) minmax(0,1fr)}.k-stick{position:sticky;top:0;min-height:100vh;padding:36px 32px;display:flex;flex-direction:column;justify-content:center}.k-stick .brand{color:#fff;font-size:1.5rem;margin-bottom:auto}.k-stick .actions{margin-bottom:auto}.k-stick .logo{align-self:flex-start;background:#fff;padding:12px 16px;border-radius:var(--kr);max-height:92px;margin-bottom:auto}.top .logo{max-height:56px}
.k-stick .k-orn{margin:28px -32px 32px}.k-rail h1{font-size:clamp(2.4rem,calc(3.9vw*var(--ks)*var(--fit)),calc(4rem*var(--ks)))}.k-page>.k-img{height:clamp(320px,46vw,640px)}.k-page>.k-sec{padding:72px clamp(24px,5vw,72px)}.k-page .one .k-fields{max-width:560px}
.k-pin{display:grid;grid-template-columns:minmax(0,1.2fr) minmax(340px,.8fr);gap:clamp(32px,6vw,80px);align-items:start;padding-top:56px}.k-pin .k-copy{padding:16px 0 72px;align-self:center}
.s-poster h1{font-size:clamp(3rem,calc(10.6vw*var(--ks)*var(--fit)*.95),calc(9rem*var(--ks)));line-height:.9;max-width:none;text-shadow:.035em .035em 0 var(--mark),.065em .065em 0 #fff}
.k-slip{position:relative;padding:36px 32px 28px;margin-bottom:-72px;box-shadow:0 18px 40px -18px rgba(0,0,0,.4)}.k-slip::before{content:"";position:absolute;left:0;right:0;top:-9px;height:10px;background:radial-gradient(circle at 8px 0,transparent 6px,#fff 6.5px) 0 0/16px 10px}
.k-slip legend{font-size:calc(2rem*var(--ks));margin-bottom:10px}.k-slip .k-left{margin-bottom:26px}.s-poster .k-hero+.k-sec{padding-top:168px}
.k-mosaic{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:14px;padding:0 14px 14px;background:#fff}.k-mosaic>*{border-radius:var(--kr);overflow:hidden}.m-copy{grid-column:span 7;padding:clamp(32px,5vw,72px);min-height:440px;display:flex;flex-direction:column;justify-content:flex-end}
.k-mosaic>.k-img:nth-child(2){grid-column:span 5;height:clamp(300px,44vw,560px)}.m-list{grid-column:span 4;padding:clamp(28px,3.4vw,48px)}.k-mosaic>.k-img:nth-child(4){grid-column:span 8;height:clamp(260px,32vw,420px)}.m-copy:has(+.m-list){grid-column:span 8}.m-list:last-child{grid-column:span 12}.m-list{display:flex;flex-direction:column;justify-content:flex-end}.k-mosaic>.k-stock:nth-child(4),.k-page>.k-stock{grid-template-columns:1fr 1fr;gap:5%;padding:4% 6%}.k-page>.k-stock{height:auto;min-height:0;grid-auto-rows:minmax(0,240px)}.m-copy:has(+.m-list)+.m-list{grid-column:span 4}
.k-index>.wrap{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,.7fr);gap:56px;padding:72px 0 88px;align-items:center}.k-index .k-copy{padding:0}.k-index .k-list{grid-column:1/-1;border-top:2px solid var(--mark);padding-top:26px}.s-index h1{font-size:clamp(2.2rem,calc(4vw*var(--ks)*var(--fit)),calc(3.9rem*var(--ks)))}.k-index .wrap>.k-img{aspect-ratio:4/3;border-radius:var(--kr)}
.k-over{padding-bottom:88px;background:#fff}.k-over>.k-img{height:min(78vh,700px)}.k-sign{position:relative;width:min(660px,100% - 40px);margin:-240px 0 0 max(20px,calc((100vw - 1180px)/2));padding:clamp(28px,4vw,52px);border-radius:var(--kr)}.k-sign h1{font-size:clamp(2.4rem,calc(4.6vw*var(--ks)*var(--fit)),calc(4.4rem*var(--ks)))}.s-over .k-sec{padding-top:24px}
.s-over .half>.k-img{max-height:none}
.k-extra>section{background:#fff;padding:clamp(56px,7vw,96px) 0}.k-extra>.moment{background:var(--ink2)}
.k :is(h1,h2,h3,legend,.k-lede){text-wrap:balance}.s-poster h1{text-wrap:wrap}
.k-list.l-panels ul{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:14px}.l-panels li{position:relative;display:flex;flex-direction:column;min-height:clamp(170px,19vw,250px);padding:26px;border-radius:var(--kr);overflow:hidden}
.l-panels h3{font-size:clamp(1.7rem,calc(2.7vw*var(--ks)),calc(2.5rem*var(--ks)));line-height:1.08;margin-top:auto}.l-panels p{margin-top:8px}.l-panels a{align-self:flex-start;margin-top:12px;padding:6px 0;font-weight:600;color:inherit;text-underline-offset:4px}.l-panels a::after{content:"";position:absolute;inset:0}.l-panels a:focus-visible{outline:3px solid currentColor;outline-offset:4px}
.l-run ul{gap:6px 0}.l-run li{position:relative;padding:0 clamp(18px,2.4vw,34px)}.l-run li:not(:last-child)::after{content:"";position:absolute;right:-5px;top:calc(50% - 5px);width:10px;height:10px;border-radius:50%;background:var(--mark)}
.k-index>.wrap{grid-template-columns:minmax(0,1fr) minmax(0,1fr)}
body:has(.k) header.top .brand{font-size:clamp(1.35rem,calc(2vw*var(--ks)),calc(1.9rem*var(--ks)));font-weight:var(--kw);line-height:1.1}
body:has(.k)>footer .foot{padding:clamp(48px,7vw,96px) 0 clamp(40px,5vw,64px);align-items:end}body:has(.k)>footer .brand{font-size:clamp(2.6rem,calc(8vw*var(--ks)),calc(7rem*var(--ks)));font-weight:var(--kw);line-height:.95;overflow-wrap:anywhere;text-wrap:balance;max-width:100%}
@media(max-width:900px){.l-run ul{display:block}.l-run li{padding:14px 0}.l-run li:not(:last-child)::after{display:none}.l-run li+li{border-top:3px solid var(--mark)}.l-panels li:last-child:nth-child(odd){grid-column:1/-1}.k-list.l-panels ul{grid-template-columns:1fr 1fr;gap:10px}.l-panels li{min-height:150px;padding:18px}.l-panels h3{font-size:calc(1.45rem*var(--ks));overflow-wrap:anywhere}}
@media(max-width:900px){body:has(.k)>footer .foot{padding-bottom:110px}}
.k-when{border:0;margin-top:34px}.k .k-when legend{font:600 1.08rem/1.3 var(--kb),sans-serif!important;letter-spacing:0;color:inherit!important;margin-bottom:12px;text-transform:none!important}.k-when>div{display:flex;flex-wrap:wrap;gap:10px}
.k-when label{position:relative;cursor:pointer}.k-when input{position:absolute;inset:0;width:100%;height:100%;opacity:0;cursor:pointer}.k-when span{display:flex;align-items:center;min-height:46px;padding:8px 18px;border:1.5px solid var(--ln);border-radius:var(--kr);font-weight:600}
.k-when input:checked+span{background:var(--cb);border-color:var(--cb);color:var(--co)}.k-when input:focus-visible+span{outline:3px solid var(--cb);outline-offset:3px}
.k-ticks.k-pad{display:block}.k .k-qty>span{border:0;display:block;min-height:0}.k .k-qty>span::before{content:none}.k-qty{display:grid;grid-template-columns:minmax(0,1fr) 46px 44px 46px;align-items:center;min-height:66px;border-bottom:1.5px dashed var(--ln);font-weight:600;font-size:1.15rem}.k-qty output{text-align:center;font-variant-numeric:tabular-nums;font-size:1.3rem;opacity:.6}.k-qty.on output{opacity:1}
.k-qty button{width:46px;height:46px;border-radius:50%;border:1.5px solid var(--ln);background:none;color:inherit;font:600 1.4rem/1 var(--kb),sans-serif;cursor:pointer}.k-qty button:last-child,.k-qty.on button{background:var(--cb);border-color:var(--cb);color:var(--co)}.k-qty button:focus-visible,.k-much:focus-visible{outline:3px solid var(--cb);outline-offset:3px}
.k-amt{display:grid;grid-template-columns:minmax(0,1fr) minmax(96px,150px);gap:16px;align-items:center;border-bottom:1.5px dashed var(--ln)}.k-amt .k-tick span{border:0;min-height:62px}.k-much{width:100%;min-height:44px;font:inherit;font-weight:600;background:none;color:inherit;border:0;border-bottom:2px solid currentColor;padding:6px 2px;border-radius:0}.k-much::placeholder{color:inherit;opacity:.75;font-weight:400}
.k-facts .wrap{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,330px),1fr));gap:clamp(32px,6vw,88px);align-items:start}.k-facts h2{font-size:clamp(2rem,calc(4vw*var(--ks)),calc(3.6rem*var(--ks)));line-height:1.08}.k-facts p{font-size:1.15rem;margin-top:20px;max-width:46ch}
.k-facts dl>div{display:grid;grid-template-columns:minmax(0,.7fr) minmax(0,1.3fr);gap:20px;padding:16px 0;border-top:1.5px solid var(--ln)}.k-facts dt{font-weight:600;opacity:.8}.k-facts dd{font-weight:600;font-size:1.12rem;overflow-wrap:anywhere}.k-facts a{text-underline-offset:4px}.k-facts .k-price{align-items:baseline}.k-facts .k-price dd{font:var(--kw) clamp(1.9rem,calc(3.2vw*var(--ks)),calc(2.9rem*var(--ks)))/1.1 var(--kd);color:var(--h)}
.l-panels li.has-pic{background:var(--ink2);min-height:clamp(260px,27vw,340px)}.l-panels li>img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}.l-panels li.has-pic::before{content:"";position:absolute;inset:0;z-index:1;background:linear-gradient(to top,color-mix(in srgb,var(--ink2) 96%,transparent) 42%,transparent 86%)}.l-panels li.has-pic>:is(h3,p,a){position:relative;z-index:2}.l-panels li.has-pic>a{position:static}.l-panels li.has-pic>a::after{z-index:3}.l-panels .has-pic{--h:#fff}
.l-rows li{align-items:center}.l-rows li>img{width:104px;height:104px;object-fit:cover;border-radius:50%;flex:none}.l-rows h3{flex:1 1 auto}.l-rows p{flex:0 1 40%}.k .k-side .l-rows li:has(p) h3{font-size:clamp(1.5rem,calc(2.5vw*var(--ks)),calc(2.2rem*var(--ks)))}.l-big li+li,.l-plain li+li{margin-top:14px}.l-big p,.l-plain p{max-width:38ch}
.l-trio h2{font:600 1.1rem var(--kb),sans-serif;letter-spacing:0;color:inherit;opacity:.8;margin-bottom:26px}.l-trio ul{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr))}.l-trio li{padding:4px clamp(16px,2.4vw,34px)}.l-trio li+li{border-left:3px solid var(--mark)}.l-trio h3{font-size:clamp(1.6rem,calc(2.8vw*var(--ks)),calc(2.6rem*var(--ks)));line-height:1.12}.l-trio p{margin:10px auto 0;max-width:28ch}
.k-tile p{opacity:.85;margin-top:-18px}.k-tile span{margin-top:auto}
.k-tick span,.k .btn{transition:background-color .18s,color .18s,transform .18s}.k-tick input:active+span,.k .btn:active{transform:scale(.97)}
.own .am-in,.own .am-hero>*{opacity:1!important;transform:none!important;animation:none!important;transition:none!important}
.mv .k-wide{overflow:hidden}
.s-split.mv .k-orn::after{clip-path:inset(0 100% 0 0)}.s-split.mv .k-orn.go::after{clip-path:inset(0);transition:clip-path 1.5s cubic-bezier(.3,0,.2,1)}
.s-stage.mv .k-wide .k-img{clip-path:inset(0 32%);transform:scale(1.12)}.s-stage.mv .k-wide.go .k-img{clip-path:inset(0);transform:none;transition:clip-path 1.2s cubic-bezier(.3,0,.1,1),transform 1.6s cubic-bezier(.2,.7,.2,1)}
.s-ask.mv .k-tick{opacity:0;transform:translateY(18px)}.s-ask.mv .go .k-tick{opacity:1;transform:none;transition:opacity .35s,transform .45s cubic-bezier(.2,.8,.2,1);transition-delay:calc(var(--i)*70ms + .15s)}
.s-poster.mv .k-slip{transform:translateY(-36px) rotate(-3deg);transform-origin:50% 0;opacity:0}.s-poster.mv .k-slip.go{transform:none;opacity:1;transition:transform .8s cubic-bezier(.3,1.5,.5,1) .2s,opacity .25s .2s}
.s-mosaic.mv .k-mosaic>*{opacity:0;transform:scale(.94)}.s-mosaic.mv .k-mosaic.go>*{opacity:1;transform:none;transition:opacity .45s,transform .6s cubic-bezier(.2,.8,.2,1);transition-delay:calc(var(--i)*110ms)}
.s-index.mv .l-giant li{overflow:hidden;padding-bottom:.6rem;margin-bottom:-.6rem}.s-index.mv .l-giant h3{transform:translateY(115%)}.s-index.mv .l-giant.go h3{transform:none;transition:transform .7s cubic-bezier(.2,.8,.2,1);transition-delay:calc(var(--i)*90ms)}
.s-over.mv .k-sign{transform:rotate(-5deg);transform-origin:0 0}.s-over.mv .k-sign.go{animation:k-hang 1.4s ease-out both}@keyframes k-hang{0%{transform:rotate(-5deg)}35%{transform:rotate(2.4deg)}65%{transform:rotate(-1deg)}100%{transform:none}}
@supports(animation-timeline:view()){.s-rail.mv .k-page>img.k-img{animation:k-drift linear both;animation-timeline:view()}@keyframes k-drift{from{object-position:50% 0}to{object-position:50% 100%}}}
.mv :is(.k-tick,.l-giant li,.k-mosaic>*):nth-child(2){--i:1}.mv :is(.k-tick,.l-giant li,.k-mosaic>*):nth-child(3){--i:2}.mv :is(.k-tick,.l-giant li,.k-mosaic>*):nth-child(4){--i:3}.mv :is(.k-tick,.l-giant li,.k-mosaic>*):nth-child(5){--i:4}.mv :is(.k-tick,.l-giant li,.k-mosaic>*):nth-child(6){--i:5}.mv :is(.k-tick,.l-giant li,.k-mosaic>*):nth-child(7){--i:6}.mv :is(.k-tick,.l-giant li,.k-mosaic>*):nth-child(8){--i:7}
.mv :is(.k-door,.k-tile):nth-of-type(2){--i:1}.mv :is(.k-door,.k-tile):nth-of-type(3){--i:2}.mv :is(.k-door,.k-tile):nth-of-type(4){--i:3}.mv :is(.k-door,.k-tile):nth-of-type(n+5){--i:4}
.k{--i:0}
.k-cover{position:sticky;top:0;height:calc(100vh - 100px);height:calc(100svh - 100px);min-height:520px;max-height:1000px;display:flex;align-items:flex-end;background:var(--ink2)}.k-cover>.k-img{position:absolute;inset:0;object-position:50% 45%}
.k-foot{position:relative;width:100%;padding:170px 0 clamp(36px,6vh,72px);--h:#fff;background:none}.k-foot::before{content:"";position:absolute;inset:0;background:radial-gradient(78% 135% at 0 100%,color-mix(in srgb,var(--ink2) 90%,transparent) 58%,transparent);-webkit-mask:linear-gradient(to top,#000 calc(100% - 170px),transparent);mask:linear-gradient(to top,#000 calc(100% - 170px),transparent)}.k-foot>.wrap{position:relative}.k-foot .k-lede{margin:16px 0 26px}.k-foot h1{max-width:min(15ch,58vw)}
.k-over-it{position:relative;z-index:1;background:#fff}.k-side .k-list{display:grid;grid-template-columns:minmax(0,.7fr) minmax(0,1.3fr);gap:clamp(24px,6vw,88px)}.k-side .l-rows h3{font-size:clamp(1.8rem,calc(3.4vw*var(--ks)),calc(3rem*var(--ks)))}
.s-fan .k-hero{padding:88px 0 0;overflow:hidden}.s-fan .actions{justify-content:center}.s-fan h1{max-width:18ch}
.k-fan{display:flex;justify-content:center;padding:64px 0 0;margin-bottom:-56px}.k-card{flex:0 0 clamp(150px,23vw,310px);aspect-ratio:3/4;margin:0 -1.1vw;border-radius:max(var(--kr),10px);overflow:hidden;border:6px solid #fff;background:#fff;z-index:calc(5 - var(--d));transform-origin:50% 130%;transform:rotate(calc(var(--n)*7deg)) translateY(calc(var(--d)*6px))}
.k-card>*{width:100%;height:100%;object-fit:cover;display:block}.k-card>.on-mark{display:grid;align-content:space-evenly}.k-card .k-stock{display:flex;align-items:center;padding:0 7% 22%;min-height:0}.k-card .k-stock svg{height:auto;width:100%;border-bottom-width:8px}
.s-fan.mv .k-card{transform:rotate(0) translateX(calc(var(--n)*-92%))}.s-fan.mv .go .k-card{transform:rotate(calc(var(--n)*7deg)) translateY(calc(var(--d)*6px));transition:transform 1s cubic-bezier(.2,.9,.2,1) .15s}
.k-lobby{padding:72px 0 56px}.k-lobby .wrap{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);column-gap:56px;align-items:end}.k-lobby h1{grid-column:1;grid-row:2/span 3;max-width:13ch}.k-lobby .k-where{grid-column:1/-1;grid-row:1}.k-lobby .k-lede{margin:0 0 24px}.k-lobby .k-lede,.k-lobby .actions{grid-column:2}
.k-doors{display:flex;height:clamp(440px,64vh,600px)}.k-doors>.k-img{flex:3 1 0;width:0}
.k-door{position:relative;flex:1 1 0;min-width:84px;cursor:pointer;overflow:hidden;transition:flex-grow .55s cubic-bezier(.3,.8,.2,1);display:flex;flex-direction:column;justify-content:flex-end;align-items:flex-start;padding:28px}.k-door input{position:absolute;opacity:0;inset:0;width:100%;height:100%;cursor:pointer}
.k-door h3{writing-mode:vertical-rl;transform:rotate(180deg);font-size:clamp(1.5rem,calc(2.3vw*var(--ks)),calc(2.2rem*var(--ks)));line-height:1.1;white-space:nowrap}.k-in{display:none;position:relative;width:100%}.k-in svg{width:min(260px,80%);margin:0 0 26px;display:block}
.k-door:has(input:checked){flex-grow:3.6;cursor:default}.k-door:has(input:checked) h3{writing-mode:horizontal-tb;transform:none;white-space:normal;font-size:clamp(2.1rem,calc(4vw*var(--ks)),calc(3.7rem*var(--ks)));margin-bottom:20px}.k-door:has(input:checked) .k-in{display:block}.k-door:has(input:focus-visible){outline:4px solid var(--cb);outline-offset:-8px}
.k-in .a{fill:var(--cb)}.k-in .b{fill:currentColor}.k-in .w{fill:var(--fill,#fff)}.on-ink .k-in,.on-deep .k-in{--fill:var(--ink)}.k-in p{margin-bottom:18px;max-width:34ch}
.s-doors.mv .k-door{clip-path:inset(100% 0 0)}.s-doors.mv .go .k-door{clip-path:inset(0);transition:clip-path .7s cubic-bezier(.3,.8,.2,1),flex-grow .55s cubic-bezier(.3,.8,.2,1);transition-delay:calc(var(--i)*90ms),0s}
.s-counter .k-sign-front .k-copy{padding-bottom:150px}.k-tiles{position:relative;z-index:1;margin-top:-92px;margin-bottom:clamp(56px,7vw,96px);display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));background:#fff;border-radius:var(--kr);box-shadow:0 22px 50px -26px rgba(0,0,0,.45);overflow:hidden}
.k-tile{display:flex;flex-direction:column;justify-content:space-between;gap:34px;min-height:184px;padding:26px 26px 22px;color:var(--text);text-decoration:none;box-shadow:0 0 0 .75px color-mix(in srgb,var(--ink) 35%,transparent);transition:background-color .18s,color .18s}.k-tile h3{--h:var(--ink);font-size:calc(1.85rem*var(--ks));line-height:1.12}.k-tile span{font-weight:600;text-decoration:underline;text-underline-offset:4px}
.k-tile:hover,.k-tile:focus-visible{background:var(--mark);color:var(--onmark)}.k-tile:is(:hover,:focus-visible) h3{color:inherit}.k-tile:focus-visible{outline:3px solid var(--ink);outline-offset:-5px}.k-tile svg{width:min(190px,90%)}.k-tile .a{fill:var(--mark)}.k-tile .b{fill:var(--ink)}.k-tile .w{fill:#fff}.k-tile:is(:hover,:focus-visible) .a{fill:#fff}
.s-counter.mv .k-tile{opacity:0;transform:translateY(40px)}.s-counter.mv .go .k-tile{opacity:1;transform:none;transition:opacity .35s,transform .55s cubic-bezier(.2,.8,.2,1),background-color .18s,color .18s;transition-delay:calc(var(--i)*80ms),calc(var(--i)*80ms),0s,0s}
@media(max-width:900px){.k-cover{height:calc(100svh - 84px)}.k-cover>.k-img{inset:0 0 auto;height:72%}.k-foot h1{max-width:none}.k-foot::before{background:linear-gradient(to top,var(--ink2) 55%,color-mix(in srgb,var(--ink2) 86%,transparent) calc(100% - 170px),transparent)}.k-side .k-list,.k-lobby .wrap{grid-template-columns:minmax(0,1fr)}.k-lobby h1,.k-lobby .k-lede,.k-lobby .actions{grid-column:1;grid-row:auto}.k-lobby{padding:48px 0 40px}.k-lobby .k-lede{margin:18px 0 24px}
.k-doors{flex-direction:column;height:auto}.k-doors>.k-img{flex:none;width:100%;height:56vw}.k-door{flex:none;padding:20px;min-height:72px;justify-content:center}.k-door h3{writing-mode:horizontal-tb;transform:none}.k-door:has(input:checked){padding:34px 20px 30px}
.s-fan .k-hero{padding-top:56px}.k-fan{padding-top:44px;margin-bottom:-24px}.k-card{flex-basis:31vw;margin:0 -2.4vw;border-width:4px}.s-counter .k-sign-front .k-copy{padding-bottom:110px!important}.k-tiles{margin-top:-72px;grid-template-columns:1fr 1fr}.k-tile{min-height:132px;padding:18px;gap:20px}.k-tile h3{font-size:calc(1.4rem*var(--ks));overflow-wrap:anywhere}}
@media(min-width:901px){body:has(.k-rail) header.top{display:none}}
/* the top of the page belongs to the layout: over the photo, on the shop's colour, or centred like a sign */
body:has(.s-cover) header.top:not(:has(.logo)){position:absolute;inset:0 0 auto;z-index:5;background:linear-gradient(color-mix(in srgb,var(--ink2) 88%,transparent),color-mix(in srgb,var(--ink2) 62%,transparent) 55%,transparent)}
body:has(.s-ask,.s-fan,.s-index) header.top:not(:has(.logo)){background:none;position:absolute;inset:0 0 auto;z-index:5}body:has(.s-ask,.s-fan,.s-index) header.top:not(:has(.logo))+main .k-hero{padding-top:clamp(120px,11vw,164px)}
body:has(.s-cover,.s-ask,.s-fan,.s-index) header.top:not(:has(.logo)) .brand{color:#fff}body:has(.s-cover,.s-ask,.s-fan,.s-index) header.top:not(:has(.logo)) .btn{background:var(--mark);border-color:var(--mark);color:var(--onmark)}
body:has(.s-cover) header.top:not(:has(.logo))+main .k-cover{height:100vh;height:100svh}
@media(min-width:901px){body:has(.s-stage,.s-doors) header.top:not(:has(.logo)) .wrap{display:grid;grid-template-columns:1fr auto 1fr}body:has(.s-stage,.s-doors) header.top:not(:has(.logo)) .brand{grid-column:2;font-size:clamp(1.7rem,calc(3vw*var(--ks)),calc(2.8rem*var(--ks)))}body:has(.s-stage,.s-doors) header.top:not(:has(.logo)) .btn{justify-self:end}}
/* the slip you fill in looks like that trade's paper */
:is(.p-food,.p-shop,.p-bakery,.p-fashion,.p-beauty) .k-fields .fld :is(input,textarea){border-width:0 0 2px;border-radius:0;background:none;padding-inline:2px}
.p-education .k-form:not(.slip,.one) .k-fields,.p-education .on-ink .one .k-fields{background:linear-gradient(90deg,transparent 20px,color-mix(in srgb,var(--pop) 60%,transparent) 20px 22px,transparent 22px),repeating-linear-gradient(#fff 0 33px,color-mix(in srgb,var(--ink) 14%,#fff) 33px 34px)}.p-education .k-form:not(.slip,.one) .k-fields,.p-education .on-ink .one .k-fields{padding-left:44px}
.p-repairs .k-form:not(.slip) .k-fields{border:0 solid!important;border-top-width:14px!important;border-image:repeating-linear-gradient(-55deg,var(--mark) 0 14px,var(--ink2) 14px 28px) 14}
:is(.p-food,.p-shop) .k-form:not(.slip,.one) .k-fields,:is(.p-food,.p-shop) .on-ink .one .k-fields{border:0;border-radius:0;padding-bottom:44px;-webkit-mask:linear-gradient(#000 0 0) 0 0/100% calc(100% - 10px) no-repeat,conic-gradient(from 135deg at 50% 0,#000 90deg,transparent 0) 50% 100%/20px 11px repeat-x;mask:linear-gradient(#000 0 0) 0 0/100% calc(100% - 10px) no-repeat,conic-gradient(from 135deg at 50% 0,#000 90deg,transparent 0) 50% 100%/20px 11px repeat-x}
@media(max-width:900px){.l-trio ul{display:block}.l-trio li{padding:18px 0}.l-trio li+li{border-left:0;border-top:3px solid var(--mark)}.l-rows li{flex-wrap:wrap;gap:6px 18px}.l-rows li>img{width:76px;height:76px}.l-rows p{flex:1 0 100%}.l-panels li.has-pic{min-height:270px}.l-panels li.has-pic::before{background:linear-gradient(to top,color-mix(in srgb,var(--ink2) 96%,transparent) 60%,transparent 92%)}.k-facts dl>div{gap:12px}.k-tile p{margin-top:-10px}}
@media(max-width:480px){.k-fields>.fld:nth-child(n){grid-column:1/-1}}
@media(max-width:900px){.k-mosaic>.k-stock:nth-child(n){height:auto;min-height:0;grid-auto-rows:minmax(0,150px)}.top .wrap{gap:16px;padding:14px 0}.top .logo{max-width:44vw;max-height:52px;object-fit:contain;object-position:left}.top .logo{min-width:0;flex:0 1 auto}.top .btn{flex:none;min-height:44px;padding:8px 14px;font-size:.95rem;white-space:nowrap}.half,.k-rail,.k-pin,.k-index>.wrap,.k-form.two{grid-template-columns:minmax(0,1fr)}.two>*,.two>.k-left{grid-column:1;grid-row:auto}.two .k-left{margin-bottom:32px}.k-form.two{grid-template-rows:none}
.half>.k-img{min-height:0;height:auto;aspect-ratio:1}.half>.k-stock{aspect-ratio:auto}.k-hero.half>.k-img{order:-1}.k .half>.k-copy,.k .half>.k-img+div{padding:44px 20px 52px}.two .k-fields,.on-ink .one .k-fields{padding:24px 20px}
.k-stick{position:static;min-height:0;padding:12px 20px 44px}.k-stick .brand,.k-stick .logo{display:none}.k-stick .k-orn{margin:0 -20px 28px}.k-page>.k-sec{padding:52px 20px}.k-pin{padding-top:28px}.k-pin .k-copy{padding:8px 0}.k-slip{padding:30px 22px 22px}.s-poster h1{font-size:max(2.7rem,calc(17vw*var(--ks)*var(--fit)*.95))}
.k-mosaic>*,.k-mosaic>.k-img:nth-child(n),.m-copy:has(+.m-list),.m-list:last-child{grid-column:1/-1!important}.m-copy{min-height:0}.k-sign{margin:-72px auto 0}.k-over{padding-bottom:56px}.k-over>.k-img{height:58vh}.k-index>.wrap{gap:32px;padding:44px 0 56px}.t-box .k-ticks{grid-template-columns:1fr 1fr}.t-box span{min-height:72px;padding:12px 14px}.l-cols.drawn ul{grid-template-columns:1fr 1fr}}
""" + "".join(f".o-{n}{{height:{h}px}}.o-{n}::after{{-webkit-mask:{m} 50% 0 repeat-x;mask:{m} 50% 0 repeat-x}}" for n, (m, h) in _masks.items()) + """
.o-drip{background:none}.o-drip::after{background:var(--ink)}.o-lanes{height:44px}.o-lanes::after{background:repeating-linear-gradient(var(--mark) 0 4px,transparent 4px 13px);top:7px}
.o-ruled{height:52px}.o-ruled::after{background:linear-gradient(90deg,transparent 88px,var(--mark) 88px 92px,transparent 92px),repeating-linear-gradient(transparent 0 11px,var(--mark) 11px 13px)}
.t-box .k-ticks:has(>:nth-child(4):last-child){grid-template-columns:1fr 1fr}
.p-food .k-index .wrap>.k-img{aspect-ratio:1;border-radius:50%}.p-food .l-rows li{border-top-style:dotted;border-top-width:3px}
.p-bakery .o-bunting::after{background-image:linear-gradient(90deg,var(--ink) 50%,var(--mark) 0)}.p-bakery .t-chip span{border:3px dotted var(--ln)}.p-bakery .t-chip input:checked+span{border-style:solid;border-color:var(--cb)}.p-bakery .k-index .wrap>.k-img{border-radius:44px}
.p-beauty .k-index .wrap>.k-img{aspect-ratio:3/4;border-radius:999px 999px 0 0}.p-beauty .k-tick span{border-radius:99px}.p-beauty .t-line .k-tick span{border-radius:0}
.p-fitness :is(h1,h3,legend,.l-cols h2,.l-rows h2){text-transform:uppercase}.p-fitness .t-box span{transform:skewX(-9deg)}
.p-clinic .k-form .k-fields{border-top:14px solid var(--mark)}.p-clinic .on-mark .k-form .k-fields{border-top-color:var(--ink)}.p-clinic .k-form.slip .k-fields,.p-clinic .on-white .k-form.one .k-fields{border:0}
.p-education .k-ticks{counter-reset:q}.p-education .k-tick{counter-increment:q}.p-education .k-tick span{gap:14px}
.p-education .k-tick span::before{content:counter(q,upper-alpha);width:36px;height:36px;flex:none;border:2px solid currentColor;border-radius:50%;display:grid;place-items:center;font-size:1rem}
.p-education .k-tick input:checked+span::before{background:currentColor;border-color:currentColor}.p-education .t-line input:checked+span::before{background:var(--cb);border-color:var(--cb);color:var(--cb)}
.p-realestate .t-box span{border:0;border-radius:0;min-height:136px;padding:52px 14px 14px;justify-content:center;text-align:center;background:color-mix(in srgb,var(--ln) 24%,transparent);clip-path:polygon(50% 0,100% 34%,100% 100%,0 100%,0 34%)}
.p-realestate .on-ink .t-box span{background:rgba(0,0,0,.26)}.p-realestate .k-hero .t-box input:checked+span,.p-realestate .on-ink .t-box input:checked+span,.p-realestate .t-box input:checked+span{background:var(--cb)}.p-realestate .t-box .k-tick:has(:focus-visible){outline:3px solid var(--cb);outline-offset:3px}
@media(min-width:901px){.p-beauty .half>.k-img{align-self:end;justify-self:center;width:82%;height:calc(100% - 64px);max-height:none;border-radius:999px 999px 0 0}}
@media(max-width:900px){.p-realestate .t-box span{min-height:112px;padding:42px 10px 10px}}
""").replace("TEMPLE", _TEMPLE).replace("WAVE", _WAVE).replace("COLOUR", "%23fff")
