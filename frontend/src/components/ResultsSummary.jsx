import { useState } from "react";
import { Link } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowDownRight, ArrowUpRight, ChevronDown, Lightbulb } from "lucide-react";
import { cx } from "./ui";
import { Tooltip } from "./shadcn/tooltip";
import { LEAD_TONE, LOST_WHY, TONE, deltaTone } from "../lib/tone";
import { tr } from "../lib/i18n";

/**
 * Results, read top to bottom (owner 2026-11-29: "it is not systematic and is not showing itself as a result"):
 *   1. one message that answers "how did it go?", with the change against the days before,
 *   2. the one thing to do next, with its button,
 *   3. the money: spent, sales, cost per customer,
 *   4. each ad with its leads and verdict, and what happened to the leads, in one fixed order,
 * and everything else (every number on one board, or products, budgets, charts, pages) one tap away (owner 2026-12-23).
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
  // One message. The amounts (spend, sales, cost per customer) live once, in the numbers below (owner 2026-11-29: "too much").
  const v = change(f.leads, f.prev.leads);
  return (
    <div>
      <p className="text-xs font-semibold uppercase tracking-wider text-muted">{project && <span>{project} · </span>}{rangeLabel(f)}<span className="hidden sm:inline"> · {day(f.since)} to {day(f.until)}</span></p>
      <h2 className="mt-1.5 font-display text-xl font-bold leading-snug text-strong sm:text-3xl">
        {f.leads ? <>{plural(f.leads, "person", "people")} asked, {num(f.booked)} of them booked or bought.</> : <>No leads in these {f.days} days.</>}
      </h2>
      {f.leads > 0 && v !== null && (
        <p className="mt-1.5 text-sm text-ink">{v === 0 ? <>The same as the {f.days} days before.</>
          : <><b className={cx("font-semibold", TONE[deltaTone(v, "up")].text)}>{Math.abs(v)}% {v > 0 ? "more" : "fewer"} people</b> than the {f.days} days before, when {num(f.prev.leads)} asked.</>}</p>
      )}
      {f.junk > 0 && <p className="mt-1.5 text-sm text-muted"><Link to="/app/leads?colour=red" className="font-semibold text-ink underline underline-offset-2 hover:text-strong">{plural(f.junk, "fake lead")}</Link> left out of these numbers.</p>}
    </div>
  );
}

/** The one thing to do next, with the button that opens the place where it is done. */
export function NextStep({ next }) {
  if (!next?.text) return null;
  return (
    <section aria-labelledby="next-h" className="flex flex-col gap-3 rounded-2xl border border-line border-l-4 border-l-brand bg-surface p-4 sm:flex-row sm:items-center sm:justify-between sm:gap-6">
      <div className="min-w-0">
        <h3 id="next-h" className="text-xs font-semibold text-muted">{next.to ? "Do this next" : "All good"}</h3>
        <p className="mt-0.5 text-body-lg font-medium text-strong">{next.text}</p>
      </div>
      {next.to && <Link to={next.to} className="btn-accent shrink-0 self-start sm:self-center">{next.label}</Link>}
    </section>
  );
}

export function Delta({ now, before, invert, days }) {
  const v = change(now, before);
  const t = TONE[deltaTone(v, invert ? "down" : "up")];  // green better, red worse, yellow about the same or nothing before
  if (v === null) return <span className="text-xs text-muted">none before</span>;
  if (v === 0) return <span className="text-xs text-muted">same as before</span>;
  const up = v > 0;
  const I = up ? ArrowUpRight : ArrowDownRight;
  return (
    <span className={cx("inline-flex items-center gap-0.5 text-xs font-semibold tabular-nums", t.text)}>
      <I className="size-3.5" aria-hidden />{Math.abs(v)}%<span className="ml-1 hidden font-normal text-muted sm:inline">vs the {days} days before</span>
    </span>
  );
}

