// Preview-only page: three futuristic directions for the landing hero, for the owner to pick from. /lab?d=a|b|c
import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { Mascot } from "../components/Mascot";

const BRAND = { cyan: "#5FE3F0", teal: "#0FB5AE", marigold: "#F4A21C", ink: "#04070D" };

function useProgress(ref) {
  // Native scroll only: progress of a tall section through the viewport, 0..1.
  const [p, setP] = useState(0);
  useEffect(() => {
    let raf = 0;
    const on = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const el = ref.current;
        if (!el) return;
        const r = el.getBoundingClientRect();
        const total = r.height - window.innerHeight;
        setP(Math.min(1, Math.max(0, -r.top / Math.max(1, total))));
      });
    };
    on();
    window.addEventListener("scroll", on, { passive: true });
    window.addEventListener("resize", on);
    return () => { window.removeEventListener("scroll", on); window.removeEventListener("resize", on); };
  }, [ref]);
  return p;
}

function useGL(canvasRef, setup) {
  useEffect(() => {
    const canvas = canvasRef.current;
    const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
    renderer.setPixelRatio(+new URLSearchParams(window.location.search).get("pr") || Math.min(window.devicePixelRatio, 2));
    const api = setup(renderer);
    const size = () => {
      const w = canvas.clientWidth, h = canvas.clientHeight;
      renderer.setSize(w, h, false);
      api.resize?.(w, h);
    };
    size();
    window.addEventListener("resize", size);
    let raf, t0 = performance.now();
    const loop = () => { api.frame((performance.now() - t0) / 1000); raf = requestAnimationFrame(loop); };
    loop();
    return () => { cancelAnimationFrame(raf); window.removeEventListener("resize", size); renderer.dispose(); };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
}

const Nav = ({ dark = true }) => (
  <div className={`fixed inset-x-0 top-0 z-30 flex items-center justify-between px-8 py-5 ${dark ? "text-white" : "text-slate-900"}`}>
    <div className="font-mono text-[17px] font-semibold tracking-tight">aimva<span style={{ color: BRAND.teal }}>_</span></div>
    <div className={`hidden gap-8 text-[13px] md:flex ${dark ? "text-white/60" : "text-slate-600"}`}><span>Product</span><span>Use cases</span><span>Pricing</span></div>
    <div className={`rounded-full px-4 py-2 text-[13px] font-medium ${dark ? "bg-white text-black" : "bg-slate-900 text-white"}`}>Start free</div>
  </div>
);

/* ---------------- A: Aurora night ---------------- */
const AURORA_FS = `
precision highp float; uniform float t; uniform vec2 res; uniform float scroll; varying vec2 vUv;
float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float v=0.,a=.5;for(int i=0;i<5;i++){v+=a*n(p);p*=2.02;a*=.5;}return v;}
void main(){
  vec2 uv=vUv; vec2 p=(uv-.5)*vec2(res.x/res.y,1.);
  vec3 col=vec3(.012,.02,.04);
  for(int i=0;i<3;i++){
    float fi=float(i);
    float y=.18+fi*.09+.12*fbm(vec2(p.x*1.2+t*.05+fi*3.,t*.03))-scroll*.35;
    float band=exp(-pow((p.y-y)*(7.-fi),2.))*smoothstep(.0,.9,fbm(vec2(p.x*3.+t*.12,fi+t*.05)));
    float rays=.6+.4*fbm(vec2(p.x*22.+fi*9.,t*.4));
    vec3 c=mix(vec3(.05,.9,.95),vec3(.06,.6,.55),fi*.5); if(i==2)c=mix(c,vec3(.96,.63,.11),.55);
    col+=c*band*rays*(.55-fi*.12);
  }
  float r=length(p-vec2(0.,-.62));
  col+=vec3(.06,.55,.6)*.35*exp(-r*r*5.);
  col+=vec3(.96,.63,.11)*.10*exp(-pow(length(p-vec2(0.,-.2))*3.,2.));
  float g=h(uv*res+t)*.035; col+=g-.017;
  col*=1.-.55*pow(length(uv-.5)*1.25,2.);
  gl_FragColor=vec4(col,1.);
}`;

function ShaderBg({ fs, scroll = 0, className = "" }) {
  const ref = useRef(null);
  const s = useRef(0);
  s.current = scroll;
  useGL(ref, (renderer) => {
    const scene = new THREE.Scene(), cam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    const u = { t: { value: 0 }, res: { value: new THREE.Vector2(1, 1) }, scroll: { value: 0 } };
    scene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({ uniforms: u, fragmentShader: fs, vertexShader: "varying vec2 vUv;void main(){vUv=uv;gl_Position=vec4(position,1.);}" })));
    return {
      resize: (w, h) => u.res.value.set(w, h),
      frame: (t) => { u.t.value = t; u.scroll.value += (s.current - u.scroll.value) * 0.1; renderer.render(scene, cam); },
    };
  });
  return <canvas ref={ref} className={`h-full w-full ${className}`} />;
}

