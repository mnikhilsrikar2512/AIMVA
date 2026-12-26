"""Sign-up from what the owner already has: a website, or only a brochure (app/brand_source.py, app/page_kit.py)."""
import io
import json

import pytest
from PIL import Image, ImageDraw

from app import brand_source as bs
from app import google_media, page_kit
from app.models import Asset, User
from app.presence import SITE_KEY

TEXT = ("Lotus Dental Care. Gentle dentistry for families. Implants, Braces, Root canal. "
        "Plot 12, Road 3, Kukatpally, Hyderabad. ")


def logo_png(colour=(15, 118, 110), size=(240, 120), bg=(255, 255, 255)):
    img = Image.new("RGB", size, bg)
    ImageDraw.Draw(img).ellipse((20, 10, 120, 110), fill=colour)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def photo(size=(640, 480)):
    return Image.effect_noise(size, 90).convert("RGB")


def pdf(text: str, pictures: list) -> bytes:
    """A small real PDF: one page with Helvetica text and pictures (PIL has no text layer, so it is written by hand)."""
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>", b"", b"",
            b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    draw = "BT /F1 12 Tf 40 780 Td (" + text.replace("(", "").replace(")", "") + ") Tj ET\n"
    refs = ""
    for i, img in enumerate(pictures):
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "JPEG", quality=95)
        raw = buf.getvalue()
        objs.append(f"<< /Type /XObject /Subtype /Image /Width {img.width} /Height {img.height} /ColorSpace /DeviceRGB "
                    f"/BitsPerComponent 8 /Filter /DCTDecode /Length {len(raw)} >>\nstream\n".encode() + raw + b"\nendstream")
        refs += f"/Im{i} {len(objs)} 0 R "
        draw += f"q 200 0 0 100 40 {600 - i * 120} cm /Im{i} Do Q\n"
    objs[2] = f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> /XObject << {refs}>> >> >>".encode()
    objs[3] = f"<< /Length {len(draw)} >>\nstream\n{draw}endstream".encode()
    out, at = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        at.append(len(out))
        out += f"{i} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode() + b"".join(f"{a:010d} 00000 n \n".encode() for a in at)
    return out + f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF".encode()


@pytest.fixture
def reader(monkeypatch):
    """The AI that turns a brochure's words into facts, answering the same thing each time."""
    facts = {"business": "Lotus Dental Care", "features": ["Implants", "Braces", "Root canal"], "offer": "Gentle dentistry for families",
             "location_line": "Kukatpally, Hyderabad", "phone": ""}

    def writer(*a, **k):
        return lambda prompt, *x, **y: json.dumps(facts) if "extract facts" in prompt else None
    monkeypatch.setattr("app.routers.providers.writer", writer)
    monkeypatch.setattr("app.routers.agents._run_launch", lambda job_id: None)
    return facts


def _upload(client, data, name="brochure.pdf"):
    r = client.post("/api/references", files={"file": (name, data)})
    assert r.status_code == 200, r.text
    return r.json()


def _me(db):
    db.expire_all()
    return db.query(User).order_by(User.id).first()


def test_brochure_alone_fills_setup_and_offers_its_logo(auth_client, db, reader):
    mark = Image.open(io.BytesIO(logo_png()))
    ref = _upload(auth_client, pdf(TEXT + "Call 98480 22338", [mark, photo()]))
    out = auth_client.post("/api/start", json={"reference_ids": [ref["id"]], "hold": True})
    assert out.status_code == 200, out.text
    p = out.json()["profile"]
    assert p["name"] == "Lotus Dental Care" and p["phone"] == "98480 22338" and "Kukatpally" in p["area"]
    assert "customer_area" not in out.json()["gaps"] and "business_name" not in out.json()["gaps"]
    # offered, not worn: no logo in the kit until the owner says yes
    kit = auth_client.get("/api/brand").json()
    assert kit["logos"] == [] and kit["found_logo"]["from"] == "brochure" and kit["colors"]
    assert auth_client.get(kit["found_logo"]["url"]).status_code == 200
    got = auth_client.post("/api/brand/found-logo", json={"use": True}).json()
    assert got["asset"]["is_primary"] and got["suggested_colors"]
    kit = auth_client.get("/api/brand").json()
    assert len(kit["logos"]) == 1 and kit["found_logo"] is None
    # the page is made from the brochure and wears the photo inside it, not the logo
    auth_client.post("/api/start/name", json={"name": "", "launch": True})
    from app.models import AgentJob
    job = db.query(AgentJob).filter_by(kind="launch").one()
    assert job.input["reference_ids"] == [ref["id"]] and job.input["image"].startswith("ref:")


