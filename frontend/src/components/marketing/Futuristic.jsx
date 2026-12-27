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

/* ---------------- Three steps, beside four shapes made of particles ---------------- */
// One enquiry in four shapes (owner 2026-12-27): a message, AIMVA's orb, a phone call, a rupee, and round again. Each
// holds still, then its dots flow into the next. A mouse smears the dots the way it moves, with no swirl, and they come back once it is out.
// Mouse only ("no touching just hovering"). Between changes nothing is drawn, so it costs next to nothing.
// They are built as glass: grains of light gather on the edges and thin out across the faces, and each piece has a front,
// a back and sides, seen from an angle.
const COOL = [[0.72, 0.99, 1], [0.2, 0.84, 0.92], [0.04, 0.5, 0.62]], WARM = [[1, 0.8, 0.46], [1, 0.62, 0.17], [0.9, 0.42, 0.07]];
const round = (x, y, w, h, r) => (g) => { g.beginPath(); g.roundRect(x, y, w, h, r); g.fill(); };
const SHAPES = [
  ["A customer writes to you.", () => [
    { draw: (g) => { g.beginPath(); g.roundRect(56, 100, 400, 262, 96); g.fill(); g.beginPath(); g.moveTo(120, 320); g.quadraticCurveTo(122, 404, 84, 438); g.quadraticCurveTo(180, 424, 226, 350); g.fill(); }, tint: COOL, deep: 0.17, share: 0.8 },
    { draw: (g) => [168, 256, 344].forEach((x) => { g.beginPath(); g.arc(x, 231, 22, 0, 7); g.fill(); }), tint: WARM, deep: 0.05, z: 0.12, face: 0.8, share: 0.2 },
  ]],
  ["AIMVA works out the answer.", null], // the orb is a ball, not a cut-out: see orb()
  ["It calls them back.", () => [
    { draw: round(134, 26, 244, 460, 56), tint: COOL, deep: 0.1, share: 0.68 },
    { draw: round(216, 52, 80, 20, 10), tint: COOL, deep: 0.01, z: 0.06, face: 0.7, share: 0.05 },
    { draw: (g) => [30, 74, 128, 190, 236, 176, 212, 120, 66, 28].forEach((h, i) => round(170 + i * 18, 262 - h / 2, 9, h, 4.5)(g)), tint: WARM, deep: 0.03, z: 0.1, face: 0.9, share: 0.27 },
  ]],
  ["You make the sale.", () => [
    { draw: (g) => { g.beginPath(); g.arc(256, 256, 214, 0, 7); g.fill(); }, tint: COOL, deep: 0.15, share: 0.55 },
    { draw: (g) => {
      g.font = `600 300px ${getComputedStyle(document.body).fontFamily}`; g.textAlign = "center";
      const m = g.measureText("₹"); g.fillText("₹", 256, 256 + (m.actualBoundingBoxAscent - m.actualBoundingBoxDescent) / 2);
    }, tint: WARM, deep: 0.1, z: 0.12, face: 0.55, share: 0.45 },
  ]],
];
const YAW = 0.46, PITCH = 0.2;

// Every grain is [x, y, red, green, blue, strength], with x and y from -1 to 1.
function grain(out, x, y, z, tint, strength) {
  const x1 = x * Math.cos(YAW) + z * Math.sin(YAW), z1 = z * Math.cos(YAW) - x * Math.sin(YAW);
  const y1 = y * Math.cos(PITCH) - z1 * Math.sin(PITCH), near = 1 / (1 - 0.22 * (z1 * Math.cos(PITCH) + y * Math.sin(PITCH)));
  const k = Math.max(0, Math.min(1.999, 1 + (x - y) * 0.75)), a = tint[k | 0], b = tint[(k | 0) + 1], f = k % 1;
  out.push([x1 * near, y1 * near, a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f, strength * near]);
}

