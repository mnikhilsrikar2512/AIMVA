// Landing page, dark direction (owner picked 2026-11-23: aurora hero + particle story).
// - AuroraBackdrop: ONE fixed light-field behind the whole page, so there are no seams or gaps between sections.
//   Its colour drifts with page scroll (cyan at the top, marigold near the end).
// - AuroraHero: big headline that sharpens in word by word, glowing proof cards that drift apart as you scroll.
// - SignalStory: ~34k light particles that take the shape of each step (message, thinking, call, rupee) as you scroll.
// Scroll is always native; WebGL only reads scroll position.
import { Fragment, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, AudioLines, BarChart3, Globe, Image, Megaphone, MessageCircle } from "lucide-react";
import * as THREE from "three";
import { MascotSpot } from "./MascotGuide";
import { MascotDissolve } from "./MascotDissolve";

const small = () => typeof window !== "undefined" && window.innerWidth < 640;
import { signupHref } from "./Site";
import { prefersReduced, useGL, useScrollProgress } from "./gl";

/* ---------------- Aurora light-field ---------------- */
const AURORA_FS = `
precision highp float; uniform float t; uniform vec2 res; uniform float page; uniform float shore; uniform float wet; varying vec2 vUv;
float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float v=0.,a=.5;for(int i=0;i<4;i++){v+=a*n(p);p*=2.02;a*=.5;}return v;}
// Film-style tone curve (a common fit of ACES): bright light rolls off softly and keeps its colour instead of clipping.
vec3 film(vec3 x){return clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.);}
void main(){
  vec2 uv=vUv; vec2 p=(uv-.5)*vec2(res.x/res.y,1.);
  // Still water under the hero: below the shore line the same light is read again upside down, bent by ripples that
  // tighten with distance. It costs almost nothing extra, because each pixel is either sky or water.
  float far=shore-.5, deep=max(0.,far-p.y), water=wet*smoothstep(0.,.004,far-p.y), z=.16/(deep+.035);
  vec2 rp=vec2(p.x*z*5.,z*7.+t*.35);
  float rip=(n(rp)+.5*n(rp*2.3-t*.4)-.75)*water;
  p=mix(p,vec2(p.x+rip*.05,far+deep*1.5+rip*(.03+deep*.55)),water);
  vec3 col=vec3(.012,.02,.038);
  float top=1.-smoothstep(.05,.5,page);           // full aurora in the hero, a quiet glow lower down
  float warm=smoothstep(.75,1.,page);             // marigold creeps in near the finale
  for(int i=0;i<3;i++){
    float fi=float(i);
    float y=.16+fi*.09+.12*fbm(vec2(p.x*1.2+t*.05+fi*3.,t*.03))+(1.-top)*.25;
    float band=exp(-pow((p.y-y)*(7.-fi),2.))*smoothstep(.0,.9,fbm(vec2(p.x*3.+t*.12,fi+t*.05)));
    float rays=.6+.4*fbm(vec2(p.x*22.+fi*9.,t*.4));
    vec3 c=mix(vec3(.05,.9,.95),vec3(.06,.6,.55),fi*.5); if(i==2)c=mix(c,vec3(.96,.63,.11),.55);
    c=mix(c,vec3(.96,.6,.15),warm*.6);
    col+=c*band*rays*(.62-fi*.12)*(.35+.65*top);
  }
  // A slow drifting glow keeps the lower page alive without competing with the text.
  vec2 g=vec2(sin(t*.07)*.5,-.15+cos(t*.05)*.2);
  col+=mix(vec3(.04,.4,.45),vec3(.5,.3,.05),warm)*.22*exp(-pow(length(p-g)*1.8,2.))*(1.-top*.5);
  col+=vec3(.06,.55,.6)*.3*exp(-pow(length(p-vec2(0.,-.65))*2.2,2.))*top*(1.-wet);
  // On the water: mirrors best at a low angle, the mascot's light runs down it, and the ripples catch bright lines.
  float low=exp(-deep*3.2);
  col*=mix(1.,.35+.75*low,water);
  float x0=(uv.x-.5)*res.x/res.y+rip*.09;
  float trail=exp(-pow(x0/(.05+deep*.22),2.));
  float lines=pow(1.-abs(2.*n(vec2(rp.x*1.3+rip*2.,rp.y*.8))-1.),9.);
  col+=water*(vec3(.12,.62,.68)*trail*(.12+.75*low)*exp(-deep*1.6)+vec3(.96,.6,.15)*trail*exp(-pow((deep-.17)*9.,2.))*.3+vec3(.3,.85,.9)*lines*(.07+.3*trail)*smoothstep(.0,.06,deep)*(1.-smoothstep(.35,.8,deep)));
  col+=wet*vec3(.05,.34,.38)*exp(-pow((uv.y-shore)*15.,2.))*(.35+.65*fbm(vec2(uv.x*4.+t*.06,t*.05))); // mist on the shore line
  col=film(col*.74);
  col+=h(uv*res+fract(t))*.03-.015;
  col*=1.-.5*pow(length(uv-.5)*1.25,2.);
  gl_FragColor=vec4(col,1.);
}`;

