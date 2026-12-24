"""Motion and interaction kit added to every generated page (template, AI-written and extra pages).

AI-written pages have their scripts stripped (sites.sanitize_html), so the behaviour lives here, written once, and
works on any page structure: it reads the page's own colours and buttons instead of relying on our class names.

What it adds, all of it off for visitors whose phone asks for less motion:
- a hero entrance and sections and cards that rise in as they scroll into view
- hover and press feedback on buttons, cards and pictures
- a slim bar that appears at the top once the hero is out of view (name + the main button) and a scroll progress line
- on phones, a bottom bar with the main button (and call or WhatsApp), hidden while the form is on screen
- smooth scrolling to the form, an animated FAQ and a gentle focus glow on form fields
Nothing is hidden without JavaScript: the reveal styles only apply once the script has marked the page.
"""
import re

MARK = 'id="aimva-motion"'

CSS = """<style id="aimva-motion">
html{scroll-behavior:smooth}
section[id],[id=contact],form[data-aimva-lead]{scroll-margin-top:84px}
a,button,summary,input,textarea,select{-webkit-tap-highlight-color:transparent}
a:focus-visible,button:focus-visible,summary:focus-visible{outline:3px solid var(--am-p);outline-offset:3px}
a[class],button,.btn,[type=submit]{transition:transform .18s ease,box-shadow .18s ease,filter .18s ease,background-color .18s ease}
a[class]:hover,button:hover,[type=submit]:hover{transform:translateY(-2px);filter:brightness(1.06);box-shadow:0 10px 24px -10px rgba(0,0,0,.35)}
a[class]:active,button:active,[type=submit]:active{transform:translateY(0) scale(.98);box-shadow:none}
.f,.card,.t-feat,.plan,.hl,figure,[class*=card],[class*=feature],[class*=service],[class*=tile]{transition:transform .25s ease,box-shadow .25s ease,border-color .25s ease}
.f:hover,.t-feat:hover,.plan:hover,.hl:hover,[class*=feature]:hover,[class*=service]:hover,[class*=tile]:hover{transform:translateY(-4px);box-shadow:0 18px 40px -22px rgba(0,0,0,.35)}
.gallery img,figure img,[class*=gallery] img{transition:transform .5s ease,filter .5s ease}
.gallery img:hover,figure:hover img,[class*=gallery] img:hover{transform:scale(1.03);filter:saturate(1.1)}
input,textarea,select{transition:border-color .2s ease,box-shadow .2s ease}
input:focus,textarea:focus,select:focus{box-shadow:0 0 0 4px color-mix(in srgb,var(--am-p) 22%,transparent)}
details summary{list-style:none;display:flex;justify-content:space-between;align-items:center;gap:16px}
details summary::-webkit-details-marker{display:none}
details summary::after{content:"+";font-size:1.4em;line-height:1;transition:transform .25s ease;flex:none;opacity:.7}
details[open] summary::after{transform:rotate(45deg)}
details[open]>:not(summary){animation:am-open .3s ease both}
@keyframes am-open{from{opacity:0;transform:translateY(-6px)}to{opacity:1;transform:none}}
.am-js .am-in{opacity:0;transform:translateY(22px);transition:opacity .7s cubic-bezier(.2,.7,.2,1),transform .7s cubic-bezier(.2,.7,.2,1)}
.am-js .am-in.am-on{opacity:1;transform:none}
.am-js .am-hero>*{animation:am-rise .8s cubic-bezier(.2,.7,.2,1) both}
.am-js .am-hero>*:nth-child(2){animation-delay:.08s}.am-js .am-hero>*:nth-child(3){animation-delay:.16s}.am-js .am-hero>*:nth-child(4){animation-delay:.24s}
@keyframes am-rise{from{opacity:0;transform:translateY(18px)}to{opacity:1;transform:none}}
.am-backdrop{position:relative;isolation:isolate;background:var(--am-hero)!important;overflow:hidden}
.am-deco{position:absolute;inset:0;z-index:-1;pointer-events:none;overflow:hidden}
.am-deco i{position:absolute;border-radius:50%;filter:blur(60px);opacity:var(--am-glow,.75);animation:am-drift 16s ease-in-out infinite alternate}
.am-deco i:nth-child(1){width:46vw;height:46vw;max-width:620px;max-height:620px;right:-8%;top:-22%;background:var(--am-a)}
.am-deco i:nth-child(2){width:38vw;height:38vw;max-width:520px;max-height:520px;left:-10%;bottom:-30%;background:var(--am-p);animation-delay:-6s}
.am-deco i:nth-child(3){width:22vw;height:22vw;max-width:300px;max-height:300px;left:38%;top:30%;background:var(--am-a);opacity:.35;animation-duration:22s}
.am-deco b{position:absolute;inset:0;background-image:radial-gradient(var(--am-dots) 1px,transparent 1.4px);background-size:22px 22px;
 -webkit-mask-image:linear-gradient(to bottom,#000 10%,transparent 85%);mask-image:linear-gradient(to bottom,#000 10%,transparent 85%)}
.am-art{position:relative;overflow:hidden;background:radial-gradient(60% 70% at 80% 15%,color-mix(in srgb,var(--am-a) 70%,transparent),transparent 70%),
 radial-gradient(55% 60% at 15% 90%,color-mix(in srgb,var(--am-p) 75%,transparent),transparent 70%),linear-gradient(135deg,color-mix(in srgb,var(--am-p) 82%,#000),color-mix(in srgb,var(--am-p) 40%,#05070d))!important;min-height:220px}
.am-art::after{content:"";position:absolute;inset:0;background-image:radial-gradient(rgba(255,255,255,.16) 1px,transparent 1.4px);background-size:20px 20px}
@keyframes am-drift{from{transform:translate3d(0,0,0) scale(1)}to{transform:translate3d(-4%,6%,0) scale(1.12)}}
#am-progress{position:fixed;left:0;top:0;height:3px;width:100%;transform-origin:0 50%;transform:scaleX(0);background:var(--am-p);z-index:2147483600;pointer-events:none}
#am-bar{position:fixed;left:0;right:0;top:0;z-index:2147483500;display:flex;align-items:center;justify-content:space-between;gap:12px;
 padding:10px max(16px,calc(50% - 560px));background:color-mix(in srgb,var(--am-bg) 88%,transparent);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);
 box-shadow:0 6px 24px -14px rgba(0,0,0,.4);transform:translateY(-110%);transition:transform .3s ease;font:600 15px/1.2 inherit;color:var(--am-fg)}
#am-bar.am-show{transform:none}
#am-bar b{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.am-btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:44px;padding:10px 18px;border-radius:999px;background:var(--am-p);color:var(--am-on);
 font-weight:700;text-decoration:none;white-space:nowrap;border:0}
.am-alt{background:transparent;color:var(--am-fg);border:1.5px solid color-mix(in srgb,var(--am-fg) 25%,transparent)}
#am-dock{display:none}
@media(max-width:820px){
 #am-bar{display:none}
 #am-dock{position:fixed;left:12px;right:12px;bottom:12px;z-index:2147483500;display:flex;gap:8px;padding:8px;border-radius:999px;
  background:color-mix(in srgb,var(--am-bg) 92%,transparent);backdrop-filter:blur(12px);-webkit-backdrop-filter:blur(12px);box-shadow:0 12px 30px -10px rgba(0,0,0,.45);
  transform:translateY(140%);transition:transform .3s ease}
 #am-dock.am-show{transform:none}
 #am-dock .am-btn{flex:1}
 #am-dock .am-alt{flex:0 0 auto}
 body.am-docked .wa-float{bottom:88px}
}
@media(prefers-reduced-motion:reduce){
 html{scroll-behavior:auto}
 .am-deco i{animation:none!important}
 .am-js .am-in,.am-js .am-hero>*{opacity:1!important;transform:none!important;animation:none!important;transition:none!important}
 a[class]:hover,button:hover,.f:hover,.t-feat:hover,.plan:hover,.hl:hover,figure:hover img,.gallery img:hover{transform:none!important}
}
</style>"""

