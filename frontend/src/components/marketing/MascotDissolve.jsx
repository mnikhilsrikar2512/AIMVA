// Landing page, "What's inside" (owner 2026-11-30: ONE particle effect, no other heavy effects): the mascot's shape
// breaks into light particles that fly apart and settle into the lead card, the app screen, which then appears.
// It says "AI turns into your business tools" without words.
// - Plays once, when the card first comes into view. Plain 2D canvas, about 1,000 to 2,200 dots, 2.4 seconds, then stops.
// - Skipped (the card is simply there, as a still) for "reduce motion", data saver, 2G/3G, devices under 4 GB of
//   memory, or no canvas. Nothing is hidden before the script decides, so the card never goes missing.
import { useEffect, useRef, useState } from "react";

function able() {
  if (typeof window === "undefined" || window.matchMedia?.("(prefers-reduced-motion: reduce)").matches) return false;
  const c = navigator.connection || {};
  if (c.saveData || /(^|-)(2g|3g)$/.test(c.effectiveType || "")) return false;
  if (navigator.deviceMemory && navigator.deviceMemory < 4) return false;
  return !!document.createElement("canvas").getContext;
}

// Points inside a shape drawn on a scratch canvas, fitted to (w, h).
function sample(draw, w, h, n) {
  const c = document.createElement("canvas");
  c.width = Math.max(1, Math.round(w)); c.height = Math.max(1, Math.round(h));
  const g = c.getContext("2d", { willReadFrequently: true });
  g.fillStyle = g.strokeStyle = "#fff";
  draw(g, c.width, c.height);
  const d = g.getImageData(0, 0, c.width, c.height).data, pts = [];
  for (let y = 0; y < c.height; y += 3) for (let x = 0; x < c.width; x += 3) if (d[(y * c.width + x) * 4 + 3] > 120) pts.push(x, y);
  const out = new Float32Array(n * 2), m = pts.length / 2;
  for (let i = 0; i < n; i++) { const k = ((Math.random() * m) | 0) * 2; out[i * 2] = pts[k] ?? w / 2; out[i * 2 + 1] = pts[k + 1] ?? h / 2; }
  return out;
}

const ease = (k) => (k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2);

export function MascotDissolve({ children, bleed = 48 }) {
  const box = useRef(null), canvas = useRef(null);
  const [phase, setPhase] = useState("still");  // still (no effect) | waiting | playing | done
  useEffect(() => {
    if (!able()) return undefined;
    setPhase("waiting");
    let raf = 0, io = null, img = new Image(), dead = false;
    img.src = "/mascot/body.webp";
    const play = () => {
      const el = box.current, cv = canvas.current;
      if (!el || !cv || dead) return;
      const r = el.getBoundingClientRect(), W = r.width + bleed * 2, H = r.height + bleed * 2;
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      cv.width = W * dpr; cv.height = H * dpr; cv.style.width = `${W}px`; cv.style.height = `${H}px`;
      const g = cv.getContext("2d");
      g.scale(dpr, dpr);
      const N = window.innerWidth < 640 ? 1000 : 2200;
      // A: the mascot, centred over the card. B: the card itself (outline, avatar, header, rows), where it really sits.
      const s = Math.min(r.width, r.height) * 0.95;
      const A = sample((c, w, h) => { const ar = img.naturalWidth / img.naturalHeight || 1.2; const iw = s * ar, ih = s; c.drawImage(img, (w - iw) / 2, (h - ih) / 2, iw, ih); }, W, H, N);
      const B = sample((c) => {
        const x = bleed, y = bleed, w = r.width, h = r.height;
        c.lineWidth = 3; c.beginPath(); c.roundRect(x + 2, y + 2, w - 4, h - 4, 16); c.stroke();
        c.beginPath(); c.arc(x + 40, y + 40, 20, 0, 7); c.fill();
        c.fillRect(x + 72, y + 28, w * 0.35, 8); c.fillRect(x + 72, y + 44, w * 0.25, 6);
        for (let i = 0; i < 5; i++) c.fillRect(x + 28, y + 100 + i * ((h - 150) / 5), w - 70, 4);
      }, W, H, N);
      const dir = new Float32Array(N * 2), hue = new Uint8Array(N);
      for (let i = 0; i < N; i++) { const a = Math.random() * 6.283, v = 40 + Math.random() * 120; dir[i * 2] = Math.cos(a) * v; dir[i * 2 + 1] = Math.sin(a) * v; hue[i] = Math.random() < 0.12 ? 2 : Math.random() < 0.5 ? 1 : 0; }
      const COLORS = ["rgba(95,227,240,", "rgba(15,181,174,", "rgba(244,162,28,"];
      setPhase("playing");
      const t0 = performance.now(), DUR = 2400;
      const frame = (now) => {
        const t = Math.min(1, (now - t0) / DUR);
        g.clearRect(0, 0, W, H);
        g.globalCompositeOperation = "lighter";
        const burst = t < 0.3 ? 0 : t < 0.5 ? ease((t - 0.3) / 0.2) : 1;
        const settle = t < 0.5 ? 0 : ease((t - 0.5) / 0.5);
        const fade = t > 0.85 ? 1 - (t - 0.85) / 0.15 : 1;
        for (let c = 0; c < 3; c++) {
          g.fillStyle = `${COLORS[c]}${0.85 * fade})`;
          g.beginPath();
          for (let i = 0; i < N; i++) {
            if (hue[i] !== c) continue;
            const ax = A[i * 2] + dir[i * 2] * burst, ay = A[i * 2 + 1] + dir[i * 2 + 1] * burst;
            const x = ax + (B[i * 2] - ax) * settle, y = ay + (B[i * 2 + 1] - ay) * settle;
            g.rect(x, y, 1.8, 1.8);
          }
          g.fill();
        }
        if (t > 0.8) setPhase((p) => (p === "playing" ? "done" : p));
        if (t < 1) raf = requestAnimationFrame(frame); else g.clearRect(0, 0, W, H);
      };
      raf = requestAnimationFrame(frame);
    };
    const start = () => {
      io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { io.disconnect(); play(); } }, { threshold: 0.45 });
      if (box.current) io.observe(box.current);
    };
    img.onload = start;
    img.onerror = () => setPhase("still");
    return () => { dead = true; cancelAnimationFrame(raf); io?.disconnect(); };
  }, [bleed]);
  const hidden = phase === "waiting" || phase === "playing";
  return (
    <div ref={box} className="relative">
      <div className="transition-opacity duration-500" style={{ opacity: hidden ? 0 : 1 }}>{children}</div>
      {phase !== "still" && <canvas ref={canvas} aria-hidden className="pointer-events-none absolute" style={{ left: -bleed, top: -bleed }} />}
    </div>
  );
}
