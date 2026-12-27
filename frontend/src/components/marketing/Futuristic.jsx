// Landing page, dark direction. Order picked by the owner 2026-12-27: promise and proof, what happens next, three steps,
// samples, you stay in control, price and questions.
// - AuroraBackdrop: ONE fixed light-field behind the whole page, so there are no seams or gaps between sections.
//   Its colour drifts with page scroll (cyan at the top, marigold near the end).
// - Hero: the promise beside its proof, one short message turning into a page and an ad.
// - Steps: the mascot over one large vortex of light, which a moving mouse stirs.
import { useRef, useState } from "react";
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

/* ---------------- Three steps, beside the four stories in particles ---------------- */
// The earlier scrolling story's four shapes, dots and colours as they were (owner 2026-12-27: "exactly like the old version"):
// a message, AIMVA thinking, a call, a rupee, each with its line. They now change by themselves, with no swirl, and a mouse
// pushes the dots the way it moves; they come back once it is out. Mouse only ("no touching just hovering").
const STORIES = [
  ["A lead messages you.", "hello", "9:02 pm"], ["AIMVA answers in their language.", "thinking", "Seconds later"],
  ["Then it calls back.", "calling", "Two minutes later"], ["They walk in. You close.", "cheer", "Saturday"],
];
const HOLD = 2.8, CHANGE = 1.6; // seconds

// Points inside a drawing, from -1 to 1, with a little depth.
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

function storyShapes(N) {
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
  return [bubble, orb, phone, rupee].map((a) => new THREE.BufferAttribute(a, 3));
}

const DOTS_VS = `
uniform float t, change, px, calm; uniform vec2 view, spin; uniform sampler2D stir;
attribute vec3 from, to; attribute float seed; varying float vSeed; varying float vNear; varying float vFade;
vec3 turn(vec3 p,float a){ return vec3(p.x*cos(a)+p.z*sin(a),p.y,p.z*cos(a)-p.x*sin(a)); }
void main(){
  vec3 p=mix(turn(from,spin.x),turn(to,spin.y),smoothstep(0.,1.,change));
  vec2 own=vec2(fract(seed*57.3),fract(seed*91.7))-.5; // each dot's own way to stray, always the same, so nothing swirls
  p.xy+=own*sin(change*3.14159)*.34;
  p.xy+=vec2(sin(t*.8+seed*20.),cos(t*.6+seed*13.))*.006*calm;
  vSeed=seed;
  vec4 mv=modelViewMatrix*vec4(p*2.2,1.);
  gl_Position=projectionMatrix*mv;
  vNear=smoothstep(8.6,5.6,-mv.z); // haze: dots at the back are dimmer and smaller, so round shapes look round
  // Under the mouse the shape breaks up: dots go the way the mouse went, some much further than others, and spread out.
  vec2 ndc=gl_Position.xy/gl_Position.w, way=texture2D(stir,ndc*.5+.5).xy;
  gl_Position.xy+=(way*(.3+1.5*seed*seed)+own*length(way)*1.9)*2./view*gl_Position.w;
  vec2 rim=abs(gl_Position.xy/gl_Position.w); vFade=smoothstep(1.,.88,max(rim.x,rim.y)); // no straight cut where the canvas ends
  gl_PointSize=px*(1.4+seed*1.8)*(.75+vNear*.6)/-mv.z*6.6;
}`;
const DOTS_FS = `
precision mediump float; uniform float gold; varying float vSeed; varying float vNear; varying float vFade;
void main(){ float d=length(gl_PointCoord-.5); if(d>.5)discard;
  vec3 cyan=vec3(.37,.89,.94), teal=vec3(.06,.71,.68), mari=vec3(.96,.63,.11);
  vec3 c=mix(cyan,teal,vSeed); c=mix(c,mari,gold*(.4+vSeed*.6)); if(vSeed>.93)c=mari;
  float core=exp(-d*d*34.), halo=(1.-d*2.)*.42; // a bright grain with its own soft glow
  gl_FragColor=vec4(mix(c,vec3(1.),core*.35*vNear),(core+halo)*(.45+.75*vNear)*vFade); }`;

const CELLS = 64; // a coarse map of how far the mouse has pushed each part of the shape, and which way

