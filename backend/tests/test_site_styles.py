"""Motion styles, page looks and the build view (2026-11-30)."""
import random

from app import site_looks, site_motion
from app.models import Lead, Site, User

from .test_sites_leads import make_site


def test_motion_styles_are_optional_layers_with_fallbacks():
    page = "<html><head></head><body><h1>Hi</h1></body></html>"
    assert site_motion.add_style(page, "calm") == site_motion.add_motion(page)  # Calm = the plain kit, nothing extra
    for sid in ("smooth", "flip", "carousel"):
        out = site_motion.add_style(page, sid, "https://app.example")
        assert out.count("data-aimva-motion-style") == 2 and site_motion.add_style(out, sid) == out
        # every style checks reduce-motion, data saver, slow networks, low memory and frame rate before doing anything
        for gate in ("prefers-reduced-motion", "saveData", "deviceMemory", "requestAnimationFrame", "addEventListener('load'"):
            assert gate in out, (sid, gate)
    assert "https://app.example/api/public/motion/lenis.js" in site_motion.add_style(page, "smooth", "https://app.example")
    assert "gsap" not in site_motion.add_style(page, "smooth").lower()
    assert site_motion.split_slash("/smooth salon in Kukatpally") == ("salon in Kukatpally", "smooth")
    assert site_motion.split_slash("/3d-gallery wedding shoots")[1] == "carousel"
    assert site_motion.split_slash("/2 offer") == ("/2 offer", None)
    assert site_motion.clean("nonsense") == "calm"


def test_looks_one_per_page_with_contrast_check():
    page = "<html><body><div class=card><p>x</p></div></body></html>"
    for look in site_looks.LOOK_IDS:
        out = site_looks.add_look(page, look)
        assert out.count("<style data-aimva-look=") == 1 and "data-aimva-look-check" in out
        assert site_looks.add_look(out, "bold") == out  # never two looks on one page
    assert site_looks.add_look(page, None) == page
    assert site_looks.clean("glassmorphism") == "glass" and site_looks.clean("claymorphism") == "soft"


def test_pick_spreads_then_follows_what_converts(db):
    rng = random.Random(1)
    u = User(email="looks@example.com", name="L", password_hash="x")
    db.add(u)
    db.commit()
    first = site_looks.pick(db, "healthcare", rng)
    assert first in site_looks.FIT["healthcare"]
    db.add(Site(user_id=u.id, name="a", slug="look-a", brief={"finish": first, "finish_kind": "healthcare"}, html=""))
    db.commit()
    assert site_looks.pick(db, "healthcare", rng) != first  # the next clinic gets a different look
    # with enough visitors, the look whose visitors fill the form most often wins (most of the time)
    db.add_all([Site(user_id=u.id, name="b", slug="look-b", brief={"finish": "soft", "finish_kind": "healthcare"}, html="", visits=400),
                Site(user_id=u.id, name="c", slug="look-c", brief={"finish": "glass", "finish_kind": "healthcare"}, html="", visits=400)])
    db.add_all([Lead(user_id=u.id, name=f"L{i}", source="website", source_ref="look-b") for i in range(40)])
    db.commit()
    picks = [site_looks.pick(db, "healthcare", random.Random(i)) for i in range(40)]
    assert picks.count("soft") > 20


def test_page_gets_a_look_owner_can_change_and_build_view(auth_client):
    s = make_site(auth_client)
    assert site_looks.clean(s["brief"]["finish"]) and s["brief"]["finish_by"] == "auto"
    r = auth_client.patch(f"/api/sites/{s['id']}", json={"finish": "bold", "motion": "flip"})
    assert r.status_code == 200 and r.json()["brief"]["finish"] == "bold" and r.json()["brief"]["finish_by"] == "owner"
    html = auth_client.get(f"/api/sites/{s['id']}/preview").text
    assert 'data-aimva-look="bold"' in html and 'data-aimva-motion-style="flip"' in html and "aimva:'built'" not in html
    assert "aimva:'built'" in auth_client.get(f"/api/sites/{s['id']}/preview?build=1").text
    assert auth_client.get("/api/public/motion/lenis.js").status_code == 200
    assert [x["id"] for x in auth_client.get("/api/content/styles?kind=page").json()] == ["calm", "smooth", "flip", "carousel"]
