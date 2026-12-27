// Landing page, dark direction. Order picked by the owner 2026-12-27: promise and proof, what happens next, three steps,
// samples, you stay in control, price and questions.
// - AuroraBackdrop: ONE fixed light-field behind the whole page, so there are no seams or gaps between sections.
//   Its colour drifts with page scroll (cyan at the top, marigold near the end).
// - Hero: the promise beside its proof, one short message turning into a page and an ad.
// - Steps: the mascot's speech bubble made of light particles, woven like silk: it folds under a moving mouse and settles back.
import { useRef } from "react";
import { Link } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import * as THREE from "three";
import { MascotSpot } from "./MascotGuide";
import { SAMPLES, sampleImg } from "./samples";
import { Heading, signupHref } from "./Site";
import { prefersReduced, useGL } from "./gl";

/* ---------------- Aurora light-field ---------------- */
const AURORA_FS = `
precision highp float; uniform float t; uniform vec2 res; uniform float page; uniform float shore; uniform float wet; uniform float side; varying vec2 vUv;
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
  float x0=(uv.x-side)*res.x/res.y+rip*.09;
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
    const u = { t: { value: 0 }, res: { value: new THREE.Vector2(1, 1) }, page: { value: 0 }, shore: { value: 0 }, wet: { value: 0 }, side: { value: 0.5 } };
    const still = prefersReduced();
    const stands = document.querySelectorAll("#hero [data-mascot-spot], #faq [data-mascot-spot]");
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
        // it clears before the next section starts; at the end of the page it stays under the last words.
        const vh = window.innerHeight, at = [...stands].findIndex((e) => { const b = e.getBoundingClientRect(); return b.bottom > -vh && b.top < vh; }), r = stands[at]?.getBoundingClientRect();
        u.shore.value = r ? 1 - (r.top + r.height * 0.42) / vh : 0;
        u.wet.value = r ? Math.min(1, Math.max(0, ((at ? 1.7 : 0.95) - u.shore.value) * 3)) : 0;
        if (r) u.side.value = (r.left + r.width / 2) / window.innerWidth; // the light on the water runs down from the mascot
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
const small = () => window.innerWidth < 640;

export function StartButton({ user }) {
  return (
    <Link to={user ? "/app" : signupHref("home")} className="mk-go inline-flex h-12 items-center justify-center gap-2 rounded-full bg-[#F4A21C] px-7 text-body-lg font-semibold text-[#1d1100] shadow-[0_0_40px_-6px_rgba(244,162,28,.75)] transition-colors hover:bg-[#ffb751]">
      {user ? "Open app" : "Start free"} <ArrowRight className="size-4" />
    </Link>
  );
}

/** One message in, a page and an ad out. The page is the real dental sample; the words are its own brief. */
function Proof() {
  const s = SAMPLES.find((x) => x.key === "dental");
  return (
    <div className="relative mx-auto w-full max-w-[620px]">
      <div className="fx-rise ml-auto w-[88%] max-w-[430px] rounded-2xl rounded-tr-md bg-[#005c4b] px-4 py-3 text-left text-[#e9edef]" style={{ animationDelay: "300ms" }}>
        <p className="text-xs font-semibold text-[#9ff5e8]">What the owner typed</p>
        <p className="mt-1 text-body-sm leading-relaxed sm:text-body-lg">Smile Studio Dental, Jubilee Hills. Cleaning, braces, root canal. Children are welcome here. Open 9 am to 7 pm.</p>
      </div>
      <div className="relative mt-4 pb-[16%] sm:mt-5 sm:pb-[13%]">
        <figure className="fx-rise overflow-hidden rounded-xl bg-white shadow-[0_40px_80px_-30px_rgb(0_0_0/.9)] ring-1 ring-white/15" style={{ animationDelay: "900ms" }}>
          <figcaption className="bg-[#0a1220] px-4 py-2 text-xs font-medium text-white/80">The page AIMVA made</figcaption>
          <img src={sampleImg(s.key, "d")} alt="A dental clinic's page: a photo of the clinic, its services and an Ask for an appointment button" width="960" height="600" fetchpriority="high" className="block w-full" />
        </figure>
        <figure className="fx-rise absolute bottom-0 right-[3%] w-[42%] max-w-[230px] overflow-hidden rounded-xl bg-white text-[#0f282f] shadow-[0_30px_60px_-20px_rgb(0_0_0/.9)] ring-1 ring-black/10 sm:right-[-3%]" style={{ animationDelay: "1500ms" }}>
          <figcaption className="bg-[#0a1220] px-3 py-1.5 text-xs font-medium text-white/80">The ad AIMVA drafted</figcaption>
          <p className="px-3 py-2 text-xs"><b className="font-semibold">{s.business}</b><span className="block text-[#5b6b70]">Sponsored</span></p>
          <img src="/samples/app-ad.webp" alt="A dentist with a smiling child" width="460" height="343" className="block w-full" />
          <p className="px-3 py-2.5 text-xs font-semibold sm:text-body-sm">Children are welcome here</p>
        </figure>
        <div className="absolute bottom-[-4%] left-[2%] sm:bottom-[-5%] sm:left-[-9%]"><MascotSpot mood="hello" size={small() ? 100 : 165} /></div>
      </div>
      <p className="mt-3 text-right text-xs text-white/60">Example business</p>
    </div>
  );
}

export function Hero({ user }) {
  return (
    <section id="hero" className="relative isolate -mt-14 sm:-mt-16">
      <div className="mx-auto grid max-w-6xl items-center gap-10 px-4 pb-10 pt-[88px] sm:px-6 lg:min-h-[100svh] lg:grid-cols-[1fr_1.08fr] lg:gap-14 lg:pb-8">
        <div>
          <p className="fx-in text-sm font-semibold text-warm">Free during early access</p>
          <h1 className="mt-4 text-[clamp(40px,min(5.4vw,10svh),76px)] font-semibold leading-[1] tracking-[-0.045em] text-balance text-white">
            Your page, your ads, <span className="fx-grad">every lead answered.</span>
          </h1>
          <p className="mt-5 max-w-lg text-base leading-relaxed text-white/80 sm:text-title">
            Tell AIMVA about your business in a line or two. It writes your page and ads, then replies to every lead on WhatsApp within seconds, in their own language.
          </p>
          <div className="mt-7 flex flex-col gap-3 sm:flex-row">
            <StartButton user={user} />
            <a href="#how" className="inline-flex h-12 items-center justify-center rounded-full border border-white/15 bg-white/[.07] px-6 text-body-lg text-white/85 transition-colors hover:bg-white/10">See what happens next</a>
          </div>
        </div>
        <Proof />
      </div>
    </section>
  );
}

/* ---------------- Three steps, beside the particle bubble ---------------- */
/** Dots spread evenly over a shape drawn on a scratch canvas, thinning out towards its edge so there is no hard border. */
function weave(draw, count, size = 256) {
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const g = c.getContext("2d", { willReadFrequently: true });
  g.scale(size / 512, size / 512);
  draw(g);
  const d = g.getImageData(0, 0, size, size).data;
  let soft = Float32Array.from({ length: size * size }, (_, i) => d[i * 4 + 3] / 255);
  const R = 5;
  for (const step of [1, size, 1, size]) { // two box blurs each way: 1 well inside, a half on the edge
    const from = soft;
    soft = from.map((_, i) => { let sum = 0; for (let k = -R; k <= R; k++) sum += from[i + k * step] || 0; return sum / (2 * R + 1); });
  }
  const pts = [];
  for (let i = 0; i < size * size; i++) if (Math.random() < Math.max(0, soft[i] - 0.42) * 2.1) pts.push(i);
  const out = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) {
    const p = pts[Math.floor(((i + Math.random()) / count) * pts.length)];
    out[i * 3] = ((p % size) + Math.random()) / size * 2 - 1;
    out[i * 3 + 1] = 1 - ((Math.floor(p / size) + Math.random()) / size) * 2;
  }
  return out;
}

const DOTS_VS = `
uniform float t; uniform float px; uniform float calm; attribute float seed; attribute float sheen; attribute float gold; varying float vSeed; varying float vLit; varying float vGold;
void main(){
  vec3 p=position; p.xy+=vec2(sin(t*.8+seed*20.),cos(t*.6+seed*13.))*.005*calm;
  gl_Position=projectionMatrix*modelViewMatrix*vec4(p,1.);
  vSeed=seed; vLit=sheen; vGold=gold;
  gl_PointSize=px*(1.5+seed*1.5)*(.75+sheen*.5);
}`;
const DOTS_FS = `
precision mediump float; varying float vSeed; varying float vLit; varying float vGold;
void main(){ float d=length(gl_PointCoord-.5); if(d>.5)discard;
  vec3 cyan=vec3(.37,.89,.94), teal=vec3(.06,.71,.68), mari=vec3(.96,.63,.11);
  vec3 c=mix(mix(teal,cyan,clamp(vLit*.9+vSeed*.2,0.,1.)),mari,max(vGold,step(.975,vSeed)));
  float core=exp(-d*d*34.), halo=(1.-d*2.)*.42; // a bright grain with its own soft glow
  gl_FragColor=vec4(mix(c,vec3(1.),clamp(vLit-.7,0.,.7)*(1.-vGold*.7)+core*.15),(core+halo)*(clamp(.1+vLit*.95,.1,1.35)+vGold*.35)); }`;

// The dots are woven into one sheet of silk (owner 2026-12-27). A coarse cloth underneath holds a height and a sideways
// pull at each knot; a moving mouse drags the cloth and raises folds across its path, neighbours pass them on, and it all
// smooths out again. Dots only ride the cloth, so they bunch on a fold and thin beside it, and never open a hole.
// Mouse only (owner 2026-12-27: "no touching just hovering"), so on phones the bubble simply keeps its shape.
const KNOTS = 56, REACH = 0.3, GOLD = [-0.34, 0, 0.34];

function silk() {
  const n = KNOTS * KNOTS, h = new Float32Array(n), hv = new Float32Array(n), ux = new Float32Array(n), uy = new Float32Array(n), sx = new Float32Array(n), sy = new Float32Array(n);
  const at = (k) => (k / (KNOTS - 1)) * 2.4 - 1.2; // the cloth reaches a little past the bubble on every side
  const near = (v) => Math.max(1, Math.min(KNOTS - 3, ((v + 1.2) / 2.4) * (KNOTS - 1)));
  return {
    /** The mouse at (x, y) moved by (dx, dy) since the last frame. */
    stroke(x, y, dx, dy) {
      const fast = Math.hypot(dx, dy), v = Math.min(0.07, fast);
      if (v < 0.0005) return;
      const cx = dx / fast, cy = dy / fast;
      for (let j = 1; j < KNOTS - 1; j++) for (let i = 1; i < KNOTS - 1; i++) {
        const px = at(i) - x, py = at(j) - y, along = px * cx + py * cy, across = py * cx - px * cy;
        const w = Math.exp(-(along * along) / (REACH * REACH) - (across * across) / (REACH * REACH * 2.6));
        if (w < 0.01) continue;
        const k = j * KNOTS + i;
        ux[k] += cx * v * w * 0.13; uy[k] += cy * v * w * 0.13;
        hv[k] += Math.sin(along * 12 + across * 3) * w * v * 0.24;
      }
    },
    step() {
      for (let j = 1; j < KNOTS - 1; j++) for (let i = 1; i < KNOTS - 1; i++) {
        const k = j * KNOTS + i;
        hv[k] = (hv[k] + (h[k - 1] + h[k + 1] + h[k - KNOTS] + h[k + KNOTS] - 4 * h[k]) * 0.05 - h[k] * 0.004) * 0.955;
        ux[k] = (ux[k] + (ux[k - 1] + ux[k + 1] + ux[k - KNOTS] + ux[k + KNOTS] - 4 * ux[k]) * 0.08) * 0.965;
        uy[k] = (uy[k] + (uy[k - 1] + uy[k + 1] + uy[k - KNOTS] + uy[k + KNOTS] - 4 * uy[k]) * 0.08) * 0.965;
      }
      for (let k = 0; k < n; k++) h[k] += hv[k];
      for (let j = 1; j < KNOTS - 1; j++) for (let i = 1; i < KNOTS - 1; i++) {
        const k = j * KNOTS + i;
        sx[k] = (h[k + 1] - h[k - 1]) * 0.5; sy[k] = (h[k + KNOTS] - h[k - KNOTS]) * 0.5;
      }
    },
    /** Where a dot whose place is (x, y) sits now, and how much light it catches, into out. */
    read(x, y, t, out) {
      const gx = near(x), gy = near(y), i = gx | 0, j = gy | 0, fx = gx - i, fy = gy - j, k = j * KNOTS + i;
      const mix = (f) => (f[k] * (1 - fx) + f[k + 1] * fx) * (1 - fy) + (f[k + KNOTS] * (1 - fx) + f[k + KNOTS + 1] * fx) * fy;
      const lx = mix(sx), ly = mix(sy);
      // Long lazy folds that are always there, so it reads as silk before anyone touches it. Two sets cross at a slant.
      const f = x * 3.4 + y * 5.2 + Math.sin(y * 2.4 - x * 1.7 + t * 0.3) * 1.5 + t * 0.35, g = x * 6.1 - y * 2.6 + Math.sin(x * 1.9 + y * 3.1 - t * 0.24) * 1.7 - t * 0.22;
      const ridge = 0.5 + 0.5 * Math.cos(f), pleat = 0.5 + 0.5 * Math.cos(g);
      out[0] = x + mix(ux) + lx * 1.2 - Math.sin(f) * 0.018 - Math.sin(g) * 0.012;
      out[1] = y + mix(uy) + ly * 1.2 - Math.sin(f) * 0.026 + Math.sin(g) * 0.005;
      out[2] = Math.max(0.24, Math.min(1.45, 0.26 + ridge * ridge * ridge * 0.6 + pleat * pleat * pleat * 0.26 + (lx * 0.7 - ly) * 13));
    },
  };
}

function ParticleBubble() {
  const ref = useRef(null);
  const ok = useGL(ref, (renderer) => {
    const N = window.innerWidth < 768 ? 14000 : 42000;
    const home = weave((g) => {
      g.beginPath(); g.moveTo(140, 330); g.lineTo(104, 462); g.lineTo(262, 340); g.fill();
      g.beginPath(); g.roundRect(36, 84, 440, 280, 96); g.fill();
    }, N);
    const pos = home.slice(), lit = new Float32Array(N), cloth = silk(), out = [0, 0, 0];
    const geo = new THREE.BufferGeometry();
    const place = new THREE.BufferAttribute(pos, 3).setUsage(THREE.DynamicDrawUsage), sheen = new THREE.BufferAttribute(lit, 1).setUsage(THREE.DynamicDrawUsage);
    geo.setAttribute("position", place);
    geo.setAttribute("sheen", sheen);
    geo.setAttribute("seed", new THREE.BufferAttribute(new Float32Array(N).map(Math.random), 1));
    // The three typing dots are woven in gold.
    geo.setAttribute("gold", new THREE.BufferAttribute(new Float32Array(N).map((_, i) => (GOLD.some((x) => Math.hypot(home[i * 3] - x, home[i * 3 + 1] - 0.125) < 0.085) ? 1 : 0)), 1));
    const u = { t: { value: 0 }, px: { value: renderer.getPixelRatio() }, calm: { value: prefersReduced() ? 0 : 1 } };
    const mat = new THREE.ShaderMaterial({ uniforms: u, vertexShader: DOTS_VS, fragmentShader: DOTS_FS, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending });
    const pts = new THREE.Points(geo, mat), scene = new THREE.Scene();
    pts.frustumCulled = false;
    scene.add(pts);
    // One unit is half the shorter side of the canvas, with room left around the bubble for the cloth to swing.
    const cam = new THREE.OrthographicCamera(-1, 1, 1, -1, -5, 5), ROOM = 1.22;
    let mouse = null, last = null;
    const move = (e) => { mouse = e.pointerType === "mouse" ? [e.clientX, e.clientY] : null; };
    const leave = () => { mouse = null; };
    if (!prefersReduced()) {
      window.addEventListener("pointermove", move, { passive: true });
      document.documentElement.addEventListener("pointerleave", leave);
    }
    return {
      resize: (w, h) => {
        const m = Math.min(w, h);
        cam.right = (w / m) * ROOM; cam.left = -cam.right; cam.top = (h / m) * ROOM; cam.bottom = -cam.top;
        cam.updateProjectionMatrix();
      },
      frame: (t) => {
        if (mouse) { // measured each frame, so scrolling under a still mouse counts too
          const r = renderer.domElement.getBoundingClientRect();
          const x = (((mouse[0] - r.left) / r.width) * 2 - 1) * cam.right, y = (1 - ((mouse[1] - r.top) / r.height) * 2) * cam.top;
          if (last) cloth.stroke(x, y, x - last[0], y - last[1]);
          last = [x, y];
        } else last = null;
        cloth.step();
        for (let i = 0; i < N; i++) {
          cloth.read(home[i * 3], home[i * 3 + 1], t, out);
          pos[i * 3] = out[0]; pos[i * 3 + 1] = out[1]; lit[i] = out[2];
        }
        place.needsUpdate = sheen.needsUpdate = true;
        u.t.value = t;
        renderer.render(scene, cam);
      },
      dispose: () => {
        geo.dispose(); mat.dispose();
        window.removeEventListener("pointermove", move);
        document.documentElement.removeEventListener("pointerleave", leave);
      },
    };
  }, { maxDpr: 1.5 });
  return ok ? <canvas ref={ref} aria-hidden className="pointer-events-none absolute left-0 -top-[7%] h-[107%] w-full md:-left-[10%] md:w-[120%]" /> : null;
}

const STEPS = [
  ["Tell AIMVA about your business", "Type a line or two, or share your website or a brochure."],
  ["Check what it made", "Your page and ads are ready to read. Change any word or picture before they go live."],
  ["Get leads", "Each enquiry is answered in seconds, and you see who is ready to buy."],
];

export function Steps() {
  return (
    <section id="steps" className="mk-fit">
      <div className="mx-auto mk-fit-in grid max-w-6xl items-center gap-6 px-4 sm:px-6 md:grid-cols-2 md:gap-10">
        <div>
          <Heading label="How you start" title="Three steps, no developer needed." />
          <ol className="mk-gap space-y-[clamp(18px,3.6svh,34px)]">
            {STEPS.map(([title, text], i) => (
              <li key={title} className="flex gap-4">
                <span aria-hidden className="w-8 shrink-0 text-[32px] font-semibold leading-none tracking-tight text-brand">{i + 1}</span>
                <span>
                  <span className="block text-title font-semibold text-strong">{title}</span>
                  <span className="mt-1 block text-body-lg leading-relaxed text-muted">{text}</span>
                </span>
              </li>
            ))}
          </ol>
        </div>
        <div className="relative order-first h-[360px] md:order-none md:h-[min(74svh,680px)]">
          <ParticleBubble />
          <div className="absolute bottom-0 left-[4%] md:left-0"><MascotSpot mood="happy" size={small() ? 100 : 170} /></div>
        </div>
      </div>
    </section>
  );
}
