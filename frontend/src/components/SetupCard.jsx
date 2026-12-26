// The owner's business card, beside every sign-up question: it fills in as they answer and as their pages are read
// (owner, 2026-12-26: each step should feel closer to the goal). It only ever shows what they gave or what was found.
import { Check, Store } from "lucide-react";
import { Swatches } from "./SetupFields";
import { cx } from "./ui";

export function SetupCard({ d, t }) {
  const c = t.card;
  const rows = [
    !d.name && ["name", t.found.business, ""],  // once known, it is the card's title
    ["services", t.found.services, d.services?.join(", ")],
    ["area", t.found.location_line, d.area],
    ["phone", t.found.phone, d.phone],
    d.online !== null && ["online", c.online, d.online?.join(", ")],
    d.logo !== null && ["logo", c.logo, d.logo && <img src={d.logo} alt="" className="h-6 max-w-24 object-contain" />],
    ["colours", c.colours, d.colours?.length > 0 && <Swatches colors={d.colours} />],
    d.photos !== null && ["photos", c.photos, d.photos?.length > 0 && String(d.photos.length)],
  ].filter(Boolean);
  const done = rows.filter((r) => r[2]).length + (d.name ? 1 : 0);
  const total = rows.length + (d.name ? 1 : 0);
  const picture = d.cover || d.photos?.[0];
  const main = d.colours?.[0];
  return (
    <section aria-label={c.title}>
      <div className="mb-2 flex items-baseline justify-between text-sm">
        <h2 className="font-semibold text-strong">{c.title}</h2>
        <span className="tabular-nums text-muted">{done} / {total}</span>
      </div>
      <div className="overflow-hidden rounded-2xl bg-surface shadow-lift">
        <div className="h-24 bg-accent-soft transition-colors duration-500" style={main && { background: main }}>
          {picture && <img key={picture} src={picture} alt="" className="h-full w-full object-cover object-[50%_25%]" style={{ animation: "fade 400ms ease-out" }} />}
        </div>
        <div className="px-4 pb-2">
          <span className={cx("relative -mt-7 grid size-14 place-items-center overflow-hidden rounded-2xl bg-surface text-h2 font-semibold shadow-soft ring-4 ring-surface", !main && "text-brand")} style={main && { color: main }}>
            {d.logo ? <img src={d.logo} alt="" className="max-h-10 max-w-10 object-contain" /> : d.name ? d.name.trim().slice(0, 1).toUpperCase() : <Store className="size-7" aria-hidden />}
          </span>
          {d.name && <p className="mt-2 break-words text-title font-semibold text-strong">{d.name}</p>}
          {d.offer && <p className="line-clamp-2 text-sm text-muted">{d.offer}</p>}
          <ul className="mt-2 divide-y divide-line text-sm">
            {rows.map(([k, label, value]) => (
              <li key={k} className="flex items-center gap-2.5 py-1.5">
                <span aria-hidden className={cx("grid size-5 shrink-0 place-items-center rounded-full", value ? "bg-brand text-white" : "ring-1 ring-inset ring-field")}
                  style={value ? { animation: "pop 250ms ease-out" } : undefined}>{value && <Check className="size-3" strokeWidth={3} />}</span>
                <span className={cx("shrink-0", value ? "text-muted" : "text-ink")}>{label}</span>
                {value && <span className="ml-auto min-w-0 truncate text-right font-medium text-strong">{value}</span>}
              </li>
            ))}
          </ul>
        </div>
      </div>
    </section>
  );
}
