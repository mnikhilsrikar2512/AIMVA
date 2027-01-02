"""Command center: every product, campaign and page in one place, with explainable next steps.

Products group the campaigns (Meta, Google, LinkedIn or anything else) and landing pages that sell them.
Leads are attributed to a product/campaign when they arrive (ad lead forms, or ?aimva_c=<id> on the page link).
Recommendations are plain rules over those numbers, so every suggestion says exactly why it was made;
the user accepts (safe actions run in one click), snoozes or dismisses each, and every decision is logged.
"""
import calendar
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from statistics import median
from typing import Literal, Optional
from urllib.parse import urlencode, urlsplit

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, false
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..judge import judge
from ..lead_quality import local_today
from ..lead_reply import _contacts
from ..models import Booking, Call, Campaign, CampaignStat, Decision, Lead, Product, Site, User, VoiceAgent, WaMessage, utcnow
from ..security import current_user, rate_limit
from .campaigns import CampaignPatch, campaign_out, record_stat, update_campaign
from .leads import AD_SOURCES
from .providers import writer

router = APIRouter(tags=["command"])
CUR = "₹"


def money(v: float) -> str:
    return f"{CUR}{v:,.0f}" if v >= 100 or v == int(v) else f"{CUR}{v:,.2f}"


# ---- products ------------------------------------------------------------------------------------------
class ProductIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    kind: Literal["product", "service", "offer"] = "product"
    price: float = Field(0, ge=0, le=1e9)
    target_cpl: float = Field(0, ge=0, le=1e7)
    monthly_budget: float = Field(0, ge=0, le=1e9)
    status: Literal["active", "paused", "archived"] = "active"
    notes: str = Field("", max_length=2000)


def product_out(p: Product) -> dict:
    return {"id": p.id, "name": p.name, "kind": p.kind, "price": p.price, "target_cpl": p.target_cpl,
            "monthly_budget": p.monthly_budget, "status": p.status, "notes": p.notes, "created_at": p.created_at.isoformat()}


def _product(db: Session, user: User, pid: int) -> Product:
    p = db.get(Product, pid)
    if not p or p.user_id != user.id:
        raise HTTPException(404, "Product not found.")
    return p


