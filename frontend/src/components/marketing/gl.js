// Small WebGL helper for the landing page's light and particles. Plain three.js, no extra libraries.
// - Renders only while the canvas is on screen and the tab is visible (no battery drain below the fold).
// - Scroll stays native: callers pass progress through refs, nothing here touches scrolling.
// - If WebGL is missing or fails, `ok` is false and the caller shows its CSS fallback.
import { useEffect, useState } from "react";
import * as THREE from "three";

export function hasWebGL() {
  try {
    const c = document.createElement("canvas");
    return !!(window.WebGLRenderingContext && (c.getContext("webgl2") || c.getContext("webgl")));
  } catch {
    return false;
  }
}

export const prefersReduced = () => typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

/**
 * Mount a three.js renderer on `canvasRef`. `setup(renderer)` returns { frame(t), resize?(w, h), dispose?() }.
 * `scale` lowers the drawing resolution (soft light looks the same at half resolution and costs a quarter).
 * With reduced motion the scene draws one still frame and stops; a scene
 * with `follow` is also redrawn, just as still, when the page scrolls, so its light stays with the part it belongs to. `fps` caps the draw rate for slow, soft scenes so
 * the GPU stays free for scrolling (Safari stutters when a full-screen canvas redraws every frame under the page).
 */
export function useGL(canvasRef, setup, { scale = 1, maxDpr = 2, fps = 60 } = {}) {
  const [ok, setOk] = useState(true);
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return undefined;
    if (!hasWebGL()) { setOk(false); return undefined; }
    let renderer, api;
    try {
      renderer = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: true, powerPreference: "high-performance" });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, maxDpr) * scale);
      api = setup(renderer);
    } catch {
      setOk(false);
      return undefined;
    }
    const reduce = prefersReduced();
    let visible = false, raf = 0, last = 0, t = 0, acc = 0;
    const step = 1 / fps;
    const size = () => {
      const w = canvas.clientWidth, h = canvas.clientHeight;
      if (!w || !h) return;
      renderer.setSize(w, h, false);
      api.resize?.(w, h);
      if (reduce) api.frame(4);
    };
    const loop = (now) => {
      raf = 0;
      if (!visible || document.hidden) return;
      // Clamp the step so a backgrounded tab doesn't jump the animation when it comes back.
      const dt = Math.min(0.05, last ? (now - last) / 1000 : 0.016);
      last = now;
      t += dt; acc += dt;
      if (acc >= step - 0.002) { acc = 0; api.frame(t); }
      raf = requestAnimationFrame(loop);
    };
    const start = () => { if (!raf && !reduce) { last = 0; raf = requestAnimationFrame(loop); } };
    const io = new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (visible) start(); }, { rootMargin: "100px" });
    io.observe(canvas);
    const ro = new ResizeObserver(size);
    ro.observe(canvas);
    const vis = () => !document.hidden && start();
    document.addEventListener("visibilitychange", vis);
    canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); setOk(false); });
    const follow = () => { if (!raf) raf = requestAnimationFrame(() => { raf = 0; api.frame(4); }); };
    if (reduce && api.follow) window.addEventListener("scroll", follow, { passive: true });
    size();
    if (reduce) api.frame(4);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("scroll", follow);
      io.disconnect();
      ro.disconnect();
      document.removeEventListener("visibilitychange", vis);
      api.dispose?.();
      renderer.dispose();
    };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return ok;
}

/** Progress (0..1) of a tall section through the viewport, written into a ref and a CSS variable on `target`.
 * No React re-render per scroll frame; `onChange` lets callers react to coarse steps only. */
export function useScrollProgress(sectionRef, { varTarget, onChange } = {}) {
  const progress = { current: 0 };
  useEffect(() => {
    let raf = 0;
    const read = () => {
      raf = 0;
      const el = sectionRef.current;
      if (!el) return;
      const r = el.getBoundingClientRect();
      // A tall (sticky) section: progress across its extra height. A screen-high one: progress as it scrolls away.
      const total = r.height - window.innerHeight > 50 ? r.height - window.innerHeight : r.height;
      const p = Math.min(1, Math.max(0, -r.top / Math.max(1, total)));
      progress.current = p;
      const t = varTarget?.current || el;
      t.style.setProperty("--p", p.toFixed(4));
      onChange?.(p);
    };
    const on = () => { if (!raf) raf = requestAnimationFrame(read); };
    read();
    window.addEventListener("scroll", on, { passive: true });
    window.addEventListener("resize", on);
    return () => { cancelAnimationFrame(raf); window.removeEventListener("scroll", on); window.removeEventListener("resize", on); };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return progress;
}
