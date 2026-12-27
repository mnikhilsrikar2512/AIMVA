// Landing page, dark direction. Order picked by the owner 2026-12-27: promise and proof, what happens next, three steps,
// samples, you stay in control, price and questions.
// - AuroraBackdrop: ONE fixed light-field behind the whole page, so there are no seams or gaps between sections.
//   Its colour drifts with page scroll (cyan at the top, marigold near the end).
// - Hero: the promise beside its proof, one short message turning into a page and an ad.
// - Steps: the mascot over one large vortex of light, which a moving mouse stirs.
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

/* ---------------- Three steps, beside a picture made of particles ---------------- */
// What the three steps end in: a finished page on a phone and a customer already answered, drawn in dots. Owner 2026-12-27:
// it stays intact until a mouse is over it, the dots there drift apart, and they come back once the mouse is out.
// Mouse only ("no touching just hovering"), so on phones it is drawn once and costs nothing after that.
const ART_W = 270, ART_H = 300; // the drawing's own units

// One dot for each pixel of the drawing; `z` is how many dots a unit gets.
function drawArt(photo, business, z) {
  const c = document.createElement("canvas"); c.width = Math.round(ART_W * z); c.height = Math.round(ART_H * z);
  const g = c.getContext("2d", { willReadFrequently: true }), family = getComputedStyle(document.body).fontFamily;
  g.scale(z, z);
  const box = (x, y, w, h, r, fill) => { g.beginPath(); g.roundRect(x, y, w, h, r); g.fillStyle = fill; g.fill(); };
  const write = (text, x, y, size, fill) => { g.font = `700 ${size}px ${family}`; g.fillStyle = fill; g.fillText(text, x, y); };
  box(100, 2, 152, 296, 22, "#8fe9f0"); box(103, 5, 146, 290, 19, "#0b2f39");
  g.save(); g.beginPath(); g.roundRect(103, 5, 146, 290, 19); g.clip();
  write(business, 114, 25, 10, "#ffffff");
  g.drawImage(photo, 103, 34, 146, 109);
  g.restore();
  write("Children are", 114, 168, 17, "#ffffff"); write("welcome here", 114, 187, 17, "#ffffff");
  box(114, 258, 124, 24, 12, "#f9ae33"); g.textAlign = "center"; write("Ask for a visit", 176, 274, 11, "#1b1204"); g.textAlign = "left";
  // The chat lies over the page; a cleared edge around each bubble keeps them apart.
  const bubble = (x, y, w, fill, text, ink) => { g.globalCompositeOperation = "destination-out"; box(x - 3, y - 3, w + 6, 30, 14, "#000"); g.globalCompositeOperation = "source-over"; box(x, y, w, 24, 11, fill); write(text, x + 10, y + 16.5, 12, ink); };
  bubble(4, 196, 128, "#ffffff", "Is Saturday free?", "#0f282f");
  bubble(78, 226, 128, "#3fd6c4", "Yes, 11 am works", "#04231f");
  return g.getImageData(0, 0, c.width, c.height);
}

const DOTS_VS = `
uniform vec2 view; uniform float dotSize, t; uniform sampler2D stir;
attribute vec4 spot; attribute float seed; varying vec4 vCol;
void main(){
  vec2 p=spot.xy; vec4 s=texture2D(stir,p/view+.5);
  // Dots drift along a smoky current, each its own distance, so they loosen without leaving a hole.
  vec2 q=p*.018; float a=sin(q.x+1.7*sin(q.y*1.3+t*.5))*3.+cos(q.y*1.1-t*.4)*2.+seed*1.6;
  float h=s.z*(.72+.28*sin(q.x*2.3+t*.7)*cos(q.y*2.7-t*.6));
  p+=(vec2(cos(a),sin(a))*(16.+95.*seed*seed)*h+s.xy*(.35+.65*seed));
  gl_Position=vec4(p/view*2.,0.,1.);
  float n=spot.z; vCol=vec4(floor(n/65536.),floor(mod(n,65536.)/256.),mod(n,256.),spot.w*255.)/255.;
  vCol.rgb+=h*.12; vCol.a*=1.-h*.3*seed;
  gl_PointSize=dotSize*(1.+h*seed*.35);
}`;
const DOTS_FS = "precision mediump float; varying vec4 vCol; void main(){ float d=length(gl_PointCoord-.5); gl_FragColor=vec4(vCol.rgb,vCol.a*smoothstep(.62,.42,d)); }";

const CELLS = 64; // a coarse map of where the mouse has loosened the picture, and which way it pulled

