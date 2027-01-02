"""Launch Agent: from one link, brochure or sentence to everything needed to start getting leads.

Steps (each is recorded; a step that can't run is skipped with the reason, the rest still happen):
  1. read the facts      from the website link (import), the uploaded brochure, and/or the one-line description
  2. product              a Command Center product with the monthly budget, so results roll up in one place
  3. landing page         a Showcase page (or the best layout for the facts), written by AI from those facts only
  4. page fixes           the Page Fixer cleans up anything safe before the user sees it
  5. ad drafts            Meta / Google / LinkedIn drafts with copy, the page's photo and a tracked link
  6. voice assistant      a call-back assistant for the industry, if the user doesn't have one yet
  7. lead follow-up       the Lead Concierge is switched on for the new page's leads
Nothing goes live on its own unless the user asked to publish: ads stay drafts until they press Publish.
"""
import re
from typing import List, Literal, Optional

from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import Job, setting
from ..billing import agency_on
from ..config import settings
from ..models import AgentJob, Asset, BrandAsset, Campaign, Product, Site, User, VoiceAgent, utcnow
from ..quality import PLAYBOOKS, match_playbook

CTA = {"real_estate": "Book now", "healthcare": "Book now", "education": "Sign up", "restaurant": "Book now", "beauty": "Book now"}
FACT_KEYS = ("business", "industry", "audience", "offer", "headline", "subheadline", "about", "features", "faqs", "phone",
             "whatsapp", "contact_email", "address", "location_line", "price_from", "approvals", "amenities", "stats",
             "configurations", "distances")


class LaunchIn(BaseModel):
    url: str = Field("", max_length=500)  # the business's website, a project page, or a listing
    business: str = Field("", max_length=160)  # the business being launched; else read from the site, the profile or the description
    description: str = Field("", max_length=1000)  # or just one line: "3 BHK flats in Kokapet from ₹1.2 Cr, ready by 2027"
    reference_id: Optional[int] = None  # an uploaded brochure / document
    reference_ids: List[int] = Field(default_factory=list, max_length=10)  # or several, all read for the page
    product: str = Field("", max_length=160)
    monthly_budget: float = Field(0, ge=0, le=1e8)
    platforms: List[Literal["meta", "google", "linkedin"]] = Field(default_factory=lambda: ["meta"], max_length=3)
    publish: bool = False  # put the page live straight away
    image: str = Field("", max_length=1000)  # optional hero photo (https:// or asset:/brand:/ref: id)
    gallery: List[str] = Field(default_factory=list, max_length=8)  # more attached photos: the page's gallery
    confirmed: bool = False  # sign-up: the owner checked what was read, so their word beats a second reading
    motion: str = Field("", max_length=20)  # motion style for the page (app/site_motion.py), from the "/" menu or a typed "/smooth"


_DEAL = re.compile(r"\d+\s*%|\boff\b|\bfree\b|₹\s*\d|\brs\.?\s*\d|\bdiscount\b|\boffer\b", re.I)


def sentence_facts(desc: str) -> dict:
    """Rules backup for a one-line description, e.g. "Glow Salon in Kondapur, Hyderabad: haircuts, facials and bridal
    makeup for women. First facial 30% off." -> offer, location_line, audience and features. {} when nothing fits."""
    out, parts = {}, [p.strip() for p in re.split(r"(?<=[.!])\s+", desc.strip()) if p.strip()]
    deal = next((p for p in parts if _DEAL.search(p)), "")
    if deal and len(deal) <= 160:
        out["offer"] = deal.rstrip(".!")
    head = parts[0] if parts else ""
    if ":" in head and head != deal:
        who, what = head.split(":", 1)
        where = re.search(r"\b(?:in|at|near)\s+(.{3,80})$", who.strip(), re.I)
        if where:
            out["location_line"] = where.group(1).strip(" ,")
        what = what.strip().rstrip(".!")
        aud = re.search(r"\bfor\s+(.{3,160})$", what, re.I)
        if aud:
            out["audience"], what = aud.group(1).strip(), what[:aud.start()].strip()
        items = [i.strip(" ,") for i in re.split(r",|\band\b|&", what) if i.strip(" ,")]
        if 2 <= len(items) <= 8 and all(len(i) <= 40 for i in items):
            out["features"] = [i[0].upper() + i[1:] for i in items]
    return out