function GlowCard({ children, className = "", style }) {
  return (
    <div className={`lab-glow absolute rounded-2xl p-[1px] ${className}`} style={style}>
      <div className="rounded-[15px] bg-[#0a1220]/70 px-4 py-3 text-white backdrop-blur-xl">{children}</div>
    </div>
  );
}

function Wave({ color = BRAND.cyan }) {
  return (
    <div className="flex h-5 items-end gap-[3px]">
      {Array.from({ length: 18 }).map((_, i) => (
        <span key={i} className="lab-bar w-[3px] rounded-full" style={{ background: color, animationDelay: `${(i * 97) % 900}ms` }} />
      ))}
    </div>
  );
}

function Aurora() {
  const sec = useRef(null);
  const p = useProgress(sec);
  const words = ["Every", "lead,", "answered", "in", "their", "language."];
  return (
    <div className="bg-[#03060b] text-white">
      <Nav />
      <section ref={sec} className="relative h-[220vh]">
        <div className="sticky top-0 h-screen overflow-hidden">
          <div className="absolute inset-0"><ShaderBg fs={AURORA_FS} scroll={p} /></div>
          <div className="relative z-10 mx-auto flex h-full max-w-6xl flex-col items-center pt-[16vh] text-center" style={{ transform: `translateY(${-p * 120}px)`, opacity: 1 - p * 1.4 }}>
            <div className="mb-6 rounded-full border border-white/10 bg-white/5 px-3 py-1 font-mono text-[11px] uppercase tracking-[0.2em] text-cyan-200/80 backdrop-blur">Replies in 6 seconds · 10 Indian languages</div>
            <h1 className="max-w-4xl text-[clamp(44px,7.2vw,104px)] font-semibold text-white leading-[0.95] tracking-[-0.045em]">
              {words.map((w, i) => (
                <span key={i} className="lab-word inline-block pr-[0.22em]" style={{ animationDelay: `${200 + i * 110}ms` }}>
                  {i >= 4 ? <span className="lab-grad">{w}</span> : w}
                </span>
              ))}
            </h1>
            <p className="lab-fade mt-6 max-w-xl text-[17px] leading-relaxed text-white/60" style={{ animationDelay: "1000ms" }}>AIMVA writes your ads and page, replies on WhatsApp in Telugu, Hindi or Hinglish, and calls them back. You just close.</p>
            <div className="lab-fade mt-8 flex gap-3" style={{ animationDelay: "1150ms" }}>
              <span className="rounded-full px-6 py-3 text-[14px] font-semibold text-black shadow-[0_0_40px_-6px_rgba(244,162,28,.8)]" style={{ background: BRAND.marigold }}>Start free →</span>
              <span className="rounded-full border border-white/15 bg-white/5 px-6 py-3 text-[14px] text-white/80 backdrop-blur">Watch it reply</span>
            </div>
          </div>
          <div className="absolute bottom-[1vh] left-1/2 z-10 -translate-x-1/2" style={{ transform: `translate(-50%, ${-p * 260}px) scale(${1 + p * 0.5})` }}>
            <div className="relative">
              <div className="absolute inset-x-[-60%] bottom-[-10%] h-24 rounded-[50%] bg-cyan-300/20 blur-3xl" />
              <Mascot mood={p > 0.45 ? "cheer" : "hello"} size={150} />
            </div>
          </div>
          <GlowCard className="left-[7%] top-[52%] w-64" style={{ transform: `translate(${-p * 200}px, ${-p * 300}px) rotate(-4deg)` }}>
            <div className="font-mono text-[10px] uppercase tracking-widest text-white/40">WhatsApp · 9:02 pm</div>
            <div className="mt-1 text-[13px]">నమస్తే! రేపు ఉదయం 11 గంటలకు స్లాట్ ఉంది.</div>
            <div className="mt-1 text-[11px] text-cyan-300">Replied in Telugu · 6s</div>
          </GlowCard>
          <GlowCard className="right-[8%] top-[46%] w-60" style={{ transform: `translate(${p * 220}px, ${-p * 260}px) rotate(3deg)` }}>
            <div className="flex items-center justify-between"><span className="text-[13px]">Calling Lakshmi back</span><span className="font-mono text-[11px] text-white/40">0:14</span></div>
            <div className="mt-2"><Wave /></div>
          </GlowCard>
          <GlowCard className="right-[16%] top-[74%] w-48" style={{ transform: `translate(${p * 160}px, ${-p * 200}px) rotate(-2deg)` }}>
            <div className="font-mono text-[10px] uppercase tracking-widest text-white/40">New sale</div>
            <div className="text-[26px] font-semibold tracking-tight" style={{ color: BRAND.marigold }}>₹4,500</div>
          </GlowCard>
          <div className="absolute inset-x-0 bottom-[12vh] z-20 text-center" style={{ opacity: Math.max(0, (p - 0.5) * 3) }}>
            <div className="text-[clamp(36px,5vw,72px)] font-semibold tracking-[-0.04em]">You just <span className="lab-grad">close.</span></div>
          </div>
        </div>
      </section>
    </div>
  );
}

