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
 .am-js .am-in,.am-js .am-hero>*{opacity:1!important;transform:none!important;animation:none!important;transition:none!important}
 a[class]:hover,button:hover,.f:hover,.t-feat:hover,.plan:hover,.hl:hover,figure:hover img,.gallery img:hover{transform:none!important}
}
</style>"""

JS = """<script data-aimva-motion>(function(){
var d=document,root=d.documentElement,still=matchMedia('(prefers-reduced-motion: reduce)').matches;
function rgb(c){var m=(c||'').match(/\\d+(\\.\\d+)?/g);return m&&m.length>=3&&(m.length<4||+m[3]>0.1)?m.slice(0,3).map(Number):null}
function lum(a){return(0.299*a[0]+0.587*a[1]+0.114*a[2])/255}
var form=d.querySelector('form[data-aimva-lead]');
var target=d.getElementById('contact')||(form&&(form.closest('section,div')||form));
if(target&&!target.id)target.id='contact';
var ctas=[].slice.call(d.querySelectorAll('a[href^="#"],button:not([type=button])')).filter(function(a){return!a.closest('#am-bar,#am-dock')});
var main=null,p=null;
ctas.concat(form?[form.querySelector('[type=submit],button')]:[]).some(function(a){if(!a)return false;var c=rgb(getComputedStyle(a).backgroundColor);if(c&&lum(c)<0.92&&lum(c)>0.04){main=a;p=c;return true}return false});
var bodyBg=rgb(getComputedStyle(d.body).backgroundColor)||rgb(getComputedStyle(root).backgroundColor)||[255,255,255];
var dark=lum(bodyBg)<0.45;p=p||(dark?[255,255,255]:[17,24,39]);
var on=lum(p)>0.6?'#111827':'#ffffff';
root.style.setProperty('--am-p','rgb('+p.join(',')+')');root.style.setProperty('--am-on',on);
root.style.setProperty('--am-bg','rgb('+bodyBg.join(',')+')');root.style.setProperty('--am-fg',dark?'#f8fafc':'#0f172a');
var label=(form&&form.querySelector('[type=submit],button')||main||{}).textContent;label=(label||'Get in touch').replace(/\\s+/g,' ').trim().slice(0,32);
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
var hero=d.querySelector('[data-aimva-section=hero],.hero,header+section,section');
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
