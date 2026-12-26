"""Talk to the business from its published page (owner, 2026-12-05: "give a mic icon so users can talk directly").

Published pages get a small "Ask us" button (sites.with_nav) that opens /talk/<slug>: our own page, outside the page
sandbox, so the browser's microphone and speech work. Visitors speak (browser speech-to-text) or type; answers come
from the same facts the call and WhatsApp assistants use (voice.business_facts: the page's product, brand book, the
existing website's brand DNA) and are read aloud by the browser. Nothing is invented: unknowns go to the team.
"""
import html as H
import json
import re
import secrets
from types import SimpleNamespace

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import Site
from .security import client_ip, rate_limit

router = APIRouter(tags=["talk"])
SPEECH = {"en": "en-IN", "hi": "hi-IN", "te": "te-IN", "ta": "ta-IN", "kn": "kn-IN", "ml": "ml-IN", "mr": "mr-IN",
          "bn": "bn-IN", "gu": "gu-IN", "pa": "pa-IN"}


def button_html(s: Site) -> str:
    """The floating button every published page gets (bottom left, clear of the WhatsApp button)."""
    url = f"{settings.public_url}/talk/{H.escape(s.slug)}"
    # Phones: a round icon-only button, so it doesn't sit over the headline when the page opens (QA 2026-12-19).
    return ('<style>@media (max-width:640px){#am-ask{padding:0!important;width:48px;justify-content:center}#am-ask span{display:none}}</style>'
            f'<a id="am-ask" href="{url}" target="_blank" rel="noopener" aria-label="Ask us a question by voice or text" '
            'style="position:fixed;left:16px;bottom:16px;z-index:2147483000;display:inline-flex;align-items:center;gap:8px;'
            'min-height:48px;padding:0 18px;border-radius:999px;background:#0F282F;color:#fff;font:600 15px/1 system-ui,sans-serif;'
            'text-decoration:none;box-shadow:0 6px 20px rgba(0,0,0,.25)">'
            '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">'
            '<rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0M12 17v5"/></svg><span>Ask us</span></a>'
            + _STEP_ASIDE)


# The button steps aside while it would sit on words, a control or the phone's bottom bar (it covered one on a third of
# screens, 2026-12-24); the same link stays in the footer, so it can always be reached.
_STEP_ASIDE = """<script>(function(){var a=document.getElementById('am-ask'),t;if(!a)return;a.style.transition='opacity .2s,visibility .2s';
var foot=document.querySelector('footer .wrap')||document.querySelector('footer');if(foot){var l=document.createElement('a');l.id='am-ask-foot';l.href=a.href;l.target='_blank';l.rel='noopener';l.textContent='Ask us a question';
l.style.cssText='color:inherit;text-decoration:underline;display:inline-flex;align-items:center;min-height:44px';foot.appendChild(l)}
function check(){var q=a.getBoundingClientRect(),hit=false,E=document.querySelectorAll('h1,h2,h3,h4,p,li,legend,label,a,button,input:not([type=hidden]),textarea,select,#am-dock');
for(var i=0;i<E.length&&!hit;i++){var e=E[i];if(e===a||e.offsetParent===null&&e.id!=='am-dock')continue;var z=e.getBoundingClientRect();if(z.bottom<q.top-60||z.top>q.bottom+60||!z.width)continue;
if(/^(H\d|P|LI|LEGEND)$/.test(e.tagName)){var r=document.createRange();r.selectNodeContents(e);z=r.getBoundingClientRect()}
hit=z.left<q.right+4&&z.right>q.left-4&&z.top<q.bottom+4&&z.bottom>q.top-4}
var off=hit&&document.activeElement!==a;a.style.opacity=off?0:1;a.style.visibility=off?'hidden':'visible'}
function soon(){clearTimeout(t);t=setTimeout(check,120)}
addEventListener('scroll',soon,{passive:true});addEventListener('resize',soon);addEventListener('load',soon);if(document.fonts)document.fonts.ready.then(soon);soon()})()</script>"""


def _site(db: Session, slug: str) -> Site:
    s = db.scalar(select(Site).where(Site.slug == slug))
    if not s or not s.published:
        raise HTTPException(404, "Not found")
    return s


PHONE = re.compile(r"\+?\d[\d\s().-]{8,18}\d")


def phone_in(text: str) -> str:
    """The first phone number a visitor typed or said ("98123 45678", "+91-98123-45678"), or ""."""
    for m in PHONE.finditer(text):
        digits = re.sub(r"\D", "", m.group())
        if 10 <= len(digits) <= 13:
            return ("+" if m.group().startswith("+") else "") + digits
    return ""


