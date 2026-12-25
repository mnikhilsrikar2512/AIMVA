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
export function SiteFrame({ site, play = false, className = "", pageWidth = 0 }) {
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
  const pageW = pageWidth || (size.w > 420 ? DESK_W : PHONE_W); // wide boxes show the desktop layout
  const k = size.w ? size.w / pageW : 0;
  if (site.shots) { // a built-in sample: a photograph of the whole page that scrolls to its end
    const [src, tall] = pageW > PHONE_W ? site.shots.wide : site.shots.phone;
    const travel = Math.max(0, size.w * tall - size.h), secs = Math.min(16, 3 + travel / 90);
    return (
      <span ref={box} className={`relative block overflow-hidden bg-white ${className}`}>
        <img src={src} alt="" loading="lazy" decoding="async" className="absolute inset-x-0 top-0 w-full"
          style={{ aspectRatio: 1 / tall, transform: `translateY(${play ? -travel : 0}px)`, transition: `transform ${play ? secs : 0.8}s cubic-bezier(0.45,0,0.25,1) ${play ? "0.8s" : "0s"}` }} />
      </span>
    );
  }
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

// One site on two devices at their real widths, so its responsive layout shows: a laptop (1280 px) or a landscape
// tablet (1024 px) with a phone (390 px) in front. On narrow screens only the phone is shown.
export function DeviceGroup({ site, play = false, tablet = false }) {
  return (
    <span className="relative block">
      <span className="relative hidden aspect-[16/11] w-full sm:block">
        {tablet ? (
          <span className="absolute left-[4%] top-[4%] block w-[80%] rounded-[22px] bg-[#0b0f14] p-[2.2%] shadow-[0_30px_60px_-25px_rgba(0,0,0,.7)] ring-1 ring-white/10">
            <SiteFrame site={site} play={play} pageWidth={1024} className="aspect-[4/3] w-full rounded-[12px]" />
          </span>
        ) : (
          <span className="absolute left-0 top-[2%] block w-[86%]">
            <span className="block rounded-t-[14px] bg-[#0b0f14] p-[1.8%] pb-[2.4%] ring-1 ring-white/10">
              <SiteFrame site={site} play={play} pageWidth={1280} className="aspect-[16/10] w-full rounded-[4px]" />
            </span>
            <span className="mx-[-5%] block h-[10px] rounded-b-[12px] bg-gradient-to-b from-[#2a3038] to-[#14181d] shadow-[0_24px_40px_-18px_rgba(0,0,0,.8)]" />
          </span>
        )}
        <span className="absolute bottom-0 right-0 block w-[24%] rounded-[26px] bg-[#0b0f14] p-[1.6%] shadow-[0_24px_50px_-20px_rgba(0,0,0,.8)] ring-1 ring-white/15">
          <SiteFrame site={site} play={play} pageWidth={390} className="aspect-[9/19] w-full rounded-[20px]" />
        </span>
      </span>
      <span className="mx-auto block w-full rounded-[28px] bg-[#0b0f14] p-[3%] ring-1 ring-white/15 sm:hidden">
        <SiteFrame site={site} play={play} pageWidth={390} className="aspect-[9/19] w-full rounded-[22px]" />
      </span>
    </span>
  );
}