export function AuroraBackdrop() {
  const ref = useRef(null);
  const ok = useGL(ref, (renderer) => {
    const scene = new THREE.Scene(), cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    const u = { t: { value: 0 }, res: { value: new THREE.Vector2(1, 1) }, page: { value: 0 }, shore: { value: 0 }, wet: { value: 0 } };
    const still = prefersReduced();
    const stands = document.querySelectorAll("#hero .fx-mascot, #finale [data-mascot-spot]");
    const mat = new THREE.ShaderMaterial({ uniforms: u, fragmentShader: AURORA_FS, vertexShader: "varying vec2 vUv;void main(){vUv=uv;gl_Position=vec4(position,1.);}" });
    scene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), mat));
    return {
      follow: true,
      resize: (w, h) => u.res.value.set(w, h),
      frame: (t) => {
        const max = Math.max(1, document.documentElement.scrollHeight - window.innerHeight);
        const target = Math.min(1, window.scrollY / max);
        u.page.value += (target - u.page.value) * (still ? 1 : 0.08);
        // The far edge of the water sits behind the mascot at chest height and scrolls away with him. In the hero
        // it clears before the story starts; at the end of the page it stays under the last words.
        const vh = window.innerHeight, at = [...stands].findIndex((e) => { const b = e.getBoundingClientRect(); return b.bottom > -vh && b.top < vh; }), r = stands[at]?.getBoundingClientRect();
        u.shore.value = r ? 1 - (r.top + r.height * 0.42) / vh : 0;
        u.wet.value = r ? Math.min(1, Math.max(0, ((at ? 1.7 : 0.95) - u.shore.value) * 3)) : 0;
        u.t.value = t;
        renderer.render(scene, cam);
      },
      dispose: () => mat.dispose(),
    };
  }, { scale: 0.4, maxDpr: 1.5, fps: 30 });
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 bg-[#03060b]">
      {ok ? <canvas ref={ref} className="h-full w-full" /> : <div className="h-full w-full bg-[radial-gradient(70%_50%_at_50%_10%,rgba(15,181,174,.35),transparent_70%),radial-gradient(50%_40%_at_70%_30%,rgba(244,162,28,.12),transparent_70%)]" />}
    </div>
  );
}

/* ---------------- Hero ---------------- */
function Wave() {
  return (
    <div className="flex h-5 items-end gap-[3px]" aria-hidden>
      {Array.from({ length: 18 }).map((_, i) => <span key={i} className="fx-bar w-[3px] rounded-full bg-[#5FE3F0]" style={{ animationDelay: `${(i * 97) % 900}ms` }} />)}
    </div>
  );
}

function GlowCard({ children, className = "", drift }) {
  // Drift is read from --p (hero scroll progress) in CSS, so scrolling never re-renders React.
  return (
    <div className={`fx-card absolute hidden xl:block ${className}`} style={{ "--dx": drift[0], "--dy": drift[1], "--r": drift[2] }}>
      <div className="fx-in" style={{ animationDelay: "1100ms" }}>
        <div className="fx-glow rounded-2xl p-px">
          <div className="rounded-[15px] bg-[#0a1220] px-4 py-3 text-left text-white">{children}</div>
        </div>
      </div>
    </div>
  );
}

const WORDS = ["Your", "leads,", "answered", "while", "you", "work."];
const GRAD_FROM = 3;

const spot = (most) => Math.round(Math.min(most, Math.max(130, window.innerHeight * 0.55 - 215))); // the robot gives way on a short screen