/* ---------------- B: Liquid glass sky ---------------- */
const SKY_FS = `
precision highp float; uniform float t; uniform vec2 res; uniform float scroll; varying vec2 vUv;
float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float v=0.,a=.5;for(int i=0;i<6;i++){v+=a*n(p);p*=2.03;a*=.5;}return v;}
void main(){
  vec2 uv=vUv; vec2 p=uv*vec2(res.x/res.y,1.);
  vec3 top=mix(vec3(.16,.42,.86),vec3(.98,.62,.32),scroll*.8), bot=mix(vec3(.72,.86,.98),vec3(1.,.86,.7),scroll);
  vec3 col=mix(bot,top,pow(uv.y,1.2));
  float c=fbm(p*1.6+vec2(t*.02,-scroll*.8)); c=smoothstep(.45,.85,c+ (1.-uv.y)*.25);
  float c2=fbm(p*3.2-vec2(t*.035,scroll*1.2)); c2=smoothstep(.55,.9,c2+(1.-uv.y)*.3);
  col=mix(col,vec3(1.),c*.85); col=mix(col,vec3(1.,.99,.97),c2*.6);
  col+=vec3(1.,.8,.5)*.18*exp(-pow(length(uv-vec2(.5,.95))*2.2,2.));
  gl_FragColor=vec4(col,1.);
}`;

