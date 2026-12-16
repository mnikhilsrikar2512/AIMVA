import json
import re

from sqlalchemy import select

from app.models import Site, User


def _site(db, **over):
    u = db.scalar(select(User).where(User.email == "owner@example.com"))
    s = Site(user_id=u.id, name="Sri Dental", slug="sri-dental-seo", published=True,
             brief={"business": "Sri Dental", "phone": "+91 98450 12345", "location_line": "Kukatpally, Hyderabad"},
             html='<html><head><title>Sri Dental</title><meta name="description" content="Painless root canal"></head>'
                  '<body><img src="/api/files/1/a.png"></body></html>', **over)
    db.add(s)
    db.commit()
    return s


def test_served_page_gets_search_and_share_tags(auth_client, client, db):
    _site(db)
    html = client.get("/s/sri-dental-seo").text
    assert 'rel="canonical" href="' in html and "/s/sri-dental-seo" in html
    assert 'property="og:image" content="' in html and "/api/files/1/a.png" in html
    assert 'name="twitter:card" content="summary_large_image"' in html
    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html).group(1))
    assert ld["@type"] == "LocalBusiness" and ld["telephone"] == "+91 98450 12345" and ld["description"] == "Painless root canal"


def test_tags_the_page_has_are_not_added_twice(auth_client, client, db):
    s = _site(db)
    s.html = s.html.replace("</head>", '<link rel="canonical" href="https://x.example/"><script type="application/ld+json">{}</script></head>')
    db.commit()
    html = client.get("/s/sri-dental-seo").text
    assert html.count('rel="canonical"') == 1 and html.count("application/ld+json") == 1