export function AuroraHero({ user }) {
  const sec = useRef(null);
  useScrollProgress(sec);
  return (
    <section id="hero" ref={sec} className="fx-hero relative isolate -mt-14 overflow-hidden sm:-mt-16" style={{ "--p": 0 }}>
      <div className="relative mx-auto flex min-h-[100svh] max-w-6xl flex-col items-center px-4 pb-4 pt-[clamp(84px,14svh,144px)] text-center sm:px-6">
        <div className="fx-lift flex flex-col items-center">
          <p className="fx-in rounded-full border border-white/10 bg-white/5 px-3 py-1 font-mono text-xs uppercase tracking-[0.2em] text-cyan-200/80" style={{ animationDelay: "60ms" }}>
            Free during early access<span className="hidden sm:inline"> · 10 Indian languages</span>
          </p>
          <h1 className="mt-[clamp(14px,2.6svh,24px)] max-w-5xl text-[clamp(40px,min(6.4vw,11svh),88px)] font-semibold leading-[0.95] tracking-[-0.045em] text-balance text-white">
            {/* Real spaces between the words (not padding), so screen readers and copy-paste don't run them together. */}
            {WORDS.map((w, i) => (
              <Fragment key={i}>{i > 0 && " "}<span className="fx-word inline-block" style={{ animationDelay: `${160 + i * 100}ms` }}>
                {i >= GRAD_FROM ? <span className="fx-grad">{w}</span> : w}
              </span></Fragment>
            ))}
          </h1>
          <p className="fx-in mt-[clamp(14px,2.6svh,24px)] max-w-xl text-base leading-relaxed text-white/80 sm:text-title" style={{ animationDelay: "850ms" }}>
            AIMVA replies to every lead on WhatsApp within seconds, in the language they wrote in, then calls them back. Describe your business in one line and it builds your page and ads too. You close the sale.
          </p>
          <div className="fx-in mt-[clamp(18px,3.2svh,32px)] flex flex-col gap-3 sm:flex-row" style={{ animationDelay: "1000ms" }}>
            <Link to={user ? "/app" : signupHref("home")} className="mk-go inline-flex h-12 items-center justify-center gap-2 rounded-full bg-[#F4A21C] px-7 text-body-lg font-semibold text-[#1d1100] shadow-[0_0_40px_-6px_rgba(244,162,28,.75)] transition-colors hover:bg-[#ffb751]">
              {user ? "Open app" : "Start free"} <ArrowRight className="size-4" />
            </Link>
            <a href="#how" className="inline-flex h-12 items-center justify-center rounded-full border border-white/15 bg-white/[.07] px-6 text-body-lg text-white/85 transition-colors hover:bg-white/10">See it work</a>
          </div>
        </div>
        <div className="fx-mascot relative mt-auto pt-3">
          <div aria-hidden className="absolute inset-x-[-60%] bottom-[-10%] h-24 rounded-[50%] bg-cyan-300/20 blur-3xl" />
          <MascotSpot mood="hello" size={spot(small() ? 170 : 250)} />
        </div>
      </div>
      <GlowCard className="left-[4%] top-[50%] w-64 lg:left-[6%]" drift={["-220px", "-260px", "-4deg"]}>
        <div className="font-mono text-[10px] uppercase tracking-widest text-white/40">WhatsApp · 9:02 pm</div>
        <div className="mt-1 text-body-sm">నమస్తే లక్ష్మి గారు! శనివారం ఉదయం 11 గంటలకా, సాయంత్రం 4 గంటలకా?</div>
        <div className="mt-1 text-xs text-cyan-300">Same language · 6 s</div>
      </GlowCard>
      <GlowCard className="right-[4%] top-[44%] w-60 lg:right-[7%]" drift={["240px", "-220px", "3deg"]}>
        <div className="flex items-center justify-between"><span className="text-body-sm">Calling Lakshmi back</span><span className="font-mono text-xs text-white/60">0:14</span></div>
        <div className="mt-2"><Wave /></div>
      </GlowCard>
      <GlowCard className="right-[12%] top-[70%] w-48 lg:right-[15%]" drift={["180px", "-160px", "-2deg"]}>
        <div className="font-mono text-[10px] uppercase tracking-widest text-white/60">New sale</div>
        <div className="text-[26px] font-semibold tracking-tight text-[#F4A21C]">₹4,500</div>
      </GlowCard>
    </section>
  );
}