function GlassScene({ scroll }) {
  const ref = useRef(null);
  const s = useRef(0);
  s.current = scroll;
  useGL(ref, (renderer) => {
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    const scene = new THREE.Scene();
    const cam = new THREE.PerspectiveCamera(35, 1, 0.1, 100);
    cam.position.set(0, 0, 9);
    // Sky backdrop rendered into the scene so the glass refracts it.
    const u = { t: { value: 0 }, res: { value: new THREE.Vector2(1, 1) }, scroll: { value: 0 } };
    const sky = new THREE.Mesh(new THREE.PlaneGeometry(40, 24), new THREE.ShaderMaterial({ uniforms: u, fragmentShader: SKY_FS, vertexShader: "varying vec2 vUv;void main(){vUv=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}" }));
    sky.position.z = -6;
    scene.add(sky);
    const pmrem = new THREE.PMREMGenerator(renderer);
    const envScene = new THREE.Scene();
    envScene.background = new THREE.Color("#5a7fb0");
    const lightBox = new THREE.Mesh(new THREE.BoxGeometry(2, 0.3, 2), new THREE.MeshBasicMaterial({ color: "#ffffff" }));
    lightBox.position.set(0, 4, 0); lightBox.scale.setScalar(3);
    const strip = new THREE.Mesh(new THREE.BoxGeometry(0.4, 6, 0.4), new THREE.MeshBasicMaterial({ color: "#ffffff" }));
    strip.position.set(-4, 0, 1); envScene.add(strip);
    const strip2 = strip.clone(); strip2.position.set(3, 0, -3); envScene.add(strip2);
    envScene.add(lightBox);
    const warm = new THREE.Mesh(new THREE.SphereGeometry(1), new THREE.MeshBasicMaterial({ color: "#ffb347" }));
    warm.position.set(4, 1, 2); envScene.add(warm);
    scene.environment = pmrem.fromScene(envScene, 0.02).texture;

    const glass = (tint = "#ffffff") => new THREE.MeshPhysicalMaterial({ color: "#ffffff", transmission: 1, roughness: 0, metalness: 0, thickness: 0.9, ior: 1.5, attenuationColor: new THREE.Color(tint), attenuationDistance: 2.5, specularIntensity: 1, clearcoat: 1, clearcoatRoughness: 0, dispersion: 1.5, envMapIntensity: 2.2 });
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.95, 0.22, 64, 160), glass("#ffcf7a"));
    const bubbleShape = new THREE.Shape();
    const W = 1.6, H = 1.0, R = 0.45;
    bubbleShape.moveTo(-W + R, -H); bubbleShape.lineTo(-W * 0.4, -H); bubbleShape.lineTo(-W * 0.75, -H - 0.45); bubbleShape.lineTo(-W * 0.1, -H);
    bubbleShape.lineTo(W - R, -H); bubbleShape.quadraticCurveTo(W, -H, W, -H + R); bubbleShape.lineTo(W, H - R); bubbleShape.quadraticCurveTo(W, H, W - R, H);
    bubbleShape.lineTo(-W + R, H); bubbleShape.quadraticCurveTo(-W, H, -W, H - R); bubbleShape.lineTo(-W, -H + R); bubbleShape.quadraticCurveTo(-W, -H, -W + R, -H);
    const bubble = new THREE.Mesh(new THREE.ExtrudeGeometry(bubbleShape, { depth: 0.35, bevelEnabled: true, bevelThickness: 0.18, bevelSize: 0.16, bevelSegments: 12, curveSegments: 32 }), glass("#e6fbff"));
    bubble.geometry.center(); bubble.scale.setScalar(0.5);
    const coin = new THREE.Mesh(new THREE.CylinderGeometry(0.55, 0.55, 0.16, 96), new THREE.MeshPhysicalMaterial({ color: BRAND.marigold, metalness: 1, roughness: 0.18, clearcoat: 1, envMapIntensity: 1.6 }));
    coin.rotation.x = Math.PI / 2;
    const pill = new THREE.Mesh(new THREE.CapsuleGeometry(0.3, 0.9, 16, 48), glass("#dff7ff"));
    const objs = [
      { m: ring, x: 0, y: -0.5, z: 0.4 },
      { m: bubble, x: -3.6, y: 0.6, z: 0 },
      { m: coin, x: 3.6, y: -1.2, z: -0.4 },
      { m: pill, x: 3.3, y: 1.6, z: -1 },
    ];
    objs.forEach((o) => scene.add(o.m));
    const key = new THREE.DirectionalLight("#ffffff", 2.2); key.position.set(3, 5, 6); scene.add(key);
    scene.add(new THREE.AmbientLight("#ffffff", 0.4));
    const mouse = { x: 0, y: 0 };
    window.addEventListener("pointermove", (e) => { mouse.x = e.clientX / window.innerWidth - 0.5; mouse.y = e.clientY / window.innerHeight - 0.5; });
    let aspect = 1;
    return {
      resize: (w, h) => { aspect = w / h; cam.aspect = aspect; cam.updateProjectionMatrix(); u.res.value.set(w, h); },
      frame: (t) => {
        u.t.value = t; u.scroll.value += (s.current - u.scroll.value) * 0.1;
        const sc = u.scroll.value, spread = Math.min(1, aspect / 1.4);
        objs.forEach((o, i) => {
          o.m.position.set(o.x * spread * (1 + sc * 0.6), o.y + Math.sin(t * 0.8 + i) * 0.12 + sc * (i === 0 ? 2.2 : 3.5), o.z + sc * (i === 0 ? 2.5 : 0));
        });
        ring.rotation.set(0.35 + Math.sin(t * 0.4) * 0.15 + mouse.y * 0.4, t * 0.25 + mouse.x * 0.8, 0);
        bubble.rotation.set(0.2 + mouse.y * 0.3, -0.35 + Math.sin(t * 0.5) * 0.2 + mouse.x * 0.5, 0.05);
        coin.rotation.z = t * 0.9; coin.rotation.x = Math.PI / 2 + 0.3 * Math.sin(t * 0.6);
        pill.rotation.set(0.6, 0, -0.8 + Math.sin(t * 0.7) * 0.2);
        cam.position.x += (mouse.x * 0.6 - cam.position.x) * 0.05; cam.position.y += (-mouse.y * 0.4 - cam.position.y) * 0.05; cam.lookAt(0, 0, 0);
        renderer.render(scene, cam);
      },
    };
  });
  return <canvas ref={ref} className="h-full w-full" />;
}