JS = """<script data-aimva-motion>(function(){
var d=document,root=d.documentElement,still=matchMedia('(prefers-reduced-motion: reduce)').matches;
// Any CSS colour (rgb, color(srgb 0-1), oklch...) read back as 0-255 through a 1px canvas; null when see-through.
var cx=d.createElement('canvas').getContext('2d',{willReadFrequently:true});
function rgb(c){if(!c||!cx)return null;cx.clearRect(0,0,1,1);cx.fillStyle='rgba(0,0,0,0)';cx.fillStyle=c;cx.fillRect(0,0,1,1);var a=cx.getImageData(0,0,1,1).data;return a[3]>25?[a[0],a[1],a[2]]:null}
function lum(a){return(0.299*a[0]+0.587*a[1]+0.114*a[2])/255}
var form=d.querySelector('form[data-aimva-lead]');
var target=d.getElementById('contact')||(form&&(form.closest('section,div')||form));
if(target&&!target.id)target.id='contact';
var ctas=[].slice.call(d.querySelectorAll('a[href^="#"],button:not([type=button])')).filter(function(a){return!a.closest('#am-bar,#am-dock')});
var main=null,p=null;
ctas.concat(form?[form.querySelector('[type=submit],button')]:[]).some(function(a){if(!a)return false;var c=rgb(getComputedStyle(a).backgroundColor);if(c&&lum(c)<0.92&&lum(c)>0.04){main=a;p=c;return true}return false});
var bodyBg=rgb(getComputedStyle(d.body).backgroundColor)||rgb(getComputedStyle(root).backgroundColor)||[255,255,255];
var dark=lum(bodyBg)<0.45;root.classList.toggle('am-dark',dark);p=p||(dark?[255,255,255]:[17,24,39]);
var on=main?getComputedStyle(main).color:lum(p)>0.6?'#111827':'#ffffff';
root.style.setProperty('--am-p','rgb('+p.join(',')+')');root.style.setProperty('--am-on',on);
root.style.setProperty('--am-bg','rgb('+bodyBg.join(',')+')');root.style.setProperty('--am-fg',dark?'#f8fafc':'#0f172a');
var sb=form&&form.querySelector('[type=submit],button')||main||{},label=sb.dataset&&sb.dataset.label||sb.textContent;label=(label||'Get in touch').replace(/\\s+/g,' ').trim().slice(0,32);
var name=((d.querySelector('nav b,header b,.brand,nav img[alt],header img[alt]')||{}).textContent||d.title.split(/[|\\-\\u2013:]/)[0]||'').trim().slice(0,40);
var tel=d.querySelector('a[href^="tel:"]'),wa=d.querySelector('a[href*="wa.me"]');
function el(t,a,h){var e=d.createElement(t);for(var k in a)e.setAttribute(k,a[k]);if(h)e.innerHTML=h;return e}
function esc(s){return s.replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
var go=target?'#'+target.id:'#';
var bar=el('div',{id:'am-bar','aria-hidden':'true'},'<b>'+esc(name)+'</b><a class="am-btn" tabindex="-1" href="'+go+'">'+esc(label)+'</a>');
var alt=tel?'<a class="am-btn am-alt" href="'+esc(tel.getAttribute('href'))+'" aria-label="Call">Call</a>':wa?'<a class="am-btn am-alt" href="'+esc(wa.getAttribute('href'))+'" target="_blank" rel="noopener" aria-label="WhatsApp">WhatsApp</a>':'';
var dock=el('div',{id:'am-dock'},'<a class="am-btn" href="'+go+'">'+esc(label)+'</a>'+alt);
var prog=el('div',{id:'am-progress','aria-hidden':'true'});
d.body.appendChild(prog);if(target){d.body.appendChild(bar);d.body.appendChild(dock)}
if(!root.style.getPropertyValue('--am-a'))root.style.setProperty('--am-a',['--a','--accent','--secondary'].map(function(v){return getComputedStyle(root).getPropertyValue(v).trim()}).filter(Boolean)[0]||'color-mix(in srgb,var(--am-p) 45%,#fbbf24)');
// Picture boxes left empty (an empty url('') the AI wrote, or a picture that didn't load) become brand artwork, not a blank box.
(function(){var page=location.href.split('#')[0];[].slice.call(d.querySelectorAll('body *')).forEach(function(x){
 if(x.closest('#am-bar,#am-dock'))return;var b=getComputedStyle(x).backgroundImage||'';if(b.indexOf('url(')<0)return;
 var us=(b.match(/url\\([^)]*\\)/g)||[]).map(function(u){return u.slice(4,-1).replace(/["']/g,'').trim()});
 if(us.length&&us.every(function(v){return!v||v===page})&&x.offsetWidth>120&&x.offsetHeight>80&&(x.textContent||'').trim().length<2)x.classList.add('am-art')});
 [].slice.call(d.querySelectorAll('[class*=image],[class*=img],[class*=photo],[class*=visual],[class*=media],[class*=picture]')).forEach(function(x){
  if(!x.children.length&&!(x.textContent||'').trim()&&x.offsetWidth>120&&x.offsetHeight>80)x.classList.add('am-art')});
 [].slice.call(d.querySelectorAll('img')).forEach(function(i){function bad(){var w=el('div',{'class':'am-art','aria-hidden':'true','style':'border-radius:'+getComputedStyle(i).borderRadius+';width:100%;aspect-ratio:4/3'});i.replaceWith(w)}
  function again(){var t=new Image();t.onerror=bad;t.src=i.src} // a slow phone can report a good photo as missing: ask once more before covering it
  if(!(i.getAttribute('src')||'').trim())bad();else if(i.complete&&i.naturalWidth===0)again();else i.addEventListener('error',again)})})();
// A box pulled up over a picture with a negative margin must sit above it: a plain (static) box's background is painted
// under the picture, so its words would land on the photo. Lift any such box that has its own background.
[].slice.call(d.querySelectorAll('body *')).forEach(function(x){var cs=getComputedStyle(x);if(cs.position!=='static'||parseFloat(cs.marginTop)>=-4)return;
 var p=x.previousElementSibling;if(!p||!(p.tagName==='IMG'||p.querySelector('img,picture,video')))return;
 var bg=rgb(cs.backgroundColor);if(!bg&&cs.backgroundImage==='none')return;x.style.position='relative';x.style.zIndex='1'});
var h1=d.querySelector('h1');
function wideHero(){for(var x=h1;x&&x!==d.body;x=x.parentElement){if(x.matches('section,header,[class*=hero]')&&x.offsetWidth>=innerWidth*0.9)return x}return null}
var wide=h1&&wideHero();
var hero=d.querySelector('[data-aimva-section=hero]')||wide||(h1&&(h1.closest('section,[class*=hero]')||h1.parentElement))||d.querySelector('section');
var heroWide=!!hero&&hero.offsetWidth>=innerWidth*0.9;
// A hero with no photo gets a designed backdrop in the brand colours, never a flat block (AI pages; ours have decor).
if(hero&&heroWide&&!d.querySelector('meta[name="aimva:layout"]')){var cs=getComputedStyle(hero),bgi=cs.backgroundImage||'',page=location.href.split('#')[0];
 var urls=(bgi.match(/url\\([^)]*\\)/g)||[]).map(function(u){return u.slice(4,-1).replace(/["']/g,'').trim()}).filter(function(v){return v&&v!==page&&v!==location.origin+'/'});
 var pics=[].slice.call(hero.querySelectorAll('img')).filter(function(i){return(i.getAttribute('src')||'').trim()&&i.naturalWidth!==0});
 if(!urls.length&&!pics.length&&hero.querySelector('h1')){
  var h1c=rgb(getComputedStyle(hero.querySelector('h1')).color)||[17,24,39],lightText=lum(h1c)>0.6;
  var acc=['--a','--accent','--secondary','--color-accent','--accent-color'].map(function(v){return getComputedStyle(root).getPropertyValue(v).trim()}).filter(Boolean)[0];
  root.style.setProperty('--am-a',acc||'color-mix(in srgb,var(--am-p) 45%,#fbbf24)');
  root.style.setProperty('--am-hero',lightText?'linear-gradient(135deg,color-mix(in srgb,var(--am-p) 70%,#000),color-mix(in srgb,var(--am-p) 35%,#05070d))':'linear-gradient(160deg,color-mix(in srgb,var(--am-p) 14%,#fff),color-mix(in srgb,var(--am-a) 16%,#fff))');
  root.style.setProperty('--am-dots',lightText?'rgba(255,255,255,.14)':'rgba(15,23,42,.08)');
  root.style.setProperty('--am-glow',lightText?'.75':'.38');
  hero.classList.add('am-backdrop');var deco=el('div',{'class':'am-deco','aria-hidden':'true'},'<i></i><i></i><i></i><b></b>');hero.insertBefore(deco,hero.firstChild)}}
var heroBox=hero&&(hero.querySelector('h1')||{}).parentElement;
var formSeen=false,heroGone=false;
function paint(){var h=root.scrollHeight-innerHeight;prog.style.transform='scaleX('+(h>0?Math.min(1,scrollY/h):0)+')';
 var hb=hero?hero.getBoundingClientRect().bottom:innerHeight;heroGone=hb<60;
 bar.classList.toggle('am-show',heroGone&&!formSeen);var showDock=scrollY>innerHeight*0.6&&!formSeen;dock.classList.toggle('am-show',showDock);d.body.classList.toggle('am-docked',showDock)}
addEventListener('scroll',function(){requestAnimationFrame(paint)},{passive:true});addEventListener('resize',paint);
if('IntersectionObserver' in window&&target){new IntersectionObserver(function(es){formSeen=es[0].isIntersecting;paint()},{threshold:0.15}).observe(target)}
paint();
if(still||!('IntersectionObserver' in window))return;
root.classList.add('am-js');
if(heroBox)heroBox.classList.add('am-hero');
var items=[];
[].slice.call(d.querySelectorAll('section,[data-aimva-section]')).forEach(function(s){if(s===hero||s.contains(hero)||(hero&&hero.contains(s)))return;
 var kids=[].slice.call(s.querySelectorAll('.f,.t-feat,.plan,.hl,figure,li,details,[class*=card],[class*=step],[class*=feature],[class*=service]')).filter(function(k){return k.tagName!=='OL'&&k.tagName!=='UL'&&k.closest('section,[data-aimva-section]')===s});
 kids=kids.filter(function(k){return!kids.some(function(o){return o!==k&&o.contains(k)})});
 if(kids.length>=2&&kids.length<=24){var h=s.querySelector('h2');if(h)items.push([h,0]);kids.forEach(function(k,i){items.push([k,(i%4)*70])})}else items.push([s,0])});
var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){var t=e.target;setTimeout(function(){t.classList.add('am-on')},+t.dataset.amDelay||0);io.unobserve(t)}})},{rootMargin:'0px 0px -8% 0px',threshold:0.08});
items.forEach(function(x){var t=x[0];if(t.getBoundingClientRect().top<innerHeight*0.9)return;t.classList.add('am-in');t.dataset.amDelay=x[1];io.observe(t)});
})();</script>"""