/* ---------------- Particle story ---------------- */
function sampleShape(draw, count, size = 512) {
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const g = c.getContext("2d", { willReadFrequently: true });
  g.fillStyle = "#fff"; g.strokeStyle = "#fff";
  draw(g, size);
  const d = g.getImageData(0, 0, size, size).data, pts = [];
  for (let y = 0; y < size; y += 2) for (let x = 0; x < size; x += 2) if (d[(y * size + x) * 4 + 3] > 128) pts.push((x / size - 0.5) * 2, -(y / size - 0.5) * 2);
  const out = new Float32Array(count * 3), m = pts.length / 2;
  for (let i = 0; i < count; i++) {
    const k = ((Math.random() * m) | 0) * 2;
    out[i * 3] = (pts[k] || 0) + (Math.random() - 0.5) * 0.01;
    out[i * 3 + 1] = (pts[k + 1] || 0) + (Math.random() - 0.5) * 0.01;
    out[i * 3 + 2] = (Math.random() - 0.5) * 0.15;
  }
  return out;
}

const STREAM_VS = `
uniform float t; uniform float m; uniform float px; uniform float calm; uniform vec3 hand; uniform float pop; uniform float aspect;
attribute vec3 a0; attribute vec3 a1; attribute vec3 a2; attribute vec3 a3; attribute float seed;
varying float vSeed; varying float vM; varying float vNear;
vec3 pick(float k){ if(k<1.) return mix(a0,a1,smoothstep(0.,1.,k)); if(k<2.) return mix(a1,a2,smoothstep(0.,1.,k-1.)); return mix(a2,a3,smoothstep(0.,1.,k-2.)); }
void main(){
  float k=m; float f=fract(k); float turb=sin(f*3.14159)*(k<3.?1.:0.)*calm;
  vec3 p=pick(k);
  // Between shapes the dots drift along one swirling current (an ABC flow), so they move like smoke and not like static.
  vec3 q=p*3.2+t*.35+seed*.9; p+=turb*vec3(sin(q.z)+cos(q.y),sin(q.x)+cos(q.z),sin(q.y)+cos(q.x))*.2;
  p.xy+=vec2(sin(t*.8+seed*20.),cos(t*.6+seed*13.))*.006*calm;
  vSeed=seed; vM=k;
  vec4 mv=modelViewMatrix*vec4(p*2.2,1.);
  gl_Position=projectionMatrix*mv;
  vNear=smoothstep(8.6,5.6,-mv.z); // haze: dots at the back are dimmer and smaller, so round shapes look round
  // Play (owner 2026-11-30): dots near the cursor or finger are pushed away; a click or tap sends a bigger ripple.
  vec2 ndc=gl_Position.xy/gl_Position.w; vec2 dv=(ndc-hand.xy)*vec2(aspect,1.); float dd=length(dv);
  float r=.22+pop*.35; float push=hand.z*calm*exp(-dd*dd/(r*r))*(.10+pop*.32)*(.6+seed*.8);
  ndc+=dd>1e-4?(dv/dd)*vec2(1./aspect,1.)*push:vec2(0.);
  gl_Position.xy=ndc*gl_Position.w;
  gl_PointSize=px*(1.4+seed*1.8)*(1.+turb*.8+push*3.)*(.75+vNear*.6)/-mv.z*6.6;
}`;
const STREAM_FS = `
precision mediump float; varying float vSeed; varying float vM; varying float vNear;
void main(){ float d=length(gl_PointCoord-.5); if(d>.5)discard;
  vec3 cyan=vec3(.37,.89,.94), teal=vec3(.06,.71,.68), mari=vec3(.96,.63,.11);
  vec3 c=mix(cyan,teal,vSeed); c=mix(c,mari,smoothstep(2.,3.,vM)*(.4+vSeed*.6)); if(vSeed>.93)c=mari;
  float core=exp(-d*d*34.), halo=(1.-d*2.)*.42; // a bright grain with its own soft glow
  gl_FragColor=vec4(mix(c,vec3(1.),core*.35*vNear),(core+halo)*(.45+.75*vNear)); }`;

