"""The landing page's showcase: real published sites only, public, and opt-in in production."""
from app.config import settings

from .test_sites_leads import make_site as _make_site


def make_site(c, **over):
    """A clinic, whose page has sample photos: a property page has none until its owner adds some, and isn't shown."""
    return _make_site(c, **{"business": "City Dental", "page_type": "lead_gen", "industry": "dental clinic", "offer": "Dental check-ups", **over})


def _list(monkeypatch, *sites):
    monkeypatch.setattr(settings, "showcase_slugs", [s["slug"] for s in sites])


def _publish(c, s):
    assert c.post(f"/api/sites/{s['id']}/deploy", json={"target": "aimva"}).status_code == 200


def test_showcase_lists_published_sites_only(auth_client, client, monkeypatch):
    hidden = make_site(auth_client, business="Hidden Draft Co")
    shown = make_site(auth_client, business="Shown Clinic", layout="split", address="Kukatpally")
    _publish(auth_client, shown)
    _list(monkeypatch, hidden, shown)
    rows = client.get("/api/public/showcase").json()
    assert [r["slug"] for r in rows] == [shown["slug"]]
    r = rows[0]
    assert r["business"] == "Shown Clinic" and r["layout"] == "Split layout" and r["place"] == "Kukatpally"
    assert r["url"] == f"/s/{shown['slug']}" and "user_id" not in r and "phone" not in r
    assert client.get(f"/api/public/showcase/{hidden['slug']}").status_code == 404


def test_showcase_frame_does_not_count_visits(auth_client, client, monkeypatch):
    s = make_site(auth_client)
    _list(monkeypatch, s)
    _publish(auth_client, s)
    r = client.get(f"/api/public/showcase/{s['slug']}")
    assert r.status_code == 200 and "sandbox" in r.headers["content-security-policy"]
    assert r.headers["x-robots-tag"] == "noindex" and 'aimva==="play"' in r.text
    assert auth_client.get("/api/sites").json()[0]["visits"] == 0


def test_showcase_is_opt_in_everywhere(auth_client, client, monkeypatch):
    s = make_site(auth_client)
    _publish(auth_client, s)
    monkeypatch.setattr(settings, "showcase_slugs", [])  # a test copy too: its half-made pages were on the landing page
    assert client.get("/api/public/showcase").json() == []
    monkeypatch.setattr(settings, "showcase_slugs", [s["slug"]])
    assert [r["slug"] for r in client.get("/api/public/showcase").json()] == [s["slug"]]


def test_own_photos_pick_page_pictures_about_this_business(auth_client, db):
    from sqlalchemy import select
    from app.models import Asset, User
    from app.routers.sites import Brief, _own_photos
    me = db.scalar(select(User).where(User.email == "owner@example.com"))
    pic = lambda prompt, **p: Asset(user_id=me.id, kind="image", prompt=prompt, model="m", url="/api/files/x.png", status="done", params=p)
    good = pic("Bright dental clinic chair, patient smiling", style="photographic")
    db.add_all([good, pic("Free check-up poster for the dental clinic"), pic("Dental clinic hero", batch="demo3"),
                pic("A cup of masala chai on a table"), pic("Dental clinic reception, flat icons", style="flat")])
    db.commit()
    b = Brief(business="Smile Dental Clinic", industry="Dental clinic", offer="Free check-up")
    assert _own_photos(db, me.id, b) == [f"asset:{good.id}"]


def test_showcase_leaves_out_pages_without_pictures(auth_client, client, monkeypatch):
    from app.routers import sites as S
    s = make_site(auth_client)
    _publish(auth_client, s)
    _list(monkeypatch, s)
    assert client.get("/api/public/showcase").json()
    monkeypatch.setattr(S, "_SHOWCASE_PHOTO", __import__("re").compile("never-matches"))
    assert client.get("/api/public/showcase").json() == []
