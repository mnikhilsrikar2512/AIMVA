// The app's mascot. The drawing itself is in marketing/Mascot3D.jsx, with MascotFlat.jsx where WebGL isn't available.
import { Suspense, lazy, useEffect, useState } from "react";
import cx from "clsx";
import { cueMascot } from "../lib/cue";

export { cueMascot };

// The 3D mascot (owner 2026-11-23: "change the mascot in the remaining pages as well"). Loaded on demand so three.js
// never weighs on the first paint; the flat mascot shows until it arrives, and stays where WebGL isn't available.
const Mascot3D = lazy(() => import("./marketing/Mascot3D"));
// The flat drawing brings the whole animation library with it, so it also loads only where it shows.
const Flat = lazy(() => import("./MascotFlat").then((m) => ({ default: m.MascotFlat })));
let glOk = null;
const canGL = () => {
  if (glOk !== null) return glOk;
  try { const c = document.createElement("canvas"); glOk = !!(c.getContext("webgl2") || c.getContext("webgl")); } catch { glOk = false; }
  return glOk;
};

/**
 * <Mascot mood="hello" size={96} />  The app's mascot: the 3D one, with the same props as before.
 *  mood     hello | idle | calm | happy | cheer | thinking | sorry | surprised | wink | cheeky | pointing | sleepy |
 *           confused | busy | focused | data | sit | peek
 *  size     width in px
 *  watch    he covers his eyes while a password is typed
 *  gaze     [x, y] where to look (about -18..18, -14..14)
 *  say      a short line in a bubble; onTap: a tap makes him giggle and lets the caller change mood or line
 *  stage    big, with room beside him for his props (screen, thought cloud); for empty stages
 *  flat     force the flat drawing
 */
export function Mascot(props) {
  const { mood = "hello", size = 96, watch = false, say = null, sayAlign = "left", onTap, className, label, gaze = null, arrive = null, flat = false, stage = false } = props;
  const [secret, setSecret] = useState(false);
  useEffect(() => {
    if (!watch) return undefined;
    const on = () => setSecret(document.activeElement?.type === "password");
    document.addEventListener("focusin", on); document.addEventListener("focusout", on);
    return () => { document.removeEventListener("focusin", on); document.removeEventListener("focusout", on); };
  }, [watch]);
  if (flat || typeof window === "undefined" || !canGL()) return <Suspense fallback={<div className={cx("inline-block shrink-0", className)} style={{ width: size, height: size * 1.2 }} />}><Flat {...props} /></Suspense>;
  return (
    <div className={cx("relative inline-block shrink-0 select-none", className)} style={{ width: stage ? size * 1.6 : size }}>
      {say && (
        <p key={say} style={arrive ? { animationDelay: "0.6s" } : undefined}
          className={cx("say-in absolute bottom-[96%] z-10 w-max max-w-[220px] rounded-xl bg-surface px-3 py-2 text-body-sm leading-snug text-strong shadow-[var(--shadow-lift)] ring-1 ring-line",
            sayAlign === "side" ? "bottom-auto right-full top-[8%] mr-2 rounded-tr-sm" : sayAlign === "left" ? "right-[55%] rounded-br-sm" : "left-[55%] rounded-bl-sm")} role="status">
          {say}
        </p>
      )}
      <Suspense fallback={<div style={{ width: stage ? size * 1.6 : size, height: size * 1.2 }} />}>
        <Mascot3D compact={!stage} mood={secret ? "shy" : mood} size={size} label={label || "AIMVA"} onTap={onTap} gaze={gaze} />
      </Suspense>
    </div>
  );
}

/** Size for a centre-stage mascot: bigger on laptops, smaller on phones. */
export const stageSize = (wide = 190, narrow = 125) => (typeof window !== "undefined" && window.innerWidth >= 768 ? wide : narrow);

// Live reactions (owner 2026-12-05: "give expressions according to what is going on"). Anything can cue the Home
// mascot: cueMascot("thinking", "Thinking…") holds until the next cue; pass ms to fall back after a while; null clears.
export function useMascotCue() {
  const [cue, setCue] = useState(null);
  useEffect(() => {
    let t;
    const on = (e) => { clearTimeout(t); setCue(e.detail); if (e.detail?.ms) t = setTimeout(() => setCue(null), e.detail.ms); };
    window.addEventListener("aimva:mascot", on);
    return () => { clearTimeout(t); window.removeEventListener("aimva:mascot", on); };
  }, []);
  return cue;
}

// The floating mascot for every app screen: shown only while a request or result has a cue, so it never sits idle.
export function MascotCorner() {
  const cue = useMascotCue();
  if (!cue) return null;
  return (
    <div className="pointer-events-none fixed bottom-4 right-4 z-40" aria-live="polite">
      <Mascot key={cue.mood} mood={cue.mood} say={cue.say} sayAlign="side" size={stageSize(120, 96)} arrive="pop" />
    </div>
  );
}