function StreamCanvas({ kRef }) {
  const ref = useRef(null);
  const ok = useGL(ref, (renderer) => {
    const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(40, 1, 0.1, 100);
    cam.position.z = 7;
    const small = window.innerWidth < 768;
    const N = small ? 14000 : 34000;
    const bubble = sampleShape((g) => {
      g.beginPath(); g.roundRect(70, 120, 372, 230, 70); g.fill();
      g.beginPath(); g.moveTo(130, 330); g.lineTo(100, 420); g.lineTo(210, 340); g.fill();
      g.globalCompositeOperation = "destination-out";
      [180, 256, 332].forEach((x) => { g.beginPath(); g.arc(x, 235, 26, 0, 7); g.fill(); });
    }, N);
    const orb = new Float32Array(N * 3);
    for (let i = 0; i < N; i++) {
      const z = Math.random() * 2 - 1, th = Math.random() * 6.2832, r = 0.62 + Math.random() * Math.random() * 0.12, q = Math.sqrt(1 - z * z);
      orb[i * 3] = q * Math.cos(th) * r; orb[i * 3 + 1] = z * r; orb[i * 3 + 2] = q * Math.sin(th) * r;
    }
    const phone = sampleShape((g) => {
      g.lineWidth = 34; g.beginPath(); g.roundRect(160, 60, 192, 392, 44); g.stroke();
      for (let i = 0; i < 9; i++) { const hh = 30 + Math.abs(Math.sin(i * 1.7)) * 110; g.fillRect(186 + i * 16, 256 - hh / 2, 8, hh); }
    }, N);
    const rupee = sampleShape((g, s) => { g.font = "600 420px Geist, Inter, 'Noto Sans', sans-serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText("₹", s / 2, s / 2); }, N);
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(N * 3), 3));
    [bubble, orb, phone, rupee].forEach((a, i) => geo.setAttribute(`a${i}`, new THREE.BufferAttribute(a, 3)));
    geo.setAttribute("seed", new THREE.BufferAttribute(new Float32Array(N).map(() => Math.random()), 1));
    const reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const u = { t: { value: 0 }, m: { value: 0 }, px: { value: renderer.getPixelRatio() }, calm: { value: reduce ? 0 : 1 },
      hand: { value: new THREE.Vector3(0, 0, 0) }, pop: { value: 0 }, aspect: { value: 1 } };
    // The cursor or finger, in screen space over this canvas. The section's text sits on top, so listen on the window
    // and only count positions inside the canvas. Touch never blocks scrolling (passive listeners).
    const canvasEl = renderer.domElement, aim = { x: 0, y: 0, on: 0 };
    const at = (x, y) => {
      const r = canvasEl.getBoundingClientRect();
      const inside = x >= r.left && x <= r.right && y >= r.top && y <= r.bottom;
      aim.on = inside ? 1 : 0;
      if (inside) { aim.x = ((x - r.left) / r.width) * 2 - 1; aim.y = -(((y - r.top) / r.height) * 2 - 1); }
      return inside;
    };
    const onMove = (e) => at(e.clientX, e.clientY);
    const onTouch = (e) => { const p = e.touches[0]; if (p) at(p.clientX, p.clientY); };
    const onDown = (e) => { const p = e.touches ? e.touches[0] : e; if (p && at(p.clientX, p.clientY)) u.pop.value = 1; };
    const onLeave = () => { aim.on = 0; };
    if (!reduce) {
      window.addEventListener("pointermove", onMove, { passive: true });
      window.addEventListener("pointerdown", onDown, { passive: true });
      window.addEventListener("touchmove", onTouch, { passive: true });
      window.addEventListener("touchend", onLeave, { passive: true });
      document.documentElement.addEventListener("pointerleave", onLeave);
    }
    const mat = new THREE.ShaderMaterial({ uniforms: u, vertexShader: STREAM_VS, fragmentShader: STREAM_FS, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending });
    const pts = new THREE.Points(geo, mat);
    pts.frustumCulled = false;
    scene.add(pts);
    return {
      resize: (w, h) => {
        cam.aspect = w / h; cam.updateProjectionMatrix(); u.aspect.value = w / h;
        const wide = w >= 900;
        pts.position.set(wide ? 1.9 : 0, wide ? 0 : 1.0, 0);
        pts.scale.setScalar(wide ? 1 : Math.min(0.7, (w / h) * 1.1));
      },
      frame: (t) => {
        u.t.value = t;
        u.m.value += (kRef.current - u.m.value) * 0.09;
        const hv = u.hand.value;
        hv.x += (aim.x - hv.x) * 0.25; hv.y += (aim.y - hv.y) * 0.25; hv.z += (aim.on - hv.z) * 0.08;
        u.pop.value *= 0.94;
        const orbSpin = Math.max(0, 0.5 - Math.abs(u.m.value - 1));
        pts.rotation.y = Math.sin(t * 0.3) * 0.25 + t * 0.6 * orbSpin;
        pts.rotation.x = Math.sin(t * 0.21) * 0.08;
        renderer.render(scene, cam);
      },
      dispose: () => {
        geo.dispose(); mat.dispose();
        window.removeEventListener("pointermove", onMove); window.removeEventListener("pointerdown", onDown);
        window.removeEventListener("touchmove", onTouch); window.removeEventListener("touchend", onLeave);
        document.documentElement.removeEventListener("pointerleave", onLeave);
      },
    };
  }, { maxDpr: 1.5 });
  if (!ok) return null;
  return <canvas ref={ref} aria-hidden className="h-full w-full" />;
}

