"""The Facebook Page setup steps AIMVA does for the owner: Page picture sizes, brochure pictures, Page About/pictures."""
import io

from PIL import Image

from app import page_setup
from app.db import SessionLocal
from app.models import Asset, Site, User
from app.prompt_sense import read_prompt
from tests.test_quality import _image


def _pdf(*pages) -> bytes:
    """A PDF whose pages are the given pictures (no text), like a scanned or exported brochure."""
    imgs = [Image.new("RGB", size, color) for size, color in pages]
    buf = io.BytesIO()
    imgs[0].save(buf, "PDF", save_all=True, append_images=imgs[1:])
    return buf.getvalue()


def test_facebook_page_sizes_are_made_without_text(auth_client):
    aid = _image(auth_client)
    r = auth_client.post(f"/api/content/image/{aid}/adset",
                         json={"sizes": ["fb-profile", "fb-cover", "1:1"], "headline": "From ₹45 L", "cta": "Book"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert [(a["params"]["width"], a["params"]["height"]) for a in out] == [(720, 720), (1640, 624), (1080, 1080)]
    assert [a["params"]["placement"] for a in out[:2]] == ["Facebook profile picture", "Facebook cover"]
    assert Image.open(io.BytesIO(auth_client.get(out[1]["url"]).content)).size == (1640, 624)


def test_profile_picture_prompt_is_square():
    assert read_prompt("make a facebook profile picture for my salon")["format"] == "1:1"
    assert read_prompt("new dp for our page")["format"] == "1:1"
    assert read_prompt("a cover photo for facebook")["format"] == "16:9"


def test_brochure_pictures_come_out_one_per_picture(auth_client):
    pdf = _pdf(((1200, 800), (20, 90, 160)), ((1200, 800), (20, 90, 160)), ((900, 1200), (200, 120, 40)), ((120, 120), (0, 0, 0)))
    r = auth_client.post("/api/references", files={"file": ("Cyber Homes brochure.pdf", pdf, "application/pdf")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["kind"] == "document"
    pics = body["pictures"]
    # the repeated page is kept once and the tiny icon is skipped
    assert [(p["width"], p["height"]) for p in pics] == [(1200, 800), (900, 1200)]
    assert [p["filename"] for p in pics] == ["Cyber Homes brochure · page 1.jpg", "Cyber Homes brochure · page 3.jpg"]
    listed = {x["id"] for x in auth_client.get("/api/references?kind=image").json()}
    assert {p["id"] for p in pics} <= listed
    assert auth_client.get(pics[0]["url"]).status_code == 200


def test_a_pdf_with_no_text_and_no_pictures_is_still_refused(auth_client):
    r = auth_client.post("/api/references", files={"file": ("blank.pdf", _pdf(((100, 100), (255, 255, 255))), "application/pdf")})
    assert r.status_code == 400


def _owner(db, **profile):
    u = db.query(User).filter_by(email="owner@example.com").one()
    u.company = "Cyber Homes"
    u.onboarding_answers = {"profile": {"offer": "Luxury 3 & 4 BHK apartments", "city": "Hyderabad", **profile}}
    db.commit()
    return u


def test_about_text_is_short_and_plain(auth_client):
    db = SessionLocal()
    u = _owner(db)
    assert page_setup.about_text(u) == "Cyber Homes: Luxury 3 & 4 BHK apartments, in Hyderabad."
    u.onboarding_answers = {"profile": {"offer": "x " * 300}}
    assert len(page_setup.about_text(u)) <= page_setup.ABOUT_MAX
    u.onboarding_answers = {"profile": {}}
    assert page_setup.about_text(u) == ""
    db.close()


class _Acct:
    page_id, page_token, token = "555", "PAGE", "USER"


def _fake_meta(monkeypatch, have: dict):
    from app import meta_ads, social
    calls = []

    def call(method, path, token, what, **kw):
        calls.append((method, path, kw.get("data") or kw.get("params")))
        if method == "GET":
            return have
        if path.endswith("/photos"):
            return {"id": "PHOTO1"}
        if "phone" in (kw.get("data") or {}):
            raise meta_ads.MetaError("Meta refused the phone", 400)
        return {"success": True}

    monkeypatch.setattr(meta_ads, "_call", call)
    monkeypatch.setattr(social, "account", lambda db, uid: _Acct())
    monkeypatch.setattr(social, "public_link", lambda uid, url, fit=False: "https://pub.example/" + url.rsplit("/", 1)[-1])
    return calls


def test_fills_only_what_the_page_is_missing(auth_client, monkeypatch):
    db = SessionLocal()
    u = _owner(db, phone="+919876543210")
    db.add(Site(user_id=u.id, slug="cyber-homes", published=True, **_site_defaults()))
    db.add(Asset(user_id=u.id, kind="image", prompt="p", model="m", url="/api/files/1/a.png", params={"size": "fb-profile"}))
    db.add(Asset(user_id=u.id, kind="image", prompt="p", model="m", url="/api/files/1/b.png", params={"size": "fb-cover"}))
    db.commit()
    calls = _fake_meta(monkeypatch, {"about": "", "website": "https://mine.example", "picture": {"data": {"is_silhouette": True}}})
    out = page_setup.fill(db, u, "555")
    assert out["filled"] == ["about", "profile picture", "cover"]
    assert any(s.startswith("phone") for s in out["skipped"])  # a refused part is skipped, the rest still go through
    posts = [(p, d) for m, p, d in calls if m == "POST"]
    assert ("555", {"about": "Cyber Homes: Luxury 3 & 4 BHK apartments, in Hyderabad."}) in posts
    assert not any("website" in d for _, d in posts)  # the owner's own website stays
    assert ("555/picture", {"picture": "https://pub.example/a.png"}) in posts
    assert ("555", {"cover": "PHOTO1"}) in posts
    db.close()


def test_never_overwrites_a_finished_page(auth_client, monkeypatch):
    db = SessionLocal()
    u = _owner(db)
    calls = _fake_meta(monkeypatch, {"about": "Ours", "phone": "1", "website": "w", "cover": {"id": "1"},
                                     "picture": {"data": {"is_silhouette": False}}})
    assert page_setup.fill(db, u, "555") == {"filled": [], "skipped": []}
    assert [c for c in calls if c[0] == "POST"] == []
    db.close()


def test_choosing_a_page_queues_the_fill_once(auth_client, monkeypatch):
    from app import jobs
    from app.models import Integration, Job
    db = SessionLocal()
    u = db.query(User).filter_by(email="owner@example.com").one()
    db.add(Integration(user_id=u.id, provider="meta", secret="x"))
    db.commit()
    monkeypatch.setattr(jobs, "run_soon", lambda *a, **k: None)
    for _ in range(2):
        r = auth_client.patch("/api/integrations/meta/meta", json={"meta": {"page_id": "555", "page_name": "Cyber Homes"}})
        assert r.status_code == 200, r.text
    db.expire_all()
    assert db.query(Job).filter_by(kind="page_setup").count() == 1
    db.close()


def _site_defaults() -> dict:
    from app.models import Site as S
    cols = {c.name: c for c in S.__table__.columns}
    out = {}
    for name, c in cols.items():
        if name in ("id", "user_id", "slug", "published") or c.nullable or c.default is not None or c.server_default is not None:
            continue
        out[name] = "x"
    return out