def add_motion(html: str) -> str:
    """The kit, once: styles before </head>, script before </body>. Each part is added only if the page lacks it, so it
    is safe on a page that already has the kit, or one whose styles an AI rewrite dropped while the script was kept."""
    if not html:
        return html
    if MARK not in html:
        if re.search(r"</head\s*>", html, re.I):
            html = re.sub(r"</head\s*>", lambda m: CSS + m.group(0), html, count=1, flags=re.I)
        else:
            html = CSS + html
    if "data-aimva-motion" not in html:
        if re.search(r"</body\s*>", html, re.I):
            html = re.sub(r"</body\s*>", lambda m: JS + m.group(0), html, count=1, flags=re.I)
        else:
            html += JS
    return html


# ---- Motion styles the owner picks (owner 2026-11-30: "like the / styles for pictures") ---------------------------
# Every style sits ON TOP of the kit above and never replaces it. A generated page exists to turn ad clicks into
# leads, so a style:
# - starts only after the page has fully loaded and the browser is idle (it never delays the first screen),
# - runs only on a phone or laptop that can take it: no "reduce motion" setting, no data saver, not on 2G/3G,
#   4 GB of memory or more where the browser says, and a quick check that frames are coming smoothly;
# - otherwise does nothing at all, and the page is the plain, fast "Calm" page.
# Licences: Lenis is MIT (app/vendor/lenis.min.js, loaded only by "Smooth scroll" on laptops). GSAP is deliberately
# NOT used: its 2025 licence forbids use in no-code tools that let people build animations and compete with Webflow,
# which is what this picker is.
STYLES = [
    ("calm", "Calm", "Gentle fades as people scroll. The fastest page."),
    ("smooth", "Smooth scroll", "Silky scrolling; headings and photos glide in."),
    ("flip", "3D product flip", "Products turn in 3D as they appear. Good for shops."),
    ("carousel", "3D gallery", "Your photos on a turning 3D ring. Good for galleries."),
]
STYLE_IDS = tuple(s[0] for s in STYLES)
DEFAULT_STYLE = "calm"


