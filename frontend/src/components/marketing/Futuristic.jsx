// Landing page, dark direction. Order picked by the owner 2026-12-27: promise and proof, what happens next, three steps,
// samples, you stay in control, price and questions.
// - AuroraBackdrop: ONE fixed light-field behind the whole page, so there are no seams or gaps between sections.
//   Its colour drifts with page scroll (cyan at the top, marigold near the end).
// - Hero: the promise beside its proof, one short message turning into a page and an ad.
// - Steps: the mascot's speech bubble made of light particles. They part under the mouse and drift back when it leaves.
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

const DOTS_VS = `
uniform float t; uniform float px; uniform float calm; attribute float seed; varying float vSeed; varying float vNear;
void main(){
  vec3 p=position; p.xy+=vec2(sin(t*.8+seed*20.),cos(t*.6+seed*13.))*.008*calm;
  vec4 mv=modelViewMatrix*vec4(p,1.); gl_Position=projectionMatrix*mv;
  vSeed=seed; vNear=smoothstep(-.2,.2,position.z);
  gl_PointSize=px*(1.9+seed*2.3)*(.8+vNear*.4);
}`;
const DOTS_FS = `
precision mediump float; varying float vSeed; varying float vNear;
void main(){ float d=length(gl_PointCoord-.5); if(d>.5)discard;
  vec3 cyan=vec3(.37,.89,.94), teal=vec3(.06,.71,.68), mari=vec3(.96,.63,.11);
  vec3 c=vSeed>.93?mari:mix(cyan,teal,vSeed);
  float core=exp(-d*d*34.), halo=(1.-d*2.)*.42; // a bright grain with its own soft glow
  gl_FragColor=vec4(mix(c,vec3(1.),core*.3),(core+halo)*(.65+.5*vNear)); }`;

// Each dot remembers its place. The mouse throws the dots around it off, each by its own amount and direction, so they
// scatter instead of opening a neat hole. Once the mouse moves off, a soft spring brings them home.
// Mouse only (owner 2026-12-27: "no touching just hovering"), so on phones the bubble simply keeps its shape.
const REACH = 0.55, THROW = 0.75, OUT = 0.03, HOME = 0.008, DRAG = 0.88;

function ParticleBubble() {
  const ref = useRef(null);
  const ok = useGL(ref, (renderer) => {
    const N = window.innerWidth < 768 ? 9000 : 24000;
    const edge = Math.round(N * 0.45);
    const bubble = (g) => { g.beginPath(); g.moveTo(150, 340); g.lineTo(118, 446); g.lineTo(236, 356); g.roundRect(46, 96, 420, 262, 84); };
    const home = new Float32Array(N * 3);
    home.set(sampleShape((g) => { bubble(g); g.lineWidth = 9; g.stroke(); g.globalCompositeOperation = "destination-out"; g.beginPath(); g.moveTo(158, 340); g.lineTo(134, 424); g.lineTo(224, 346); g.fill(); g.fillRect(140, 330, 86, 24); }, edge));
    home.set(sampleShape((g) => {
      bubble(g); g.fill();
      g.globalCompositeOperation = "destination-out";
      [166, 256, 346].forEach((x) => { g.beginPath(); g.arc(x, 227, 27, 0, 7); g.fill(); });
    }, N - edge), edge * 3);
    const pos = home.slice(), vel = new Float32Array(N * 2), seed = new Float32Array(N).map(Math.random);
    const geo = new THREE.BufferGeometry(), at = new THREE.BufferAttribute(pos, 3).setUsage(THREE.DynamicDrawUsage);
    geo.setAttribute("position", at);
    geo.setAttribute("seed", new THREE.BufferAttribute(seed, 1));
    const u = { t: { value: 0 }, px: { value: renderer.getPixelRatio() }, calm: { value: prefersReduced() ? 0 : 1 } };
    const mat = new THREE.ShaderMaterial({ uniforms: u, vertexShader: DOTS_VS, fragmentShader: DOTS_FS, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending });
    const pts = new THREE.Points(geo, mat), scene = new THREE.Scene();
    pts.frustumCulled = false;
    scene.add(pts);
    // One unit is half the shorter side of the canvas, with room left around the bubble for dots that are pushed out.
    const cam = new THREE.OrthographicCamera(-1, 1, 1, -1, -5, 5), ROOM = 1.22;
    let mouse = null;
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
        let mx = 99, my = 99;
        if (mouse) { // measured each frame, so scrolling under a still mouse counts too
          const r = renderer.domElement.getBoundingClientRect();
          mx = (((mouse[0] - r.left) / r.width) * 2 - 1) * cam.right; my = (1 - ((mouse[1] - r.top) / r.height) * 2) * cam.top;
        }
        for (let i = 0; i < N; i++) {
          const a = i * 3, b = i * 2, dx = home[a] - mx, dy = home[a + 1] - my, d = Math.hypot(dx, dy);
          let x = home[a], y = home[a + 1], pull = HOME;
          if (d < REACH) {
            const far = THROW * (1 - d / REACH) * (0.15 + seed[i]), turn = Math.atan2(dy, dx) + ((seed[i] * 97) % 1 - 0.5) * 2.4;
            x += Math.cos(turn) * far; y += Math.sin(turn) * far; pull = OUT;
          }
          vel[b] = (vel[b] + (x - pos[a]) * pull) * DRAG; vel[b + 1] = (vel[b + 1] + (y - pos[a + 1]) * pull) * DRAG;
          pos[a] += vel[b]; pos[a + 1] += vel[b + 1];
        }
        at.needsUpdate = true;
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
