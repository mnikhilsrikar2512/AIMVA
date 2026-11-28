"""Animations, interactions and the page structure every generated page gets (2026-11-27)."""
from app.routers import sites as S
from app.site_motion import add_motion

from .test_sites_leads import make_site


def test_motion_kit_is_added_once_and_respects_reduced_motion():
    page = "<html><head><title>x</title></head><body><form data-aimva-lead></form></body></html>"
    once = add_motion(page)
    assert once.count('id="aimva-motion"') == 1 and once.count("data-aimva-motion") == 1
    assert add_motion(once) == once
    assert "prefers-reduced-motion" in once and "IntersectionObserver" in once
    # an AI rewrite that kept the script but dropped the styles gets the styles back, not a second script
    no_css = once.replace(once[once.index('<style id="aimva-motion">'):once.index("</style>") + 8], "")
    fixed = add_motion(no_css)
    assert fixed.count('id="aimva-motion"') == 1 and fixed.count("<script data-aimva-motion>") == 1


def test_template_page_has_the_full_structure():
    b = S.Brief(business="Smile Studio", offer="Free check-up", cta="Book now", features=["Root canal", "Aligners"],
                whatsapp="+91 90000 11001", address="Jubilee Hills", use_ai=False, layout="split")
    html, how = S.build_html(b, "smile")
    assert how == "template"
    for part in ('class="trust"', "<h2>Why Smile Studio</h2>", 'class="steps"', 'class="cta-band"', "Jubilee Hills</span>", "wa.me/919000011001"):
        assert part in html, part
    assert html.index('class="trust"') < html.index('class="steps"') < html.index('class="cta-band"') < html.index("<footer")


def test_trust_chips_never_invent_facts():
    b = S.Brief(business="Xyz", use_ai=False, contact_mode="own_phone", contact_email="a@b.in")
    assert S._trust_chips(b, "", False) == []
    b = S.Brief(business="Xyz", chips=["Since 1998", "RERA approved"], use_ai=False)
    assert S._trust_chips(b, "", True) == ["Since 1998", "RERA approved"]


def test_published_page_and_preview_get_the_kit(auth_client):
    s = make_site(auth_client)
    assert "data-aimva-motion" not in (s.get("html") or "")  # stored pages stay clean, so the kit can improve for everyone
    r = auth_client.get(f"/api/sites/{s['id']}/preview")
    assert "data-aimva-motion" in r.text
    auth_client.patch(f"/api/sites/{s['id']}", json={"published": True})
    page = auth_client.get(f"/s/{s['slug']}").text
    assert page.count("<script data-aimva-motion>") == 1


def test_ai_brief_asks_for_the_structure():
    b = S.Brief(business="Xyz", offer="Free trial", features=["A"])
    brief = S._ai_brief(b)
    assert 'class=\\"trust\\"' in brief or 'class="trust"' in brief
    assert "cta-band" in brief and "How it works" in brief and "Don't write any JavaScript" in brief


def test_picture_slots_without_a_picture_are_dropped():
    html = "<style>.hero{background:linear-gradient(red,blue), url('') center/cover}</style><img src=\"\" alt=x><img src=\"a.png\">"
    out = S._drop_empty_images(html)
    assert "url(''" not in out and "none center/cover" in out and 'src=""' not in out and 'src="a.png"' in out


def test_no_photo_rule_reaches_the_writer(monkeypatch):
    seen = []
    def write(prompt, max_tokens=0):
        seen.append(prompt)
        return ""
    b = S.Brief(business="Xyz Clinic", offer="Free check-up", features=["A"])
    S.build_html(b, "xyz", write)
    assert S.NO_PHOTO_RULE in seen[0]


def test_kit_gives_bare_heroes_a_backdrop_and_fills_empty_picture_boxes():
    js = add_motion("<html><head></head><body></body></html>")
    assert "am-backdrop" in js and "am-art" in js and "am-deco" in js


def test_ai_pages_keep_only_contact_details_from_the_brief():
    b = S.Brief(business="Annapurna Tiffins", offer="10% off", whatsapp="+919876500011", features=["Dosa"])
    page = ('<html><head></head><body><form data-aimva-lead><div><label>Email</label><input name="email" '
            'placeholder="you@example.com"></div></form><footer><p>Audience: Office goers</p><div>'
            '<span>Email: <a href="mailto:contact@annapurna.in">contact@annapurna.in</a></span>'
            '<a href="https://wa.me/919876500011">WhatsApp</a><a href="tel:+919999988888">Call</a></div></footer></body></html>')
    out = S._drop_unknown_contacts(page, b)
    assert "contact@annapurna.in" not in out and "Audience" not in out and "tel:+919999988888" not in out
    assert "wa.me/919876500011" in out and 'placeholder="you@example.com"' in out  # real number and the form stay


def test_pages_without_photos_get_default_photos_for_the_trade():
    from app.site_stock import default_media, stock_set
    assert stock_set("dental clinic") == "clinic" and stock_set("", "Skyline Homes", "real_estate") == "realestate"
    m = default_media("dental clinic")
    assert m["hero"].startswith("data:image/webp;base64,") and len(m["gallery"]) == 3
    assert default_media("plumbing services")["hero"] == ""  # no photos for the trade: none, not a stranger's shop


def test_studio_page_renders_without_inventing(monkeypatch):
    from app import site_studio as ST
    b = S.Brief(business="Vidya Coaching", industry="coaching institute", offer="Free demo class", cta="Book a demo",
                features=["Batches of 20", "Open till 9 pm"])
    copy = ST.parse_copy('{"headline": "JEE coaching", "proof": {"value": "9", "label": "Open late"}}', b)
    assert "proof" not in copy  # a time of day is not a figure to celebrate
    copy = ST.parse_copy('{"headline": "JEE coaching", "proof": {"value": "500", "label": "Toppers"}}', b)
    assert "proof" not in copy  # not in the brief
    html = ST.render(b, "v", copy, {"hero": "", "gallery": []}, ST.preset_for(b.industry), "", "", S.FIELD_LABELS)
    assert "data-aimva-lead" in html and 'id="contact"' in html and "Bricolage" in html and ">20<" in html
