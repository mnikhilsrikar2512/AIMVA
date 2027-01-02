"""The owner's own customer list, customers who buy again, older leads, and which coupons were used."""
import io
import zipfile
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app import customer_list, opt_out
from app.models import FollowUp, Job, Lead, LeadConsent, User, WaMessage, WaScheduled, utcnow
from app.routers import leads as L

CSV = ("Lotus Furniture customers,,,\nCustomer Name,Mobile No,E-mail,Order value\n"
       "Asha Rao,98480 22338,asha@example.com,45000000\nRavi Teja,+91 98480 22417,,12000000\n"
       "Asha again,09848022338,,1\nNo Contact,,,5\nMeena,,MEENA@example.com,7\n").encode()


def owner(db):
    return db.scalar(select(User).where(User.email == "owner@example.com"))


def send(client, data, save=False, bought=True, code=200):
    r = client.post("/api/leads/import", files={"file": ("list.csv", data)}, data={"save": str(save).lower(), "bought": str(bought).lower()})
    assert r.status_code == code, r.text
    return r.json()


def xlsx(rows):
    """A minimal Excel file: text in the shared list, numbers as numbers, as Excel writes them."""
    words = sorted({c for r in rows for c in r if isinstance(c, str)})
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    cell = lambda c, ref: f'<c r="{ref}" t="s"><v>{words.index(c)}</v></c>' if isinstance(c, str) else f'<c r="{ref}"><v>{c}</v></c>' if c is not None else ""
    sheet = "".join(f'<row r="{i}">{"".join(cell(c, f"{chr(65 + j)}{i}") for j, c in enumerate(r))}</row>' for i, r in enumerate(rows, 1))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/sharedStrings.xml", f"<sst {ns}>{''.join(f'<si><t>{w}</t></si>' for w in words)}</sst>")
        z.writestr("xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData>{sheet}</sheetData></worksheet>")
    return buf.getvalue()


# ---- reading the file --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("data, want", [
    (CSV, [("Asha Rao", "98480 22338"), ("Ravi Teja", "+91 98480 22417"), ("Asha again", "09848022338"), ("Meena", "")]),
    ("Date;Amount;Note\n2024;5;x\n".encode(), None),
    (b"12-05-2024,Asha,9848022338\n13-05-2024,Ravi,9848022417\n", [("Asha", "9848022338"), ("Ravi", "9848022417")]),  # no titles; a date isn't a phone
    (xlsx([["First name", "Last name", "WhatsApp"], ["Asha", "Rao", 9848022338], ["Ravi", None, 9848022417]]),
     [("Asha Rao", "9848022338"), ("Ravi", "9848022417")]),
])
def test_finds_names_and_numbers(data, want):
    if want is None:
        with pytest.raises(Exception) as e:
            customer_list.people(data)
        assert "phone number or email" in e.value.detail
        return
    assert [(p["name"], p["phone"]) for p in customer_list.people(data)[0]] == want


def test_broken_files_say_what_to_do(auth_client):
    for bad in (b"PK\x03\x04 not really", b"\x00\x01\x02\x00", b"\xd0\xcf\x11\xe0\x00\x00old excel"):
        assert "Save it as Excel" in send(auth_client, bad, code=400)["detail"]


# ---- bringing people in ------------------------------------------------------------------------------------------
def test_a_list_adds_people_without_touching_the_numbers_or_anyone(auth_client, db):
    uid = owner(db).id
    L.create_lead(db, uid, None, name="Ravi", phone="9848022417", source="website", message="Price?")
    seen = send(auth_client, CSV)
    assert (seen["new"], seen["already"], seen["repeated"], seen["unreachable"]) == (2, 1, 1, 1)
    assert db.scalar(select(func.count(Lead.id))) == 1  # only looked
    jobs = db.scalar(select(func.count(Job.id)))
    done = send(auth_client, CSV, save=True)
    assert send(auth_client, CSV, save=True)["new"] == 0  # the same file twice adds nobody
    rows = {r["name"]: r for r in auth_client.get("/api/leads").json()}
    assert rows["Asha Rao"]["stage"] == "won" and rows["Asha Rao"]["quality"] == {"grade": None, "colour": None, "why": "From your customer list"}
    assert not rows["Asha Rao"]["needs_reply"] and rows["Ravi"]["stage"] == "new"
    assert db.scalar(select(func.count(Job.id))) == jobs and not db.scalars(select(FollowUp)).all() and not db.scalars(select(WaMessage)).all()
    from app import consent
    asha = db.get(Lead, rows["Asha Rao"]["id"])
    assert not consent.may_ring(db, asha) and db.scalar(select(LeadConsent).where(LeadConsent.lead_id == asha.id)).source == "import"
    o = auth_client.get("/api/command/overview").json()
    assert o["kpis"]["leads"] == 1 and o["kpis"]["won"] == 0 and o["kpis"]["revenue"] == 0
    assert auth_client.get("/api/story").json()["leads"]["leads"] == 1
    t = auth_client.get("/api/today").json()
    assert t["new"]["count"] == 1 and t["won"]["count"] == 0
    assert "2000" not in [l for l in auth_client.get("/api/leads/export.csv").text.splitlines() if "Asha Rao" in l][0]
    assert auth_client.delete(f"/api/leads/import/{done['batch']}").json()["removed"] == 2
    assert [r["name"] for r in auth_client.get("/api/leads").json()] == ["Ravi"]


