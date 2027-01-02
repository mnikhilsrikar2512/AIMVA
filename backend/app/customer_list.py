"""The owner's own customer list (Excel or CSV) brought into Leads.

Nobody is messaged or called because of it, and it changes no number: these people didn't ask through AIMVA, so they are
not new leads, sales or "ready" ones. They can be found, sent an offer, and when one asks again the owner sees it.
"""
import csv
import io
import re
import uuid
import zipfile
from datetime import datetime

from fastapi import HTTPException
from lxml import etree
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import consent, lead_reply, opt_out
from .models import Lead, LeadEvent, User
from .services import one_phone

SOURCE = "import"
# The list doesn't say when each person first came, so they are dated before AIMVA: outside every "last 30 days" count
# and below the newest leads. Screens and files show no date for them.
BEFORE_AIMVA = datetime(2000, 1, 1)
MAX_BYTES, MAX_ROWS, MAX_UNZIPPED = 5_000_000, 5000, 60_000_000
NOTICE = "Brought in from the business's own customer list. The business is responsible for having their agreement."
UNREADABLE = "We couldn't read that file. Save it as Excel (.xlsx) or CSV and try again."

_HEAD = {
    "phone": re.compile(r"phone|mobile|whats ?app|\bcell\b|\btel\b|contact (?:no|num)|\bmob\b|फ़?ोन|मोबाइल", re.I),
    "email": re.compile(r"e-?mail", re.I),
    "first": re.compile(r"first ?name", re.I),
    "last": re.compile(r"last ?name|surname", re.I),
    "name": re.compile(r"^(?:full |customer'?s? |client'?s? |guest |patient |contact )?name\b|^customer$|^client$|नाम", re.I),
    "note": re.compile(r"note|remark|comment|requirement|interested in", re.I),
}
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _xlsx(data: bytes) -> list:
    """The first sheet's cells as text. shortcut: reads values only (no dates or formulas), which names and numbers don't need."""
    z = zipfile.ZipFile(io.BytesIO(data))
    sheets = sorted((n for n in z.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)), key=lambda n: int(re.sub(r"\D", "", n)))
    parts = [n for n in ("xl/sharedStrings.xml", *sheets[:1]) if n in z.namelist()]
    if not sheets or sum(z.getinfo(n).file_size for n in parts) > MAX_UNZIPPED:
        raise ValueError("no sheet, or too big")
    tree = lambda n: etree.fromstring(z.read(n), etree.XMLParser(resolve_entities=False, no_network=True))  # noqa: E731
    text = lambda el: "".join(t.text or "" for t in el.iter(_NS + "t"))  # noqa: E731
    shared = [text(si) for si in tree(parts[0]).iter(_NS + "si")] if parts[0] != sheets[0] else []
    rows = []
    for r in tree(sheets[0]).iter(_NS + "row"):
        row = {}
        for i, c in enumerate(r.iter(_NS + "c")):
            col = 0
            for ch in re.sub(r"[^A-Z]", "", c.get("r") or ""):
                col = col * 26 + ord(ch) - 64
            v = c.findtext(_NS + "v") or ""
            kind = c.get("t")
            if kind == "s":
                v = shared[int(v)]
            elif kind == "inlineStr":
                v = text(c)
            elif kind is None and re.fullmatch(r"[\d.]+(?:E\+?\d+)?", v) and float(v).is_integer():
                v = str(int(float(v)))  # Excel keeps 9848022338 as 9.848022338E9
            if col <= 200:
                row[col - 1 if col else i] = v
        rows.append([row.get(i, "") for i in range(max(row, default=-1) + 1)])
        if len(rows) > MAX_ROWS + 10:
            break
    return rows