def public() -> list:
    return [{"id": i, "name": n, "hint": h} for i, n, h in STYLES]


def clean(v) -> str:
    v = str(v or "").strip().lstrip("/").lower().replace(" ", "_").replace("-", "_")
    alias = {"smooth_scroll": "smooth", "product_flip": "flip", "3d_product_flip": "flip", "3d_flip": "flip",
             "gallery": "carousel", "3d_gallery": "carousel", "cylinder": "carousel"}
    v = alias.get(v, v)
    return v if v in STYLE_IDS else DEFAULT_STYLE


def split_slash(prompt: str) -> tuple:
    """(prompt without the command, style id or None) for a typed "/smooth a salon in Kukatpally"."""
    m = re.match(r"\s*/([a-z0-9_&-]+)\b\s*", prompt or "", re.I)
    if not m:
        return prompt, None
    key = m.group(1).lower()
    hit = clean(key)
    if hit == DEFAULT_STYLE and key not in ("calm",):
        named = {n.lower().replace(" ", "").replace("3d", ""): i for i, n, _ in STYLES}
        hit = named.get(key.replace("-", "").replace("3d", ""))
        if not hit:
            return prompt, None
    rest = prompt[m.end():].strip()
    return (rest or prompt), hit


def style_of(site) -> str:
    return clean(((getattr(site, "brief", None) or {}).get("motion")))


