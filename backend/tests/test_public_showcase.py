"""The landing page's showcase: real published sites only, public, and opt-in in production."""
from app.config import settings

from .test_sites_leads import make_site


def _publish(c, s):
    assert c.post(f"/api/sites/{s['id']}/deploy", json={"target": "aimva"}).status_code == 200


def test_showcase_lists_published_sites_only(auth_client, client):
    hidden = make_site(auth_client, business="Hidden Draft Co")
    shown = make_site(auth_client, business="Shown Clinic", layout="split", address="Kukatpally")
    _publish(auth_client, shown)
    rows = client.get("/api/public/showcase").json()
    assert [r["slug"] for r in rows] == [shown["slug"]]
    r = rows[0]
    assert r["business"] == "Shown Clinic" and r["layout"] == "Split layout" and r["place"] == "Kukatpally"
    assert r["url"] == f"/s/{shown['slug']}" and "user_id" not in r and "phone" not in r
    assert client.get(f"/api/public/showcase/{hidden['slug']}").status_code == 404


def test_showcase_frame_does_not_count_visits(auth_client, client):
    s = make_site(auth_client)
    _publish(auth_client, s)
    r = client.get(f"/api/public/showcase/{s['slug']}")
    assert r.status_code == 200 and "sandbox" in r.headers["content-security-policy"]
    assert r.headers["x-robots-tag"] == "noindex" and 'aimva==="play"' in r.text
    assert auth_client.get("/api/sites").json()[0]["visits"] == 0


def test_showcase_is_opt_in_in_production(auth_client, client, monkeypatch):
    s = make_site(auth_client)
    _publish(auth_client, s)
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "showcase_slugs", [])
    assert client.get("/api/public/showcase").json() == []
    monkeypatch.setattr(settings, "showcase_slugs", [s["slug"]])
    assert [r["slug"] for r in client.get("/api/public/showcase").json()] == [s["slug"]]