def _csv(data: bytes) -> list:
    if b"\x00" in data[:4096] and data[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        raise ValueError("not text")
    for enc in ("utf-16",) if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252", "latin-1"):
        try:
            text = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError("unknown letters")
    first = "\n".join(text.splitlines()[:5])
    return list(csv.reader(io.StringIO(text), delimiter=max(",;\t|", key=first.count)))


def _phone(cell: str) -> str:
    p = one_phone(cell.strip())
    return p if re.fullmatch(r"[+()\d\s.\-]+", p) and 8 <= len(re.sub(r"\D", "", p)) <= 15 else ""


def people(data: bytes) -> tuple:
    """([{name, phone, email, note}], rows with no phone or email). Finds the columns by their titles, else by what is in them."""
    try:
        rows = _xlsx(data) if data[:2] == b"PK" else _csv(data)
    except Exception:  # noqa: BLE001  (a broken or odd file, whatever the reason: say what to do instead)
        raise HTTPException(400, UNREADABLE)
    rows = [[" ".join(str(c).split()) for c in r] for r in rows]
    rows = [r for r in rows if any(r)]
    col, start = {}, 0
    for i, r in enumerate(rows[:6]):  # a title line may sit above the column names
        found = {}
        for j, c in enumerate(r):
            key = next((k for k, rx in _HEAD.items() if len(c) <= 40 and rx.search(c)), None)
            if key and not _EMAIL.search(c):
                found.setdefault(key, []).append(j)
        if "phone" in found or "email" in found or len(found) > 1:
            col, start = found, i + 1
            break
    body = rows[start:]
    if len(body) > MAX_ROWS:
        raise HTTPException(400, f"That list has more than {MAX_ROWS:,} people. Split it into smaller files.")
    width = max((len(r) for r in body), default=0)
    cell = lambda r, j: r[j] if j is not None and j < len(r) else ""  # noqa: E731
    fits = lambda j, test: sum(bool(test(cell(r, j))) for r in body)  # noqa: E731
    best = lambda cols, test: max(cols, key=lambda j: fits(j, test), default=None)  # noqa: E731
    # Without a title, only a full mobile number counts: a date or an amount has 8 digits too.
    full = lambda c: _phone(c) and len(re.sub(r"\D", "", c)) >= 10  # noqa: E731
    phone = best(col["phone"], _phone) if "phone" in col else best(range(width), full)
    email = best(col.get("email") or range(width), _EMAIL.fullmatch)
    if phone is not None and not fits(phone, _phone):
        phone = None
    if email is not None and not fits(email, _EMAIL.fullmatch):
        email = None
    if phone is None and email is None:
        raise HTTPException(400, "We couldn't find a phone number or email column in that file.")
    first, last = (col.get(k, [None])[0] for k in ("first", "last"))
    name = col["name"][0] if "name" in col else None
    if name is None and first is None and not col:
        name = best([j for j in range(width) if j not in (phone, email)], lambda c: re.search(r"[^\W\d]{2}", c))
    out, unreachable = [], 0
    for r in body:
        p, e = _phone(cell(r, phone)), cell(r, email).lower()
        e = e if _EMAIL.fullmatch(e) and len(e) <= 255 else ""
        if not (p or e):
            unreachable += 1
            continue
        out.append({"name": (cell(r, name) or f"{cell(r, first)} {cell(r, last)}".strip())[:160], "phone": p[:40], "email": e,
                    "note": cell(r, col.get("note", [None])[0])[:1000]})
    return out, unreachable


def bring_in(db: Session, user: User, data: bytes, bought: bool, save: bool) -> dict:
    """What is in the file, and with `save` the new people added. Someone already in Leads is left exactly as they are."""
    rows, unreachable = people(data)
    seen, mails = set(), set()
    for p, e in db.execute(select(Lead.phone, Lead.email).where(Lead.user_id == user.id)):
        seen |= lead_reply._contacts(p) if p else set()
        mails.add(e.lower())
    mails.discard("")
    had, had_mail, new, already, repeated = frozenset(seen), frozenset(mails), [], 0, 0
    for r in rows:
        numbers = lead_reply._contacts(r["phone"]) if r["phone"] else set()
        if numbers & had or r["email"] in had_mail:
            already += 1
        elif numbers & seen or r["email"] in mails:
            repeated += 1
        else:
            new.append(r)
            seen |= numbers
            if r["email"]:
                mails.add(r["email"])
    out = {"new": len(new), "already": already, "repeated": repeated, "unreachable": unreachable,
           "sample": [{k: r[k] for k in ("name", "phone", "email")} for r in new[:3]], "batch": ""}
    if not save or not new:
        return out
    out["batch"] = batch = uuid.uuid4().hex[:12]
    stage = "won" if bought else "contacted"
    leads = [Lead(user_id=user.id, name=r["name"], phone=r["phone"], email=r["email"], message=r["note"], source=SOURCE, stage=stage,
                  created_at=BEFORE_AIMVA, synced={"import": {"batch": batch, "stage": stage}}) for r in new]
    for l in leads:
        opt_out.mark_new_lead(db, l)  # a number that said STOP stays stopped
    db.add_all(leads)
    db.flush()
    for l in leads:
        consent.record(db, l, "contact", True, SOURCE, NOTICE)
        db.add(LeadEvent(user_id=user.id, lead_id=l.id, kind="created", title="Added from your customer list", body="", meta={"source": SOURCE}))
    db.commit()
    return out


def take_back(db: Session, user: User, batch: str) -> int:
    """Undo: removes the people that file added, except anyone something has happened with since."""
    leads = [l for l in db.scalars(select(Lead).where(Lead.user_id == user.id, Lead.source == SOURCE, Lead.synced[("import", "batch")].as_string() == batch))
             if lead_reply.only_on_list(l)]
    act = lead_reply.activity(db, user.id, leads)
    gone = [l for l in leads if not any(act[l.id][k] for k in ("last_in_at", "last_out_at", "reminder"))]
    for l in gone:
        db.delete(l)
    db.commit()
    return len(gone)