# Shared by every style: decide once whether this device gets the extra motion, then run it when idle.
_GATE = r"""var d=document,root=d.documentElement;
function able(){if(matchMedia('(prefers-reduced-motion: reduce)').matches)return false;var c=navigator.connection||{};
 if(c.saveData||/(^|-)(2g|3g)$/.test(c.effectiveType||''))return false;if(navigator.deviceMemory&&navigator.deviceMemory<4)return false;return true}
function steady(cb){var n=0,last=0,slow=0;function f(t){if(last&&t-last>34)slow++;last=t;if(++n<30)requestAnimationFrame(f);else cb(slow<6)}requestAnimationFrame(f)}
function when(fn){if(!able())return;var s=function(){(window.requestIdleCallback||function(f){setTimeout(f,200)})(function(){steady(function(ok){if(ok){root.classList.add('am-rich');fn()}})},{timeout:2000})};
 if(d.readyState==='complete')s();else addEventListener('load',s)}
function below(e){return e.getBoundingClientRect().top>innerHeight*0.9}
function hero(){var h=d.querySelector('[data-aimva-section=hero]')||(d.querySelector('h1')||{}).closest&&d.querySelector('h1').closest('section,header,[class*=hero]');return h||null}
function watch(list,on,delay){if(!list.length)return;var io=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){var t=e.target;setTimeout(function(){t.classList.add(on)},+(t.dataset.amD||0));io.unobserve(t)}})},{rootMargin:'0px 0px -6% 0px',threshold:0.1});
 list.forEach(function(e,i){if(delay)e.dataset.amD=(i%4)*delay;io.observe(e)})}
"""