function ParticlePicture({ business }) {
  const ref = useRef(null);
  const ok = useGL(ref, (renderer) => {
    const el = renderer.domElement, half = new Uint16Array(CELLS * CELLS * 4), heat = new Float32Array(CELLS * CELLS * 3);
    const map = new THREE.DataTexture(half, CELLS, CELLS, THREE.RGBAFormat, THREE.HalfFloatType);
    map.magFilter = map.minFilter = THREE.LinearFilter; map.needsUpdate = true;
    const u = { view: { value: new THREE.Vector2(1, 1) }, dotSize: { value: 2 }, t: { value: 0 }, stir: { value: map } };
    const mat = new THREE.ShaderMaterial({ uniforms: u, vertexShader: DOTS_VS, fragmentShader: DOTS_FS, transparent: true, depthTest: false, depthWrite: false });
    const geo = new THREE.BufferGeometry(), scene = new THREE.Scene(), cam = new THREE.Camera();
    const points = new THREE.Points(geo, mat); points.frustumCulled = false;
    let ready = false, gone = false, dirty = true, k = 1, mouse = null, last = null, awake = false;
    const draw = () => { if (ready) { renderer.render(scene, cam); dirty = false; } };

    // Dots sit exactly on the screen's pixels: any other spacing shows as stripes across the picture.
    const build = () => {
      const px = renderer.getPixelRatio(), step = Math.max(2, Math.round(1.5 * px)), art = drawArt(photo, business, (k * px) / step), d = art.data;
      const left = Math.round((el.width - art.width * step) / 2), top = Math.round((el.height - art.height * step) / 2), spot = [], seed = [];
      for (let y = 0; y < art.height; y++) for (let x = 0; x < art.width; x++) {
        const i = (y * art.width + x) * 4;
        if (d[i + 3] < 40) continue;
        spot.push((left + (x + 0.5) * step - el.width / 2) / px, (el.height / 2 - top - (y + 0.5) * step) / px, d[i] * 65536 + d[i + 1] * 256 + d[i + 2], d[i + 3] / 255);
        seed.push(Math.random());
      }
      geo.dispose();
      geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(seed.length * 3), 3));
      geo.setAttribute("spot", new THREE.BufferAttribute(new Float32Array(spot), 4));
      geo.setAttribute("seed", new THREE.BufferAttribute(new Float32Array(seed), 1));
      u.dotSize.value = step; u.view.value.set(el.width / px, el.height / px);
    };
    const photo = new Image(); photo.src = "/samples/app-ad.webp";
    Promise.all([photo.decode(), document.fonts?.ready]).then(() => {
      if (gone) return;
      ready = true; build(); scene.add(points); draw();
    }).catch(() => {}); // no photo, no picture: the steps and the mascot still stand on their own

    const move = (e) => { mouse = e.pointerType === "mouse" ? [e.clientX, e.clientY] : null; };
    const leave = () => { mouse = null; };
    if (!prefersReduced()) {
      window.addEventListener("pointermove", move, { passive: true });
      document.documentElement.addEventListener("pointerleave", leave);
    }
    const loosen = (w, h) => {
      let at = null;
      if (mouse) { // measured each frame, so scrolling under a still mouse counts too
        const r = el.getBoundingClientRect(), x = mouse[0] - r.left, y = r.bottom - mouse[1];
        if (Math.abs(x - w / 2) < (ART_W / 2) * k + 30 && Math.abs(y - h / 2) < (ART_H / 2) * k + 30) at = [x, y];
      }
      if (!at && !awake) { last = null; return false; }
      const dx = at && last ? at[0] - last[0] : 0, dy = at && last ? at[1] - last[1] : 0, H = THREE.DataUtils.toHalfFloat;
      last = at; awake = false;
      for (let j = 0, c = 0; j < CELLS; j++) for (let i = 0; i < CELLS; i++, c++) {
        const f = c * 3, w2 = at ? Math.exp(-(((i + 0.5) * w / CELLS - at[0]) ** 2 + ((j + 0.5) * h / CELLS - at[1]) ** 2) / 5200) : 0;
        heat[f] = Math.max(-60, Math.min(60, heat[f] * 0.92 + dx * w2 * 0.35));
        heat[f + 1] = Math.max(-60, Math.min(60, heat[f + 1] * 0.92 + dy * w2 * 0.35));
        heat[f + 2] += (w2 - heat[f + 2]) * (w2 > heat[f + 2] ? 0.16 : 0.055);
        if (heat[f + 2] < 0.002) heat[f + 2] = 0; else awake = true;
        half[c * 4] = H(heat[f]); half[c * 4 + 1] = H(heat[f + 1]); half[c * 4 + 2] = H(heat[f + 2]);
      }
      if (!awake) { heat.fill(0); half.fill(0); } // every dot is exactly home again
      map.needsUpdate = true;
      return true;
    };
    return {
      resize: (w, h) => { k = Math.min((h * 0.96) / ART_H, (el.parentElement.clientWidth * 0.98) / ART_W); if (ready) build(); dirty = true; },
      frame: (t) => { u.t.value = t; if (loosen(u.view.value.x, u.view.value.y) || dirty) draw(); },
      dispose: () => {
        gone = true; [geo, mat, map].forEach((x) => x.dispose());
        window.removeEventListener("pointermove", move);
        document.documentElement.removeEventListener("pointerleave", leave);
      },
    };
  });
  return ok ? <canvas ref={ref} role="img" aria-label="A finished page on a phone, and a customer's question already answered" className="pointer-events-none absolute left-0 top-0 h-full w-full md:-left-[14%] md:w-[128%]" /> : null;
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
          <ParticlePicture business={SAMPLES.find((x) => x.key === "dental").business} />
          <div className="absolute left-0 top-[4%] sm:left-0 md:top-[14%]"><MascotSpot mood="happy" size={small() ? 110 : 180} /></div>
          <p className="absolute bottom-0 left-0 text-xs text-white/60 sm:left-[4%]">Example business</p>
        </div>
      </div>
    </section>
  );
}