function LiquidGlass() {
  const sec = useRef(null);
  const p = useProgress(sec);
  return (
    <div className="bg-[#cfe3fb] text-slate-900">
      <Nav dark={false} />
      <section ref={sec} className="relative h-[220vh]">
        <div className="sticky top-0 h-screen overflow-hidden">
          <div className="absolute inset-0"><GlassScene scroll={p} /></div>
          <div className="pointer-events-none relative z-10 mx-auto flex h-full max-w-6xl flex-col items-center justify-start pt-[15vh] text-center" style={{ transform: `translateY(${-p * 160}px)`, opacity: 1 - p * 1.5 }}>
            <div className="lab-fade mb-5 rounded-full bg-white/50 px-3 py-1 font-mono text-[11px] uppercase tracking-[0.2em] text-slate-600 shadow-[inset_0_1px_0_rgba(255,255,255,.9)] backdrop-blur-xl">Free while in early access</div>
            <h1 className="max-w-4xl text-[clamp(44px,7vw,100px)] font-semibold leading-[0.95] tracking-[-0.045em] text-slate-900">
              {["From", "ad", "to", "sale,"].map((w, i) => <span key={i} className="lab-word inline-block pr-[0.22em]" style={{ animationDelay: `${150 + i * 90}ms` }}>{w}</span>)}
              <br />
              {["on", "autopilot."].map((w, i) => <span key={i} className="lab-word inline-block pr-[0.22em] text-white [text-shadow:0_2px_30px_rgba(30,90,180,.45)]" style={{ animationDelay: `${520 + i * 90}ms` }}>{w}</span>)}
            </h1>
            <p className="lab-fade mt-5 max-w-lg text-[17px] text-slate-700" style={{ animationDelay: "900ms" }}>One sentence about your business. AIMVA writes the page and ads, replies to every lead in their language and calls them back.</p>
            <div className="lab-fade pointer-events-auto mt-7 flex gap-3" style={{ animationDelay: "1050ms" }}>
              <span className="rounded-full bg-slate-900 px-6 py-3 text-[14px] font-semibold text-white">Start free →</span>
              <span className="rounded-full bg-white/50 px-6 py-3 text-[14px] text-slate-800 shadow-[inset_0_1px_0_rgba(255,255,255,.9)] backdrop-blur-xl">See it work</span>
            </div>
          </div>
          <div className="absolute bottom-[6vh] left-1/2 z-10" style={{ transform: `translate(-50%, ${-p * 120}px)` }}>
            <Mascot mood={p > 0.5 ? "cheer" : "hello"} size={150} />
          </div>
          <div className="absolute inset-x-0 top-[38vh] z-20 text-center" style={{ opacity: Math.max(0, (p - 0.45) * 3) }}>
            <div className="text-[clamp(36px,5vw,72px)] font-semibold tracking-[-0.04em] text-slate-900">Every lead, answered.</div>
            <div className="mt-2 text-[17px] text-slate-700">Telugu · हिन्दी · Hinglish · தமிழ் · English</div>
          </div>
        </div>
      </section>
    </div>
  );
}