function StoryParticles({ onStory }) {
  const ref = useRef(null);
  const ok = useGL(ref, (renderer) => {
    const el = renderer.domElement, half = new Uint16Array(CELLS * CELLS * 4), push = new Float32Array(CELLS * CELLS * 2), still = prefersReduced();
    const map = new THREE.DataTexture(half, CELLS, CELLS, THREE.RGBAFormat, THREE.HalfFloatType);
    map.magFilter = map.minFilter = THREE.LinearFilter; map.needsUpdate = true;
    const N = window.innerWidth < 768 ? 13000 : 26000, shapes = storyShapes(N);
    const u = { t: { value: 0 }, change: { value: 0 }, px: { value: renderer.getPixelRatio() }, calm: { value: still ? 0 : 1 }, gold: { value: 0 },
      view: { value: new THREE.Vector2(1, 1) }, spin: { value: new THREE.Vector2(0, 0) }, stir: { value: map } };
    const mat = new THREE.ShaderMaterial({ uniforms: u, vertexShader: DOTS_VS, fragmentShader: DOTS_FS, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending });
    const geo = new THREE.BufferGeometry(), scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(40, 1, 0.1, 100);
    cam.position.z = 7;
    geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(N * 3), 3));
    geo.setAttribute("seed", new THREE.BufferAttribute(new Float32Array(N).map(() => Math.random()), 1));
    const points = new THREE.Points(geo, mat); points.frustumCulled = false; scene.add(points);
    let mouse = null, last = null, awake = false, size = 1, now = -1, said = 0, clock = 0, before = 0;

    const move = (e) => { mouse = e.pointerType === "mouse" ? [e.clientX, e.clientY] : null; };
    const leave = () => { mouse = null; };
    if (!still) {
      window.addEventListener("pointermove", move, { passive: true });
      document.documentElement.addEventListener("pointerleave", leave);
    }
    const smear = (w, h) => {
      let at = null;
      if (mouse) { // measured each frame, so scrolling under a still mouse counts too
        const r = el.getBoundingClientRect(), x = mouse[0] - r.left, y = r.bottom - mouse[1];
        if (Math.abs(x - w / 2) < size * 0.42 && Math.abs(y - h / 2) < size * 0.42) at = [x, y];
      }
      if (!at && !awake) { last = null; return false; }
      const dx = at && last ? at[0] - last[0] : 0, dy = at && last ? at[1] - last[1] : 0, H = THREE.DataUtils.toHalfFloat;
      last = at; awake = false;
      for (let j = 0, c = 0; j < CELLS; j++) for (let i = 0; i < CELLS; i++, c++) {
        const f = c * 2, near = at ? Math.exp(-(((i + 0.5) * w / CELLS - at[0]) ** 2 + ((j + 0.5) * h / CELLS - at[1]) ** 2) / 20000) : 0;
        // It stays pushed while the mouse is on the shape and springs home once the mouse is out.
        let x = push[f] * (at ? 0.985 : 0.9) + dx * near * 0.95, y = push[f + 1] * (at ? 0.985 : 0.9) + dy * near * 0.95;
        const far = Math.hypot(x, y);
        if (far > 130) { x *= 130 / far; y *= 130 / far; }
        if (far < 0.15) x = y = 0; else awake = true;
        push[f] = x; push[f + 1] = y; half[c * 4] = H(x); half[c * 4 + 1] = H(y);
      }
      map.needsUpdate = true;
      return true;
    };
    return {
      resize: (w, h) => {
        size = Math.min(h * 1.1, (h * 0.59 - (small() ? 78 : 112)) / 0.39, el.parentElement.clientWidth * 1.28); // the tallest shape ends above the caption
        cam.aspect = w / h; cam.updateProjectionMatrix(); u.view.value.set(w, h);
        points.scale.setScalar((size / h) * 1.158); // at 1.158 the drawing is exactly as tall as the canvas
      },
      frame: (t) => {
        // A shape under the mouse waits: it goes back to itself first, stays a moment, and only then changes.
        const cycle = HOLD + CHANGE, smeared = smear(u.view.value.x, u.view.value.y), into = clock % cycle;
        if (smeared && into < HOLD) clock -= Math.max(0, into - (HOLD - 1.4)); else if (!still) clock += t - before;
        before = t;
        const i = Math.floor(clock / cycle) % 4, next = (i + 1) % 4, change = Math.max(0, (clock % cycle) - HOLD) / CHANGE;
        if (i !== now) { now = i; geo.setAttribute("from", shapes[i]); geo.setAttribute("to", shapes[next]); }
        const say = change > 0.5 ? next : i;
        if (say !== said) { said = say; onStory(say); }
        u.t.value = t; u.change.value = change;
        u.gold.value = i === 3 ? 1 - change : i === 2 ? change : 0;
        if (!still) {
          u.spin.value.set(i === 1 ? t * 0.3 : 0, next === 1 ? t * 0.3 : 0); // only the orb turns
          points.rotation.set(Math.sin(t * 0.21) * 0.08, Math.sin(t * 0.3) * 0.25, 0);
        }
        renderer.render(scene, cam);
      },
      dispose: () => {
        [geo, mat, map].forEach((x) => x.dispose());
        window.removeEventListener("pointermove", move);
        document.documentElement.removeEventListener("pointerleave", leave);
      },
    };
  }, { maxDpr: 1.5 });
  return ok ? <canvas ref={ref} aria-hidden className="pointer-events-none absolute left-0 top-[-9%] h-full w-full md:-left-[14%] md:w-[128%]" /> : null;
}

const STEPS = [
  ["Tell AIMVA about your business", "Type a line or two, or share your website or a brochure."],
  ["Check what it made", "Your page and ads are ready to read. Change any word or picture before they go live."],
  ["Get leads", "Each enquiry is answered in seconds, and you see who is ready to buy."],
];

export function Steps() {
  const [story, setStory] = useState(0);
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
          <div aria-hidden className="absolute -inset-x-[25%] inset-y-0 bg-[radial-gradient(closest-side,rgba(15,181,174,.16),transparent)]" />
          <StoryParticles onStory={setStory} />
          <div aria-hidden className="absolute inset-x-0 bottom-0 flex items-center justify-center gap-1">
            <MascotSpot mood={STORIES[story][1]} size={small() ? 84 : 120} />
            <p key={story} className="fx-in ml-7 w-[13rem] text-body-lg font-medium text-white/85 sm:text-title">
              <span className="mb-1 block text-xs text-brand">{STORIES[story][2]}</span>{STORIES[story][0]}
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