const BEATS = [
  { k: "9:02 pm", h: <>A lead messages you.</>, s: "In their own language, on WhatsApp, long after you've closed for the day.", mood: "hello" },
  { k: "Seconds later", h: <>AIMVA answers in their language.</>, s: "It understands the question, checks your timings and offers a slot.", mood: "thinking" },
  { k: "Two minutes later", h: <>Then it calls back.</>, s: "A friendly voice confirms the visit. The summary waits for you in Leads.", mood: "calling" },
  { k: "Saturday", h: <>They walk in. <span className="fx-grad">You close.</span></>, s: "₹4,500, and you can see exactly which ad brought them in.", mood: "cheer" },
];

export function SignalStory({ user }) {
  const sec = useRef(null);
  const kRef = useRef(0);
  const [beat, setBeat] = useState(0);
  useScrollProgress(sec, {
    onChange: (p) => {
      // Morph continuously; each shape holds briefly so its sentence can be read. No dead stretch: the next morph
      // starts as soon as the hold ends.
      // Owner 2026-11-23: it went by too fast to read. Each beat now holds for 60% of its stretch and the
      // section is taller, so a normal scroll stops on every one.
      const raw = Math.min(3, p * 3.25);
      const fr = raw - Math.floor(raw), sm = Math.min(1, Math.max(0, (fr - 0.6) / 0.4));
      const k = Math.min(3, Math.floor(raw) + sm * sm * (3 - 2 * sm));
      kRef.current = k;
      setBeat((b) => { const nb = Math.round(k); return nb === b ? b : nb; });
    },
  });
  return (
    <section id="how" ref={sec} aria-label="How it works" className="relative h-[520vh] scroll-mt-0">
      <div className="sticky top-0 h-[100svh] overflow-hidden">
        <div aria-hidden className="absolute inset-0 bg-[radial-gradient(55%_55%_at_70%_50%,rgba(15,181,174,.14),transparent_70%)] max-[899px]:bg-[radial-gradient(70%_40%_at_50%_30%,rgba(15,181,174,.16),transparent_70%)]" />
        <div className="absolute inset-0"><StreamCanvas kRef={kRef} /></div>
        <div className="relative z-10 mx-auto flex h-full max-w-6xl flex-col justify-end px-4 pb-[12svh] sm:px-6 min-[900px]:justify-center min-[900px]:pb-0">
          <div className="relative max-w-md">
            <div className="mb-4 flex gap-1.5" aria-hidden>
              {BEATS.map((_, i) => <span key={i} className="h-[3px] w-10 rounded-full transition-colors duration-500" style={{ background: i <= beat ? "#5FE3F0" : "rgba(255,255,255,.15)" }} />)}
            </div>
            <ol className="relative min-h-[15rem] sm:min-h-[17rem]">
              {BEATS.map((b, i) => (
                <li key={i} className="fx-beat absolute inset-x-0 top-0" data-on={i === beat} style={{ "--o": i - beat }} aria-current={i === beat ? "step" : undefined}>
                  <p className="font-mono text-xs uppercase tracking-[0.2em] text-cyan-300/80">{b.k}</p>
                  <h2 className="mt-3 text-[clamp(36px,5.6vw,76px)] font-semibold leading-[0.98] tracking-[-0.045em] text-white">{b.h}</h2>
                  <p className="mt-4 text-base leading-relaxed text-white/75 sm:text-title">{b.s}</p>
                  {i === 3 && (
                    <Link to={user ? "/app" : signupHref("home")} tabIndex={i === beat ? 0 : -1} className="mk-go mt-6 inline-flex h-12 items-center gap-2 rounded-full bg-[#F4A21C] px-6 text-body-lg font-semibold text-[#1d1100] shadow-[0_0_40px_-6px_rgba(244,162,28,.75)]">
                      {user ? "Open app" : "Start free"} <ArrowRight className="size-4" />
                    </Link>
                  )}
                </li>
              ))}
            </ol>
          </div>
        </div>
        <p aria-hidden className="pointer-events-none absolute right-6 top-24 z-10 hidden font-mono text-xs uppercase tracking-[0.2em] text-white/35 min-[900px]:block motion-reduce:hidden">Move through the dots. Click to scatter.</p>
        <div className="absolute bottom-2 right-4 z-10 hidden sm:block min-[900px]:right-[24%]"><MascotSpot mood={BEATS[beat].mood} size={200} /></div>
      </div>
    </section>
  );
}