/* ---------------- C: Signal stream (particles morph through the story) ---------------- */
function sampleShape(draw, count, w = 512, h = 512) {
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  const g = c.getContext("2d"); g.fillStyle = "#fff"; g.strokeStyle = "#fff"; draw(g, w, h);
  const d = g.getImageData(0, 0, w, h).data, pts = [];
  for (let y = 0; y < h; y += 2) for (let x = 0; x < w; x += 2) if (d[(y * w + x) * 4 + 3] > 128) pts.push([(x / w - 0.5) * 2, -(y / h - 0.5) * 2]);
  const out = new Float32Array(count * 3);
  for (let i = 0; i < count; i++) { const q = pts[(Math.random() * pts.length) | 0] || [0, 0]; out[i * 3] = q[0] + (Math.random() - 0.5) * 0.01; out[i * 3 + 1] = q[1] + (Math.random() - 0.5) * 0.01; out[i * 3 + 2] = (Math.random() - 0.5) * 0.15; }
  return out;
}

const STREAM_VS = `
uniform float t; uniform float m; uniform float px; attribute vec3 a0; attribute vec3 a1; attribute vec3 a2; attribute vec3 a3; attribute float seed;
varying float vSeed; varying float vM;
vec3 pick(float k){ if(k<1.) return mix(a0,a1,smoothstep(0.,1.,k)); if(k<2.) return mix(a1,a2,smoothstep(0.,1.,k-1.)); return mix(a2,a3,smoothstep(0.,1.,k-2.)); }
void main(){
  float k=m;
  float f=fract(k); float turb=sin(f*3.14159)*(k<3.?1.:0.);
  vec3 p=pick(k);
  p+=turb*vec3(sin(seed*40.+t),cos(seed*31.+t*1.3),sin(seed*17.+t*.7))*.35;
  p.xy+=vec2(sin(t*.8+seed*20.),cos(t*.6+seed*13.))*.006;
  vSeed=seed; vM=k;
  vec4 mv=modelViewMatrix*vec4(p*2.2,1.);
  gl_Position=projectionMatrix*mv;
  gl_PointSize=px*(1.4+seed*1.8)*(1.+turb*.8)/-mv.z*6.;
}`;
const STREAM_FS = `
varying float vSeed; varying float vM;
void main(){ float d=length(gl_PointCoord-.5); if(d>.5)discard;
  vec3 cyan=vec3(.37,.89,.94), teal=vec3(.06,.71,.68), mari=vec3(.96,.63,.11);
  vec3 c=mix(cyan,teal,vSeed); c=mix(c,mari,smoothstep(2.,3.,vM)*(.4+vSeed*.6)); if(vSeed>.93)c=mari;
  gl_FragColor=vec4(c,(1.-d*2.)*.9); }`;