export function KeyNumbers({ f }) {
  const p = f.prev;
  // Only the money. Leads and bookings are already in the headline and in the journey below (owner: "too much").
  const items = [];
  const sales = f.revenue > 0 && { label: "Sales", value: inr(f.revenue), d: <span className="text-xs text-muted">from {plural(f.won, "customer")}{f.won_earlier > 0 ? (f.won_earlier === f.won ? " who asked earlier" : `, ${num(f.won_earlier)} asked earlier`) : ""}{f.spend > 0 && f.ad_won < f.won ? `, ${f.ad_won || "none"} from these ads` : ""}</span>, tip: "Sales you marked as won in these days." };
  if (!f.has_ads && sales) items.push(sales);
  if (f.has_ads) {
    items.push({ label: "Spent on ads", value: f.spend_tracked ? inr(f.spend) : "Not tracked", d: f.spend_tracked ? <Delta now={f.spend} before={p.spend} invert days={f.days} /> : <span className="text-xs text-muted">connect ads</span>, tip: "Ad money spent in these days." });
    if (sales) items.push(sales);
    items.push(f.per_booking
      ? { label: "Cost per customer", value: inr(f.per_booking), d: p.per_booking ? <Delta now={f.per_booking} before={p.per_booking} invert days={f.days} /> : <span className="text-xs text-muted">none before</span>, tip: "Ad spend divided by leads who booked or bought." }
      : { label: "Cost per lead", value: inr(f.per_lead), d: <span className="text-xs text-muted">{f.ad_leads ? "none booked yet" : "none from these ads yet"}</span>, tip: "Ad spend divided by the real leads your ads brought. Shows cost per customer once someone books or buys." });
  }
  if (!items.length) return null;
  return (
    <dl className={cx("grid items-start gap-x-3 border-y border-line py-4 sm:divide-x sm:divide-line", items.length > 2 ? "grid-cols-3" : "grid-cols-2")}>
      {items.map((it) => (
        <div key={it.label} className="min-w-0 px-1 sm:px-5 first:sm:pl-0">
          <Tooltip content={it.tip}><dt tabIndex={0} className="inline-block cursor-help text-xs font-semibold text-muted">{it.label}</dt></Tooltip>
          <dd className="mt-1 truncate font-display text-title font-semibold leading-none sm:text-2xl tracking-tight text-strong tabular-nums">{it.value}</dd>
          <dd className="mt-1.5 flex min-h-5 items-center">{it.d}</dd>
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
  const noAd = f.leads - f.ad_leads - f.other_ads;
  const others = [f.other_ads > 0 && `${num(f.other_ads)} came from other ads`, noAd > 0 && `${num(noAd)} came without an ad`].filter(Boolean).join(", ");
  const ctr = f.seen && f.clicked !== null ? (f.clicked / f.seen) * 100 : null;
  return (
    <section aria-labelledby="journey-h">
      <h3 id="journey-h" className="text-sm font-semibold text-strong">What happened to the leads</h3>
      {f.has_ads && (
        <p className="mt-2 text-sm text-muted">
          {f.seen !== null ? <><b className="font-semibold text-strong">{num(f.seen)}</b> saw your ads</> : "Ad views not tracked"}
          <span className="mx-1.5 text-muted" aria-hidden>→</span>
          {f.clicked !== null ? <><b className="font-semibold text-strong">{num(f.clicked)}</b> clicked{ctr !== null ? ` (${ctr < 1 ? ctr.toFixed(1) : Math.round(ctr)}%)` : ""}</> : "clicks not tracked"}
          <span className="mx-1.5 text-muted" aria-hidden>→</span>
          <b className="font-semibold text-strong">{num(f.ad_leads)}</b> became leads{others ? `. ${others}.` : ""}
        </p>
      )}
      <ol className="mt-3 space-y-2.5">
        <Step label="Leads" n={f.leads} of={f.leads} tip="Everyone who sent their details in these days. Fake leads are left out." first />
        <Colours of={f.colours} leads={f.leads} lost={f.lost_why} />
        {steps.map((s) => <Step key={s.label} {...s} of={f.leads} />)}
      </ol>
      {Object.keys(f.coupons || {}).length > 0 && (
        <p className="mt-3 text-sm text-muted">{tr("Coupons used:")} {Object.entries(f.coupons).map(([c, n]) => `${c} ${n === 1 ? tr("once") : tr("{n} times", { n: num(n) })}`).join(", ")}</p>
      )}
    </section>
  );
}

/** Where those leads stand, in the colours of the Leads page. Each opens its list there. */
function Colours({ of, leads, lost = {} }) {
  const why = Object.entries(lost).map(([r, n]) => `${LOST_WHY[r].toLowerCase()} ${num(n)}`).join(", ");
  const gone = leads - Object.values(of).reduce((a, n) => a + n, 0);
  return (
    <li className="flex flex-wrap gap-2 pb-1">
      {Object.entries(of).map(([c, n]) => (
        <Link key={c} to={`/app/leads?colour=${c}`} className="inline-flex min-h-9 items-center gap-2 rounded-full border border-line px-3 text-sm text-ink hover:border-line-strong">
          <span className={cx("size-2.5 rounded-full", LEAD_TONE[c].dot)} aria-hidden />{LEAD_TONE[c].word} <b className="font-semibold tabular-nums text-strong">{num(n)}</b>
        </Link>
      ))}
      {gone > 0 && <span className="self-center px-1 text-sm text-muted">{num(gone)} lost or opted out{why ? `: ${why}` : ""}</span>}
    </li>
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
      <span className="text-right tabular-nums"><b className="font-semibold text-strong">{num(n)}</b>{!first && of ? <span className="text-muted"> of {num(of)}</span> : null}</span>
    </li>
  );
}

export function Reading({ title = "What this means", items, recs, onForYou }) {
  if (!items?.length) return null;
  return (
    <section aria-labelledby="reading-h">
      <h3 id="reading-h" className="flex items-center gap-2 text-sm font-semibold text-strong"><Lightbulb className="size-4 text-warm" aria-hidden />{title}</h3>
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
        <ChevronDown className={cx("size-4 shrink-0 text-muted transition-transform", open && "rotate-180")} aria-hidden />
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
