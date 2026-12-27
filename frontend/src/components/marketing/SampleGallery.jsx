// "Made with AIMVA": the sample pages on a laptop or tablet with a phone, on a rail. The centred one scrolls through its whole page so people
// see what the builder actually makes, top to bottom. On capable devices the side phones turn away in 3D as they leave
// the centre (one transform per card per frame, written directly, no React re-render).
// Real published sites from /api/public/showcase are shown when there are any; the built-in samples otherwise.
import { useEffect, useRef, useState } from "react";
import { ArrowUpRight } from "lucide-react";
import { SAMPLES, sampleImg, sampleUrl } from "./samples";
import { DeviceGroup, siteKind, siteMeta, useShowcase } from "./showcase";
import { prefersReducedMotion, richMotion } from "./device";
import { cx } from "./Site";

export default function SampleGallery() {
  const rail = useRef(null);
  const [active, setActive] = useState(0);
  const [rich] = useState(richMotion);
  const [still] = useState(prefersReducedMotion);
  const [seen, setSeen] = useState(false);
  const sites = useShowcase();
  const items = sites?.length
    ? sites.map((x) => ({ key: x.slug, site: x, kind: siteKind(x), meta: siteMeta(x), href: x.url }))
    : SAMPLES.map((x) => ({ key: x.key, kind: x.kind, meta: `${x.business} · ${x.place}`, href: sampleUrl(x.key),
      site: { business: x.business, shots: { wide: [sampleImg(x.key, "wide"), x.wide], phone: [sampleImg(x.key, "full"), x.tall] } } }));

  useEffect(() => {
    const el = rail.current;
    if (!el) return;
    const io = new IntersectionObserver(([e]) => setSeen(e.isIntersecting), { threshold: 0.35 });
    io.observe(el);
    let raf = 0;
    const paint = () => {
      raf = 0;
      const box = el.getBoundingClientRect();
      const mid = box.left + box.width / 2;
      let best = 0, bestD = Infinity;
      [...el.children].forEach((card, n) => {
        const r = card.getBoundingClientRect();
        const d = (r.left + r.width / 2 - mid) / r.width;
        if (Math.abs(d) < bestD) { bestD = Math.abs(d); best = n; }
        if (rich) {
          const c = Math.max(-1.6, Math.min(1.6, d));
          card.style.transform = `perspective(1100px) rotateY(${-c * 22}deg) translateZ(${-Math.abs(c) * 70}px)`;
          card.style.opacity = String(1 - Math.min(0.45, Math.abs(c) * 0.3));
        }
      });
      setActive(best);
    };
    const on = () => { if (!raf) raf = requestAnimationFrame(paint); };
    paint();
    el.addEventListener("scroll", on, { passive: true });
    window.addEventListener("resize", on);
    return () => { io.disconnect(); el.removeEventListener("scroll", on); window.removeEventListener("resize", on); cancelAnimationFrame(raf); };
  }, [rich, items.length]);

  const go = (n) => {
    const el = rail.current, card = el?.children[Math.max(0, Math.min(items.length - 1, n))];
    card?.scrollIntoView({ behavior: still ? "auto" : "smooth", block: "nearest", inline: "center" });
  };

  return (
    <div className="mk-gallery">
      <div ref={rail} tabIndex={0} aria-label="Sample pages. Use the arrow keys to move between them." role="region"
        onKeyDown={(e) => { if (e.key === "ArrowRight") { e.preventDefault(); go(active + 1); } if (e.key === "ArrowLeft") { e.preventDefault(); go(active - 1); } }}
        className={cx("mk-rail flex gap-4 overflow-x-auto py-4 focus-visible:outline-offset-[-2px] sm:gap-12", "[padding-inline:calc(50%-var(--dw)/2)]")}>
        {items.map((it, n) => {
          const on = n === active;
          return (
            <div key={it.key} className={cx("group shrink-0 transition-[opacity] duration-300 will-change-transform", "w-[var(--dw)]")}>
              <button type="button" onClick={() => (on ? window.open(it.href, "_blank", "noopener") : go(n))}
                aria-label={on ? `Open the ${it.kind} page in a new tab` : `Show the ${it.kind} page`}
                className="block w-full cursor-pointer">
                <DeviceGroup site={it.site} play={on && seen && !still} tablet={n % 2 === 1} />
              </button>
            </div>
          );
        })}
      </div>
      {/* Named by kind of business, so owners find their own. */}
      <div className="flex flex-wrap items-center justify-center gap-1.5 px-4" role="group" aria-label="Kinds of business">
        {items.map((it, n) => (
          <button key={it.key} type="button" aria-pressed={n === active} onClick={() => go(n)}
            className={cx("min-h-10 rounded-full px-3.5 text-sm font-semibold transition-colors", n === active ? "bg-strong text-[#03060b]" : "text-muted ring-1 ring-line hover:text-strong")}>
            {it.kind}
          </button>
        ))}
      </div>
      <p className="mt-2 px-4 text-center text-sm text-muted" aria-live="polite">
        {items[Math.min(active, items.length - 1)].meta}
        <a href={items[Math.min(active, items.length - 1)].href} target="_blank" rel="noopener" className="mk-go ml-1 inline-flex min-h-10 items-center gap-1 px-2 font-semibold text-brand hover:underline">
          Open it <ArrowUpRight className="size-4" />
        </a>
      </p>
    </div>
  );
}
