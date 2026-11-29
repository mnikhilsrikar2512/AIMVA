import { useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowDownRight, ArrowUpRight, ChevronDown, Lightbulb } from "lucide-react";
import { cx } from "./ui";
import { Tooltip } from "./shadcn/tooltip";

/**
 * Results, read top to bottom (owner 2026-11-29: "it is not systematic and is not showing itself as a result"):
 *   1. one sentence that answers "how did it go?",
 *   2. four numbers, each with the same time range and a change against the days before,
 *   3. the journey in one fixed order (ad seen, clicked, lead, got a reply, called, booked or bought),
 *   4. what that means and what to do, in plain words,
 * and everything else (campaigns, products, budgets, charts, pages) folded away under Details.
 * Numbers come from /api/command/overview's `funnel`, so they all cover the same days.
 */

const inr = (v) => {
  if (v === null || v === undefined) return "—";
  const n = Number(v);
  if (n >= 1e7) return `₹${(n / 1e7).toFixed(n >= 1e8 ? 0 : 1)} Cr`;
  if (n >= 1e5) return `₹${(n / 1e5).toFixed(n >= 1e6 ? 0 : 1)} L`;
  return `₹${n.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
};
const num = (v) => Number(v || 0).toLocaleString("en-IN");
const plural = (n, one, many = `${one}s`) => `${num(n)} ${n === 1 ? one : many}`;
const day = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
const change = (now, before) => (before ? Math.round(((now - before) / before) * 100) : null);

/** "Last 30 days" plus the exact dates, so nobody has to guess what a number covers. */
export function rangeLabel(f) {
  return `Last ${f.days} days`;
}

export function Headline({ f, project }) {
  const bits = [plural(f.leads, "lead")];
  if (f.leads) bits.push(`${num(f.booked)} booked or bought`);
  if (f.spend) bits.push(`${inr(f.spend)} spent`);
  if (f.spend && f.per_booking) bits.push(`${inr(f.per_booking)} per customer`);
  else if (f.spend && f.per_lead) bits.push(`${inr(f.per_lead)} per lead`);
  return (
    <div>
      <p className="text-xs font-semibold uppercase tracking-wider text-faint">{project && <span>{project} · </span>}{rangeLabel(f)} · {day(f.since)} to {day(f.until)}</p>
      <h2 className="mt-1.5 font-display text-2xl font-bold leading-snug text-strong sm:text-3xl">
        {f.leads ? <>{bits.join(", ")}.</> : <>No leads in these {f.days} days{f.spend ? `, ${inr(f.spend)} spent` : ""}.</>}
      </h2>
      {f.revenue > 0 && <p className="mt-1 text-sm text-muted">Sales marked as won from these leads: <b className="font-semibold text-strong">{inr(f.revenue)}</b></p>}
    </div>
  );
}

function Delta({ now, before, invert, days }) {
  const v = change(now, before);
  if (v === null) return <span className="text-xs text-faint">{now ? `none in the ${days} days before` : `none before either`}</span>;
  if (v === 0) return <span className="text-xs text-faint">same as the {days} days before</span>;
  const up = v > 0;
  const good = invert ? !up : up;
  const I = up ? ArrowUpRight : ArrowDownRight;
  return (
    <span className={cx("inline-flex items-center gap-0.5 text-xs font-semibold tabular-nums", good ? "text-brand" : "text-danger")}>
      <I className="size-3.5" aria-hidden />{Math.abs(v)}%<span className="ml-1 font-normal text-faint">vs {days} days before</span>
    </span>
  );
}

export function KeyNumbers({ f }) {
  const p = f.prev;
  const items = [
    { label: "Leads", value: num(f.leads), d: <Delta now={f.leads} before={p.leads} days={f.days} />, tip: "People who sent their details in these days." },
    { label: "Booked or bought", value: num(f.booked), d: <Delta now={f.booked} before={p.booked} days={f.days} />, tip: "Of those leads, how many booked a visit or were marked as a sale." },
  ];
  if (f.has_ads) {
    items.push({ label: "Spent on ads", value: f.spend_tracked ? inr(f.spend) : "Not tracked", d: f.spend_tracked ? <Delta now={f.spend} before={p.spend} invert days={f.days} /> : <span className="text-xs text-faint">connect your ad account</span>, tip: "Ad money spent in these days." });
    items.push(f.per_booking
      ? { label: "Cost per customer", value: inr(f.per_booking), d: p.per_booking ? <Delta now={f.per_booking} before={p.per_booking} invert days={f.days} /> : <span className="text-xs text-faint">first customers in this range</span>, tip: "Ad spend divided by leads who booked or bought." }
      : { label: "Cost per lead", value: inr(f.per_lead), d: <span className="text-xs text-faint">{f.leads ? "no bookings yet to divide by" : "no leads yet"}</span>, tip: "Ad spend divided by leads. Shows cost per customer once someone books or buys." });
  }
  return (
    <dl className={cx("grid grid-cols-2 gap-y-4 border-y border-line py-4", items.length === 4 ? "lg:grid-cols-4 lg:divide-x lg:divide-line" : "sm:grid-cols-2 sm:divide-x sm:divide-line")}>
      {items.map((it) => (
        <div key={it.label} className="min-w-0 px-1 sm:px-5 first:sm:pl-0">
          <Tooltip content={it.tip}><dt tabIndex={0} className="inline-block cursor-help text-xs font-semibold text-muted">{it.label}</dt></Tooltip>
          <dd className="mt-1 truncate font-display text-2xl font-semibold leading-none tracking-tight text-strong tabular-nums">{it.value}</dd>
          <dd className="mt-1.5 min-h-4">{it.d}</dd>
        </div>
      ))}
    </dl>
  );
}

/** The fixed order every business reads the same way. Lead steps are bars against the leads you got. */
export function Journey({ f }) {
  const steps = [
    { label: "Got a reply", n: f.replied, tip: "A WhatsApp message went out, someone called, or you moved the lead on yourself." },
    { label: "Called", n: f.called, tip: "A call with the lead happened (not counting failed calls)." },
    { label: "Booked or bought", n: f.booked, tip: "Booked a visit, or you marked the lead as a sale." },
  ];
  const ctr = f.seen && f.clicked !== null ? (f.clicked / f.seen) * 100 : null;
  return (
    <section aria-labelledby="journey-h">
      <h3 id="journey-h" className="text-sm font-semibold text-strong">What happened to them</h3>
      {f.has_ads && (
        <p className="mt-2 text-sm text-muted">
          {f.seen !== null ? <><b className="font-semibold text-strong">{num(f.seen)}</b> saw your ads</> : "Ad views not tracked"}
          <span className="mx-1.5 text-faint" aria-hidden>→</span>
          {f.clicked !== null ? <><b className="font-semibold text-strong">{num(f.clicked)}</b> clicked{ctr !== null ? ` (${ctr < 1 ? ctr.toFixed(1) : Math.round(ctr)}%)` : ""}</> : "clicks not tracked"}
          <span className="mx-1.5 text-faint" aria-hidden>→</span>
          <b className="font-semibold text-strong">{num(f.leads)}</b> became leads
        </p>
      )}
      <ol className="mt-3 space-y-2.5">
        <Step label="Leads" n={f.leads} of={f.leads} tip="Everyone who sent their details in these days." first />
        {steps.map((s) => <Step key={s.label} {...s} of={f.leads} />)}
      </ol>
    </section>
  );
}

function Step({ label, n, of, tip, first }) {
  const w = of ? Math.max(n ? 3 : 0, Math.round((n / of) * 100)) : 0;
  return (
    <li className="grid grid-cols-[7.5rem_minmax(0,1fr)_4.5rem] items-center gap-3 text-sm sm:grid-cols-[9rem_minmax(0,1fr)_6rem]">
      <Tooltip content={tip}><span tabIndex={0} className="cursor-help truncate text-ink">{label}</span></Tooltip>
      <span className="h-2 overflow-hidden rounded-full bg-ink/[0.06]" aria-hidden>
        <motion.span className={cx("block h-full rounded-full", first ? "bg-strong/70" : "bg-brand")} initial={{ width: 0 }} animate={{ width: `${w}%` }}
          transition={{ type: "spring", stiffness: 140, damping: 24 }} />
      </span>
      <span className="text-right tabular-nums"><b className="font-semibold text-strong">{num(n)}</b>{!first && of ? <span className="text-faint"> of {num(of)}</span> : null}</span>
    </li>
  );
}

export function Reading({ items, recs, onForYou }) {
  if (!items?.length) return null;
  return (
    <section aria-labelledby="reading-h">
      <h3 id="reading-h" className="flex items-center gap-2 text-sm font-semibold text-strong"><Lightbulb className="size-4 text-warm" aria-hidden />What this means</h3>
      <ol className="mt-2.5 space-y-2">
        {items.map((t, i) => (
          <li key={i} className="flex gap-2.5 text-sm text-ink"><span className="mt-0.5 grid size-5 shrink-0 place-items-center rounded-full bg-warm/15 text-xs font-bold text-warm">{i + 1}</span>{t}</li>
        ))}
      </ol>
      {recs > 0 && (
        <button type="button" onClick={onForYou} className="mt-3 text-sm font-semibold text-brand hover:underline">
          {recs} more step{recs === 1 ? "" : "s"} for your campaigns, ranked by impact →
        </button>
      )}
    </section>
  );
}

/** One folded row of detail. Closed by default, so the page opens on the answer, not on tables. */
export function Detail({ id, title, summary, open, onToggle, children }) {
  return (
    <section id={id} className="scroll-mt-6 border-b border-line last:border-0">
      <button type="button" onClick={onToggle} aria-expanded={open} aria-controls={`${id}-body`}
        className="flex w-full items-center gap-3 py-3.5 text-left">
        <span className="flex-1 font-semibold text-strong">{title}</span>
        {summary && <span className="hidden truncate text-sm text-muted sm:block">{summary}</span>}
        <ChevronDown className={cx("size-4 shrink-0 text-faint transition-transform", open && "rotate-180")} aria-hidden />
      </button>
      {summary && !open && <p className="-mt-2 pb-3 text-xs text-muted sm:hidden">{summary}</p>}
      <AnimatePresence initial={false}>
        {open && (
          <motion.div id={`${id}-body`} initial={{ height: 0, opacity: 0 }} animate={{ height: "auto", opacity: 1 }} exit={{ height: 0, opacity: 0 }}
            transition={{ duration: 0.2 }} className="overflow-hidden">
            <div className="pb-6 pt-1">{children}</div>
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}

export function useDetails(initial = []) {
  const [open, setOpen] = useState(() => new Set(initial));
  const toggle = (k) => setOpen((s) => { const n = new Set(s); n.has(k) ? n.delete(k) : n.add(k); return n; });
  const show = (k) => setOpen((s) => new Set(s).add(k));
  return { open, toggle, show };
}