def save_lead(db: Session, s: Site, phone: str, chat: list, request: Request, bg: BackgroundTasks):
    """A visitor shared their number: make it a lead like a form fill (deduped by phone, welcomed, owner alerted)."""
    from . import consent as C
    from .routers.leads import create_lead
    rate_limit(f"talklead:{s.slug}:{phone[-10:]}", 3, 3600)  # one number can't be used to keep messaging someone
    ip = client_ip(request)
    return create_lead(db, s.user_id, bg, phone=phone, message="\n".join(chat)[-2400:], source="website",
                       source_ref=s.slug, product_id=s.product_id,
                       event={"title": f"Shared their number in the Ask us chat on {s.name}"},
                       consent={"notice": C.TALK_NOTICE, "ref": f"{s.slug} ({s.name})"[:160], "ip": ip,
                                "user_agent": request.headers.get("user-agent", "")})


def _lang(db: Session, s: Site) -> str:
    from .lead_reply import LANGUAGES
    from .models import User
    u = db.get(User, s.user_id)
    langs = (((u.onboarding_answers or {}).get("profile") or {}).get("customer_languages") if u else None) or []
    langs = [langs] if isinstance(langs, str) else langs
    code = next((l for l in langs if l in SPEECH), "en")
    return code if code in LANGUAGES or code == "en" else "en"


@router.post("/api/public/talk/{slug}")
async def ask(slug: str, request: Request, bg: BackgroundTasks, db: Session = Depends(get_db)):
    s = _site(db, slug)
    rate_limit(f"talk:{slug}:{client_ip(request)}", 30, 600)
    rate_limit(f"talk:{slug}", 400, 86400)  # caps one page's daily AI spend
    try:  # sent as text/plain so the browser needs no CORS preflight
        body = json.loads((await request.body())[:8000] or b"{}")
    except ValueError:
        raise HTTPException(400, "Bad request")
    text = str(body.get("text") or "").strip()[:500]
    if not text:
        raise HTTPException(400, "Say or type a question.")
    hist = [h for h in (body.get("history") or [])[-8:] if isinstance(h, dict)]
    lines = [f"{'Customer' if h.get('who') == 'me' else 'You'}: {str(h.get('text') or '')[:300]}" for h in hist]
    phone = phone_in(text)
    if phone:
        try:
            save_lead(db, s, phone, lines + [f"Customer: {text}"], request, bg)
        except HTTPException:
            pass  # same number sent too often: still answer, the lead already exists
    from .ai_engine import agent_writer
    from .models import User
    from .routers.voice import business_facts
    user = db.get(User, s.user_id)
    business = (user.company if user else "") or s.name
    facts = business_facts(db, s.user_id, SimpleNamespace(campaign_id=None, product_id=s.product_id))
    fallback = ("Thank you! We have your number and the team will reach you soon." if phone else
                "Thanks for asking! The team will get back to you. Please leave your name and number in the form on this page, or type it here.")
    write = agent_writer(db, s.user_id, "lead_replier")
    answer = None
    if write:
        system = (f"You are the friendly assistant on {business}'s website, talking with a possible customer who may be "
                  "speaking out loud. Reply in 1 to 3 short, warm sentences, plain text, no markdown, no emoji. Answer "
                  "questions about what they want to buy using only the facts given. Answer each question they asked, one by one; "
                  "for any point not in the facts, say the team will confirm that point. Never invent prices, dates, "
                  "discounts, stock, addresses or promises; if something isn't in the facts, say the team will confirm "
                  "and invite them to type their number here or leave it in the form on the page (or call the phone number, if given). "
                  "If they want to buy or book, tell them how using the facts. Never claim to be a person. Reply in the "
                  "language and script of the customer's last message.")
        if phone:
            system += (" The customer has just shared their phone number and it has been passed to the team: thank them "
                       "and confirm the team will reach them soon, then answer anything else they asked.")
        prompt = "\n".join(filter(None, [f"Facts: {facts}", "Conversation so far:\n" + "\n".join(lines) if lines else "",
                                         f"Customer: {text}", "You:"]))
        try:
            answer = (write(prompt, system, 300) or "").strip()
        except Exception:
            answer = None
    return JSONResponse({"answer": answer or fallback}, headers={"Access-Control-Allow-Origin": "*"})


