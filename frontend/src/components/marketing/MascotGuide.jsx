// One mascot for the whole landing page (owner 2026-11-23: "only one mascot should live on the landing page").
// Sections drop an empty <MascotSpot> where he can stand. <MascotGuide> owns the single 3D mascot and moves its DOM
// node into whichever spot is nearest the middle of the screen, taking that spot's mood and size.
// - Inside a spot he scrolls natively with the page (no JS following the scroll, so no jitter in Safari).
// - When he changes spot while both are on screen, he flies across in an arc.
// - Moving a canvas in the DOM keeps its WebGL context, so it is one renderer for the whole page.
// Outside a guide (other pages), a spot simply draws its own mascot, so shared sections keep working.
import { Suspense, createContext, lazy, useContext, useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { afterFirstPaint } from "./later";
import { prefersReduced } from "./reduced";

const Mascot3D = lazy(() => afterFirstPaint(() => import("./Mascot3D")));

const Ctx = createContext(false);
const BASE = 250; // the one canvas is drawn at this size and scaled per spot

export function MascotSpot({ mood = "hello", size = 200, className = "", label }) {
  const guided = useContext(Ctx);
  if (!guided) return <Suspense fallback={<div className={className} style={{ width: size, height: size * 1.2 }} />}><Mascot3D mood={mood} size={size} className={className} label={label} /></Suspense>;
  return <div data-mascot-spot data-mood={mood} data-size={size} className={`relative ${className}`} style={{ width: size * 1.6, height: size * 1.2 }} />;
}

export function MascotGuide({ children }) {
  const [host] = useState(() => {
    const d = document.createElement("div");
    d.style.cssText = `position:absolute;left:0;top:0;width:${BASE * 1.6}px;height:${BASE * 1.2}px;transform-origin:0 0`;
    return d;
  });
  const [mood, setMood] = useState("hello");

  useEffect(() => {
    const reduce = prefersReduced();
    let active = null, raf = 0, fly = 0;
    const scaleOf = (spot) => Number(spot.dataset.size) / BASE;
    const onScreen = (r) => r.bottom > 0 && r.top < window.innerHeight && r.width > 0;
    const mo = new MutationObserver(() => active && setMood(active.dataset.mood));

    // Flights happen in a fixed layer on top of everything (so no section's overflow clips him), heading for the
    // spot's live position each frame; when he lands, his node goes into the spot and scrolls natively again.
    const settle = (spot) => {
      spot.appendChild(host);
      host.style.position = "absolute"; host.style.zIndex = "";
      host.style.transform = `scale(${scaleOf(spot)})`;
    };
    const moveTo = (spot) => {
      const from = host.isConnected ? host.getBoundingClientRect() : null;
      const fromScale = active ? scaleOf(active) : scaleOf(spot);
      active = spot;
      setMood(spot.dataset.mood);
      mo.disconnect(); mo.observe(spot, { attributes: true, attributeFilter: ["data-mood"] });
      cancelAnimationFrame(fly);
      if (!from || reduce || !onScreen(from) || !onScreen(spot.getBoundingClientRect())) { settle(spot); return; }
      document.body.appendChild(host);
      host.style.position = "fixed"; host.style.zIndex = "35";
      const t0 = performance.now(), toScale = scaleOf(spot);
      const step = (now) => {
        const k = Math.min(1, (now - t0) / 900), e = 1 - Math.pow(1 - k, 3);
        const r = spot.getBoundingClientRect();
        const x = from.left + (r.left - from.left) * e, y = from.top + (r.top - from.top) * e - Math.sin(Math.PI * k) * 60;
        host.style.transform = `translate(${x}px, ${y}px) scale(${fromScale + (toScale - fromScale) * e})`;
        if (k < 1 && active === spot) fly = requestAnimationFrame(step);
        else if (active === spot) settle(spot);
      };
      fly = requestAnimationFrame(step);
    };

    const pick = () => {
      raf = 0;
      const mid = window.innerHeight / 2;
      let best = null, bestD = Infinity;
      for (const spot of document.querySelectorAll("[data-mascot-spot]")) {
        const r = spot.getBoundingClientRect();
        if (!r.width) continue; // hidden at this width
        const d = Math.abs(r.top + r.height / 2 - mid);
        if (d < bestD) { bestD = d; best = spot; }
      }
      if (best && best !== active) moveTo(best);
    };
    const on = () => { if (!raf) raf = requestAnimationFrame(pick); };
    pick();
    window.addEventListener("scroll", on, { passive: true });
    window.addEventListener("resize", on);
    return () => {
      cancelAnimationFrame(raf); cancelAnimationFrame(fly); mo.disconnect();
      window.removeEventListener("scroll", on); window.removeEventListener("resize", on);
      host.remove();
    };
  }, [host]);

  return (
    <Ctx.Provider value={true}>
      {children}
      {createPortal(<Suspense fallback={null}><Mascot3D mood={mood} size={BASE} label="AIMVA" /></Suspense>, host)}
    </Ctx.Provider>
  );
}