/* ---------------- Finale ---------------- */
export function AuroraFinale({ user }) {
  return (
    <section id="finale" aria-labelledby="finale-h" className="mk-fit relative">
      <div className="mx-auto mk-fit-in flex max-w-3xl flex-col items-center px-4 text-center sm:px-6">
        <MascotSpot mood="happy" size={spot(small() ? 170 : 220)} />
        <h2 id="finale-h" className="mt-5 text-[clamp(36px,min(6vw,10svh),72px)] font-semibold leading-[1] tracking-[-0.045em] text-white">Your next customer is <span className="fx-grad inline-block">already typing.</span></h2>
        <p className="mx-auto mt-5 max-w-lg text-base text-white/65 sm:text-lg">Create a free account, describe your business in one line, and AIMVA writes your first page.</p>
        <div className="mt-8 flex flex-col items-center justify-center gap-3 sm:flex-row">
          <Link to={user ? "/app" : signupHref("home")} className="mk-go inline-flex h-12 items-center justify-center gap-2 rounded-full bg-[#F4A21C] px-7 text-body-lg font-semibold text-[#1d1100] shadow-[0_0_40px_-6px_rgba(244,162,28,.75)] transition-colors hover:bg-[#ffb751]">
            {user ? "Open app" : "Start free"} <ArrowRight className="size-4" />
          </Link>
          <Link to="/tour" className="inline-flex h-12 items-center justify-center rounded-full border border-white/15 bg-white/[.07] px-6 text-body-lg text-white/85 transition-colors hover:bg-white/10">Take the product tour</Link>
        </div>
        <p className="mt-5 text-sm text-white/60">Free during early access. No card needed.</p>
      </div>
    </section>
  );
}

/* ---------------- What's inside: six tools wired into one lead ---------------- */
// Replaces the plain feature list (owner 2026-11-23: "i dont like this section"). The point of the section is that
// every tool feeds the same lead, so it shows that literally: tools on both sides, light running along their wires
// into one lead card in the middle. Phones: the lead card first, then the tools on one glowing wire.
const HUB_LEFT = [
  { icon: Globe, name: "Pages", text: "Landing pages with a lead form, on your own domain.", tour: "page" },
  { icon: Image, name: "Pictures and videos", text: "Ad pictures and promo videos from one sentence.", tour: "page" },
  { icon: Megaphone, name: "Campaigns", text: "Facebook and Instagram ads, drafted in your account.", tour: "page" },
];
const HUB_RIGHT = [
  { icon: MessageCircle, name: "WhatsApp", text: "A welcome in seconds, follow-ups on day 2 and day 7.", tour: "reply" },
  { icon: AudioLines, name: "Calls", text: "Your AI assistant rings new leads back.", tour: "reply" },
  { icon: BarChart3, name: "Results", text: "Spend, leads and sales per campaign, with a PDF report.", tour: "results" },
];
const TRAIL = [["Ad", "Sat 8:41 pm"], ["Page", "8:44 pm"], ["WhatsApp", "replied in 6 s"], ["Call", "2 min later"], ["Sale", "₹4,500"]];