def test_missing_phone_is_not_made_up(auth_client, reader):
    reader["phone"] = "+91 90000 00000"  # the AI invents one that isn't printed
    ref = _upload(auth_client, pdf(TEXT, []))
    out = auth_client.post("/api/start", json={"reference_ids": [ref["id"]], "hold": True}).json()
    assert not out["profile"].get("phone")  # so setup asks for it


def test_photo_of_a_brochure_is_read(auth_client, db, reader, monkeypatch):
    page = photo((900, 1200))
    page.paste(Image.open(io.BytesIO(logo_png())), (90, 120))
    buf = io.BytesIO()
    page.save(buf, "JPEG")
    answer = {"text": TEXT + "Call 98480 22338", "logo": {"picture": 0, "box_2d": [100, 100, 200, 367]}}
    monkeypatch.setattr(google_media, "key", lambda: "k")
    monkeypatch.setattr(google_media, "_post", lambda *a, **k: {"candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}]})
    ref = _upload(auth_client, buf.getvalue(), "photo.jpg")
    out = auth_client.post("/api/start", json={"reference_ids": [ref["id"]], "hold": True})
    assert out.status_code == 200, out.text
    assert out.json()["profile"]["phone"] == "98480 22338"
    assert auth_client.get("/api/brand").json()["found_logo"]
    assert _me(db).onboarding_answers["pending_launch"]["reference_ids"] == [ref["id"]]  # now a document the page writer reads


def test_unreadable_brochure_says_so(auth_client, reader, monkeypatch):
    monkeypatch.setattr(google_media, "key", lambda: "")
    buf = io.BytesIO()
    photo().save(buf, "JPEG")
    ref = _upload(auth_client, buf.getvalue(), "blurry.jpg")
    r = auth_client.post("/api/start", json={"reference_ids": [ref["id"]], "hold": True})
    assert r.status_code == 422 and "couldn't read that brochure" in r.json()["detail"]


def test_someone_elses_brochure_is_refused(auth_client, other_client, reader):
    ref = _upload(other_client, pdf(TEXT, []))
    assert auth_client.post("/api/start", json={"reference_ids": [ref["id"]]}).status_code == 404


def test_website_logo_and_colours(auth_client, mock_http):
    html = ('<html><head><title>Lotus</title><meta name="theme-color" content="#ffffff"></head><body>'
            '<img class="client-logo" src="/partner.png"><img class="site-logo" src="/img/logo.png" alt="Lotus"><h1>Lotus Dental</h1></body></html>')
    mock_http.get("https://lotus.example/").respond(200, text=html)
    mock_http.get("https://lotus.example/img/logo.png").respond(200, content=logo_png())
    assert auth_client.post("/api/presence", json={"url": "lotus.example/"}).status_code == 200
    kit = auth_client.get("/api/brand").json()
    assert kit["found_logo"]["from"] == "website"
    assert "#ffffff" not in kit["colors"] and kit["colors"][0].startswith("#0")  # the logo's teal, not the white page
    auth_client.post("/api/brand/found-logo", json={"use": False})
    kit = auth_client.get("/api/brand").json()
    assert kit["found_logo"] is None and kit["logos"] == []
    assert auth_client.post("/api/brand/found-logo", json={"use": True}).status_code == 404


def test_logo_guards():
    assert bs.site_logo('<link rel="apple-touch-icon" href="/i.png">', "https://www.instagram.com/lotus") is None
    assert bs.logo_links('<img class="logo" src="/a.svg"><link rel="apple-touch-icon" href="/t.png">', "https://x.example/") == ["https://x.example/t.png"]
    white = Image.new("RGBA", (200, 80), (0, 0, 0, 0))
    ImageDraw.Draw(white).rectangle((20, 20, 180, 60), fill=(255, 255, 255, 255))
    buf = io.BytesIO()
    white.save(buf, "PNG")
    assert not bs.usable_logo(buf.getvalue()) and bs.usable_logo(logo_png())
    assert bs.pdf_logo(pdf(TEXT, [photo()])) is None  # a photo is never offered as the logo


def test_preview_and_page_kit(auth_client, db, reader):
    ref = _upload(auth_client, pdf(TEXT + "Call 98480 22338", [photo()]))
    auth_client.post("/api/start", json={"reference_ids": [ref["id"]], "hold": True})
    me = _me(db)
    assert page_kit.make(db, me) == 4 and page_kit.make(db, me) == 0  # cover + three posts, once
    p = auth_client.get("/api/start/preview").json()
    assert p["name"] == "Lotus Dental Care" and "Gentle dentistry" in p["about"] and p["cover"] and len(p["posts"]) == 3
    assert len(p["bio"]) <= page_kit.BIO_MAX and "98480 22338" in p["bio"] and p["handle"] == "lotusdentalcare" and not p["has_instagram"]
    cover = db.query(Asset).filter(Asset.prompt == "Facebook cover").one()
    from app.page_setup import _picture
    assert _picture(db, me, "fb-cover") == cover.url  # what page_setup puts on an empty Page
    me.onboarding_answers = {**me.onboarding_answers, SITE_KEY: {"links": {"instagram": "https://instagram.com/lotus.hyd"}}}
    db.commit()
    p = auth_client.get("/api/start/preview").json()
    assert p["handle"] == "lotus.hyd" and p["has_instagram"]


def test_unreadable_website_alone_says_so(auth_client, mock_http, reader):
    mock_http.get("https://shut.example/").respond(403, text="no")
    r = auth_client.post("/api/start", json={"link": "https://shut.example/", "hold": True})
    assert r.status_code == 422 and "couldn't read that website" in r.json()["detail"]


def test_photographed_logo_colours_skip_the_paper():
    assert all(c != "#c8c8c8" for c in bs.logo_colours(logo_png(bg=(200, 200, 200)))) and bs.logo_colours(logo_png(bg=(200, 200, 200)))


# ---- the sign-up scan: read each thing the owner gave, show what was found, and make only what they confirmed -----
PAGE = ('<html><head><title>Lotus Dental Care</title><meta name="viewport" content="width=device-width">'
        '<meta property="og:image" content="/front.png"></head><body><h1>Lotus Dental Care</h1>'
        '<p>Implants, braces and root canal in Kukatpally, Hyderabad.</p><a href="tel:+919848022338">Call +91 98480 22338</a>'
        '<a href="https://www.instagram.com/lotus.dental/">Instagram</a></body></html>')


@pytest.fixture
def website(monkeypatch, reader):
    front = io.BytesIO()
    photo().save(front, "PNG")
    from app.routers import providers
    monkeypatch.setattr("app.routers.sites.writer", providers.writer)  # the reader's stand-in, where sites.py holds it
    monkeypatch.setattr("app.providers.download",
                        lambda url, *a, **k: front.getvalue() if url.endswith("/front.png") else PAGE.encode())
    return reader


def test_scan_shows_what_the_website_holds(auth_client, website):
    got = auth_client.post("/api/start/scan", json={"url": "lotusdental.example"})
    assert got.status_code == 200, got.text
    got = got.json()
    assert got["facts"]["business"] == "Lotus Dental Care" and got["facts"]["services"]
    assert [l["key"] for l in got["links"]] == ["instagram"]
    assert auth_client.get(got["cover"]).status_code == 200  # the site's own picture, shown in its box
    # the Instagram on their site is their handle, until they type another at sign-up
    assert auth_client.get("/api/start/preview").json()["handle"] == "lotus.dental"
    auth_client.post("/api/start/scan", json={"social": "instagram", "url": "@lotus_kphb"})
    assert auth_client.get("/api/start/preview").json()["handle"] == "lotus_kphb"


def test_scan_wants_one_thing_and_not_a_social_page(auth_client, website):
    assert auth_client.post("/api/start/scan", json={}).status_code == 400
    r = auth_client.post("/api/start/scan", json={"url": "https://www.instagram.com/lotus.dental"})
    assert r.status_code == 400 and "social" in r.json()["detail"]
    assert auth_client.post("/api/start/scan", json={"reference_ids": [99999]}).status_code == 404


def test_what_the_owner_corrects_reaches_the_page_and_stays(auth_client, db, website):
    from app.agents.launch import Job, LaunchIn, _facts
    from app.models import AgentJob
    auth_client.post("/api/start/scan", json={"url": "lotusdental.example"})
    facts = auth_client.post("/api/start/confirm", json={"business": "Lotus Smiles", "services": ["Braces"], "phone": "", "location_line": "KPHB"}).json()["facts"]
    assert facts["business"] == "Lotus Smiles" and "phone" not in facts and "whatsapp" not in facts
    out = auth_client.post("/api/start", json={"link": "lotusdental.example", "hold": True}).json()
    assert out["profile"]["name"] == "Lotus Smiles" and not out["profile"].get("phone") and out["profile"]["area"] == "KPHB"
    auth_client.post("/api/start/name", json={"name": "", "launch": True})
    job = db.query(AgentJob).filter_by(kind="launch").one()
    assert job.input["confirmed"]
    # making the page reads the website again, and it still says the old things
    page = _facts(db, _me(db), LaunchIn(**job.input), Job(db, job.user_id, "launch", "Making your page", job=job))
    assert page["business"] == "Lotus Smiles" and page["features"] == ["Braces"] and page["location_line"] == "KPHB"
    assert "phone" not in page and "whatsapp" not in page


def test_brochure_is_read_once_and_scanning_again_starts_clean(auth_client, db, reader, monkeypatch):
    ref = _upload(auth_client, pdf(TEXT + "Call 98480 22338", [photo()]))
    got = auth_client.post("/api/start/scan", json={"reference_ids": [ref["id"]]}).json()
    assert got["facts"]["phone"] == "98480 22338" and got["pictures"] == 1
    assert auth_client.get(got["cover"]).status_code == 200
    monkeypatch.setattr(bs, "learn_files", lambda *a: pytest.fail("read twice"))
    assert auth_client.post("/api/start", json={"reference_ids": [ref["id"]], "hold": True}).status_code == 200
    auth_client.delete("/api/start/scan")
    assert bs.seen(_me(db)) == {"facts": {}, "colors": []}


INSTA = ('<meta property="og:title" content="Lotus Dental (&#064;lotus_kphb) &#x2022; Instagram photos and videos" />'
         '<meta property="og:description" content="2,140 Followers, 16 Following, 85 Posts - See Instagram photos and videos from Lotus Dental" />'
         '<meta property="og:image" content="https://cdn.example/face.png" />')
FACEBOOK = ('<meta property="og:title" content="Lotus Dental" /><meta property="og:description" content="Lotus Dental. 1,560 followers &#xb7; '
            '19 talking about this. Braces and implants for families in KPHB." />')


def test_every_social_page_given_is_read_from_its_own_preview(auth_client, db, reader, monkeypatch):
    from app.presence import socials
    from app.providers import ProviderError

    def download(url, *a, **k):
        if url.endswith("face.png"):
            return logo_png()
        if "gone" in url:
            raise ProviderError("Couldn't download the result from that page (404).", 502)
        return (INSTA if "instagram" in url else FACEBOOK if "facebook" in url else '<meta property="og:title" content="Threads • Log in">').encode()
    monkeypatch.setattr("app.providers.download", download)

    def scan(kind, url):
        return auth_client.post("/api/start/scan", json={"social": kind, "url": url})
    got = scan("instagram", "@lotus_kphb").json()
    assert got["read"] and got["followers"] == "2,140" and got["posts"] == "85" and got["facts"] == {"business": "Lotus Dental"}
    assert auth_client.get(got["cover"]).status_code == 200
    assert scan("facebook", "https://facebook.com/lotusdental").json()["facts"]["offer"] == "Braces and implants for families in KPHB."
    wall = scan("threads", "lotus_kphb").json()  # a login screen is not their page: kept, but not called read
    assert not wall["read"] and wall["facts"] == {} and wall["url"] == "https://www.threads.com/@lotus_kphb"
    assert scan("youtube", "gone").status_code == 400
    assert scan("instagram", "https://evil.example/instagram.com/x").status_code == 400
    assert scan("google", "just a name").status_code == 400 and scan("myspace", "x").status_code == 400
    db.expire_all()
    assert list(socials(_me(db))) == ["instagram", "facebook", "threads"]
    # enough to set up from: no website, brochure or typed idea
    out = auth_client.post("/api/start", json={"hold": True})
    assert out.status_code == 200 and out.json()["profile"]["name"] == "Lotus Dental"