def _facts(db: Session, user: User, body: LaunchIn, job: Job) -> dict:
    from ..quality import visible_text
    from ..routers import sites
    from ..routers.providers import writer
    from ..routers.references import reference_text
    from .. import providers as P
    facts, write = {}, writer(db, user.id, "auto", agent="site_reader")
    if body.url:
        url = body.url.strip() if re.match(r"^https?://", body.url.strip(), re.I) else "https://" + body.url.strip()
        try:
            page = P.download(url, 3 * 1024 * 1024, "that website").decode("utf-8", errors="replace")
            facts.update(sites.extract_business(page, url))
            if write:
                facts.update({k: v for k, v in sites._ai_extract(write, visible_text(page)).items()
                              if k not in facts or k not in ("business", "phone", "whatsapp", "contact_email")})
            job.step("Read your website", detail=f"Found: {', '.join(sorted(facts)) or 'nothing usable'}")
        except P.ProviderError as e:
            job.step("Read your website", "failed", e.message)
    if _docs(body):
        text = reference_text(db, user.id, _docs(body), limit=12000)
        got = sites._ai_extract(write, text) if (write and text) else {}
        for k, v in got.items():
            facts.setdefault(k, v)
        job.step("Read your brochure", "done" if got else "skipped", f"Found: {', '.join(sorted(got))}" if got else
                 "No AI writer was free to read it; its text still briefs the page writer.")
    if body.description:
        # One sentence holds the name, place, services and deal: split them so the page leads with the deal, lists the
        # services and names the area, instead of repeating the whole sentence (owner, 2026-12-17: output must make sense).
        got = sites._ai_extract(write, body.description) if (write and not body.url) else {}
        for k, v in {**sentence_facts(body.description), **{k: v for k, v in got.items() if v}}.items():
            facts.setdefault(k, v)
        facts.setdefault("offer", body.description[:160])
        if len(body.description) > 160:
            facts.setdefault("about", body.description)
    if body.confirmed:
        from ..brand_source import use_confirmed
        facts = use_confirmed(user, facts)
    if body.business.strip():
        facts["business"] = body.business.strip()
    known = (user.onboarding_answers or {}).get("profile") or {}
    if known.get("services"):  # the owner ticked these themselves
        facts["features"] = known["services"][:6]
    if known.get("plain") and known.get("offer"):  # the clean line alone: services and area have their own places on the page
        facts["offer"] = known["offer"]
        if facts.get("about") == body.description:
            facts.pop("about")
    # The description often starts with the name ("SmileCare Dental, Kondapur…"): better than failing the launch.
    facts.setdefault("business", user.company or (short_name(body.description) if body.description else ""))
    if not facts.get("industry") and user.industry:
        facts["industry"] = PLAYBOOKS[match_playbook("", user.industry)]["label"]
    phone = ((user.onboarding_answers or {}).get("profile") or {}).get("phone")
    if phone:  # the number the owner gave at setup: customers can call or WhatsApp it from the page
        facts.setdefault("phone", phone)
    return {k: v for k, v in facts.items() if k in FACT_KEYS and v}


def _docs(body: LaunchIn) -> list:
    """Every attached document, in order, each once."""
    out = []
    for rid in ([body.reference_id] if body.reference_id else []) + list(body.reference_ids):
        if rid not in out:
            out.append(rid)
    return out[:10]


def _gallery(body: LaunchIn) -> list:
    """The other attached photos (not the hero), in order, for the page's gallery."""
    out = []
    for g in body.gallery:
        g = (g or "").strip()
        if g and g != body.image and g not in out and re.match(r"^(https://\S+|(asset|brand|ref):\d+)$", g):
            out.append(g)
    return out[:8]


def short_name(text: str) -> str:
    """“Skyline Heights: 2 & 3 BHK in Kokapet…” → “Skyline Heights”; otherwise the first few words."""
    text = text.strip()
    m = re.match(r"^(.{3,60}?)\s*(?::|\s[-–—|]\s)", text)
    if m:
        return m.group(1).strip()
    text = re.split(r",|;|\.\s|\s(?:from|starting|at|for just|with)\s", text, maxsplit=1)[0].strip().rstrip(".!")
    words = text.split()
    return " ".join(words[:7]) + ("…" if len(words) > 7 else "")