function StreamScene({ m }) {
  const ref = useRef(null);
  const mm = useRef(0);
  mm.current = m;
  useGL(ref, (renderer) => {
    const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(40, 1, 0.1, 100);
    cam.position.z = 7;
    const N = window.innerWidth < 700 ? 16000 : 34000;
    const font = (g, w, txt, size) => { g.font = `600 ${size}px Geist, Inter, sans-serif`; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(txt, w / 2, w / 2); };
    const bubble = sampleShape((g, w) => { g.beginPath(); g.roundRect(70, 120, 372, 230, 70); g.fill(); g.beginPath(); g.moveTo(130, 330); g.lineTo(100, 420); g.lineTo(210, 340); g.fill(); g.globalCompositeOperation = "destination-out"; [180, 256, 332].forEach((x) => { g.beginPath(); g.arc(x, 235, 26, 0, 7); g.fill(); }); }, N);
    const scatter = new Float32Array(N * 3);
    for (let i = 0; i < N; i++) { const u1 = Math.random() * 2 - 1, th = Math.random() * 6.2832, r = 0.62 + Math.random() * 0.12 * Math.random(), q = Math.sqrt(1 - u1 * u1); scatter[i * 3] = q * Math.cos(th) * r; scatter[i * 3 + 1] = u1 * r; scatter[i * 3 + 2] = q * Math.sin(th) * r; }
    const phone = sampleShape((g, w) => { g.lineWidth = 34; g.beginPath(); g.roundRect(160, 60, 192, 392, 44); g.stroke(); for (let i = 0; i < 9; i++) { const hgt = 30 + Math.abs(Math.sin(i * 1.7)) * 110; g.fillRect(186 + i * 16, 256 - hgt / 2, 8, hgt); } }, N);
    const rupee = sampleShape((g, w) => font(g, w, "₹", 420), N);
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.BufferAttribute(new Float32Array(N * 3), 3));
    geo.setAttribute("a0", new THREE.BufferAttribute(bubble, 3));
    geo.setAttribute("a1", new THREE.BufferAttribute(scatter, 3));
    geo.setAttribute("a2", new THREE.BufferAttribute(phone, 3));
    geo.setAttribute("a3", new THREE.BufferAttribute(rupee, 3));
    geo.setAttribute("seed", new THREE.BufferAttribute(new Float32Array(N).map(() => Math.random()), 1));
    const u = { t: { value: 0 }, m: { value: 0 }, px: { value: renderer.getPixelRatio() } };
    const pts = new THREE.Points(geo, new THREE.ShaderMaterial({ uniforms: u, vertexShader: STREAM_VS, fragmentShader: STREAM_FS, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending }));
    pts.frustumCulled = false;
    scene.add(pts);
    return {
      resize: (w, h) => { cam.aspect = w / h; cam.updateProjectionMatrix(); pts.position.x = w > 900 ? 1.9 : 0; pts.scale.setScalar(w > 900 ? 1 : 0.7); },
      frame: (t) => { u.t.value = t; u.m.value += (mm.current - u.m.value) * 0.08; pts.rotation.y = Math.sin(t * 0.3) * 0.25 + (Math.abs(u.m.value - 1) < 0.5 ? t * 0.6 * (0.5 - Math.abs(u.m.value - 1)) : 0); pts.rotation.x = Math.sin(t * 0.21) * 0.08; renderer.render(scene, cam); },
    };
  });
  return <canvas ref={ref} className="h-full w-full" />;
}

const BEATS = [
  { k: "9:02 pm", h: "A lead messages you.", s: "In Telugu, on WhatsApp, while you're closing the shop.", mood: "hello" },
  { k: "6 seconds later", h: "AIMVA reads it.", s: "Understands the ask, checks your slots, writes back in her language.", mood: "thinking" },
  { k: "2 minutes later", h: "And calls her back.", s: "A friendly voice confirms the visit. You get the summary.", mood: "focused" },
  { k: "Saturday", h: "You just close.", s: "₹4,500, traced back to the ad that found her.", mood: "cheer" },
];

