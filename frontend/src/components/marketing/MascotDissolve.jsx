// Landing page, "What's inside" (owner 2026-11-30: ONE particle effect, no other heavy effects): the light particles
// of the story above stream down into this section and settle into the lead card, the app screen, which then appears.
// Owner 2026-11-30: a mascot-shaped cloud "doesn't align with the flow", so the dots arrive as a flowing stream instead.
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

const TOP = 180; // the canvas reaches this far above the card, so the stream is seen arriving
const ease = (k) => (k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2);

export function MascotDissolve({ children, bleed = 48 }) {
  const box = useRef(null), canvas = useRef(null);
  const [phase, setPhase] = useState("still");  // still (no effect) | waiting | playing | done
  useEffect(() => {
    if (!able()) return undefined;
    setPhase("waiting");
    let raf = 0, io = null, dead = false;
    const play = () => {
      const el = box.current, cv = canvas.current;
      if (!el || !cv || dead) return;
      const r = el.getBoundingClientRect(), W = r.width + bleed * 2, H = r.height + bleed + TOP;
      const dpr = Math.min(window.devicePixelRatio || 1, 1.5);
      cv.width = W * dpr; cv.height = H * dpr; cv.style.width = `${W}px`; cv.style.height = `${H}px`;
      const g = cv.getContext("2d");
      g.scale(dpr, dpr);
      const N = window.innerWidth < 640 ? 1000 : 2200;
      // B: the card itself (outline, avatar, header, rows), where it really sits. Each dot starts above the card, as part
      // of a stream coming down from the section above, and curves into its place; the stream arrives front first.
      const B = sample((c) => {
        const x = bleed, y = TOP, w = r.width, h = r.height;
        c.lineWidth = 3; c.beginPath(); c.roundRect(x + 2, y + 2, w - 4, h - 4, 16); c.stroke();
        c.beginPath(); c.arc(x + 40, y + 40, 20, 0, 7); c.fill();
        c.fillRect(x + 72, y + 28, w * 0.35, 8); c.fillRect(x + 72, y + 44, w * 0.25, 6);
        for (let i = 0; i < 5; i++) c.fillRect(x + 28, y + 100 + i * ((h - 150) / 5), w - 70, 4);
      }, W, H, N);
      const S = new Float32Array(N * 2), C = new Float32Array(N * 2), lag = new Float32Array(N), hue = new Uint8Array(N);
      for (let i = 0; i < N; i++) {
        const lane = (Math.random() - 0.5) * 2, depth = Math.random();
        S[i * 2] = W / 2 + lane * W * 0.12; S[i * 2 + 1] = -H * (0.1 + depth * 0.6);  // a narrow stream, coming from above
        C[i * 2] = W / 2 + Math.sin(lane * 2.4) * W * 0.28; C[i * 2 + 1] = TOP * 0.6 + Math.random() * r.height * 0.3;  // swirls out
        lag[i] = depth * 0.42;
        hue[i] = Math.random() < 0.12 ? 2 : Math.random() < 0.5 ? 1 : 0;
      }
      const COLORS = ["rgba(95,227,240,", "rgba(15,181,174,", "rgba(244,162,28,"];
      setPhase("playing");
      const t0 = performance.now(), DUR = 2400;
      const frame = (now) => {
        const t = Math.min(1, (now - t0) / DUR);
        g.clearRect(0, 0, W, H);
        g.globalCompositeOperation = "lighter";
        const fade = t > 0.86 ? 1 - (t - 0.86) / 0.14 : 1;
        for (let c = 0; c < 3; c++) {
          g.fillStyle = `${COLORS[c]}${0.85 * fade})`;
          g.beginPath();
          for (let i = 0; i < N; i++) {
            if (hue[i] !== c) continue;
            const k = ease(Math.min(1, Math.max(0, (t - lag[i]) / 0.5))), q = 1 - k;
            const x = q * q * S[i * 2] + 2 * q * k * C[i * 2] + k * k * B[i * 2];
            const y = q * q * S[i * 2 + 1] + 2 * q * k * C[i * 2 + 1] + k * k * B[i * 2 + 1];
            if (y > -2) g.rect(x, y, 1.8, 1.8);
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
    start();
    return () => { dead = true; cancelAnimationFrame(raf); io?.disconnect(); };
  }, [bleed]);
  const hidden = phase === "waiting" || phase === "playing";
  return (
    <div ref={box} className="relative">
      <div className="transition-opacity duration-500" style={{ opacity: hidden ? 0 : 1 }}>{children}</div>
      {phase !== "still" && <canvas ref={canvas} aria-hidden className="pointer-events-none absolute" style={{ left: -bleed, top: -TOP }} />}
    </div>
  );
}