@router.get("/talk/{slug}", response_class=HTMLResponse)
def talk_page(slug: str, db: Session = Depends(get_db)):
    s = _site(db, slug)
    nonce = secrets.token_urlsafe(16)
    name = H.escape((s.brief or {}).get("business") or s.name)
    lang = SPEECH.get(_lang(db, s), "en-IN")
    page = TALK_HTML.replace("{{NAME}}", name).replace("{{NONCE}}", nonce).replace("{{LANG}}", lang) \
        .replace("{{API}}", f"/api/public/talk/{H.escape(s.slug)}").replace("{{BACK}}", f"/s/{H.escape(s.slug)}")
    csp = (f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; connect-src 'self'; "
           "img-src 'self' data:; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
    return HTMLResponse(page, headers={"Content-Security-Policy": csp, "Permissions-Policy": "microphone=(self)",
                                       "X-Content-Type-Options": "nosniff", "X-Robots-Tag": "noindex",
                                       "Referrer-Policy": "strict-origin-when-cross-origin"})


TALK_HTML = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Talk to {{NAME}}</title><style>
*{box-sizing:border-box}body{margin:0;font:16px/1.5 system-ui,sans-serif;background:#F4F7F7;color:#0F282F;display:flex;flex-direction:column;min-height:100vh}
header{padding:16px 20px;background:#0F282F;color:#fff;display:flex;justify-content:space-between;align-items:center}
header a{color:#02EFF0;font-size:14px}h1{font-size:18px;margin:0}
#log{flex:1;overflow:auto;padding:20px;display:flex;flex-direction:column;gap:10px;max-width:720px;width:100%;margin:0 auto}
.b{max-width:85%;padding:10px 14px;border-radius:16px;white-space:pre-line}.me{align-self:flex-end;background:#0F282F;color:#fff}
.ai{align-self:flex-start;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.08)}.hint{color:#4A6066;text-align:center;font-size:14px}
form{display:flex;gap:8px;padding:12px;max-width:720px;width:100%;margin:0 auto}
input{flex:1;min-height:48px;padding:0 14px;border-radius:12px;border:1px solid #7A8F94;font:inherit}
button{min-width:48px;min-height:48px;border-radius:12px;border:0;font:600 15px system-ui;cursor:pointer}
#mic{background:#02EFF0;color:#0F282F}#mic.on{background:#00696B;color:#fff;animation:p 1s infinite}#send{background:#0F282F;color:#fff;padding:0 16px}
@keyframes p{50%{opacity:.6}}button:focus-visible,input:focus-visible,a:focus-visible{outline:3px solid #00696B;outline-offset:2px}
</style></head><body><header><h1>Talk to {{NAME}}</h1><a href="{{BACK}}">Back to the page</a></header>
<main id="log" aria-live="polite"><p class="hint" id="hint">Tap the mic and ask anything about what you'd like to buy, or type below.</p></main>
<form id="f"><button type="button" id="mic" aria-label="Speak your question" aria-pressed="false">
<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="9" y="2" width="6" height="12" rx="3"/><path d="M5 10a7 7 0 0 0 14 0M12 17v5"/></svg></button>
<input id="q" maxlength="500" placeholder="Type your question" aria-label="Type your question" autocomplete="off"><button id="send">Send</button></form>
<script nonce="{{NONCE}}">(function(){var LANG="{{LANG}}",API="{{API}}",hist=[],busy=false,log=document.getElementById("log"),q=document.getElementById("q"),mic=document.getElementById("mic");
function add(who,t){var hint=document.getElementById("hint");if(hint)hint.remove();var p=document.createElement("p");p.className="b "+(who==="me"?"me":"ai");p.textContent=t;log.appendChild(p);log.scrollTop=log.scrollHeight;hist.push({who:who,text:t});}
function speak(t){try{var u=new SpeechSynthesisUtterance(t);u.lang=LANG;speechSynthesis.cancel();speechSynthesis.speak(u)}catch(e){}}
function send(t){t=(t||"").trim();if(!t||busy)return;busy=true;add("me",t);q.value="";
fetch(API,{method:"POST",headers:{"Content-Type":"text/plain"},body:JSON.stringify({text:t,history:hist.slice(-9,-1)})})
.then(function(r){return r.json()}).then(function(d){var a=d.answer||d.detail||"Sorry, please try again.";add("ai",a);if(spoke)speak(a)})
.catch(function(){add("ai","Sorry, something went wrong. Please try again.")}).finally(function(){busy=false;spoke=false})}
var spoke=false;document.getElementById("f").addEventListener("submit",function(e){e.preventDefault();send(q.value)});
var SR=window.SpeechRecognition||window.webkitSpeechRecognition,rec=null;
if(!SR){mic.hidden=true}else mic.addEventListener("click",function(){if(rec){rec.stop();return}
rec=new SR();rec.lang=LANG;rec.interimResults=true;var said="";mic.classList.add("on");mic.setAttribute("aria-pressed","true");
rec.onresult=function(e){said="";for(var i=0;i<e.results.length;i++)said+=e.results[i][0].transcript;q.value=said};
rec.onerror=function(e){if(e.error==="not-allowed")add("ai","Please allow the microphone to talk, or type your question.")};
rec.onend=function(){rec=null;mic.classList.remove("on");mic.setAttribute("aria-pressed","false");if(said.trim()){spoke=true;send(said)}};
try{speechSynthesis.cancel()}catch(e){}rec.start()});})();</script></body></html>"""