function cutOut(out, n, { draw, tint, deep, z = 0, face = 0.16 }) {
  const M = 360, c = document.createElement("canvas"); c.width = c.height = M;
  const g = c.getContext("2d", { willReadFrequently: true }); g.scale(M / 512, M / 512); draw(g);
  const d = g.getImageData(0, 0, M, M).data, far = new Float32Array(M * M), total = new Float32Array(M * M), edge = [];
  // How far each pixel is from the outline, in two sweeps.
  for (let i = 0; i < M * M; i++) far[i] = d[i * 4 + 3] > 128 ? 999 : 0;
  for (let y = 1; y < M - 1; y++) for (let x = 1; x < M - 1; x++) { const i = y * M + x; far[i] = Math.min(far[i], far[i - 1] + 1, far[i - M] + 1, far[i - M - 1] + 1.41, far[i - M + 1] + 1.41); }
  for (let y = M - 2; y > 0; y--) for (let x = M - 2; x > 0; x--) { const i = y * M + x; far[i] = Math.min(far[i], far[i + 1] + 1, far[i + M] + 1, far[i + M + 1] + 1.41, far[i + M - 1] + 1.41); }
  let sum = 0;
  for (let i = 0; i < M * M; i++) {
    if (far[i] > 0) sum += 1.6 * Math.exp(-far[i] / 1.6) + 0.5 * Math.exp(-far[i] / 11) + face * (1.3 - (i / M / M));
    if (far[i] > 0 && far[i] < 1.5) edge.push(i);
    total[i] = sum;
  }
  const at = (i) => [((i % M) + Math.random()) / M * 2 - 1, 1 - ((i / M | 0) + Math.random()) / M * 2];
  for (let k = 0; k < n; k++) {
    const part = k / n;
    if (part < 0.2) { const [x, y] = at(edge[(Math.random() * edge.length) | 0]); grain(out, x, y, z + (Math.random() - 0.5) * deep, tint, 0.45); continue; } // the sides
    let lo = 0, hi = M * M - 1; const want = Math.random() * sum;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (total[mid] < want) lo = mid + 1; else hi = mid; }
    const [x, y] = at(lo), back = part > 0.78;
    grain(out, x, y, z + (back ? -deep / 2 : deep / 2), tint, back ? 0.35 : 0.85);
  }
}

// AIMVA's orb: a ball of light with waves flowing across it, brighter at the rim, the middle wave in gold.
function orb(out, n) {
  while (out.length < n) {
    const v = Math.random() * 2 - 1, th = Math.random() * 6.2832, q = Math.sqrt(1 - v * v), x = q * Math.cos(th), z = q * Math.sin(th);
    const front = z * Math.cos(YAW) - x * Math.sin(YAW), side = x * Math.cos(YAW) + z * Math.sin(YAW); // as seen from the page
    const wave = v * 8.5 + 1.5 * Math.sin(side * 2.6 + v * 1.4) + 0.5 * Math.sin(side * 5 - v * 2);
    const ribbon = (0.5 + 0.5 * Math.cos(wave)) ** 4, rim = (1 - Math.abs(front)) ** 3;
    if (Math.random() > (front > 0 ? 0.04 + ribbon * 0.75 : 0.05) + rim * 0.7) continue;
    const warm = front > 0 && Math.abs(wave) < 3.14 && Math.random() < ribbon * (1 - rim) * 1.2; // the middle ribbon glows gold
    grain(out, x * 0.76, v * 0.76, z * 0.76, warm ? WARM : COOL, front > 0 ? 0.8 : 0.3);
  }
}
const HOLD = 2.6, CHANGE = 1.7; // seconds