_STYLE_CSS = {
    "smooth": """html.lenis,html.lenis body{height:auto}.lenis.lenis-smooth{scroll-behavior:auto!important}.lenis.lenis-stopped{overflow:hidden}
.am-words>span{display:inline-block;opacity:0;transform:translateY(.55em);transition:opacity .6s ease,transform .7s cubic-bezier(.2,.7,.2,1);transition-delay:calc(var(--i)*45ms)}
.am-words.am-on>span,.am-words.am-said>span{opacity:1;transform:none}
.am-js .am-words.am-in{opacity:1;transform:none}
.am-wipe{clip-path:inset(14% 6% 14% 6% round 18px);transform:scale(1.08);transition:clip-path 1s cubic-bezier(.2,.7,.2,1),transform 1.2s cubic-bezier(.2,.7,.2,1)}
.am-wipe.am-wiped{clip-path:inset(0 0 0 0 round 0);transform:none}""",
    "flip": """.am-flip{opacity:0;transform:perspective(1000px) rotateY(-72deg);transform-origin:50% 50%;transition:opacity .5s ease,transform .9s cubic-bezier(.2,.8,.2,1)!important}
.am-flip.am-flipped{opacity:1;transform:perspective(1000px) rotateY(0)}
.am-tilt{transform-style:preserve-3d;will-change:transform}
.am-sheen{position:absolute;inset:0;pointer-events:none;border-radius:inherit;opacity:0;transition:opacity .3s ease;
 background:radial-gradient(circle at var(--sx,50%) var(--sy,50%),rgba(255,255,255,.35),transparent 55%);mix-blend-mode:soft-light}
.am-tilt:hover .am-sheen{opacity:1}
@keyframes am-spin{from{transform:perspective(1000px) rotateY(0)}to{transform:perspective(1000px) rotateY(360deg)}}
.am-spin{animation:am-spin 1.4s cubic-bezier(.45,.05,.2,1) both}""",
    "carousel": """.am-cyl{position:relative;perspective:1300px;overflow:hidden;touch-action:pan-y;user-select:none;-webkit-user-select:none;padding:28px 0 64px;outline:none;cursor:grab}
.am-cyl:active{cursor:grabbing}
.am-cyl:focus-visible{box-shadow:inset 0 0 0 3px var(--am-p)}
.am-ring{position:relative;margin:0 auto;transform-style:preserve-3d}
.am-panel{position:absolute;inset:0;overflow:hidden;border-radius:16px;backface-visibility:hidden;-webkit-backface-visibility:hidden;box-shadow:0 18px 40px -20px rgba(0,0,0,.5);background:#111}
.am-panel img{width:100%;height:100%;object-fit:cover;display:block;pointer-events:none;-webkit-user-drag:none}
.am-panel figcaption{position:absolute;left:0;right:0;bottom:0;padding:10px 12px;font-size:13px;color:#fff;background:linear-gradient(transparent,rgba(0,0,0,.65))}
.am-cyl-nav{position:absolute;left:0;right:0;bottom:12px;display:flex;justify-content:center;gap:10px}
.am-cyl-nav button{width:44px;height:44px;border-radius:999px;border:0;background:var(--am-p);color:var(--am-on);font:700 18px/1 system-ui;cursor:pointer}""",
}