def test_someone_from_the_list_who_asks_is_news_and_survives_undo(auth_client, db):
    done = send(auth_client, CSV, save=True, bought=False)
    L.create_lead(db, owner(db).id, None, name="Asha", phone="+919848022338", source="website", message="What is the price of a sofa?")
    r = next(r for r in auth_client.get("/api/leads").json() if r["name"] == "Asha Rao")
    assert r["needs_reply"] and r["asked_again"] and r["quality"]["colour"] == "yellow"
    assert auth_client.delete(f"/api/leads/import/{done['batch']}").json()["removed"] == 2


def test_a_number_that_said_stop_stays_stopped(auth_client, db):
    opt_out.opt_out(db, owner(db).id, "+919848022338", "whatsapp")
    send(auth_client, CSV, save=True)
    assert next(r for r in auth_client.get("/api/leads").json() if r["name"] == "Asha Rao")["opted_out"]


# ---- buying again, and coupons ------------------------------------------------------------------------------------
def test_each_sale_counts_on_its_own_day(auth_client, db):
    uid = owner(db).id
    l = Lead(user_id=uid, name="Asha", phone="+919848022338", source="website", stage="won", value=5000, created_at=utcnow() - timedelta(days=90),
             synced={"asked_again": {"at": utcnow().isoformat(), "text": "More"}})
    db.add(l)
    db.add_all([WaMessage(user_id=uid, contact="919848022338", direction="out", body="🎁 20% off\nCode: DIWALI20\nValid till 5 Jan", status="delivered"),
                WaScheduled(user_id=uid, contact="919848022338", body="Offer Code: NEW5 Valid", status="cancelled", send_at=utcnow())])
    db.commit()
    url = f"/api/leads/{l.id}"
    assert auth_client.get(url).json()["coupons"] == ["DIWALI20"]  # the cancelled offer never reached them
    assert auth_client.post(f"{url}/sales", json={"amount": 0}).status_code == 422
    assert auth_client.post(f"{url}/sales", json={"amount": 10, "coupon": "NEW5"}).status_code == 400
    r = auth_client.post(f"{url}/sales", json={"amount": 2000, "coupon": "DIWALI20"}).json()
    assert r["value"] == 7000 and [s["amount"] for s in r["sales"]] == [5000, 2000] and not r["needs_reply"]
    o = auth_client.get("/api/command/overview").json()
    assert o["kpis"]["won"] == 1 and o["kpis"]["revenue"] == 2000  # not the 5,000 from three months ago
    assert o["funnel"]["coupons"] == {"DIWALI20": 1}
    assert auth_client.get("/api/today").json()["won"] == {"count": 1, "value": 2000}
    assert auth_client.patch(url, json={"value": 4000}).status_code == 400
    assert [s["amount"] for s in auth_client.patch(url, json={"value": 8000}).json()["sales"]] == [5000, 3000]
    r = auth_client.delete(f"{url}/sales/last").json()
    assert r["value"] == 5000 and auth_client.delete(f"{url}/sales/last").status_code == 409
    o = auth_client.get("/api/command/overview").json()
    assert o["kpis"]["revenue"] == 0 and o["funnel"]["coupons"] == {}


def test_a_first_sale_can_carry_a_coupon(auth_client, db):
    l = L.create_lead(db, owner(db).id, None, name="Asha", phone="+919848022338", source="website", message="Price?")
    assert auth_client.post(f"/api/leads/{l.id}/sales", json={"amount": 5}).status_code == 409  # not a customer yet
    db.add(WaMessage(user_id=l.user_id, contact="919848022338", direction="out", body="Code: HELLO", status="own_app"))
    db.commit()
    auth_client.patch(f"/api/leads/{l.id}", json={"stage": "won", "value": 900, "coupon": "HELLO"})
    assert auth_client.get("/api/command/overview").json()["funnel"]["coupons"] == {"HELLO": 1}


def test_older_leads_can_be_loaded_and_accounts_stay_apart(auth_client, db):
    uid = owner(db).id
    other = User(email="other@example.com", name="Other", password_hash="x")
    db.add(other)
    db.flush()
    theirs = Lead(user_id=other.id, name="Theirs", phone="+919848022999", stage="won")
    db.add_all([theirs, *[Lead(user_id=uid, name=f"L{i}", phone=f"+9198480{i:05}", source="website", created_at=utcnow() - timedelta(days=i)) for i in range(6)]])
    db.commit()
    assert len(auth_client.get("/api/leads?limit=4").json()) == 4 and len(auth_client.get("/api/leads?limit=100").json()) == 6
    assert auth_client.post(f"/api/leads/{theirs.id}/sales", json={"amount": 5}).status_code == 404
    assert auth_client.delete(f"/api/leads/{theirs.id}/sales/last").status_code == 404