function HubTool({ t, side }) {
  return (
    <li className={`fx-wire relative ${side === "left" ? "md:pr-14 md:text-right" : "md:pl-14"}`} data-side={side}>
      <Link to={`/tour#${t.tour}`} className={`group flex items-start gap-3 rounded-xl py-3 pl-8 md:pl-0 ${side === "left" ? "md:flex-row-reverse" : ""}`}>
        <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-white/5 text-[#5FE3F0] ring-1 ring-white/10 transition-colors group-hover:bg-[#5FE3F0]/15"><t.icon className="size-[18px]" /></span>
        <span className="min-w-0">
          <span className="block font-semibold text-white">{t.name}</span>
          <span className="mt-0.5 block text-sm leading-snug text-white/60">{t.text}</span>
        </span>
      </Link>
    </li>
  );
}

export function FeatureHub() {
  return (
    <section id="features" className="mk-fit">
      <div className="mx-auto mk-fit-in max-w-6xl px-4 sm:px-6">
        <div className="mx-auto max-w-2xl text-center">
          <p className="font-mono text-xs uppercase tracking-[0.2em] text-cyan-300/80">What's inside</p>
          <h2 className="mt-3 text-[clamp(32px,min(4.6vw,7.4svh),56px)] font-semibold leading-[1.02] tracking-[-0.04em] text-white">Six tools. <span className="fx-grad">One lead list.</span></h2>
          <p className="mt-4 text-base leading-relaxed text-white/60 sm:text-title">Whether a lead came from an ad, your page, WhatsApp or a call, it is one person with one history.</p>
        </div>
        <div className="mk-gap relative grid items-center gap-2 md:grid-cols-[1fr_minmax(280px,340px)_1fr] md:gap-0">
          {/* Phones: the single wire the tools hang from. */}
          <span aria-hidden className="fx-spine absolute bottom-0 left-[18px] top-[300px] w-px md:hidden" />
          <ul className="order-2 grid gap-1 md:order-1 md:gap-[clamp(4px,2.6svh,24px)]">{HUB_LEFT.map((t) => <HubTool key={t.name} t={t} side="left" />)}</ul>
          <div className="order-1 mb-6 md:order-2 md:mb-0">
            {/* The mascot dissolves into particles that settle into this card (owner 2026-11-30, the one landing effect). */}
            <MascotDissolve>
            <div className="fx-glow rounded-2xl p-px">
              <div className="rounded-[15px] bg-[#0a1220] p-5">
                <div className="flex items-center gap-3">
                  <span className="grid size-10 place-items-center rounded-full bg-gradient-to-br from-[#5FE3F0] to-[#0FB5AE] text-body-lg font-bold text-[#03060b]">L</span>
                  <div className="min-w-0 flex-1">
                    <p className="font-semibold text-white">Lakshmi R.</p>
                    <p className="text-xs text-white/50">Free check-up · WhatsApp</p>
                  </div>
                  <span className="rounded-full bg-emerald-400/15 px-2 py-0.5 text-xs font-semibold text-emerald-300 ring-1 ring-emerald-300/30">Real</span>
                </div>
                <ol className="relative mt-5 space-y-3 pl-5">
                  <span aria-hidden className="absolute bottom-1 left-[5px] top-1 w-px bg-gradient-to-b from-[#5FE3F0] via-[#5FE3F0]/60 to-[#F4A21C]" />
                  {TRAIL.map(([a, b], i) => (
                    <li key={a} className="relative flex items-baseline justify-between gap-3 text-body-sm">
                      <span aria-hidden className={`absolute -left-[19px] top-[5px] size-[9px] rounded-full ring-2 ring-[#0a1220] ${i === TRAIL.length - 1 ? "bg-[#F4A21C]" : "bg-[#5FE3F0]"}`} />
                      <span className="text-white/85">{a}</span>
                      <span className={`font-mono text-xs ${i === TRAIL.length - 1 ? "font-semibold text-[#F4A21C]" : "text-white/45"}`}>{b}</span>
                    </li>
                  ))}
                </ol>
                <p className="mt-5 border-t border-white/10 pt-3 text-xs text-white/50">Leads · one record, every tool</p>
              </div>
            </div>
            </MascotDissolve>
          </div>
          <ul className="order-3 grid gap-1 md:gap-[clamp(4px,2.6svh,24px)]">{HUB_RIGHT.map((t) => <HubTool key={t.name} t={t} side="right" />)}</ul>
        </div>
        <div className="mk-gap text-center">
          <Link to="/tour" className="mk-go inline-flex items-center gap-1.5 text-body-lg font-semibold text-[#F4B44A] hover:underline">Walk through it in the product tour <ArrowRight className="size-4" /></Link>
        </div>
      </div>
    </section>
  );
}