_STYLE_JS = {
    "smooth": r"""
when(function(){
 var fine=matchMedia('(hover: hover) and (pointer: fine)').matches;
 if(fine&&!window.Lenis){var s=d.createElement('script');s.src=__LENIS__;s.async=true;s.onload=function(){try{new Lenis({autoRaf:true,anchors:{offset:-84},lerp:0.1})}catch(e){}};d.head.appendChild(s)}
 var hb=hero();
 [].slice.call(d.querySelectorAll('h2')).forEach(function(h){
  if(!below(h)||h.closest('#am-bar,#am-dock')||[].some.call(h.childNodes,function(n){return n.nodeType!==3}))return;
  var words=h.textContent.trim().split(/\s+/);if(words.length<2||words.length>16)return;
  h.setAttribute('aria-label',h.textContent.trim());
  h.innerHTML=words.map(function(w,i){return '<span aria-hidden="true" style="--i:'+i+'">'+w.replace(/[&<>]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;'}[c]})+'</span>'}).join(' ');
  h.classList.add('am-words');if(!h.classList.contains('am-in'))watch([h],'am-said')});
 var pics=[].slice.call(d.querySelectorAll('img')).filter(function(i){return(!hb||!hb.contains(i))&&below(i)&&i.offsetWidth>160&&!i.closest('#am-bar,#am-dock,nav,header,form')});
 pics.forEach(function(i){i.classList.add('am-wipe')});watch(pics,'am-wiped',0);
 if(hb){var art=hb.querySelector('img')||hb;var bg=art===hb&&(getComputedStyle(hb).backgroundImage||'').indexOf('url(')>=0;
  if(art!==hb||bg){var tick=false;addEventListener('scroll',function(){if(tick)return;tick=true;requestAnimationFrame(function(){tick=false;
   var y=Math.min(scrollY,innerHeight);if(bg)hb.style.backgroundPositionY='calc(50% + '+(y*0.25)+'px)';else art.style.transform='translate3d(0,'+(y*0.12)+'px,0) scale('+(1+y/innerHeight*0.06)+')'})},{passive:true})}}
});""",
    "flip": r"""
when(function(){
 var hb=hero(),sel='.f,.card,.plan,.t-feat,figure,[class*=product],[class*=card],[class*=item],[class*=service],[class*=tile]';
 var cards=[].slice.call(d.querySelectorAll(sel)).filter(function(c){return c.querySelector('img')&&(!hb||!hb.contains(c))&&!c.closest('nav,header,form,#am-bar,#am-dock')&&c.offsetWidth<innerWidth*0.7});
 cards=cards.filter(function(c){return!cards.some(function(o){return o!==c&&o.contains(c)})}).slice(0,24);
 var later=cards.filter(below);later.forEach(function(c){c.classList.remove('am-in');c.classList.add('am-flip');
  c.addEventListener('transitionend',function done(e){if(e.propertyName==='transform'&&c.classList.contains('am-flipped')){c.classList.remove('am-flip','am-flipped');c.removeEventListener('transitionend',done)}})});watch(later,'am-flipped',110);
 if(matchMedia('(hover: hover) and (pointer: fine)').matches)cards.forEach(function(c){
  if(getComputedStyle(c).position==='static')c.style.position='relative';
  var sh=d.createElement('span');sh.className='am-sheen';sh.setAttribute('aria-hidden','true');c.appendChild(sh);c.classList.add('am-tilt');
  var raf=0;c.addEventListener('pointermove',function(e){var r=c.getBoundingClientRect(),x=(e.clientX-r.left)/r.width,y=(e.clientY-r.top)/r.height;cancelAnimationFrame(raf);
   raf=requestAnimationFrame(function(){c.style.transform='perspective(900px) rotateY('+((x-.5)*14)+'deg) rotateX('+((.5-y)*12)+'deg) translateY(-4px)';c.style.setProperty('--sx',x*100+'%');c.style.setProperty('--sy',y*100+'%')})});
  c.addEventListener('pointerleave',function(){cancelAnimationFrame(raf);c.style.transform=''})});
 var hi=hb&&[].slice.call(hb.querySelectorAll('img')).filter(function(i){return i.offsetWidth>120&&i.offsetWidth<innerWidth*0.6})[0];
 if(hi)hi.classList.add('am-spin');
});""",
    "carousel": r"""
when(function(){
 var hb=hero(),best=null;
 [].slice.call(d.querySelectorAll('body *')).some(function(g){
  if(g.children.length<4||g.children.length>14||(hb&&hb.contains(g))||g.closest('nav,header,form,#am-bar,#am-dock'))return false;
  var kids=[].slice.call(g.children);if(!kids.every(function(k){return k.tagName==='IMG'||(k.querySelectorAll('img').length===1&&(k.textContent||'').trim().length<80)}))return false;
  if(kids.some(function(k){var i=k.tagName==='IMG'?k:k.querySelector('img');return!(i.getAttribute('src')||'').trim()||i.offsetWidth<60}))return false;
  best=g;return true});
 if(!best)return;
 var kids=[].slice.call(best.children),n=kids.length,vw=Math.min(innerWidth,best.parentElement.clientWidth||innerWidth);
 if(n<8){kids=kids.concat(kids.map(function(k){var c=k.cloneNode(true);c.setAttribute('data-am-again','');return c}));n=kids.length} // four photos make a box, not a ring: show each twice
 var w=Math.round(Math.min(320,vw*0.5)),h=Math.round(w*0.75),step=360/n,r=Math.round(w/2/Math.tan(Math.PI/n)+w*0.12);
 var stage=d.createElement('div');stage.className='am-cyl';stage.tabIndex=0;stage.setAttribute('role','group');stage.setAttribute('aria-roledescription','carousel');stage.setAttribute('aria-label','Photos. Drag or use the arrow keys to turn.');
 var ring=d.createElement('div');ring.className='am-ring';ring.style.width=w+'px';ring.style.height=h+'px';
 kids.forEach(function(k,i){var p=d.createElement('div');p.className='am-panel';if(k.hasAttribute('data-am-again'))p.setAttribute('aria-hidden','true');var img=(k.tagName==='IMG'?k:k.querySelector('img')).cloneNode(true);
  img.removeAttribute('id');img.removeAttribute('class');img.removeAttribute('style');img.loading='lazy';img.draggable=false;p.appendChild(img);
  var cap=k.querySelector&&k.querySelector('figcaption');if(cap){var fc=d.createElement('figcaption');fc.textContent=cap.textContent.trim().slice(0,80);p.appendChild(fc)}
  p.style.transform='rotateY('+(i*step)+'deg) translateZ('+r+'px)';ring.appendChild(p)});
 var nav=d.createElement('div');nav.className='am-cyl-nav';nav.innerHTML='<button type="button" aria-label="Previous photo">&#8249;</button><button type="button" aria-label="Next photo">&#8250;</button>';
 stage.appendChild(ring);stage.appendChild(nav);stage.style.minHeight=(h+92)+'px';
 best.style.display='none';best.setAttribute('data-am-cylinder','');best.parentNode.insertBefore(stage,best);
 var a=0,v=0,drag=false,lx=0,hover=false,seen=false,snapTo=null,raf=0,depth='translateZ(-'+r+'px)';
 function draw(){ring.style.transform=depth+' rotateY('+a+'deg)'}
 function loop(){raf=0;if(!seen)return;if(snapTo!==null){a+=(snapTo-a)*0.12;if(Math.abs(snapTo-a)<0.05){a=snapTo;snapTo=null}}
  else if(!drag){if(Math.abs(v)>0.02){a+=v;v*=0.94}else if(!hover)a-=0.08}
  draw();raf=requestAnimationFrame(loop)}
 function kick(){if(!raf&&seen)raf=requestAnimationFrame(loop)}
 function turn(dir){snapTo=Math.round((a-dir*step)/step)*step;v=0;kick()}
 new IntersectionObserver(function(es){seen=es[0].isIntersecting;kick()}).observe(stage);
 stage.addEventListener('pointerenter',function(e){if(e.pointerType==='mouse')hover=true});stage.addEventListener('pointerleave',function(){hover=false});
 stage.addEventListener('pointerdown',function(e){if(e.target.closest('button'))return;drag=true;lx=e.clientX;v=0;snapTo=null;stage.setPointerCapture(e.pointerId)});
 stage.addEventListener('pointermove',function(e){if(!drag)return;var dx=e.clientX-lx;lx=e.clientX;v=dx*0.25;a+=v;draw()});
 ['pointerup','pointercancel'].forEach(function(t){stage.addEventListener(t,function(){drag=false;kick()})});
 nav.children[0].onclick=function(){turn(-1)};nav.children[1].onclick=function(){turn(1)};
 stage.addEventListener('keydown',function(e){if(e.key==='ArrowLeft'){turn(-1);e.preventDefault()}if(e.key==='ArrowRight'){turn(1);e.preventDefault()}});
 draw();
});""",
}


def style_layer(style: str, public_url: str = "") -> str:
    """The extra layer for one picked style ("" for Calm)."""
    style = clean(style)
    if style == DEFAULT_STYLE:
        return ""
    js = _STYLE_JS[style].replace("__LENIS__", repr((public_url or "").rstrip("/") + "/api/public/motion/lenis.js"))
    return (f'<style data-aimva-motion-style="{style}">{_STYLE_CSS[style]}</style>'
            f'<script data-aimva-motion-style="{style}">(function(){{{_GATE}{js}}})();</script>')


def add_style(html: str, style: str, public_url: str = "") -> str:
    """The kit plus the owner's picked style, once. A page that already carries a style layer keeps it."""
    html = add_motion(html)
    layer = style_layer(style, public_url)
    if not layer or "data-aimva-motion-style" in html:
        return html
    if re.search(r"</body\s*>", html, re.I):
        return re.sub(r"</body\s*>", lambda m: layer + m.group(0), html, count=1, flags=re.I)
    return html + layer