const DOTS_VS = `
uniform vec2 view; uniform float dotSize, change; uniform sampler2D stir;
attribute vec2 from, to; attribute vec4 fromCol, toCol; attribute float seed; varying vec4 vCol;
void main(){
  // The change sweeps across from the left; on the way each dot strays a little to its own side.
  float late=clamp(from.x/view.x+.5,0.,1.)*.3+seed*.15, e=smoothstep(late,late+.55,change), fly=sin(e*3.14159);
  vec2 p=mix(from,to,e)+vec2(fract(seed*57.)-.5,fract(seed*91.)-.5)*fly*46.;
  // Under the mouse a dot goes the way the mouse went, some further than others.
  p+=texture2D(stir,p/view+.5).xy*(.35+.8*seed);
  gl_Position=vec4(p/view*2.,0.,1.);
  vCol=mix(fromCol,toCol,e);
  // Mostly fine grains; a few larger ones sparkle.
  gl_PointSize=dotSize*(.8+.5*seed+step(.985,seed)*1.3);
}`;
const DOTS_FS = "precision mediump float; varying vec4 vCol; void main(){ float d=length(gl_PointCoord-.5); gl_FragColor=vec4(vCol.rgb,vCol.a*smoothstep(.5,.1,d)); }";

const CELLS = 64; // a coarse map of how far the mouse has pushed each part of the shape, and which way

