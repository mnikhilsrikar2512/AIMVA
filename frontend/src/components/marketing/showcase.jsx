// Real pages made with AIMVA, for the landing page's carousel and the product tour. The list comes from
// /api/public/showcase (published sites only; in production only the ones listed in SHOWCASE_SLUGS). When it's empty
// or fails, callers fall back to the built-in samples in samples.js.
import { useEffect, useRef, useState } from "react";

let cache = null; // one request per page load, shared by every caller

export function useShowcase() {
  const [sites, setSites] = useState(() => (Array.isArray(cache) ? cache : null));
  useEffect(() => {
    if (Array.isArray(cache)) return;
    if (!cache) cache = fetch("/api/public/showcase").then((r) => (r.ok ? r.json() : [])).catch(() => []).then((x) => (cache = Array.isArray(x) ? x : []));
    let live = true;
    Promise.resolve(cache).then((x) => live && setSites(x));
    return () => { live = false; };
  }, []);
  return sites; // null while loading, then an array (maybe empty)
}

// Caption parts for a real site: business type (or name), then layout and place where the brief has them.
export const siteKind = (s) => s.kind || s.business;
export const siteMeta = (s) => [s.kind ? s.business : "", s.layout, s.place].filter(Boolean).join(" · ") || s.offer;

const PHONE_W = 390, DESK_W = 820; // the framed page is laid out at a phone's or a laptop's width, then scaled to fit

// The site's real page in a sandboxed frame, scaled to the box it sits in. Not interactive (it's a picture of the
// page); `play` asks the page to scroll itself top to bottom, which a sandboxed frame can't be made to do from outside.
export function SiteFrame({ site, play = false, className = "" }) {
  const box = useRef(null), frame = useRef(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setSize({ w: e.contentRect.width, h: e.contentRect.height }));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  useEffect(() => {
    if (ready) frame.current?.contentWindow?.postMessage({ aimva: play ? "play" : "stop" }, "*");
  }, [play, ready]);
  const pageW = size.w > 420 ? DESK_W : PHONE_W; // wide boxes show the desktop layout
  const k = size.w ? size.w / pageW : 0;
  return (
    <span ref={box} className={`${/\babsolute\b/.test(className) ? "" : "relative "}block overflow-hidden bg-white ${className}`}>
      {k > 0 && (
        <iframe key={pageW} ref={frame} src={site.frame} title={`${site.business} page`} loading="lazy" tabIndex={-1} aria-hidden
          sandbox="allow-scripts" onLoad={() => setReady(true)}
          className="pointer-events-none absolute left-0 top-0 origin-top-left border-0"
          style={{ width: pageW, height: size.h / k, transform: `scale(${k})`, opacity: ready ? 1 : 0, transition: "opacity .3s" }} />
      )}
    </span>
  );
}