function Stream() {
  const sec = useRef(null);
  const p = useProgress(sec);
  const raw = Math.min(3, p * 3.4);
  const fr = raw - Math.floor(raw), sm = Math.min(1, Math.max(0, (fr - 0.5) / 0.5));
  const k = Math.min(3, Math.floor(raw) + sm * sm * (3 - 2 * sm));
  const beat = Math.round(k);
  return (
    <div className="bg-[#02050a] text-white">
      <Nav />
      <section ref={sec} className="relative h-[420vh]">
        <div className="sticky top-0 h-screen overflow-hidden">
          <div className="absolute inset-0 bg-[radial-gradient(60%_60%_at_70%_50%,rgba(15,181,174,.16),transparent_70%)]" />
          <div className="absolute inset-0"><StreamScene m={k} /></div>
          <div className="relative z-10 mx-auto flex h-full max-w-6xl flex-col justify-center px-8">
            <div className="max-w-md">
              <div className="mb-4 flex gap-1.5">{BEATS.map((_, i) => <span key={i} className="h-[3px] w-10 rounded-full transition-colors duration-500" style={{ background: i <= beat ? BRAND.cyan : "rgba(255,255,255,.15)" }} />)}</div>
              {BEATS.map((b, i) => (
                <div key={i} className="absolute max-w-md transition-all duration-700" style={{ opacity: i === beat ? 1 : 0, transform: `translateY(${(i - beat) * 24}px)`, filter: i === beat ? "none" : "blur(8px)" }}>
                  <div className="font-mono text-[12px] uppercase tracking-[0.2em] text-cyan-300/80">{b.k}</div>
                  <h2 className="mt-3 text-[clamp(40px,5.6vw,80px)] font-semibold text-white leading-[0.98] tracking-[-0.045em]">{i === 3 ? <>You just <span className="lab-grad">close.</span></> : b.h}</h2>
                  <p className="mt-4 text-[17px] text-white/60">{b.s}</p>
                  {i === 3 && <span className="mt-7 inline-block rounded-full px-6 py-3 text-[14px] font-semibold text-black shadow-[0_0_40px_-6px_rgba(244,162,28,.8)]" style={{ background: BRAND.marigold }}>Start free →</span>}
                </div>
              ))}
            </div>
          </div>
          <div className="absolute bottom-8 left-8 z-10 md:left-auto md:right-[30%]"><Mascot mood={BEATS[beat].mood} size={96} /></div>
        </div>
      </section>
    </div>
  );
}

const CSS = `
.lab-word{opacity:0;filter:blur(14px);transform:translateY(28px);animation:labWord 1s cubic-bezier(.2,.8,.2,1) forwards}
@keyframes labWord{to{opacity:1;filter:blur(0);transform:none}}
.lab-fade{opacity:0;animation:labFade .9s ease forwards}@keyframes labFade{to{opacity:1}}
.lab-grad{background:linear-gradient(100deg,#5FE3F0 0%,#9ff5e8 40%,#F4A21C 100%);-webkit-background-clip:text;background-clip:text;color:transparent}
.lab-glow{background:conic-gradient(from var(--a),rgba(95,227,240,.0),rgba(95,227,240,.9),rgba(244,162,28,.7),rgba(95,227,240,.0) 40%);animation:labSpin 5s linear infinite;box-shadow:0 20px 60px -20px rgba(95,227,240,.35)}
@property --a{syntax:'<angle>';inherits:false;initial-value:0deg}@keyframes labSpin{to{--a:360deg}}
.lab-bar{height:30%;animation:labBar .9s ease-in-out infinite alternate}@keyframes labBar{to{height:100%}}
`;

export default function Lab() {
  const d = new URLSearchParams(window.location.search).get("d") || "a";
  return (
    <>
      <style>{CSS}</style>
      {d === "b" ? <LiquidGlass /> : d === "c" ? <Stream /> : <Aurora />}
    </>
  );
}
