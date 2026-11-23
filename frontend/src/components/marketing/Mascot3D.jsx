// The mascot in real 3D for the landing page (owner 2026-11-23: "make it 3D and it can rotate, move, make funny
// gestures according to the work being done or if it is just staying at the side without doing anything").
// Same approved character: frosted-glass body, dark folded-corner visor, cyan light eyes (hands removed on the
// owner's ask, 2026-11-23),
// marigold light ring. No feet, no mouth, nothing on the chest.
// - mood: what the page is doing (hello, idle, happy, thinking, working, cheer). Each mood has its own body language.
// - Left alone, he gets bored: looks around, spins, stretches, shrugs, and dozes off after a while. Scrolling or the
//   pointer wakes him with a little start. He turns toward the pointer. A tap makes him giggle and spin.
// Plain three.js. Renders only on screen. Without WebGL the flat mascot is shown instead.
import { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { RoomEnvironment } from "three/examples/jsm/environments/RoomEnvironment.js";
import { Mascot } from "../Mascot";
import { hasWebGL, prefersReduced } from "./gl";

const CYAN = "#7ff6ff";
const lerp = (a, b, k) => a + (b - a) * k;
const ease = (x) => (x < 0.5 ? 2 * x * x : 1 - Math.pow(-2 * x + 2, 2) / 2);
const wave = (t, f = 1) => Math.sin(t * Math.PI * 2 * f);

/* ---------- geometry ---------- */
function bodyGeometry() {
  const prof = [[0, -1.12], [0.42, -1.09], [0.68, -0.98], [0.8, -0.72], [0.84, -0.2], [0.86, 0.45], [0.83, 0.82], [0.68, 1.04], [0.38, 1.14], [0, 1.16]];
  const curve = new THREE.SplineCurve(prof.map(([x, y]) => new THREE.Vector2(x, y)));
  const g = new THREE.LatheGeometry(curve.getPoints(48), 72);
  g.scale(1, 1, 0.86);
  return g;
}

// The visor is bent round the body; `bend` pushes points back the further they are from the middle.
const bendGeo = (g, k, z0) => {
  const p = g.attributes.position;
  for (let i = 0; i < p.count; i++) p.setZ(i, p.getZ(i) + z0 - k * p.getX(i) * p.getX(i));
  p.needsUpdate = true;
  g.computeVertexNormals();
  return g;
};

function visorShape(w, h, r, cut) {
  // Rounded slab with the top-right corner folded off (the approved "folded corner").
  const s = new THREE.Shape(), x0 = -w / 2, x1 = w / 2, y0 = -h / 2, y1 = h / 2;
  s.moveTo(x0 + r, y0);
  s.lineTo(x1 - r, y0); s.quadraticCurveTo(x1, y0, x1, y0 + r);
  s.lineTo(x1, y1 - cut); s.lineTo(x1 - cut, y1);
  s.lineTo(x0 + r, y1); s.quadraticCurveTo(x0, y1, x0, y1 - r);
  s.lineTo(x0, y0 + r); s.quadraticCurveTo(x0, y0, x0 + r, y0);
  return s;
}

/* ---------- eyes, drawn as light on the visor ---------- */
function drawEyes(ctx, e) {
  // Every expression is light drawn on the visor. `e.t` animates the moving ones (hearts beat, stars turn, spirals spin).
  const W = ctx.canvas.width, H = ctx.canvas.height;
  ctx.clearRect(0, 0, W, H);
  ctx.save();
  ctx.translate(W / 2, H / 2); ctx.scale(1.18, 1.18); ctx.translate(-W / 2, -H / 2); // big, readable eyes
  ctx.shadowColor = "rgba(95,227,240,.95)";
  ctx.shadowBlur = 18;
  ctx.fillStyle = CYAN; ctx.strokeStyle = CYAN; ctx.lineCap = "round"; ctx.lineJoin = "round";
  const gx = e.gx * 18, gy = e.gy * 14, t = e.t || 0;
  const pill = (cx, cy, w, h) => { h = Math.max(6, h); ctx.beginPath(); ctx.roundRect(cx - w / 2, cy - h / 2, w, h, Math.min(w, h) / 2); ctx.fill(); };
  const heart = (cx, cy, r) => {
    ctx.beginPath(); ctx.moveTo(cx, cy + r * 0.9);
    ctx.bezierCurveTo(cx - r * 1.4, cy - r * 0.1, cx - r * 0.8, cy - r * 1.2, cx, cy - r * 0.45);
    ctx.bezierCurveTo(cx + r * 0.8, cy - r * 1.2, cx + r * 1.4, cy - r * 0.1, cx, cy + r * 0.9); ctx.fill();
  };
  const star = (cx, cy, r, a) => {
    ctx.beginPath();
    for (let i = 0; i < 8; i++) { const rr = i % 2 ? r * 0.32 : r, an = a + (i * Math.PI) / 4; ctx[i ? "lineTo" : "moveTo"](cx + Math.cos(an) * rr, cy + Math.sin(an) * rr); }
    ctx.closePath(); ctx.fill();
  };
  [-1, 1].forEach((side) => {
    const cx = W / 2 + side * 66 + gx, cy = H / 2 + gy;
    let kind = e.kind;
    if (kind === "wink") kind = side === 1 ? "happy" : "open";
    if (kind === "think") kind = side === -1 ? "squint" : "open";
    const open = e.open * (e.sq || 1);
    switch (kind) {
      case "happy": ctx.lineWidth = 15; ctx.beginPath(); ctx.arc(cx, cy + 12, 29, Math.PI * 1.12, Math.PI * 1.88); ctx.stroke(); break;
      case "laugh": // > <  squeezed shut with laughter
        ctx.lineWidth = 13; ctx.beginPath(); ctx.moveTo(cx - side * 18, cy - 20); ctx.lineTo(cx + side * 14, cy); ctx.lineTo(cx - side * 18, cy + 20); ctx.stroke(); break;
      case "heart": heart(cx, cy + 4, 27 + Math.sin(t * 12) * 3); break;
      case "star": star(cx, cy, 34, t * 2.5 * side); break;
      case "wide": pill(cx, cy, 46, 66 * e.open); break;
      case "sleepy": ctx.lineWidth = 9; ctx.beginPath(); ctx.moveTo(cx - 22, cy + 4); ctx.quadraticCurveTo(cx, cy + 14, cx + 22, cy + 4); ctx.stroke(); break;
      case "squint": ctx.lineWidth = 11; ctx.beginPath(); ctx.moveTo(cx - 20, cy + 4); ctx.lineTo(cx + 18, cy - 6); ctx.stroke(); break;
      case "scan": pill(cx, cy, 40, 13); break;
      case "dizzy": {
        ctx.lineWidth = 7; ctx.beginPath();
        for (let i = 0; i <= 40; i++) { const an = i * 0.42 + t * 9 * side, r = 3 + i * 0.62; ctx[i ? "lineTo" : "moveTo"](cx + Math.cos(an) * r, cy + Math.sin(an) * r); }
        ctx.stroke(); break;
      }
      case "focused": { // determined: top edge slants down toward his nose
        const h = 48 * open, w = 36;
        ctx.beginPath(); ctx.moveTo(cx - w / 2, cy - h / 2 + (side === 1 ? 12 : 0) * open); ctx.lineTo(cx + w / 2, cy - h / 2 + (side === -1 ? 12 : 0) * open);
        ctx.lineTo(cx + w / 2, cy + h / 2); ctx.lineTo(cx - w / 2, cy + h / 2); ctx.closePath(); ctx.fill(); break;
      }
      case "sad": { // outer top corners droop
        const h = 50 * open, w = 34;
        ctx.beginPath(); ctx.moveTo(cx - w / 2, cy - h / 2 + (side === -1 ? 12 : 0) * open); ctx.lineTo(cx + w / 2, cy - h / 2 + (side === 1 ? 12 : 0) * open);
        ctx.lineTo(cx + w / 2, cy + h / 2 - 6); ctx.quadraticCurveTo(cx, cy + h / 2 + 4, cx - w / 2, cy + h / 2 - 6); ctx.closePath(); ctx.fill(); break;
      }
      default: pill(cx, cy, 34, 56 * open);
    }
  });
  if (e.kind === "sleepy") { // little z's drifting up from the corner
    ctx.font = "bold 22px Geist, Inter, sans-serif"; ctx.shadowBlur = 10;
    for (let i = 0; i < 3; i++) { const k = (t * 0.35 + i / 3) % 1; ctx.globalAlpha = Math.sin(k * Math.PI); ctx.fillText("z", W / 2 + 92 + k * 26, H / 2 - 8 - k * 46); }
    ctx.globalAlpha = 1;
  }
  if (e.kind === "think") { // dots blink on in turn, like he is working it out
    for (let i = 0; i < 3; i++) { ctx.globalAlpha = ((t * 2.2) | 0) % 4 > i ? 1 : 0.25; ctx.beginPath(); ctx.arc(W / 2 - 16 + i * 16, H / 2 + 38, 5.5, 0, 7); ctx.fill(); }
    ctx.globalAlpha = 1;
  }
  ctx.restore();
}
const ANIMATED = new Set(["heart", "star", "dizzy", "sleepy", "think"]);

/* ---------- body language ---------- */
// No hands (owner 2026-11-23): everything is said with the whole body (hops, tilts, spins, squash and stretch) and
// the eyes. Each action returns a pose for its local time `t` in seconds; missing fields fall back to REST.
const REST = { y: 0, ry: 0, rx: 0, rz: 0, s: 1, eye: "open", ring: 1, gx: 0, gy: 0, sq: 1 };
const hop = (t, d, h) => Math.max(0, Math.sin(Math.min(1, t / d) * Math.PI)) * h;
const ACTIONS = {
  idle: { dur: Infinity, pose: (t) => ({ y: wave(t, 0.35) * 0.06, rz: wave(t, 0.2) * 0.03, gx: Math.sin(t * 0.7) > 0.85 ? 0.7 : Math.sin(t * 0.7) < -0.9 ? -0.6 : 0 }) },
  happyIdle: { dur: Infinity, pose: (t) => ({ y: wave(t, 0.4) * 0.07, rz: wave(t, 0.5) * 0.06, eye: "happy" }) },
  // Hello: a happy little wiggle-hop and a wink.
  wave: { dur: 2.4, pose: (t) => ({ y: hop(t, 0.5, 0.25) + hop(t - 0.6, 0.5, 0.15), rz: wave(t, 1.6) * 0.14 * Math.max(0, 1 - t / 2.2), eye: t > 1.3 && t < 2 ? "wink" : "happy" }) },
  cheer: { dur: 2.2, pose: (t) => ({ y: hop(t, 0.9, 0.6), s: 1 + hop(t, 0.9, 0.08), ry: ease(Math.min(1, t / 0.9)) * Math.PI * 2, eye: t < 1.1 ? "star" : "heart", ring: 1.7 }) },
  think: { dur: Infinity, pose: (t) => ({ y: wave(t, 0.3) * 0.04, rz: 0.14 + wave(t, 0.25) * 0.04, ry: -0.2, eye: "think", gx: 0.5, gy: -0.7 }) },
  // Working: leaning in, a quick busy bounce, eyes scanning the screen line by line.
  work: { dur: Infinity, pose: (t) => ({ y: Math.abs(wave(t, 2.6)) * 0.03, rx: 0.14, eye: "scan", gx: wave(t, 0.9) * 0.8, gy: 0.5 + (((t * 0.9) | 0) % 3) * 0.15 }) },
  lookAround: { dur: 3.2, pose: (t) => { const k = t / 3.2; const yaw = k < 0.3 ? ease(k / 0.3) * -0.7 : k < 0.65 ? lerp(-0.7, 0.7, ease((k - 0.3) / 0.35)) : lerp(0.7, 0, ease((k - 0.65) / 0.35)); return { ry: yaw, gx: yaw * 1.3, eye: Math.abs(yaw) > 0.6 ? "focused" : "open" }; } },
  // Spins for fun, then wobbles, dizzy.
  spin: { dur: 2.8, pose: (t) => t < 1.2 ? { ry: ease(t / 1.2) * Math.PI * 2, y: hop(t, 1.2, 0.3), eye: "happy" } : { rz: wave(t, 1.8) * 0.12 * (2.8 - t), eye: "dizzy" } },
  stretch: { dur: 2.6, pose: (t) => { const k = Math.sin(Math.min(1, t / 2.4) * Math.PI); return { s: 1 + k * 0.1, y: k * 0.15, eye: k > 0.5 ? "happy" : "open", sq: 1 - k * 0.4 }; } },
  // "Huh?": a head tilt with sad, puzzled eyes.
  shrug: { dur: 1.9, pose: (t) => { const k = Math.sin(Math.min(1, t / 1.7) * Math.PI); return { rz: k * 0.22, y: k * 0.05, eye: "sad", gx: -0.3 * k }; } },
  // Slow blink... then a pop.
  peekabo: { dur: 2.2, pose: (t) => t < 1.2 ? { sq: Math.max(0.05, 1 - t / 1.1), y: -0.05 * t, eye: "open" } : { eye: "wide", y: hop(t - 1.2, 0.5, 0.3), s: 1 + hop(t - 1.2, 0.5, 0.06) } },
  doze: { dur: Infinity, pose: (t) => ({ y: -0.14 + wave(t, 0.18) * 0.05, rz: 0.12, rx: 0.15, eye: "sleepy", ring: 0.55 }) },
  startle: { dur: 1.0, pose: (t) => ({ y: hop(t, 0.6, 0.4), s: 1 + hop(t, 0.6, 0.08), eye: "wide", ring: 1.5 }) },
  giggle: { dur: 1.6, pose: (t) => ({ ry: ease(Math.min(1, t / 1.2)) * Math.PI * 2, rz: wave(t, 5) * 0.09, y: Math.abs(wave(t, 2.5)) * 0.15, eye: "laugh" }) },
};
// What he settles into for each page mood, and the one-off he plays on arrival.
const MOODS = {
  hello: { enter: "wave", base: "idle" },
  idle: { enter: null, base: "idle" },
  happy: { enter: null, base: "happyIdle" },
  thinking: { enter: null, base: "think" },
  working: { enter: null, base: "work" },
  focused: { enter: null, base: "work" },
  cheer: { enter: "cheer", base: "happyIdle" },
};
const BORED = ["lookAround", "spin", "stretch", "shrug", "peekabo"];

export function Mascot3D({ mood = "idle", size = 220, className = "", label = "AIMVA's helper" }) {
  const ref = useRef(null);
  const moodRef = useRef(mood);
  const [ok] = useState(() => typeof window !== "undefined" && hasWebGL());
  const [failed, setFailed] = useState(false);
  moodRef.current = mood;

  useEffect(() => {
    if (!ok) return undefined;
    const canvas = ref.current;
    // Build the scene only when he first comes near the screen: three of him on one page would otherwise all pay
    // their start-up cost at once, which a slow phone feels.
    let cleanup = null;
    const gate = new IntersectionObserver(([e]) => {
      if (!e.isIntersecting || cleanup) return;
      gate.disconnect();
      cleanup = init() || (() => {});
    }, { rootMargin: "300px" });
    gate.observe(canvas);
    return () => { gate.disconnect(); cleanup?.(); };

    function init() {
    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: "high-performance" });
    } catch { setFailed(true); return undefined; }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    const scene = new THREE.Scene();
    const pmrem = new THREE.PMREMGenerator(renderer);
    const env = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
    scene.environment = env;
    const cam = new THREE.PerspectiveCamera(28, 1, 0.1, 50);
    cam.position.set(0, 0.25, 9.2);
    cam.lookAt(0, 0.2, 0);

    // Frosted glass: soft, milky, with a cool sheen at the edges.
    // Tinted frosted glass (owner: "the body is too white"): a cool sea-glass tone, a faint inner glow, and a cyan rim
    // light at the edges so he reads as lit glass, not white plastic.
    const glass = new THREE.MeshPhysicalMaterial({ color: "#5f808d", emissive: "#0a3a44", emissiveIntensity: 0.45, roughness: 0.28, metalness: 0.05, clearcoat: 1, clearcoatRoughness: 0.1, sheen: 0.8, sheenRoughness: 0.3, sheenColor: new THREE.Color("#7ff6ff"), envMapIntensity: 0.45 });
    glass.onBeforeCompile = (sh) => {
      sh.fragmentShader = sh.fragmentShader.replace("#include <dithering_fragment>", `
        float fx_rim = pow(1.0 - abs(dot(normalize(vNormal), normalize(vViewPosition))), 2.4);
        gl_FragColor.rgb += vec3(0.37, 0.89, 0.94) * fx_rim * 0.85;
        #include <dithering_fragment>`);
    };
    const root = new THREE.Group(); scene.add(root);
    const bob = new THREE.Group(); root.add(bob);
    const body = new THREE.Mesh(bodyGeometry(), glass); bob.add(body);

    // Visor: bent, finely divided planes cut to the folded-corner outline by a mask, so they hug the body's curve.
    // (An extruded shape only bends at its outline and its flat face sank into the body.)
    const mask = (w, h, r, cut) => {
      const c = document.createElement("canvas"); c.width = 512; c.height = Math.round(512 * h / w);
      const x = c.getContext("2d"), sx = c.width / w, sy = c.height / h;
      const sh = visorShape(w, h, r, cut).getPoints(24);
      x.fillStyle = "#fff"; x.beginPath();
      sh.forEach((p, i) => { const px = (p.x + w / 2) * sx, py = (h / 2 - p.y) * sy; i ? x.lineTo(px, py) : x.moveTo(px, py); });
      x.closePath(); x.fill();
      const t = new THREE.CanvasTexture(c); return t;
    };
    const plate = (w, h, r, cut, z0, mat) => {
      mat.alphaMap = mask(w, h, r, cut); mat.alphaTest = 0.5;
      return new THREE.Mesh(bendGeo(new THREE.PlaneGeometry(w, h, 40, 10), 0.62, z0), mat);
    };
    const rim = plate(1.58, 1.02, 0.28, 0.32, 0.765, new THREE.MeshPhysicalMaterial({ color: "#9fb3bf", metalness: 0.9, roughness: 0.22, clearcoat: 1, envMapIntensity: 1.3 }));
    const visor = plate(1.44, 0.88, 0.23, 0.27, 0.79, new THREE.MeshPhysicalMaterial({ color: "#081219", metalness: 0.1, roughness: 0.22, clearcoat: 0.8, clearcoatRoughness: 0.12, envMapIntensity: 0.35 }));
    const face = new THREE.Group(); face.position.y = 0.42; face.rotation.z = 0.04; face.add(rim, visor); bob.add(face);

    const eyeCanvas = document.createElement("canvas"); eyeCanvas.width = 256; eyeCanvas.height = 128;
    const ectx = eyeCanvas.getContext("2d");
    const eyeTex = new THREE.CanvasTexture(eyeCanvas); eyeTex.colorSpace = THREE.SRGBColorSpace;
    const eyes = new THREE.Mesh(bendGeo(new THREE.PlaneGeometry(1.3, 0.65, 24, 1), 0.62, 0.8), new THREE.MeshBasicMaterial({ map: eyeTex, transparent: true, toneMapped: false, depthWrite: false }));
    face.add(eyes);

    const ringMat = new THREE.MeshPhysicalMaterial({ color: "#e8962a", emissive: "#f08a12", emissiveIntensity: 0.6, roughness: 0.22, metalness: 0.9, clearcoat: 1, envMapIntensity: 1.2 });
    const ring = new THREE.Mesh(new THREE.TorusGeometry(0.72, 0.045, 16, 96), ringMat);
    ring.rotation.x = Math.PI / 2; ring.position.y = -1.48; root.add(ring);
    const warm = new THREE.PointLight("#ffb347", 10, 3.2, 1.6); warm.position.set(0, -1.3, 0.45); root.add(warm);
    const key = new THREE.DirectionalLight("#ffffff", 1.5); key.position.set(2.5, 4, 5); scene.add(key);
    const cool = new THREE.DirectionalLight("#7ff6ff", 0.9); cool.position.set(-4, 1, -2); scene.add(cool);

    /* state */
    const reduce = prefersReduced();
    let clock = 0, action = "idle", aT = 0, curMood = null, lastActive = 0, dozing = false, blinkAt = 2, blinkT = -1;
    const pose = JSON.parse(JSON.stringify(REST));
    let eyeState = { kind: "", open: 1, gx: 0, gy: 0, wink: false }, drawn = "";
    const pointer = { x: 0, y: 0, has: false };
    const play = (name) => { action = name; aT = 0; };
    const baseOf = () => (MOODS[moodRef.current] || MOODS.idle).base;
    const wake = () => {
      const now = clock;
      if (dozing) { dozing = false; play("startle"); }
      lastActive = now;
    };
    const onMove = (e) => {
      const r = canvas.getBoundingClientRect();
      pointer.x = Math.max(-1, Math.min(1, (e.clientX - (r.left + r.width / 2)) / (window.innerWidth / 2)));
      pointer.y = Math.max(-1, Math.min(1, (e.clientY - (r.top + r.height / 2)) / (window.innerHeight / 2)));
      pointer.has = true; wake();
    };
    const onTap = () => { wake(); play("giggle"); };
    window.addEventListener("pointermove", onMove, { passive: true });
    window.addEventListener("scroll", wake, { passive: true });
    canvas.addEventListener("pointerdown", onTap);

    const step = (dt, t) => {
      clock = t;
      const now = t;
      if (moodRef.current !== curMood) {
        curMood = moodRef.current;
        const m = MOODS[curMood] || MOODS.idle;
        dozing = false; lastActive = now;
        play(m.enter || m.base);
      }
      aT += dt;
      const A = ACTIONS[action];
      if (aT >= A.dur) play(baseOf());
      // Left alone: a fidget every 4-7 s, and a doze after 30 s with nothing happening.
      const quiet = now - lastActive;
      const fidgety = baseOf() === "idle" || baseOf() === "happyIdle";
      if (!dozing && fidgety && ACTIONS[action].dur === Infinity) {
        if (quiet > 30) { dozing = true; play("doze"); }
        else if (aT > 4 + (Math.sin(t * 13.7) + 1) * 1.5) play(BORED[(Math.random() * BORED.length) | 0]);
      }
      const target = { ...REST, ...ACTIONS[action].pose(aT) };
      // Blink every few seconds for open eyes.
      if (t > blinkAt) { blinkT = 0; blinkAt = t + 2.5 + Math.random() * 3.5; }
      let open = 1;
      if (blinkT >= 0) { blinkT += dt; open = Math.abs(1 - blinkT / 0.08); if (blinkT > 0.16) { blinkT = -1; open = 1; } }
      const k = 1 - Math.pow(0.0015, dt); // frame-rate independent smoothing
      ["y", "ry", "rx", "rz", "s", "ring", "gx", "gy", "sq"].forEach((f) => { pose[f] = lerp(pose[f], target[f], k); });
      // Turn toward the pointer on top of whatever he is doing.
      const look = pointer.has && !/spin|giggle|cheer|work/.test(action) && !dozing;
      const yaw = pose.ry + (look ? pointer.x * 0.45 : 0), pitch = pose.rx + (look ? pointer.y * 0.18 : 0);
      bob.position.y = pose.y; bob.rotation.set(pitch, yaw, pose.rz); bob.scale.set(1 / Math.sqrt(pose.s), pose.s, 1 / Math.sqrt(pose.s));
      ring.position.y = -1.48 + pose.y * 0.25; ring.rotation.z = t * 0.6;
      ringMat.emissiveIntensity = 0.55 * pose.ring + wave(t, 0.5) * 0.08; warm.intensity = 10 * pose.ring;
      const ex = { kind: target.eye, open, sq: pose.sq, t, gx: pose.gx + (look ? pointer.x * 0.6 : 0), gy: pose.gy + (look ? pointer.y * 0.5 : 0) };
      const sig = `${ex.kind}|${ex.open.toFixed(2)}|${ex.sq.toFixed(2)}|${ex.gx.toFixed(2)}|${ex.gy.toFixed(2)}|${ANIMATED.has(ex.kind) ? t.toFixed(2) : ""}`;
      if (sig !== drawn) { drawn = sig; eyeState = ex; drawEyes(ectx, eyeState); eyeTex.needsUpdate = true; }
    };

    let raf = 0, last = 0, t = 0, visible = false;
    const loop = (now) => {
      raf = 0;
      if (!visible || document.hidden) return;
      const dt = Math.min(0.05, last ? (now - last) / 1000 : 0.016); last = now; t += dt;
      step(dt, t);
      renderer.render(scene, cam);
      raf = requestAnimationFrame(loop);
    };
    const start = () => { if (!raf) { last = 0; raf = requestAnimationFrame(loop); } };
    const size_ = () => { const w = canvas.clientWidth, h = canvas.clientHeight; if (!w || !h) return; renderer.setSize(w, h, false); cam.aspect = w / h; cam.updateProjectionMatrix(); };
    const ro = new ResizeObserver(size_); ro.observe(canvas); size_();
    const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible && !reduce) start(); }, { rootMargin: "80px" });
    io.observe(canvas);
    const vis = () => !document.hidden && visible && !reduce && start();
    document.addEventListener("visibilitychange", vis);
    canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); setFailed(true); });
    if (reduce) { step(0.016, 0); step(1, 1); renderer.render(scene, cam); }
    return () => {
      cancelAnimationFrame(raf); ro.disconnect(); io.disconnect();
      document.removeEventListener("visibilitychange", vis);
      window.removeEventListener("pointermove", onMove); window.removeEventListener("scroll", wake);
      canvas.removeEventListener("pointerdown", onTap);
      scene.traverse((o) => { o.geometry?.dispose(); });
      eyeTex.dispose(); env.dispose(); pmrem.dispose(); renderer.dispose();
    };
    }
  }, [ok]);

  if (!ok || failed) return <Mascot mood={mood === "working" ? "focused" : mood} size={Math.round(size * 0.6)} label={label} />;
  // Taller than wide: room for hands thrown up and for the ring below.
  return <canvas ref={ref} role="img" aria-label={label} className={`block cursor-pointer touch-manipulation ${className}`} style={{ width: size, height: size * 1.15 }} />;
}