function ParticleShapes({ onShape }) {
  const ref = useRef(null);
  const ok = useGL(ref, (renderer) => {
    const el = renderer.domElement, half = new Uint16Array(CELLS * CELLS * 4), push = new Float32Array(CELLS * CELLS * 2), still = prefersReduced();
    const map = new THREE.DataTexture(half, CELLS, CELLS, THREE.RGBAFormat, THREE.HalfFloatType);
    map.magFilter = map.minFilter = THREE.LinearFilter; map.needsUpdate = true;
    const u = { view: { value: new THREE.Vector2(1, 1) }, dotSize: { value: 2 }, change: { value: 0 }, stir: { value: map } };
    const mat = new THREE.ShaderMaterial({ uniforms: u, vertexShader: DOTS_VS, fragmentShader: DOTS_FS, transparent: true, depthTest: false, depthWrite: false, blending: THREE.AdditiveBlending });
    const geo = new THREE.BufferGeometry(), scene = new THREE.Scene(), cam = new THREE.Camera();
    const points = new THREE.Points(geo, mat); points.frustumCulled = false; scene.add(points);
    let gone = false, ready = false, dirty = true, mouse = null, last = null, awake = false, size = 1, shapes = [], now = -1, said = 0, clock = 0, before = 0;
    const show = (i) => { now = i; const next = (i + 1) % SHAPES.length; [["from", i], ["to", next]].forEach(([k, j]) => { geo.setAttribute(k, shapes[j].at); geo.setAttribute(`${k}Col`, shapes[j].colour); }); };

    const N = window.innerWidth < 768 ? 22000 : 60000;
    const grains = [];
    // One shape at a time with a pause between, so making them never holds up the page.
    const make = async () => {
      for (const [, parts] of SHAPES) {
        await new Promise((go) => setTimeout(go, 30));
        if (gone) return;
        const out = [];
        if (parts) parts().forEach((p) => cutOut(out, Math.round(N * p.share), p)); else orb(out, N);
        while (out.length < N) out.push(out[(Math.random() * out.length) | 0]);
        out.length = N;
        out.forEach((o) => { o.push(o[0] + Math.random() * 0.5); });
        grains.push(out.sort((a, b) => a[6] - b[6])); // left goes to left, so the change flows and does not explode
      }
    };
    const build = () => {
      geo.dispose();
      shapes = grains.map((f) => {
        const xy = new Float32Array(N * 2), colour = new Float32Array(N * 4);
        f.forEach((o, i) => { xy[i * 2] = (o[0] * size) / 2; xy[i * 2 + 1] = (o[1] * size) / 2; colour.set(o.slice(2, 6), i * 4); });
        return { at: new THREE.BufferAttribute(xy, 2), colour: new THREE.BufferAttribute(colour, 4) };
      });
      geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(N * 3), 3));
      geo.setAttribute("seed", new THREE.BufferAttribute(new Float32Array(N).map(() => Math.random()), 1));
      const px = renderer.getPixelRatio();
      u.dotSize.value = 1.9 * Math.max(px, 1.15) * Math.max(0.75, Math.min(1.1, size / 440)); u.view.value.set(el.width / px, el.height / px);
      show(Math.max(0, now));
    };
    (document.fonts?.ready || Promise.resolve()).then(make).then(() => { if (!gone) { ready = true; build(); renderer.render(scene, cam); } });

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
        if (Math.abs(x - w / 2) < size / 2 + 30 && Math.abs(y - h / 2) < size / 2 + 30) at = [x, y];
      }
      if (!at && !awake) { last = null; return false; }
      const dx = at && last ? at[0] - last[0] : 0, dy = at && last ? at[1] - last[1] : 0, H = THREE.DataUtils.toHalfFloat;
      last = at; awake = false;
      for (let j = 0, c = 0; j < CELLS; j++) for (let i = 0; i < CELLS; i++, c++) {
        const f = c * 2, near = at ? Math.exp(-(((i + 0.5) * w / CELLS - at[0]) ** 2 + ((j + 0.5) * h / CELLS - at[1]) ** 2) / 2200) : 0;
        // It stays pushed while the mouse is on the shape and springs home once the mouse is out.
        let x = push[f] * (at ? 0.985 : 0.9) + dx * near * 0.95, y = push[f + 1] * (at ? 0.985 : 0.9) + dy * near * 0.95;
        const far = Math.hypot(x, y);
        if (far > 90) { x *= 90 / far; y *= 90 / far; }
        if (far < 0.15) x = y = 0; else awake = true;
        push[f] = x; push[f + 1] = y; half[c * 4] = H(x); half[c * 4 + 1] = H(y);
      }
      map.needsUpdate = true;
      return true;
    };
    return {
      resize: (w, h) => { size = Math.min(h * 0.74, el.parentElement.clientWidth * 0.84); if (ready) build(); dirty = true; },
      frame: (t) => {
        if (!ready) return;
        // A shape under the mouse waits: it goes back to itself first, stays a moment, and only then changes.
        const cycle = HOLD + CHANGE, smeared = smear(u.view.value.x, u.view.value.y), into = clock % cycle;
        if (smeared && into < HOLD) clock -= Math.max(0, into - (HOLD - 1.4)); else if (!still) clock += t - before;
        before = t;
        const i = Math.floor(clock / cycle) % SHAPES.length, change = Math.max(0, (clock % cycle) - HOLD) / CHANGE;
        if (i !== now) { show(i); dirty = true; }
        const say = change > 0.5 ? (i + 1) % SHAPES.length : i;
        if (say !== said) { said = say; onShape(say); }
        u.change.value = change;
        if (smeared || change > 0 || dirty) { renderer.render(scene, cam); dirty = false; }
      },
      dispose: () => {
        gone = true; [geo, mat, map].forEach((x) => x.dispose());
        window.removeEventListener("pointermove", move);
        document.documentElement.removeEventListener("pointerleave", leave);
      },
    };
  });
  return ok ? <canvas ref={ref} aria-hidden className="pointer-events-none absolute left-0 top-[-9%] h-full w-full md:-left-[14%] md:w-[128%]" /> : null;
}

const STEPS = [
  ["Tell AIMVA about your business", "Type a line or two, or share your website or a brochure."],
  ["Check what it made", "Your page and ads are ready to read. Change any word or picture before they go live."],
  ["Get leads", "Each enquiry is answered in seconds, and you see who is ready to buy."],
];

export function Steps() {
  const [shape, setShape] = useState(0);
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
          <ParticleShapes onShape={setShape} />
          <div aria-hidden className="absolute inset-x-0 bottom-0 flex items-center justify-center gap-1">
            <MascotSpot mood="happy" size={small() ? 84 : 120} />
            <p key={shape} className="fx-in -ml-2 w-[15rem] text-body-lg font-medium text-white/85 sm:text-title">{SHAPES[shape][0]}</p>
          </div>
        </div>
      </div>
    </section>
  );
}