def _hero(db: Session, user: User, body: LaunchIn) -> str:
    if body.image:
        return body.image
    img = db.scalar(select(BrandAsset).where(BrandAsset.user_id == user.id, BrandAsset.kind == "image").order_by(BrandAsset.id.desc()))
    if img:
        return f"brand:{img.id}"
    # not the Facebook cover or first posts AIMVA drew (app/page_kit.py): they carry words
    a = db.scalar(select(Asset).where(Asset.user_id == user.id, Asset.kind == "image", Asset.status == "done", Asset.model != "aimva")
                  .order_by(Asset.id.desc()))
    return f"asset:{a.id}" if a else ""


def clip(text: str, limit: int) -> str:
    """Shorten at a word boundary, never mid-word, without a dangling comma or 'and'."""
    text = " ".join((text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit + 1].rsplit(" ", 1)[0] if " " in text[:limit + 1] else text[:limit]
    cut = re.sub(r"[\s,;:–—-]+$", "", cut)
    cut = re.sub(r"\s+(and|or|with|in|at|for|from|the|a|an|&)$", "", cut, flags=re.I)
    return cut.rstrip(".,;: ")


def _headline(facts: dict, product: str = "") -> str:
    if facts.get("headline"):
        return clip(facts["headline"], 40)
    business, offer = facts.get("business", ""), facts.get("offer", "")
    if product and business and product != business and len(f"{product} at {business}") <= 40:
        return f"{product} at {business}"
    if offer and len(offer) <= 40:
        return offer.rstrip(".")
    return clip(product or short_name(offer or business).rstrip("…"), 40)


def _learned_audience(user: User) -> dict:
    """Ages, gender and interests this owner's own past Meta ads proved (app/ad_history.py), or {}."""
    from ..ad_history import audience
    return audience(user)


def _ad_copy(db: Session, user: User, facts: dict, playbook: str, product: str = "", ask: str = "") -> dict:
    """The ad for these facts. `ask`: the owner's own sentence, so its tone, audience and language reach the writer."""
    from ..routers.providers import writer
    from .. import ad_insights
    offer = facts.get("offer") or facts.get("headline") or facts["business"]
    biz = facts.get("business", "")
    mine = (user.onboarding_answers or {}).get("profile") or {}
    if mine.get("plain"):  # from sign-up: the clean offer alone, since the services follow as ticks
        offer = mine.get("offer") or offer
        if mine.get("label") and biz.startswith(mine["label"]):
            biz = ""  # no name given yet: "Plumbing at Plumbing Services" says it twice
    # "Christmas offer." alone says nothing: name the business and end with what to do (2026-12-18).
    bits = [offer.rstrip(".") + (f" at {biz}." if biz and biz.lower() not in offer.lower() else ".")]
    if facts.get("price_from"):
        bits.append(f"From {facts['price_from']}.")
    if facts.get("location_line") or facts.get("address"):
        bits.append(f"📍 {facts.get('location_line') or facts['address']}.")
    bits += [f"✓ {f}" for f in (facts.get("features") or [])[:3]]
    bits.append("Tap below and send your details: we'll get back to you today.")
    from ..plain_words import CARD
    from ..text_layers import script_of
    script = next((x for x in map(script_of, offer.split()) if x), "")
    bits[0] = bits[0][:1].upper() + bits[0][1:]
    if script in CARD:  # their own language, with no English around it
        bits = [f"{biz}: {offer.rstrip('.')}" if biz and biz not in offer else offer, *(f"✓ {f}" for f in (facts.get("features") or [])[:3]), CARD[script][1]]
    headline = offer if script in CARD or (mine.get("plain") and not biz) else _headline(facts, product)
    copy = {"headline": clip(headline[:1].upper() + headline[1:], 40), "text": "\n".join(bits)[:500], "cta": CTA.get(playbook, "Learn more")}
    from .. import hashtags  # built from the facts, no AI call: helps the ad get found (Ads page "Hashtags")
    where = facts.get("location_line") or facts.get("address") or ""
    copy["hashtags"] = hashtags.build(facts["business"], facts.get("industry", ""), where)
    copy["keywords"] = hashtags.keywords(facts["business"], facts.get("industry", ""), where)
    write = writer(db, user.id, agent="copywriter")
    if write:
        from .. import mediator, think
        from ..brand_book import build, copy_rules
        rules = " ".join((copy_rules(build(db, user)), ad_insights.hint(db, user.industry, user=user),
                          mediator.enrich(db, user, "copy", ask or offer, limit=2000)))
        known = ("business", "offer", "features", "price_from", "location_line", "audience", "about")
        ads = think.write_ads(write, ask, {k: facts[k] for k in known if facts.get(k)}, rules)
        if ads:
            copy.update(headline=clip(ads[0]["headline"], 40), text=ads[0]["text"][:500])
            more = [clip(a["headline"], 40) for a in ads[1:3]]
            if more:
                copy["headlines"] = more  # extra headlines Meta tries next to the main one (meta_ads._variants)
    return copy


def _voice(db: Session, user: User, playbook: str, business: str = "") -> Optional[VoiceAgent]:
    from ..template_agent import fill, user_ctx
    from ..templates_catalog import CATALOG
    if db.scalar(select(VoiceAgent.id).where(VoiceAgent.user_id == user.id)):
        return None
    voice = [t for t in CATALOG if t["module"] == "voice"]
    t = next((t for t in voice if playbook in t["industries"]), None) or next((t for t in voice if not t["industries"]), voice[0])
    p = fill(t["payload"], user_ctx(db, user))
    a = VoiceAgent(user_id=user.id, name=f"{business or user.company or 'AIMVA'} assistant"[:120], language=p.get("language", "en-US"),
                   greeting=p["greeting"], instructions=p.get("instructions", ""), questions=p["questions"])
    db.add(a)
    db.commit()
    return a


def run(db: Session, job_row: AgentJob) -> None:
    """Runs in the background after POST /api/agents/launch; progress is pushed live to the user's open tabs."""
    from ..routers import sites
    from .fixer import remaining
    user = db.get(User, job_row.user_id)
    body = LaunchIn(**job_row.input)
    from ..site_motion import clean as clean_motion, split_slash
    from ..site_stock import default_media
    body.description, typed = split_slash(body.description)
    motion = clean_motion(body.motion or typed)
    job = Job(db, user.id, "launch", job_row.title, job=job_row)
    result = {"campaign_ids": [], "next": []}
    try:
        facts = _facts(db, user, body, job)
        if not (facts.get("offer") or facts.get("about") or facts.get("headline") or facts.get("features")):
            raise HTTPException(400, "We couldn't find what you're selling. Add a one-line description and try again.")
        if not facts.get("business"):
            raise HTTPException(400, "Tell the agent the business name (or add it in Settings → Profile), then try again.")
        playbook = match_playbook(facts.get("industry", ""), user.industry)

        name = (body.product.strip() or short_name(facts.get("offer") or facts["business"]))[:160]
        product = db.scalar(select(Product).where(Product.user_id == user.id, Product.name == name))
        if not product:
            product = Product(user_id=user.id, name=name, monthly_budget=body.monthly_budget)
            db.add(product)
            db.commit()
            job.step("Created the product in Command Center", detail=f"“{name}”" + (f", budget {body.monthly_budget:,.0f}/month" if body.monthly_budget else ""))
        else:
            job.step("Using your existing product", detail=f"“{name}”")
        result["product_id"] = product.id

        from ..brand_book import effective_kit
        kit = effective_kit(db, user)
        brief = {**{k: v for k, v in facts.items() if k in sites.Brief.model_fields}, "use_ai": True, "layout": "auto", "motion": motion,
                 "page_type": playbook if playbook in ("real_estate", "restaurant") else "lead_gen",
                 # the trade's own button and form title ("Book now" for a salon), not the generic "Get a free quote"
                 "cta": PLAYBOOKS[playbook]["cta"], "form_title": PLAYBOOKS[playbook]["form_title"],
                 "hero_image": _hero(db, user, body), "references": _docs(body),
                 **({"gallery": _gallery(body)} if _gallery(body) else {}),
                 "sections": ["features", *(["faq"] if facts.get("faqs") else []), *(["about"] if facts.get("about") else []),
                              *(["gallery"] if _gallery(body) else [])]}
        trade = ((user.onboarding_answers or {}).get("profile") or {}).get("trade")
        if trade:  # the trade's playbook can be a near miss ("Reserve a table" for a home baker): use the button that fits
            from ..plain_words import CONTACT, CTA as BUTTON
            from ..text_layers import script_of
            script = next((x for x in map(script_of, str(facts.get("offer") or "").split()) if x), "")
            button, form = CONTACT.get(script, (BUTTON.get(trade, "Book now"), "Send us a message"))
            brief.update(cta=button, form_title=form)
            from .. import site_studio as ST
            design = trade if trade in ST.PRESETS else ST.preset_for("", f"{(user.onboarding_answers['profile']).get('offer') or ''} {facts['business']}")
            brief["trade"] = design
            if not (body.motion or typed):  # nobody asked for a motion style: the one that suits this business
                photos = (len(_gallery(body)) or len(default_media(facts.get("industry", ""), facts["business"], "", facts.get("offer", ""), design)["gallery"])) + 1  # with the main photo
                from .. import site_craft
                brief["motion"] = "calm" if design in site_craft.TRADES else ST.motion_for(design, user.id, photos)  # a drawn page has one movement of its own
        plain = (user.onboarding_answers or {}).get("profile") or {}
        if not facts.get("headline") and plain.get("plain") and plain.get("offer") == facts.get("offer"):
            brief["headline"] = facts["offer"].rstrip(".")  # the clean line whole, not cut at its first comma ("Fresh idli")
        elif not facts.get("headline") and name != facts["business"] and not name.endswith("…"):
            brief["headline"] = name  # the project / product name reads better than "Business: whole description"
        from ..brand import primary_logo
        brief["include_logo"] = bool(primary_logo(db, user.id))
        if kit and kit.colors:
            brief.update(primary=kit.colors[0], accent=(kit.colors[1] if len(kit.colors) > 1 else kit.colors[0]))
        if kit and kit.font_heading:
            brief.update(font="auto", font_heading=kit.font_heading, font_body=kit.font_body or kit.font_heading)
        if facts.get("phone"):
            brief["contact_mode"] = "both"
        try:
            b = sites.Brief(**brief)
        except ValidationError:  # a fact in an odd shape shouldn't stop the launch: keep the core ones
            b = sites.Brief(**{k: brief[k] for k in ("business", "offer", "use_ai", "layout", "page_type", "motion") if k in brief})
        slug = sites._slugify(b.business)
        sites.pick_finish(db, user, b)
        html, source = sites._generate(db, user, b, slug)
        html, fixes, _ = sites._auto_fix(db, user, html, b, source)  # the same scored check a page made in Websites gets
        site = Site(user_id=user.id, name=b.business, slug=slug, brief=b.model_dump(), html=html, product_id=product.id)
        db.add(site)
        db.flush()
        sites.add_version(db, site, "Made from your description", source)
        if body.publish and user.require_approval and agency_on(user):
            body.publish = False  # this client signs off first: the page stays a draft until they approve it
        if body.publish:
            from .. import billing
            try:
                billing.charge(db, user, "sites", 1, ref=f"site:{site.id}")  # plan's live-page limit (402 when full)
            except HTTPException:
                body.publish = False  # no room on the plan: the page stays a draft
        if body.publish:
            site.published, site.deploy_target, site.published_at = True, "aimva", utcnow()
            site.deploy_url = f"{settings.public_url}/s/{slug}"
        db.commit()
        url = f"{settings.public_url}/s/{slug}"
        result.update(site_id=site.id, site_url=url, live=bool(body.publish))
        job.row.result = {"site_id": site.id, "building": True}  # the Pages screen shows this page assembling while the rest runs
        job.step(f"Built the landing page ({sites.LAYOUT_LABELS.get(b.layout, b.layout)} design)", detail=("Written by AI from your facts." if source == "ai"
                 else "Built from your facts with the built-in writer.") + (" It's live." if body.publish else " It's a draft until you publish it."))
        if fixes:
            job.step("Tidied the page", detail="; ".join(fixes))
        todo = remaining(html, b.model_dump())
        if todo:
            result["next"].append({"title": "Check the page before publishing", "detail": "; ".join(todo[:3]), "link": "/app/pages"})

        copy = _ad_copy(db, user, facts, playbook, name, ask=body.description)
        image = b.hero_image if b.hero_image.startswith("https://") else ""
        platforms = [p for p in body.platforms if p in settings.ad_platforms()]  # untested platforms stay off
        body.platforms = platforms
        prof = (user.onboarding_answers or {}).get("profile") or {}
        area = (facts.get("location_line") or prof.get("area") or prof.get("city") or "").strip()  # same place a typed ad uses
        for platform in body.platforms:
            c = Campaign(user_id=user.id, platform=platform, name=f"{name} · {platform.title() if platform != 'linkedin' else 'LinkedIn'}"[:200],
                         daily_budget=round(body.monthly_budget / 30 / len(body.platforms), 2) if body.monthly_budget else 500.0,  # same start as a typed ad; still a draft
                         creative={**copy, "image_url": image}, lead_form={"fields": ["full_name", "phone_number"]}, product_id=product.id,
                         targeting={**({"locations": area, "radius_km": 10, "age_min": 18, "age_max": 65} if area else {}),
                                    **(_learned_audience(user) if platform == "meta" else {})})
            db.add(c)
            db.flush()
            c.creative = {**c.creative, "link": f"{url}?aimva_c={c.id}"}
            result["campaign_ids"].append(c.id)
        db.commit()
        if body.platforms:
            job.step(f"Drafted {len(body.platforms)} ad campaign{'s' if len(body.platforms) != 1 else ''}",
                     detail=f"“{copy['headline']}”: tracked link to the page, leads land in Command Center.")
            result["next"].append({"title": "Review the ad and press Publish", "detail": "Ads never go live without you.",
                                   "link": f"/app/campaigns/{body.platforms[0]}"})

        from .. import page_kit
        try:
            if page_kit.make(db, user):
                job.step("Prepared your Facebook and Instagram pages", detail="A cover, first posts and the words for each, ready to use.")
        except Exception:  # noqa: BLE001 - a picture that can't be drawn never fails the launch
            page_kit.log.warning("page kit not made for %s", user.id, exc_info=True)
            db.rollback()

        agent = _voice(db, user, playbook, facts.get("business", ""))
        if agent:
            result["voice_agent_id"] = agent.id
            job.step("Set up a call-back voice assistant", detail=f"“{agent.name}” asks {len(agent.questions)} questions and books the next step.")
        else:
            job.step("Your voice assistant will call new leads back", "skipped", "You already have one, so it's used as is.")

        cs = setting(db, user.id, "concierge")
        cs.enabled = True
        db.commit()
        from ..services import get_integration
        if get_integration(db, user.id, "whatsapp"):
            job.step("Replying to new leads for you", detail="Every new lead gets a WhatsApp welcome in seconds, then follow-ups on day 2 and day 7.")
        else:
            job.step("Replying to new leads for you", "done", "Welcome and follow-up messages are drafted on each lead. Connect WhatsApp to send them automatically.")
            result["next"].append({"title": "Connect WhatsApp", "detail": "So follow-ups go out by themselves.", "link": "/app/settings?tab=integrations"})
        if not body.publish:
            result["next"].insert(0, {"title": "Publish the page", "detail": "One tap from Pages.", "link": "/app/pages"})
        job.finish(result, title=f"Your page is ready: {name}")
    except HTTPException as e:
        job.step("Stopped", "failed", str(e.detail))
        job.finish(result, title=f"Launch stopped: {e.detail}"[:200], status="failed", error=str(e.detail))
    except Exception as e:  # never leave a job "running" forever
        import logging
        logging.getLogger("aimva.agents").exception("Launch agent failed")
        job.finish(result, title="Launch stopped: something went wrong on our side", status="failed", error=type(e).__name__)