@router.get("/api/products")
def list_products(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [product_out(p) for p in db.scalars(select(Product).where(Product.user_id == user.id).order_by(Product.created_at))]


@router.post("/api/products")
def create_product(body: ProductIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if db.query(Product).filter(Product.user_id == user.id).count() >= 200:
        raise HTTPException(400, "You can have up to 200 products. Archive or delete some first.")
    p = Product(user_id=user.id, **body.model_dump())
    db.add(p)
    db.commit()
    return product_out(p)


@router.put("/api/products/{pid}")
def update_product(pid: int, body: ProductIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _product(db, user, pid)
    for k, v in body.model_dump().items():
        setattr(p, k, v)
    db.commit()
    return product_out(p)


@router.delete("/api/products/{pid}")
def delete_product(pid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = _product(db, user, pid)
    for model in (Campaign, Site, Lead):  # keep the campaigns, pages and leads; just unlink them
        for row in db.scalars(select(model).where(model.user_id == user.id, model.product_id == p.id)):
            row.product_id = None
    db.delete(p)
    db.commit()
    return {"ok": True}


class LinkIn(BaseModel):
    kind: Literal["campaign", "site"]
    id: int
    product_id: Optional[int] = None  # None = unlink


@router.post("/api/products/link")
def link(body: LinkIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Attach a campaign or landing page to a product (or detach it)."""
    if body.product_id is not None:
        _product(db, user, body.product_id)
    row = db.get(Campaign if body.kind == "campaign" else Site, body.id)
    if not row or row.user_id != user.id:
        raise HTTPException(404, "Not found.")
    row.product_id = body.product_id
    db.commit()
    return {"ok": True}


# ---- manual results (Google / LinkedIn / offline ads that don't sync yet) --------------------------------
class ResultsIn(BaseModel):
    spend: float = Field(ge=0, le=1e9)
    impressions: int = Field(0, ge=0, le=10**11)
    clicks: int = Field(0, ge=0, le=10**10)
    mode: Literal["total", "add"] = "add"  # add today's numbers, or set the running totals
    day: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    since: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")  # with totals: when the campaign started running


@router.post("/api/campaigns/{cid}/results")
def enter_results(cid: int, body: ResultsIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.get(Campaign, cid)
    if not c or c.user_id != user.id:
        raise HTTPException(404, "Campaign not found.")
    today = local_today()
    if (body.day and body.day > today) or (body.since and body.since > today):
        raise HTTPException(400, "That date is in the future.")
    if body.since and body.mode == "total":
        c.started_on = body.since
    if body.mode == "add":
        c.spend, c.impressions, c.clicks = c.spend + body.spend, c.impressions + body.impressions, c.clicks + body.clicks
    else:
        if body.spend < c.spend * 0.5 and c.spend > 0:
            raise HTTPException(400, "Running totals can't drop by half. Use “add” to enter one day's numbers.")
        c.spend, c.impressions, c.clicks = body.spend, body.impressions, body.clicks
    if c.clicks > c.impressions and c.impressions:
        raise HTTPException(400, "Clicks can't be more than impressions.")
    record_stat(db, c, "manual", body.day)
    db.commit()
    return campaign_out(c)


# ---- performance ---------------------------------------------------------------------------------------------
def _ord(day: str) -> int:
    return datetime.fromisoformat(day).toordinal()


def _window(stats: list, c: Campaign, start: str, end: Optional[str]) -> tuple:
    """Spend/impressions/clicks between two days.

    Totals are running totals sampled now and then (platform syncs, hand-entered numbers). Between two samples
    we assume an even spread, starting from zero on the day the campaign started. So typing a month of lifetime
    totals today doesn't make this week look expensive.
    """
    today = local_today()
    pts = [(s.day, s.spend, s.impressions, s.clicks) for s in stats if s.day < today]
    pts.append((today, c.spend, c.impressions, c.clicks))
    zero_day = c.started_on or c.created_at.date().isoformat()
    if zero_day < pts[0][0]:
        pts.insert(0, (zero_day, 0.0, 0, 0))

    def at(day: Optional[str]) -> tuple:
        if day is None or day >= pts[-1][0]:
            return pts[-1][1:]
        if day < pts[0][0]:
            return (0.0, 0, 0)
        for (d0, *v0), (d1, *v1) in zip(pts, pts[1:]):
            if d0 <= day <= d1:
                f = (_ord(day) - _ord(d0)) / max(1, _ord(d1) - _ord(d0))
                return tuple(a + (b - a) * f for a, b in zip(v0, v1))
        return pts[-1][1:]

    a, b = at(start), at(end)
    return round(max(0.0, b[0] - a[0]), 2), max(0, round(b[1] - a[1])), max(0, round(b[2] - a[2]))


def _rate(a, b, pct=False):
    if not b:
        return None
    return round(a / b * (100 if pct else 1), 2)


def _change(now, before):
    return round((now - before) / before * 100) if before else None


def compute(db: Session, user: User, days: int) -> dict:
    now = utcnow()
    since, prev_since = now - timedelta(days=days), now - timedelta(days=days * 2)
    # Ad numbers are kept per local day (IST) and _window counts up to the local today, so the window starts on a
    # local day too. A UTC start made "last 7 days" span 8 local days every night from 00:00 to 05:30 IST.
    local = now + timedelta(minutes=settings.tz_offset_minutes)
    d_since = (local - timedelta(days=days)).date().isoformat()
    d_prev = (local - timedelta(days=days * 2)).date().isoformat()
    products = list(db.scalars(select(Product).where(Product.user_id == user.id, Product.status != "archived").order_by(Product.created_at)))
    campaigns = list(db.scalars(select(Campaign).where(Campaign.user_id == user.id).order_by(Campaign.created_at)))
    sites = list(db.scalars(select(Site).where(Site.user_id == user.id)))
    leads = list(db.scalars(select(Lead).where(Lead.user_id == user.id, Lead.is_test.is_(false()))))
    stats = defaultdict(list)
    if campaigns:
        for s in db.scalars(select(CampaignStat).where(CampaignStat.campaign_id.in_([c.id for c in campaigns])).order_by(CampaignStat.day)):
            stats[s.campaign_id].append(s)
    price = {p.id: p.price for p in products}
    in_period = [l for l in leads if l.created_at >= since]
    in_prev = [l for l in leads if prev_since <= l.created_at < since]

    # Junk leads (a number that can't be real, or one WhatsApp can't reach) don't count towards cost per lead:
    # otherwise the ad bringing the most fake form fills looks like the cheapest (app/lead_quality.py).
    from ..lead_quality import grades, keen_waiting, sales
    graded = in_period + in_prev
    marks = grades(db, user.id, graded, now) if graded else {}
    junk_ids = {i for i, g in marks.items() if g["grade"] == "junk"}

    # A sale counts on the day it was won, not the day the lead first asked: many buy weeks later.
    # Someone who bought twice in the period is one customer with both amounts.
    bought_on = sales(db, leads)
    sold = [l for l in leads if any(at >= since for at, _ in bought_on.get(l.id, []))]
    sold_prev = [l for l in leads if any(prev_since <= at < since for at, _ in bought_on.get(l.id, []))]

    def lead_stats(rows, won, product_id=None):
        """`rows` asked in the period, `won` bought in it."""
        junk = sum(l.id in junk_ids for l in rows)
        rows = [l for l in rows if l.id not in junk_ids]
        revenue = sum(amount or price.get(l.product_id or product_id, 0) for l in won for at, amount in bought_on[l.id] if at >= since)
        return {"leads": len(rows), "junk": junk, "qualified": sum(l.stage in ("qualified", "won") for l in rows), "won": len(won),
                "revenue": round(revenue, 2)}

    def ad_stats(rows, won, spend, product_id=None) -> dict:
        """Cost per lead and per customer from the leads the ads brought: real ones only (no junk), and only those
        tagged with a campaign. Walk-ins, the page found on Google and WhatsApp chats cost no ad money, so counting
        them made every rupee look cheaper than it was."""
        a = lead_stats([l for l in rows if l.campaign_id], [l for l in won if l.campaign_id], product_id)
        return {"ad_leads": a["leads"], "ad_won": a["won"], "ad_revenue": a["revenue"], "cpl": _rate(spend, a["leads"]),
                "cpw": _rate(spend, a["won"]), "roas": _rate(a["revenue"], spend)}

    rows_by_campaign = defaultdict(list)
    for l in in_period:
        if l.campaign_id:
            rows_by_campaign[l.campaign_id].append(l)
    prev_by_campaign = defaultdict(int)
    for l in in_prev:
        if l.campaign_id:
            prev_by_campaign[l.campaign_id] += 1

    camp = {}
    for c in campaigns:
        spend, imp, clicks = _window(stats[c.id], c, d_since, None)
        pspend, _, _ = _window(stats[c.id], c, d_prev, d_since)
        ls = lead_stats(rows_by_campaign[c.id], [l for l in sold if l.campaign_id == c.id], c.product_id)
        camp[c.id] = {**campaign_out(c), **ls, "period_spend": round(spend, 2), "period_impressions": imp, "period_clicks": clicks,
                      "ctr": _rate(clicks, imp, True), "cpl": _rate(spend, ls["leads"]), "cpw": _rate(spend, ls["won"]),
                      "conv": _rate(ls["leads"], clicks, True),
                      "roas": _rate(ls["revenue"], spend), "prev_spend": round(pspend, 2), "prev_leads": prev_by_campaign[c.id],
                      "leads_change": _change(ls["leads"], prev_by_campaign[c.id]),
                      "trend": _trend(stats[c.id], c, rows_by_campaign[c.id], days, now),
                      "tracked": bool(stats[c.id]) or c.spend > 0}
    cpls = [x["cpl"] for x in camp.values() if x["cpl"]]
    account_cpl = median(cpls) if cpls else None

    def target_for(c) -> Optional[float]:
        p = next((p for p in products if p.id == c["product_id"]), None)
        return (p.target_cpl if p and p.target_cpl else None) or account_cpl

    names = {p.id: p.name for p in products}
    for x in camp.values():
        x["target_cpl"] = target_for(x)
        x["target_own"] = bool(next((p.target_cpl for p in products if p.id == x["product_id"]), None))
        x["health"] = _health(x)
        x["health_why"] = _health_why(x)
        x["verdict"] = judge(x["period_spend"], x["leads"], x["period_clicks"], x["target_cpl"])["verdict"]  # Home: scale / fix / pause
        x["product_name"] = names.get(x["product_id"])
        x["fix"] = fix_for(x, sites) if x["status"] == "active" and (x["verdict"] in ("fix", "pause") or x["health"] == "attention") else None

    out_products = []
    for p in products:
        cs = [camp[c.id] for c in campaigns if c.product_id == p.id]
        rows = [l for l in in_period if l.product_id == p.id]
        prev_rows = [l for l in in_prev if l.product_id == p.id]
        bought = [l for l in sold if l.product_id == p.id]
        ls = lead_stats(rows, bought, p.id)
        spend = round(sum(c["period_spend"] for c in cs), 2)
        month_spend = _month_spend(stats, [c for c in campaigns if c.product_id == p.id], now)
        out_products.append({**product_out(p), **ls, "spend": spend, **ad_stats(rows, bought, spend, p.id),
                             "leads_change": _change(len(rows), len(prev_rows)),
                             "month_spend": month_spend, "month_projection": _project(month_spend, now),
                             "campaigns": cs, "pages": [_page(s) for s in sites if s.product_id == p.id]})
    unassigned = {"campaigns": [camp[c.id] for c in campaigns if not c.product_id],
                  "pages": [_page(s) for s in sites if not s.product_id]}
    total_spend = round(sum(x["period_spend"] for x in camp.values()), 2)
    prev_spend = round(sum(x["prev_spend"] for x in camp.values()), 2)
    totals = lead_stats(in_period, sold)
    prev_ad = ad_stats(in_prev, sold_prev, prev_spend)
    kpis = {**totals, "spend": total_spend, "spend_change": _change(total_spend, prev_spend),
            "leads_change": _change(len(in_period), len(in_prev)), **ad_stats(in_period, sold, total_spend),
            "prev_cpl": prev_ad["cpl"], "prev_cpw": prev_ad["cpw"], "prev_won": len(sold_prev),
            "won_earlier": sum(l.created_at < since for l in sold),  # bought now, first asked before this period
            "active_campaigns": sum(c.status == "active" for c in campaigns)}
    keen = keen_waiting(db, user.id, leads, now)
    kpis["keen_waiting"] = len(keen)  # ready or interested (green, yellow) and still waiting, however old
    return {"days": days, "kpis": kpis, "products": out_products, "unassigned": unassigned, "campaigns": camp,
            "account_cpl": account_cpl, "leads": leads, "sites": sites, "now": now, "raw_products": products,
            "raw_campaigns": campaigns, "junk_ids": junk_ids, "marks": marks, "keen": keen}


def _to_call(keen: list, now: datetime) -> list:
    """Worth a call now: not someone who only just arrived and is getting the automatic hello."""
    return [l for l in keen if now - l.created_at > timedelta(minutes=30)]


def _page(s: Site) -> dict:
    return {"id": s.id, "name": s.name, "published": s.published, "visits": s.visits, "url": f"{settings.public_url}/s/{s.slug}",
            "slug": s.slug, "product_id": s.product_id}


def _trend(stats: list, c: Campaign, leads: list, days: int, now: datetime) -> list:
    """Per-day leads and spend for a sparkline (spend from snapshot differences)."""
    n = min(days, 30)
    out = []
    prev = None
    start = (now - timedelta(days=n + 1)).date()  # end at yesterday: today is still a partial day
    by_day = {s.day: s for s in stats}
    base = [s for s in stats if s.day < start.isoformat()]
    prev = base[-1].spend if base else (0.0 if stats else None)
    for i in range(1, n + 1):
        d = (start + timedelta(days=i)).isoformat()
        spend = None
        if d in by_day and prev is not None:
            spend, prev = round(max(0.0, by_day[d].spend - prev), 2), by_day[d].spend
        out.append({"day": d, "leads": sum(l.created_at.date().isoformat() == d for l in leads), "spend": spend})
    return out


def _health(x: dict) -> str:
    if x["status"] == "draft":
        return "draft"
    if x["status"] == "paused":
        return "paused"
    if not x["period_spend"] and not x["period_impressions"]:
        return "no_data"
    t = x["target_cpl"]
    if x["platform"] == "other" and not x["period_clicks"] and not x["leads"]:
        return "untracked"
    if not x["leads"]:
        return "attention" if x["period_clicks"] >= 30 or (t and x["period_spend"] >= 2 * t) else "learning"
    if t and x["cpl"] > 1.5 * t:
        return "attention"
    if t and x["cpl"] <= 0.8 * t:
        return "great"
    return "ok"


def _rs(v: float) -> str:
    return f"₹{v:,.0f}"


def _in(n: float) -> str:
    """Indian digit grouping (1,99,970), as the screen around these sentences writes its numbers."""
    s = f"{n:.0f}"
    head, tail = s[:-3], s[-3:]
    return (re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head) + "," if head else "") + tail


def _landing_site(link: str, sites: list) -> Optional[Site]:
    """The owner's page an ad sends people to, or None (a page made elsewhere, or no link)."""
    u = urlsplit(link or "")
    host, path = (u.hostname or "").lower(), u.path.rstrip("/")
    for s in sites:
        d = urlsplit(s.deploy_url or "")
        if (path == f"/s/{s.slug}" or (s.custom_domain and host == s.custom_domain.lower())
                or (d.hostname and host == d.hostname.lower() and path == d.path.rstrip("/"))):
            return s
    return None


def fix_for(x: dict, sites: list) -> dict:
    """The likeliest reason an ad's leads cost too much, and one change ready to look at (Home's "Fix it").

    Follows a lead's own path: saw the ad -> clicked -> left their details. The first step that loses too many people
    is the cause. `to` opens the place that fixes it with the request already written; nothing runs until the owner
    presses the button there. A live ad's words can't be edited, so an ad fix is a new version of it."""
    cr = x.get("creative") or {}
    imp, clicks, leads, name = x["period_impressions"], x["period_clicks"], x["leads"], x["name"]
    ad = lambda ask: f"/app/campaigns/{x['platform'] if x['platform'] in ('meta', 'google', 'linkedin') else 'meta'}?" + urlencode(
        {"view": "prompt", "prompt": f"A new version of the ad “{name}”{ask}"})
    offer = f" for the offer “{cr['headline']}”" if cr.get("headline") else ""
    if imp >= 2000 and x["ctr"] is not None and x["ctr"] < 0.8:
        return {"cause": "Few people click the ad", "why": f"{_in(imp)} people saw it and {_in(clicks)} clicked ({x['ctr']}%). Above 1% is good.",
                "change": "A new version with a stronger picture and first line.", "label": "Make a new version",
                "to": ad(f"{offer}, with a stronger picture and a first line that says why to click.")}
    if clicks >= 50 and (x["conv"] or 0) < 2:
        why = f"{_in(clicks)} people clicked and {leads or 'none'} left their details."
        # On Meta, a lead ad opens Meta's own form and a WhatsApp ad opens a chat: the page never sees those people.
        to_page = cr.get("destination") != "whatsapp" and not (x["platform"] == "meta" and x["objective"] == "leads")
        site = _landing_site(cr.get("link", ""), sites) if to_page else None
        if site:
            return {"cause": "People click, then leave the page", "why": why,
                    "change": f"A shorter form and a clearer offer at the top of “{site.name}”.", "label": "Improve the page",
                    "to": f"/app/pages?{urlencode({'site': site.id, 'ask': 'Make the enquiry form shorter (name and phone only) and put the offer and one clear button at the top.'})}"}
        return {"cause": "People click, but don't get in touch", "why": why,
                "change": "A new version with a clearer offer, so the people who click are ready to ask.", "label": "Make a new version",
                "to": ad(f"{offer}, saying clearly what people get and what happens after they get in touch.")}
    seen = f"{_in(clicks)} clicks for ₹{_in(x['period_spend'])}, or ₹{_in(x['period_spend'] / clicks)} each." if clicks else f"₹{_in(x['period_spend'])} spent and nobody has clicked yet."
    return {"cause": "Each click costs too much" if clicks else "Nobody clicks the ad", "why": seen,
            "change": "A new version aimed at people closer to buying.", "label": "Make a new version",
            "to": ad(f"{offer}, aimed at people near us who are ready to buy.")}


def _health_why(x: dict) -> str:
    """Why a campaign is marked as it is, in one line with the numbers behind it (owner, 2026-11-29: "why does it
    need my attention?")."""
    h, t = x.get("health"), x.get("target_cpl")
    if h == "attention" and not x["leads"]:
        return (f"{x['period_clicks']} clicks and no leads yet" if x["period_clicks"] >= 30
                else f"{_rs(x['period_spend'])} spent, twice the {_rs(t)} a lead you aim for, and no leads yet")
    if h == "attention":
        r = x["cpl"] / t
        times = f"about {r:.0f}×" if r >= 2.5 else f"{r:.1f}×"
        return f"Each lead costs {_rs(x['cpl'])}, {times} the {_rs(t)} you aim for. Check the ad and its page."
    if h == "great":
        return f"Each lead costs {_rs(x['cpl'])}, under your {_rs(t)} target"
    if h == "ok" and t:
        return f"Each lead costs {_rs(x['cpl'])}, near your {_rs(t)} target"
    if h == "learning":
        return "Still learning: too few clicks to judge yet"
    if h == "untracked":
        return "Results aren't tracked yet: enter them by hand or add its tracking link"
    return ""


def _month_spend(stats: dict, cs: list, now: datetime) -> float:
    first = now.date().replace(day=1)
    before = (first - timedelta(days=1)).isoformat()
    total = 0.0
    for c in cs:
        snaps = stats[c.id]
        if not snaps:
            continue
        base = [s for s in snaps if s.day <= before]
        total += max(0.0, c.spend - (base[-1].spend if base else 0.0))
    return round(total, 2)


def _project(month_spend: float, now: datetime) -> float:
    dim = calendar.monthrange(now.year, now.month)[1]
    return round(month_spend / max(1, now.day) * dim, 2)


# ---- next steps ------------------------------------------------------------------------------------------
def rec(key, priority, title, why, action, impact="", product_id=None, campaign_id=None, group="fix", alt=None, notes=None):
    return {"key": key, "priority": priority, "group": group, "title": title, "why": why, "impact": impact, "action": action,
            "alt": alt, "notes": notes or [], "product_id": product_id, "campaign_id": campaign_id}


PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def recommendations(db: Session, user: User, ctx: dict) -> list:
    """Explainable next steps. One card per campaign (its biggest issue, other issues as notes); budget moves stay
    inside a product (leads for different products aren't worth the same); no "scale" while a product is over pace."""
    now, out, days = ctx["now"], [], ctx["days"]
    camp = ctx["campaigns"]
    over_pace = {p["id"] for p in ctx["products"]
                 if p["status"] == "active" and p["monthly_budget"] and p["month_projection"] > 1.15 * p["monthly_budget"]}

    # 1. Ready and interested leads waiting: the fastest money on the table.
    hot = _to_call(ctx["keen"], now)
    if hot:
        n = min(len(hot), 5)
        out.append(rec(f"call_hot:{now.date()}", "high", f"Call your {n} readiest lead{'s' if n > 1 else ''} now",
                       f"{len(hot)} ready or interested lead{'s are' if len(hot) > 1 else ' is'} still waiting for you. "
                       "Leads called within an hour are far more likely to buy.",
                       {"type": "call_hot_leads", "label": f"Voice agent calls the top {n}", "count": n},
                       impact=f"{len(hot)} waiting", group="leads"))

    # 2. Budget moves inside each product: from its most to its least expensive leads.
    moves = {}
    for p in ctx["products"]:
        live_ = [c for c in p["campaigns"] if c["status"] == "active" and c["leads"] >= 2 and c["cpl"] and c["daily_budget"] > 0]
        if len(live_) < 2:
            continue
        best, worst = min(live_, key=lambda c: c["cpl"]), max(live_, key=lambda c: c["cpl"])
        if worst["cpl"] > 1.3 * best["cpl"]:
            shift = max(1, round(worst["daily_budget"] * 0.3))
            gain = shift * 7 / best["cpl"] - shift * 7 / worst["cpl"]
            moves[worst["id"]] = {"type": "move_budget", "label": f"Move {money(shift)}/day to “{best['name']}”",
                                  "from": worst["id"], "to": best["id"], "amount": shift,
                                  "gain": max(1, round(gain)), "best": best}

    # 3. Campaigns: the biggest issue becomes the card, the rest become notes.
    for c in camp.values():
        cid, pid, name = c["id"], c["product_id"], c["name"]
        if c["status"] == "draft":
            if now - datetime.fromisoformat(c["created_at"]) > timedelta(days=3):
                out.append(rec(f"draft:{cid}", "low", f"Launch or delete the draft “{name}”", "It's been a draft for over 3 days.",
                               {"type": "open", "label": "Open campaign", "to": f"/app/campaigns/{c['platform']}"},
                               campaign_id=cid, product_id=pid, group="tidy"))
            continue
        if c["status"] != "active":
            continue
        t, spend, leads, clicks = c["target_cpl"], c["period_spend"], c["leads"], c["period_clicks"]
        weekly = money(spend / days * 7)
        found = []  # (rec, note text)
        # Pause, fix and scale only when luck alone is unlikely to explain the numbers (app/judge.py).
        j = judge(spend, leads, clicks, t)
        verdict = j["verdict"]
        if c["platform"] == "other" and not clicks and not leads and spend > 0:
            found.append((rec(f"track:{cid}", "medium", f"Track the leads from “{name}”",
                              f"{money(spend)} spent and no leads linked to it yet. Put its tracking link or a QR code in the ad, "
                              "and set the lead's campaign when people say how they heard of you.",
                              {"type": "ack", "label": "Got it"}, campaign_id=cid, product_id=pid, group="tidy"), None))
        elif verdict == "pause":
            found.append((rec(f"pause:{cid}", "high", f"Pause “{name}”: {money(spend)} spent, no leads",
                              f"{clicks} clicks and {money(spend)} in {days} days without a single lead.",
                              {"type": "pause_campaign", "label": "Pause campaign"}, impact=f"Save about {weekly}/week",
                              campaign_id=cid, product_id=pid), None))
        elif verdict == "fix":
            mv = moves.pop(cid, None)
            alt = {k: v for k, v in mv.items() if k not in ("gain", "best")} if mv else None
            found.append((rec(f"fix:{cid}", "high", f"“{name}” costs {money(c['cpl'])} per lead",
                              f"That's {round(c['cpl'] / t, 1)}× the {money(t)} target."
                              + (f" “{mv['best']['name']}” gets them for {money(mv['best']['cpl'])}." if mv else ""),
                              {"type": "pause_campaign", "label": "Pause campaign"}, alt=alt,
                              impact=(f"≈ +{mv['gain']} leads/week by moving budget" if mv else f"Save about {weekly}/week"),
                              campaign_id=cid, product_id=pid), None))
        elif verdict == "scale" and c["daily_budget"] > 0 and pid not in over_pace:
            new = round(c["daily_budget"] * 1.2)
            extra = (new - c["daily_budget"]) * 7 / c["cpl"]
            found.append((rec(f"scale:{cid}", "medium", f"Scale “{name}”: your cheapest leads",
                              f"{money(c['cpl'])} per lead vs a {money(t)} target. Raise the daily budget {money(c['daily_budget'])} → {money(new)}.",
                              {"type": "scale_budget", "label": f"Raise to {money(new)}/day", "daily_budget": new},
                              impact=f"≈ +{max(1, round(extra))} leads/week", campaign_id=cid, product_id=pid, group="grow"), None))
        if c["period_impressions"] >= 2000 and c["ctr"] is not None and c["ctr"] < 0.8:
            found.append((rec(f"creative:{cid}", "medium", f"Refresh the ad creative for “{name}”",
                              f"Only {c['ctr']}% of people who saw it clicked (good is above 1%).",
                              {"type": "open", "label": "Make new creatives", "to": "/app/pictures"}, impact="More clicks for the same spend",
                              campaign_id=cid, product_id=pid, group="grow"),
                          f"Only {c['ctr']}% click the ad: refresh the creative."))
        if clicks >= 50 and c["conv"] is not None and c["conv"] < 2:
            found.append((rec(f"page:{cid}", "medium", f"The landing page behind “{name}” converts {c['conv']}%",
                              f"{clicks} clicks turned into {leads} lead{'s' if leads != 1 else ''}. Shorten the form or sharpen the offer.",
                              {"type": "open", "label": "Improve the page", "to": "/app/pages"}, impact="Same clicks, more leads",
                              campaign_id=cid, product_id=pid, group="grow"),
                          f"The page converts {c['conv']}% of clicks: shorten the form or sharpen the offer."))
        if found:
            found.sort(key=lambda x: PRIORITY_ORDER[x[0]["priority"]])
            main = found[0][0]
            main["notes"] = [note for r, note in found[1:] if note]
            out.append(main)

    # Moves not already offered on a "fix" card.
    for wid, mv in moves.items():
        w = camp[wid]
        out.append(rec(f"move:{wid}:{mv['to']}", "medium", f"Move {money(mv['amount'])}/day from “{w['name']}” to “{mv['best']['name']}”",
                       f"Both sell the same product: {money(w['cpl'])} vs {money(mv['best']['cpl'])} per lead. Same total budget, cheaper leads.",
                       {k: v for k, v in mv.items() if k not in ("gain", "best")} | {"label": "Move the budget"},
                       impact=f"≈ +{mv['gain']} leads/week", product_id=w["product_id"], group="grow"))

    # 4. Products: pacing, profit and coverage.
    for p in ctx["products"]:
        if p["status"] != "active":
            continue
        if p["id"] in over_pace:
            ratio = p["monthly_budget"] / p["month_projection"]
            out.append(rec(f"pace:{p['id']}:{now:%Y-%m}", "high", f"“{p['name']}” is on pace to overspend",
                           f"Projected {money(p['month_projection'])} this month against a {money(p['monthly_budget'])} budget.",
                           {"type": "trim_budgets", "label": f"Trim its daily budgets {round((1 - ratio) * 100)}%", "product_id": p["id"], "ratio": round(ratio, 3)},
                           impact=f"Stay within {money(p['monthly_budget'])}", product_id=p["id"]))
        if p["spend"] > 0 and p["ad_won"] and p["roas"] is not None and p["roas"] < 1:
            out.append(rec(f"roas:{p['id']}", "high", f"“{p['name']}” is losing money on ads",
                           f"Customers from its ads paid {money(p['ad_revenue'])}, against {money(p['spend'])} spent.",
                           {"type": "scroll", "label": "Review its campaigns", "to": f"#product-{p['id']}"}, product_id=p["id"]))
        if not p["target_cpl"] and any(c["status"] == "active" and c["period_spend"] > 0 for c in p["campaigns"]):
            # Without its own target a campaign is only compared with the account's other campaigns. On the bench
            # (scripts/suggestion_bench.py) that drops right answers from about 86% to 64%, so this is worth asking.
            mine = [l for l in ctx["leads"] if l.product_id == p["id"]]
            won = sum(l.stage == "won" for l in mine)
            even = round(p["price"] * won / len(mine)) if p["price"] and won and len(mine) >= 10 else None
            out.append(rec(f"target:{p['id']}", "medium", f"Set what a lead for “{p['name']}” is worth to you",
                           (f"{won} of your last {len(mine)} leads for it bought, at {money(p['price'])}, so a lead is worth about "
                            f"{money(even)} before costs. " if even else "")
                           + "With a target, AIMVA can tell a campaign that's really too expensive from one having a slow week.",
                           ({"type": "set_target", "label": f"Use {money(even)} a lead", "product_id": p["id"], "target_cpl": even}
                            if even else {"type": "scroll", "label": "Set a target", "to": f"#product-{p['id']}"}),
                           impact="Sharper suggestions", product_id=p["id"], group="tidy"))
        if not p["campaigns"]:
            out.append(rec(f"advertise:{p['id']}", "medium", f"Start advertising “{p['name']}”", "No campaign is selling it yet.",
                           {"type": "open", "label": "Create a campaign", "to": "/app/campaigns/meta"}, product_id=p["id"], group="grow"))
        if not p["pages"]:
            out.append(rec(f"landing:{p['id']}", "medium", f"Give “{p['name']}” its own landing page",
                           "A focused page converts better than a generic one, and lets AIMVA credit leads to the right campaign.",
                           {"type": "open", "label": "Create a page", "to": "/app/pages"}, product_id=p["id"], group="grow"))

    # 5. Follow-ups and housekeeping.
    stale = [l for l in ctx["leads"] if l.stage == "contacted" and now - l.created_at > timedelta(days=7)]
    if stale:
        out.append(rec(f"followup:{now.date()}", "medium", f"Follow up {len(stale)} lead{'s' if len(stale) > 1 else ''} waiting over a week",
                       "They were contacted but haven't moved on. A WhatsApp nudge revives many of them.",
                       {"type": "open", "label": "Open these leads", "to": "/app/leads?stage=contacted"}, group="leads"))
    loose = ctx["unassigned"]["campaigns"]
    if loose and ctx["raw_products"]:
        out.append(rec("link:campaigns", "low", f"Link {len(loose)} campaign{'s' if len(loose) > 1 else ''} to a product",
                       "So their spend and leads count towards the right product.",
                       {"type": "scroll", "label": "Show them", "to": "#campaigns"}, group="tidy"))
    # Hide what the user snoozed, dismissed or recently acted on.
    hidden = {d.key for d in db.scalars(select(Decision).where(Decision.user_id == user.id, Decision.until > now))}
    return sorted([r for r in out if r["key"] not in hidden], key=lambda r: PRIORITY_ORDER[r["priority"]])


def plan(ctx: dict) -> dict:
    """The next 7 days at the current pace."""
    k, d = ctx["kpis"], ctx["days"]
    leads_week = round(k["leads"] / d * 7, 1)
    spend_week = round(k["spend"] / d * 7, 2)
    budget_week = round(sum(c["daily_budget"] for c in ctx["campaigns"].values() if c["status"] == "active") * 7, 2)
    ad_week = k["ad_leads"] / d * 7  # cost per lead counts only the leads the ads bring (compute.ad_stats)
    return {"leads_next_7": leads_week, "spend_next_7": spend_week, "planned_budget_7": budget_week,
            "cpl_next_7": round(spend_week / ad_week, 2) if ad_week else None}


def _journey(db: Session, user: User, rows: list) -> dict:
    """How far each of these leads got: a reply, a call, a booked visit, a sale. Counted per lead, so every step is
    "x of the leads you got", never more than the step before it in spirit (a lead can be booked without a call)."""
    if not rows:
        return {"replied": 0, "called": 0, "booked": 0, "won": 0}
    ids = [l.id for l in rows]
    by_contact = {}
    for l in rows:
        for c in _contacts(l.phone):
            by_contact.setdefault(c, set()).add(l.id)
    messaged = set()
    if by_contact:
        for contact in db.scalars(select(WaMessage.contact).where(WaMessage.user_id == user.id, WaMessage.direction == "out",
                                                                  WaMessage.contact.in_(list(by_contact))).distinct()):
            messaged |= by_contact.get(contact, set())
    called = set(db.scalars(select(Call.lead_id).where(Call.user_id == user.id, Call.lead_id.in_(ids), Call.status != "failed")))
    booked = set(db.scalars(select(Booking.lead_id).where(Booking.user_id == user.id, Booking.lead_id.in_(ids),
                                                          Booking.kind == "visit", Booking.status != "cancelled")))
    # Someone answered the lead: a WhatsApp message went out, a call happened, or the owner moved it on by hand.
    won = {l.id for l in rows if l.stage == "won"}
    replied = {l.id for l in rows if l.id in messaged or l.id in called or l.stage in ("contacted", "qualified", "won")}
    # The last step is the business's goal: a booked visit for a clinic or salon, a sale for a shop. Either counts.
    return {"replied": len(replied), "called": len(called), "booked": len((booked - {None}) | won), "won": len(won)}


def funnel(db: Session, user: User, ctx: dict) -> dict:
    """The period's result in one fixed order: ad seen, clicked, lead, got a reply, called, booked, won.

    The steps cover leads made in the period and what has happened to them since; `won` and `revenue` are the sales
    closed in the period, whenever the lead first asked. Ad steps are
    None when no campaign reports them, so the page can say "not tracked" instead of showing a fake zero.
    Fake leads are left out of every step, as on the Leads page, and counted once in `junk`."""
    now, d = ctx["now"], ctx["days"]
    since, prev_since = now - timedelta(days=d), now - timedelta(days=d * 2)
    real = [l for l in ctx["leads"] if l.id not in ctx["junk_ids"]]
    rows = [l for l in real if l.created_at >= since]
    prev = [l for l in real if prev_since <= l.created_at < since]
    camps = list(ctx["campaigns"].values())
    tracked = [c for c in camps if c["tracked"]]
    seen = sum(c["period_impressions"] for c in tracked) if any(c["impressions"] for c in tracked) else None
    clicked = sum(c["period_clicks"] for c in tracked) if any(c["clicks"] for c in tracked) else None
    now_j, prev_j = _journey(db, user, rows), _journey(db, user, prev)
    k = ctx["kpis"]
    spend = k["spend"]
    prev_spend = round(sum(c["prev_spend"] for c in camps), 2)
    # Cost per lead and per customer count only real leads that came from the ads (compute.ad_stats).
    paid = lambda ls: [l for l in ls if l.campaign_id]  # noqa: E731
    booked_paid = _journey(db, user, paid(rows))["booked"] if spend else 0
    prev_booked_paid = _journey(db, user, paid(prev))["booked"] if prev_spend else 0
    # An ad made outside AIMVA (its lead form comes in, but there is no campaign here to match it to).
    other_ads = sum(not l.campaign_id and l.source in AD_SOURCES for l in rows)
    steps = reading(ctx, seen, clicked, len(rows), now_j)
    colours = Counter(ctx["marks"][l.id]["colour"] for l in rows)
    return {
        "days": d, "since": since.date().isoformat(), "until": now.date().isoformat(),
        "has_ads": bool(camps), "spend_tracked": bool(tracked), "any_leads": bool(ctx["leads"]),
        "seen": seen, "clicked": clicked, "leads": len(rows), **now_j, "won": k["won"], "won_earlier": k["won_earlier"],
        "revenue": k["revenue"], "spend": spend,
        # No spend means "not known", not ₹0 a lead.
        "ad_leads": k["ad_leads"], "ad_won": k["ad_won"], "other_ads": other_ads, "junk": k["junk"],
        "lost_why": dict(Counter(r for l in rows if l.stage == "lost" and (r := (l.synced or {}).get("lost_reason"))).most_common()),
        "coupons": dict(Counter(c["code"] for l in real if l.stage == "won" for c in (l.synced or {}).get("coupons") or []
                                if c["at"] >= since.isoformat()).most_common(10)),
        "colours": {c: colours[c] for c in ("green", "yellow", "orange")},  # lost and opted-out leads have none
        "per_lead": k["cpl"] if spend else None, "per_booking": _rate(spend, booked_paid) if spend else None,
        "prev": {"leads": len(prev), "booked": prev_j["booked"], "won": k["prev_won"], "spend": prev_spend,
                 "per_lead": k["prev_cpl"] if prev_spend else None,
                 "per_booking": _rate(prev_spend, prev_booked_paid) if prev_spend else None},
        "reading": [t for t, *_ in steps],
        # The first sentence is the one thing to do next; the button opens the place where it is done.
        "next": {"text": steps[0][0], "label": steps[0][1], "to": steps[0][2]},
    }


def reading(ctx: dict, seen, clicked, leads: int, j: dict) -> list:
    """Up to three plain sentences on what the numbers mean and what to do, biggest leak first. Rules only, so each
    sentence can be checked against the numbers right above it. Each is (sentence, button, where the button goes)."""
    d, spend = ctx["days"], ctx["kpis"]["spend"]
    out = []
    if not leads:
        if fakes := ctx["kpis"]["junk"]:
            out.append((f"Only fake leads came in these {d} days ({fakes}). Check them, and ask one more question on your form to put fakes off.", "See the fake ones", "/app/leads?colour=red"))
        elif spend:
            out.append((f"You spent {money(spend)} in these {d} days but got no leads. Check that the ad's form or page still works.", "Check the ad", "/app/campaigns"))
        elif ctx["raw_campaigns"] and all(c.status == "draft" for c in ctx["raw_campaigns"]):
            out.append((f"No leads in these {d} days. Your ad isn't running yet: post it, or share your page.", "Open your ad", "/app/campaigns"))
        elif ctx["raw_campaigns"]:
            out.append((f"No leads in these {d} days. Your campaigns may be paused or not tracked yet.", "Open your ads", "/app/campaigns"))
        else:
            out.append((f"No leads in these {d} days. Launch an ad or share your page to start getting enquiries.", "Make an ad", "/app/campaigns?view=prompt"))
        return out
    unreplied = leads - j["replied"]
    if unreplied:
        out.append((f"{unreplied} of {leads} lead{'s' if leads != 1 else ''} never got a reply. Reply to them today, newest first.", "Reply now", "/app/leads"))
    if j["replied"] and not j["booked"] and not j["won"]:
        out.append((f"{j['replied']} {'person' if j['replied'] == 1 else 'people'} got a reply but nobody booked yet. Offer a time in your reply, or call them.", "Open these leads", "/app/leads?stage=contacted"))
    from_ads = ctx["kpis"]["ad_leads"]  # walk-ins and people who found the page on their own didn't click an ad
    if clicked and clicked >= 20 and from_ads / clicked < 0.05:
        out.append((f"{clicked:,} people clicked your ads but {f'only {from_ads}' if from_ads else 'nobody'} left their details. Try a shorter form or a clearer offer.", "Open your ads", "/app/campaigns"))
    elif seen and seen >= 1000 and clicked is not None and clicked / seen < 0.005:
        out.append((f"{seen:,} people saw your ads but few clicked. Try a new picture or headline.", "Change the ad", "/app/campaigns"))
    if not out:
        out.append(("Nothing is leaking right now: leads are getting replies and booking. Keep the same pace.", "", ""))
    return out[:3]


def summary(ctx: dict, recs: list) -> str:
    k, d = ctx["kpis"], ctx["days"]
    if not ctx["raw_campaigns"] and not k["leads"]:
        return "No campaigns or leads yet. Add what you sell, then launch a campaign and a landing page for it."
    parts = [f"In the last {d} days you got {k['leads']} lead{'s' if k['leads'] != 1 else ''}"]
    if k["leads_change"] is not None:
        parts[-1] += f" ({'+' if k['leads_change'] >= 0 else ''}{k['leads_change']}% vs the period before)"
    if k["spend"]:
        parts.append(f"spent {money(k['spend'])}" + (f" at {money(k['cpl'])} for each real lead from your ads" if k["cpl"] else ""))
    # "Cheapest" only means something next to another campaign, and never for one the top advice says to fix.
    flagged = {r["campaign_id"] for r in recs if r["key"].split(":")[0] in ("pause", "fix")}
    priced = [c for c in ctx["campaigns"].values() if c["cpl"]]
    best = min(priced, key=lambda c: c["cpl"]) if len(priced) >= 2 else None
    if best and best["id"] not in flagged:
        parts.append(f"“{best['name']}” brings the cheapest leads")
    text = ", ".join(parts) + "."
    if recs:
        text += f" Top priority: {recs[0]['title'].rstrip('.')}."
    return text


def _public(ctx: dict) -> dict:
    return {k: v for k, v in ctx.items() if k in ("days", "kpis", "products", "unassigned", "account_cpl")}


@router.get("/api/command/overview")
def overview(days: int = Query(30, ge=7, le=90), user: User = Depends(current_user), db: Session = Depends(get_db)):
    ctx = compute(db, user, days)
    recs = recommendations(db, user, ctx)
    log = [{"id": d.id, "title": d.title, "decision": d.decision, "result": d.result, "note": d.note, "at": d.created_at.isoformat()}
           for d in db.scalars(select(Decision).where(Decision.user_id == user.id).order_by(Decision.created_at.desc()).limit(20))]
    return {**_public(ctx), "recommendations": recs, "plan": plan(ctx), "summary": summary(ctx, recs), "decisions": log,
            "funnel": funnel(db, user, ctx), "ads_manager": ads_manager_url(db, user, ctx)}


def ads_manager_url(db: Session, user: User, ctx: dict) -> Optional[str]:
    """A quiet way out to Meta's own deep view, for an owner with Meta campaigns. Results stays the simple view."""
    if not any(c.platform == "meta" and c.external_id for c in ctx["raw_campaigns"]):
        return None
    from ..models import Integration
    integ = db.scalar(select(Integration).where(Integration.user_id == user.id, Integration.provider == "meta"))
    act = str((integ.meta or {}).get("ad_account_id") or "").removeprefix("act_") if integ else ""
    base = "https://adsmanager.facebook.com/adsmanager/manage/campaigns"
    return f"{base}?act={act}" if act.isdigit() else base


@router.get("/api/command/brief")
def ai_brief(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """An optional AI-written weekly brief over the same numbers (falls back to the rule-based summary)."""
    rate_limit(f"brief:{user.id}", 10, 600)
    ctx = compute(db, user, 7)
    recs = recommendations(db, user, ctx)
    base = summary(ctx, recs)
    write = writer(db, user.id, agent="analyst")
    if not write:
        return {"source": "rules", "text": base}
    facts = {"kpis": ctx["kpis"], "products": [{k: p[k] for k in ("name", "leads", "spend", "cpl", "won", "revenue", "roas")} for p in ctx["products"]],
             "campaigns": [{k: c[k] for k in ("name", "platform", "status", "period_spend", "leads", "cpl", "ctr", "health")} for c in ctx["campaigns"].values()],
             "next_steps": [r["title"] for r in recs[:5]]}
    text = write("You are a calm, practical marketing advisor for a small business. In under 120 words, using only these numbers "
                 f"(currency {CUR}), say how the week went and what to do next, in plain language. No preamble.\n{facts}", max_tokens=400)
    return {"source": "ai", "text": text.strip()} if text else {"source": "rules", "text": base}


def answer(db: Session, user: User, question: str) -> str:
    """Home's Ask box: answer a question about the owner's own campaigns, leads, pages and products with their real
    numbers (last 30 days), plus the top advice. Falls back to the rule-based summary when no AI writer is set."""
    ctx = compute(db, user, 30)
    recs = recommendations(db, user, ctx)
    base = summary(ctx, recs)
    write = writer(db, user.id, agent="analyst")
    if not write:
        return base
    profile = (user.onboarding_answers or {}).get("profile") or {}
    facts = {"business": {"name": user.company or profile.get("name"), "industry": user.industry or profile.get("industry"),
                          "city": profile.get("city")},
             "period_days": 30, "kpis": ctx["kpis"],
             "products": [{k: p.get(k) for k in ("name", "leads", "spend", "cpl", "won", "revenue", "roas", "leads_change",
                                                  "month_spend", "month_projection")} | {"pages": len(p["pages"])}
                          for p in ctx["products"]],
             "campaigns": [{k: c.get(k) for k in ("name", "platform", "status", "period_spend", "leads", "cpl", "ctr", "health")}
                           for c in ctx["campaigns"].values()],
             "pages": [{k: v for k, v in _page(s).items() if k in ("name", "published", "visits")} for s in ctx["sites"]][:10],
             "advice": [{"do": r["title"], "why": r["why"], "how": r["action"], "impact": r["impact"]} for r in recs[:5]]}
    text = write("You are the in-app assistant of a marketing app for a small Indian business. Answer the owner's question "
                 f"using only these facts (currency {CUR}). Be specific: name the campaign, product or page, quote the numbers "
                 "(leads, spend, cost per lead, change vs the period before) and say what they mean in plain words. Then give "
                 "one or two concrete next steps from the advice. If the facts can't answer it, say what's missing and how to "
                 "add it in the app. Under 180 words, no preamble, no made-up numbers.\n"
                 f"Question: {question}\nFacts: {facts}", max_tokens=600)
    return text.strip() if text else base


class DecideIn(BaseModel):
    decision: Literal["accepted", "snoozed", "dismissed"]
    note: str = Field("", max_length=500)
    alt: bool = False  # accept the card's alternative action instead (e.g. move budget instead of pausing)


def _camp(db: Session, user: User, cid) -> Campaign:
    c = db.get(Campaign, int(cid)) if str(cid).isdigit() else None
    if not c or c.user_id != user.id:
        raise HTTPException(404, "That campaign no longer exists.")
    return c


def execute(db: Session, user: User, r: dict) -> str:
    """Run a recommendation's action. Only safe, reversible changes run here; everything else opens a page."""
    a = r["action"]
    t = a["type"]
    if t == "pause_campaign":
        c = _camp(db, user, r["campaign_id"])
        update_campaign(c.id, CampaignPatch(status="paused"), user, db)
        return f"Paused “{c.name}”. You can resume it any time."
    if t == "scale_budget":
        c = _camp(db, user, r["campaign_id"])
        old = c.daily_budget
        update_campaign(c.id, CampaignPatch(daily_budget=float(a["daily_budget"])), user, db)
        return f"“{c.name}” daily budget {money(old)} → {money(a['daily_budget'])}."
    if t == "move_budget":
        src, dst = _camp(db, user, a["from"]), _camp(db, user, a["to"])
        amount = min(float(a["amount"]), src.daily_budget)
        update_campaign(src.id, CampaignPatch(daily_budget=round(src.daily_budget - amount, 2)), user, db)
        update_campaign(dst.id, CampaignPatch(daily_budget=round(dst.daily_budget + amount, 2)), user, db)
        return f"Moved {money(amount)}/day from “{src.name}” to “{dst.name}”."
    if t == "trim_budgets":
        p = _product(db, user, a["product_id"])
        ratio = max(0.1, min(1.0, float(a["ratio"])))
        changed = 0
        for c in db.scalars(select(Campaign).where(Campaign.user_id == user.id, Campaign.product_id == p.id, Campaign.status == "active")):
            update_campaign(c.id, CampaignPatch(daily_budget=round(c.daily_budget * ratio, 2)), user, db)
            changed += 1
        return f"Trimmed {changed} daily budget{'s' if changed != 1 else ''} for “{p.name}” by {round((1 - ratio) * 100)}%."
    if t == "set_target":
        p = _product(db, user, a["product_id"])
        p.target_cpl = max(1.0, min(1e7, float(a["target_cpl"])))
        db.commit()
        return f"“{p.name}” now aims for {money(p.target_cpl)} a lead. Change it any time under the product."
    if t == "call_hot_leads":
        from .voice import place_phone_call
        agent = db.scalar(select(VoiceAgent).where(VoiceAgent.user_id == user.id).order_by(VoiceAgent.id))
        if not agent:
            raise HTTPException(400, "Create a voice agent first (Voice Agent page), then try again.")
        from ..lead_quality import WHY, grades, keen_waiting
        hot = [l for l in _to_call(keen_waiting(db, user.id, list(db.scalars(select(Lead).where(
            Lead.user_id == user.id, Lead.is_test.is_(false()))))), utcnow()) if l.phone][:5]
        if not hot:
            raise HTTPException(400, "None of these leads has a phone number. Open them in Leads to reach them another way.")
        from .. import consent
        g = grades(db, user.id, hot)
        # Owner rule: the assistant rings only leads who said yes to a call. Someone who asked for a person gets a person.
        hot = [l for l in hot if consent.may_ring(db, l) and g[l.id]["why"] != WHY["person"]]
        if not hot:
            raise HTTPException(400, "None of these leads agreed to an automated call. Call them yourself from Leads, "
                                     "or send them a WhatsApp message.")
        placed = later = 0
        for l in hot:
            c = place_phone_call(db, user, agent, l.phone, lead_id=l.id)  # raises a clear error if Twilio isn't connected
            if c.status == "scheduled":  # outside 9 am to 9 pm their time: placed when their hours open
                later += 1
            else:
                l.stage = "contacted" if l.stage == "new" else l.stage
                placed += 1
        db.commit()
        s = lambda n: "s" if n != 1 else ""
        if not later:
            return f"{agent.name} is calling {placed} ready lead{s(placed)}."
        from .. import call_hours
        held = f"{later} ready lead{s(later)} will be called from 9 am their time (calls only go out {call_hours.window_text()})."
        return f"{agent.name} is calling {placed} ready lead{s(placed)}. {held}" if placed else f"{agent.name}: {held}"
    return "Noted." if t == "ack" else "Opened."


@router.post("/api/command/recommendations/{key}/decide")
def decide(key: str, body: DecideIn, days: int = Query(30, ge=7, le=90), user: User = Depends(current_user),
           db: Session = Depends(get_db)):
    rate_limit(f"decide:{user.id}", 60, 300)
    ctx = compute(db, user, days)
    r = next((x for x in recommendations(db, user, ctx) if x["key"] == key), None)
    if not r:
        raise HTTPException(404, "That suggestion is no longer current. Refresh to see the latest.")
    if body.alt:
        if not r.get("alt"):
            raise HTTPException(400, "That suggestion has no alternative action.")
        r = {**r, "action": r["alt"]}
    from ..agents import actions
    result = actions.run_logged(db, user, r, via="app") if body.decision == "accepted" else ""
    hide = {"accepted": 7, "snoozed": 7, "dismissed": 30}[body.decision]
    d = Decision(user_id=user.id, key=key, title=r["title"], decision=body.decision, result=result, note=body.note.strip(),
                 until=utcnow() + timedelta(days=hide))
    db.add(d)
    db.commit()
    return {"ok": True, "result": result, "action": r["action"]}
