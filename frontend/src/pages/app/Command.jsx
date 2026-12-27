import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useUrlState } from "../../lib/nav";
import { CampaignFocus } from "../../components/CampaignFocus";
import { AnimatePresence, motion } from "framer-motion";
import {
  ArrowDownRight, ArrowUpRight, Check, ChevronDown, ChevronRight, Copy, ExternalLink, Globe,
  Megaphone, MoreHorizontal, Package, Pause, Pencil, Play, Plus, Search, Trash2,
} from "lucide-react";
import { AnalyticsCharts } from "./Analytics";
import { LeadsChart } from "../../components/LeadsChart";
import { Facebook, Linkedin } from "../../lib/brandIcons";
import { toast } from "sonner";
import { Button, Card, Chip, Empty, Field, Modal, PageHeader, Spinner, Tabs, cx, IconButton } from "../../components/ui";
import { LoadError } from "../../components/LoadError";
import { AgentSwitch } from "../../components/Agents";
import { DownloadMenu } from "../../components/DownloadMenu";
import { useAuth } from "../../lib/auth";
import { adPlatformOn } from "../../lib/modules";
import { del, patch, post, put } from "../../lib/api";
import { timeAgo, useAction, useApi, useFit, useMedia } from "../../lib/hooks";
import { CountUp, Meter, Sparkline, rise, stagger } from "../../components/Motion";
import { TONE, deltaTone, productTarget, targetTone } from "../../lib/tone";
import { Delta as RDelta, Detail, Headline, Journey, KeyNumbers, NextStep, Reading, useDetails } from "../../components/ResultsSummary";

/* ---- formatting & vocabulary --------------------------------------------------------------------------- */
const inr = (v, d = 0) => (v === null || v === undefined ? "—" : `₹${Number(v).toLocaleString("en-IN", { maximumFractionDigits: d })}`);
const compact = (v) => {
  if (v === null || v === undefined) return "—";
  const n = Number(v);
  if (n >= 1e7) return `₹${(n / 1e7).toFixed(n >= 1e8 ? 0 : 1)} Cr`;
  if (n >= 1e5) return `₹${(n / 1e5).toFixed(n >= 1e6 ? 0 : 1)} L`;
  return inr(n);
};
const times = (v) => (v === null || v === undefined ? "—" : `${v >= 10 ? Math.round(v) : v.toFixed(1)}×`);
const pct = (v) => (v === null || v === undefined ? "—" : `${Number(v).toFixed(1)}%`);
const PLATFORM = { meta: [Facebook, "Meta"], google: [Search, "Google"], linkedin: [Linkedin, "LinkedIn"], other: [Megaphone, "Offline / other"] };
const HEALTH = {
  // Green = making money, red = losing it, yellow = neither (owner 2026-12-04; lib/tone.js).
  great: ["green", "Cheap leads"], ok: ["amber", "On target"], attention: ["rose", "Needs attention"], learning: ["amber", "Learning"],
  no_data: ["amber", "No results yet"], paused: ["amber", "Paused"], draft: ["amber", "Draft"], untracked: ["amber", "Leads not tracked"],
};
const SORTS = [["period_spend", "Spend"], ["leads", "Leads"], ["cpl", "Cost per lead"], ["ctr", "Click rate"], ["name", "Name"]];

function Delta({ value, invert }) {
  if (value === null || value === undefined) return null;
  const up = value >= 0;
  const I = up ? ArrowUpRight : ArrowDownRight;
  return <span className={cx("inline-flex items-center gap-0.5 text-xs font-semibold tabular-nums", TONE[deltaTone(value, invert ? "down" : "up")].text)}><I className="size-3.5" />{Math.abs(value)}%</span>;
}

function Section({ id, sub, actions, children, className }) {
  // Inside a Details row, which already carries the title: only the hint and the actions are shown here.
  return (
    <section id={id} className={cx("scroll-mt-6", className)}>
      <div className="mb-3 flex flex-wrap items-end justify-between gap-3">
        <div>{sub && <p className="text-sm text-muted">{sub}</p>}</div>
        {actions}
      </div>
      {children}
    </section>
  );
}

/* ---- details: week ahead, pacing, decisions ------------------------------------------------------- */
function WeekAhead({ plan, typical }) {
  const rows = [["Leads", plan.leads_next_7, (v) => (v === 0 ? "0" : v < 1 ? "Under 1" : String(Math.round(v)))], ["Spend", plan.spend_next_7, (v) => (v >= 1e4 && v < 1e5 ? `₹${(v / 1e3).toFixed(1)}k` : compact(v))]  /* three columns: ₹11,520 would be cut off */, ["Per lead", plan.cpl_next_7, (v) => (v && plan.leads_next_7 ? inr(v) : "—")]];
  return (
    <Card className="p-5">
      <h2 className="font-semibold text-strong">Next 7 days</h2>
      <p className="text-xs text-muted">At the current pace{plan.planned_budget_7 ? ` · budgets allow ${compact(plan.planned_budget_7)}` : ""}</p>
      <div className="mt-4 grid grid-cols-3 gap-2">
        {rows.map(([label, v, fmt]) => (
          <div key={label} className="min-w-0">
            <p className="text-xs font-medium text-muted">{label}</p>
            <p className="truncate font-display text-xl font-bold text-strong"><CountUp value={v} format={fmt} /></p>
          </div>
        ))}
      </div>
      {typical && <p className="mt-2 text-xs text-muted">Typical cost per lead across campaigns: {inr(typical)}</p>}
    </Card>
  );
}

function Pacing({ products }) {
  const rows = products.filter((p) => p.monthly_budget > 0);
  return (
    <Card className="p-5">
      <h2 className="font-semibold text-strong">Budget this month</h2>
      {rows.length === 0 ? <p className="mt-2 text-sm text-muted">Set a monthly budget on a product to track pacing.</p> : (
        <ul className="mt-3 space-y-4">
          {rows.map((p) => {
            const over = p.month_projection > p.monthly_budget * 1.15;
            const proj = Math.min(100, (p.month_projection / p.monthly_budget) * 100);
            return (
              <li key={p.id}>
                <div className="flex justify-between gap-2 text-sm"><span className="truncate text-ink">{p.name}</span><span className="shrink-0 font-semibold text-strong">{compact(p.month_spend)}</span></div>
                <div className="relative mt-1.5 h-2 rounded-full bg-ink/[0.06]">
                  <motion.div className={cx("h-full rounded-full", over ? "bg-danger" : "bg-brand")} initial={{ width: 0 }}
                    animate={{ width: `${Math.min(100, (p.month_spend / p.monthly_budget) * 100)}%` }} transition={{ type: "spring", stiffness: 160, damping: 26 }} />
                  {/* projected month-end spend */}
                  <span className={cx("absolute -top-1 h-4 w-0.5 rounded-full", over ? "bg-danger" : "bg-strong/40")} style={{ left: `calc(${proj}% - 1px)` }} title="Projected month end" />
                </div>
                <p className={cx("mt-1 text-xs", over ? "font-semibold text-danger" : "text-muted")}>
                  of {compact(p.monthly_budget)} · on pace for {compact(p.month_projection)}
                </p>
              </li>
            );
          })}
        </ul>
      )}
    </Card>
  );
}

function Decisions({ items }) {
  const [all, setAll] = useState(false);
  if (!items.length) return null;
  const shown = all ? items : items.slice(0, 4);
  return (
    <Card className="p-5">
      <h2 className="mb-3 font-semibold text-strong">Recent decisions</h2>
      <ol className="relative space-y-3 border-l border-line pl-4">
        {shown.map((d) => (
          <li key={d.id} className="relative">
            <span className={cx("absolute -left-[21px] top-1.5 size-2.5 rounded-full ring-4 ring-surface", d.decision === "accepted" ? "bg-success" : d.decision === "snoozed" ? "bg-warm" : "bg-surface-2")} />
            <p className="text-sm leading-snug text-strong">{d.title}</p>
            <p className="text-xs text-muted"><span className="capitalize">{d.decision}</span>{d.result ? ` · ${d.result}` : ""} · {timeAgo(d.at)}</p>
          </li>
        ))}
      </ol>
      {items.length > 4 && <button className="mt-3 text-xs font-semibold text-brand hover:underline" onClick={() => setAll((a) => !a)}>{all ? "Show fewer" : `Show all ${items.length}`}</button>}
    </Card>
  );
}

/* ---- 3. products ---------------------------------------------------------------------------------------- */
function Metric({ label, value, hint, className }) {
  return (
    <div className={cx("min-w-0", className)}>
      <p className="truncate text-xs font-medium text-muted">{label}</p>
      <div className="truncate text-sm font-semibold text-strong">{value}</div>
      {hint}
    </div>
  );
}

function ProductCard({ p, selected, onSelect, onEdit }) {
  const attention = p.campaigns.filter((c) => c.health === "attention").length;
  const active = p.campaigns.filter((c) => c.status === "active").length;
  const trend = useMemo(() => {
    const days = p.campaigns[0]?.trend?.map((t) => t.day) || [];
    return days.map((d) => p.campaigns.reduce((n, c) => n + (c.trend.find((t) => t.day === d)?.leads || 0), 0));
  }, [p.campaigns]);
  return (
    <motion.div variants={rise} id={`product-${p.id}`} whileHover={{ y: -3 }} transition={{ type: "spring", stiffness: 300, damping: 24 }}
      className={cx("card relative flex scroll-mt-6 flex-col p-5 transition-shadow hover:shadow-[var(--shadow-lift)]", selected && "ring-2 ring-brand/60")}>
      <div className="flex items-start gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-2xl bg-surface-2 text-strong"><Package className="size-5" /></span>
        <div className="min-w-0 flex-1">
          <p className="truncate font-bold text-strong" title={p.name}>{p.name}</p>
          <p className="truncate text-xs text-muted">{p.kind}{p.price ? ` · ${compact(p.price)}` : ""} · {active} live campaign{active === 1 ? "" : "s"}</p>
        </div>
        <button className="grid size-8 shrink-0 place-items-center rounded-full text-muted hover:bg-ink/[0.05] hover:text-strong" onClick={() => onEdit(p)} aria-label={`Edit ${p.name}`}><Pencil className="size-3.5" /></button>
      </div>
      <div className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3">
        <Metric label="Spend" value={compact(p.spend)} />
        <Metric label="Leads" value={<span className="flex flex-wrap items-center gap-x-1.5">{p.leads}<Delta value={p.leads_change} /></span>} />
        <Metric label={p.target_cpl ? `Per lead · target ${inr(p.target_cpl)}` : "Per lead"} value={inr(p.cpl)}
          hint={p.target_cpl ? <Meter value={p.cpl || 0} max={p.target_cpl} invert className="mt-1" /> : null} />
        <Metric label="Back per ₹1 spent" value={p.roas ? <span className="text-brand">{times(p.roas)}</span> : p.won ? `${p.won} won` : "—"} />
      </div>
      <div className="mt-3"><Sparkline points={trend} height={30} /></div>
      <div className="mt-auto flex items-center justify-between gap-2 pt-3">
        {attention > 0 ? <Chip tone="danger">{attention} need{attention === 1 ? "s" : ""} attention</Chip> : <Chip tone="success">All on track</Chip>}
        <button className="inline-flex items-center gap-1 text-xs font-semibold text-brand hover:underline" onClick={() => onSelect(p.id)}>
          {selected ? "Show all campaigns" : "View campaigns"} <ChevronDown className="size-3.5" />
        </button>
      </div>
    </motion.div>
  );
}

/* ---- 4. campaigns --------------------------------------------------------------------------------------- */
function MoreMenu({ c, products, page, onChanged }) {
  const [open, setOpen] = useState(false);
  const ref = useRef(null);
  useEffect(() => {
    if (!open) return;
    const close = (e) => { if (!ref.current?.contains(e.target)) setOpen(false); };
    document.addEventListener("mousedown", close);
    return () => document.removeEventListener("mousedown", close);
  }, [open]);
  const tracking = page?.published ? `${page.url}?aimva_c=${c.id}` : null;
  const linkTo = async (pid) => {
    try { await post("/api/products/link", { kind: "campaign", id: c.id, product_id: pid }); toast.success(pid ? "Linked" : "Unlinked"); onChanged(); } catch (e) { toast.error(e.message); }
    setOpen(false);
  };
  return (
    <div className="relative" ref={ref}>
      <button className="grid size-8 place-items-center rounded-full text-muted hover:bg-ink/[0.05] hover:text-strong" onClick={() => setOpen((o) => !o)} aria-label="More actions" aria-expanded={open}>
        <MoreHorizontal className="size-4" />
      </button>
      <AnimatePresence>
        {open && (
          <motion.div initial={{ opacity: 0, y: -4, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: -4, scale: 0.97 }} transition={{ duration: 0.15 }}
            className="absolute right-0 z-30 mt-1 w-64 overflow-hidden rounded-2xl bg-surface p-1.5 text-sm shadow-[var(--shadow-lift)] ring-1 ring-line">
            <button disabled={!tracking} className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-left hover:bg-ink/[0.04] disabled:opacity-50"
              onClick={() => { navigator.clipboard?.writeText(tracking); toast.success("Tracking link copied. Use it as the ad's destination URL."); setOpen(false); }}>
              <Copy className="size-4 shrink-0 text-muted" /> {tracking ? "Copy tracking link" : "Tracking link (publish its page first)"}
            </button>
            <p className="px-3 pb-1 pt-2 text-xs font-semibold uppercase tracking-wider text-muted">Product</p>
            {products.map((p) => (
              <button key={p.id} className="flex w-full items-center gap-2 rounded-xl px-3 py-1.5 text-left hover:bg-ink/[0.04]" onClick={() => linkTo(p.id)}>
                <span className="size-4 shrink-0">{c.product_id === p.id && <Check className="size-4 text-brand" />}</span><span className="truncate">{p.name}</span>
              </button>
            ))}
            {c.product_id && <button className="flex w-full items-center gap-2 rounded-xl px-3 py-1.5 text-left text-muted hover:bg-ink/[0.04]" onClick={() => linkTo(null)}><span className="size-4" />No product</button>}
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function BudgetCell({ c, onSave }) {
  const [edit, setEdit] = useState(null);
  if (edit === null) {
    return <button className="inline-flex items-center gap-1 rounded-lg px-1 py-0.5 tabular-nums hover:bg-ink/[0.05]" onClick={() => setEdit(String(c.daily_budget))} title="Edit daily budget">{inr(c.daily_budget)}<Pencil className="size-3 text-muted" /></button>;
  }
  const save = () => { const v = Number(edit); if (!Number.isNaN(v) && v >= 0 && v !== c.daily_budget) onSave(v); setEdit(null); };
  return <input className="input h-8 w-24 px-2 text-xs" type="number" min="0" value={edit} autoFocus onChange={(e) => setEdit(e.target.value)} onBlur={save}
    onKeyDown={(e) => { if (e.key === "Enter") save(); if (e.key === "Escape") setEdit(null); }} aria-label="Daily budget" />;
}

function CampaignActions({ c, products, page, onChanged, onResults }) {
  const [busy, run] = useAction();
  const toggle = () => run(async () => { await patch(`/api/campaigns/${c.id}`, { status: c.status === "active" ? "paused" : "active" }); onChanged(); },
    c.status === "active" ? "Paused" : "Marked active");
  return (
    <div className="flex items-center justify-end gap-0.5">
      {c.status !== "draft" && (
        <button className="grid size-8 place-items-center rounded-full text-muted hover:bg-ink/[0.05] hover:text-strong disabled:opacity-40" onClick={toggle} disabled={busy}
          aria-label={c.status === "active" ? "Pause" : "Resume"} title={c.status === "active" ? "Pause" : "Resume"}>
          {busy ? <Spinner className="size-3.5" /> : c.status === "active" ? <Pause className="size-3.5" /> : <Play className="size-3.5" />}
        </button>
      )}
      <Button size="sm" variant="ghost" onClick={() => onResults(c)}>Results</Button>
      <MoreMenu c={c} products={products} page={page} onChanged={onChanged} />
    </div>
  );
}

function Campaigns({ campaigns, products, pages, filter, setFilter, onChanged, onResults, onAdd }) {
  const [health, setHealth] = useState("all");
  const [sort, setSort] = useState("period_spend");
  const pageFor = (c) => pages.find((p) => p.product_id && p.product_id === c.product_id && p.published) || null;
  const saveBudget = async (c, v) => {
    try { await patch(`/api/campaigns/${c.id}`, { daily_budget: v }); toast.success("Budget updated"); onChanged(); } catch (e) { toast.error(e.message); }
  };
  const rows = campaigns
    .filter((c) => filter === "all" || (filter === "none" ? !c.product_id : c.product_id === filter))
    .filter((c) => health === "all" || (health === "attention" ? ["attention", "untracked"].includes(c.health) : health === "off" ? ["paused", "draft"].includes(c.status) : c.health === health))
    .sort((a, b) => (sort === "name" ? a.name.localeCompare(b.name) : sort === "cpl" ? (a.cpl ?? Infinity) - (b.cpl ?? Infinity) : (b[sort] ?? -1) - (a[sort] ?? -1)));
  const healthCounts = {
    attention: campaigns.filter((c) => ["attention", "untracked"].includes(c.health)).length,
    great: campaigns.filter((c) => c.health === "great").length,
    off: campaigns.filter((c) => ["paused", "draft"].includes(c.status)).length,
  };
  return (
    <Section sub="Every campaign across products. Click a budget to change it."
      actions={<Button size="sm" onClick={onAdd}><Plus className="size-3.5" /> Add campaign</Button>}>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <select className="input h-9 w-auto pr-8 text-sm" value={filter} onChange={(e) => setFilter(e.target.value === "all" || e.target.value === "none" ? e.target.value : Number(e.target.value))} aria-label="Product">
          <option value="all">All products</option>
          {products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
          <option value="none">Not linked to a product</option>
        </select>
        <div className="flex flex-wrap gap-1">
          {[["all", "All"], ["attention", `Needs attention ${healthCounts.attention}`], ["great", `Cheap leads ${healthCounts.great}`], ["off", `Paused & drafts ${healthCounts.off}`]].map(([v, l]) => (
            <button key={v} onClick={() => setHealth(v)} className={cx("rounded-full px-3 py-1.5 text-xs font-semibold transition", health === v ? "bg-strong text-white" : "bg-surface-2 text-muted hover:text-strong")}>{l}</button>
          ))}
        </div>
        <label className="ml-auto flex items-center gap-2 text-xs text-muted">Sort
          <select className="input h-9 w-auto pr-8 text-sm" value={sort} onChange={(e) => setSort(e.target.value)}>{SORTS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
        </label>
      </div>
      {rows.length === 0 ? <Card><p className="text-sm text-muted">No campaigns match these filters.</p></Card> : (
        <>
          {/* Wide screens: one table, scannable column by column */}
          <div className="card hidden overflow-visible xl:block">
            <table className="w-full table-fixed text-sm">
              <thead className="text-left text-xs font-semibold uppercase tracking-wider text-muted">
                <tr className="border-b border-line">
                  <th className="px-4 py-3">Campaign</th><th className="w-[104px] px-3 py-3 text-right">Budget / day</th>
                  <th className="w-[92px] px-3 py-3 text-right">Spend</th><th className="w-[76px] px-3 py-3 text-right">Leads</th><th className="w-[104px] px-3 py-3">Per lead</th>
                  <th className="w-[64px] px-3 py-3 text-right" title="Out of 100 people who saw the ad, how many clicked">Click rate</th><th className="w-[84px] px-3 py-3">Leads / day</th><th className="w-[150px] px-3 py-3" />
                </tr>
              </thead>
              <motion.tbody variants={stagger} initial="hidden" animate="show">
                {rows.map((c) => {
                  const [P, plabel] = PLATFORM[c.platform] || PLATFORM.other;
                  const [tone, hlabel] = HEALTH[c.health] || HEALTH.no_data;
                  return (
                    <motion.tr key={c.id} variants={rise} className="border-b border-line align-middle last:border-0 hover:bg-ink/[0.015]">
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-2.5">
                          <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-surface-2 text-ink" title={plabel}><P className="size-4" /></span>
                          <div className="min-w-0"><p className="truncate font-semibold text-strong" title={c.name}>{c.name}</p>
                            <p className="mt-0.5 flex items-center gap-1.5 text-xs text-muted"><Chip tone={tone} className="shrink-0 !px-2 !py-0 text-xs" title={c.health_why || undefined}>{hlabel}</Chip>
                              <span className="truncate">{c.product_name || <span className="text-warm">No product</span>}</span></p>
                            {/* The reason, in words, wherever a campaign is flagged (owner, 2026-11-29). */}
                            {c.health_why && ["attention", "untracked"].includes(c.health) && <p className="mt-0.5 text-xs text-danger">{c.health_why}</p>}</div>
                        </div>
                      </td>
                      <td className="px-3 py-3 text-right"><BudgetCell c={c} onSave={(v) => saveBudget(c, v)} /></td>
                      <td className="px-3 py-3 text-right tabular-nums">{inr(c.period_spend)}</td>
                      <td className="px-3 py-3 text-right tabular-nums"><span className="block font-semibold text-strong">{c.leads}</span><Delta value={c.leads_change} /></td>
                      <td className="px-3 py-3"><span className="tabular-nums">{inr(c.cpl)}</span>{c.target_cpl && c.cpl ? <Meter value={c.cpl} max={c.target_cpl} invert className="mt-1" /> : null}</td>
                      <td className="px-3 py-3 text-right tabular-nums">{pct(c.ctr)}</td>
                      <td className="px-3 py-3"><Sparkline points={c.trend.map((t) => t.leads)} height={24} fill={false} /></td>
                      <td className="px-2 py-3"><CampaignActions c={c} products={products} page={pageFor(c)} onChanged={onChanged} onResults={onResults} /></td>
                    </motion.tr>
                  );
                })}
              </motion.tbody>
            </table>
          </div>
          {/* Narrower screens: one card per campaign */}
          <motion.div variants={stagger} initial="hidden" animate="show" className="grid grid-cols-[minmax(0,1fr)] gap-2 sm:grid-cols-2 xl:hidden">
            {rows.map((c) => {
              const [P] = PLATFORM[c.platform] || PLATFORM.other;
              const [tone, hlabel] = HEALTH[c.health] || HEALTH.no_data;
              return (
                <motion.div key={c.id} variants={rise} className="card p-4">
                  <div className="flex items-start gap-2.5">
                    <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-surface-2"><P className="size-4" /></span>
                    <div className="min-w-0 flex-1"><p className="font-semibold leading-snug text-strong">{c.name}</p><p className="truncate text-xs text-muted">{c.product_name || "No product"}</p></div>
                  </div>
                  <div className="mt-2"><Chip tone={tone}>{hlabel}</Chip></div>
                  <div className="mt-3 grid grid-cols-4 gap-2">
                    <Metric label="Spend" value={compact(c.period_spend)} /><Metric label="Leads" value={c.leads} />
                    <Metric label="Per lead" value={inr(c.cpl)} /><Metric label="Click rate" value={pct(c.ctr)} />
                  </div>
                  <div className="mt-3 flex items-center justify-between gap-2 border-t border-line pt-2">
                    <span className="text-xs text-muted">Budget <BudgetCell c={c} onSave={(v) => saveBudget(c, v)} /></span>
                    <CampaignActions c={c} products={products} page={pageFor(c)} onChanged={onChanged} onResults={onResults} />
                  </div>
                </motion.div>
              );
            })}
          </motion.div>
        </>
      )}
    </Section>
  );
}

/* ---- 5. landing pages ---------------------------------------------------------------------------------- */
function Pages({ pages, products, onChanged }) {
  if (!pages.length) return null;
  const link = async (s, pid) => {
    try { await post("/api/products/link", { kind: "site", id: s.id, product_id: pid }); toast.success("Saved"); onChanged(); } catch (e) { toast.error(e.message); }
  };
  return (
    <Section sub="Link each page to what it sells, so its leads line up. Visits are counted since each page went live.">
      <div className="card divide-y divide-line">
        {pages.map((s) => (
          <div key={s.id} className="flex flex-wrap items-center gap-3 px-4 py-3 text-sm">
            <Globe className="size-4 shrink-0 text-muted" />
            <span className="min-w-0 flex-1"><span className="block truncate font-semibold text-strong">{s.name}</span>
              <span className="text-xs text-muted">{s.published ? "Live" : "Draft"} · {s.visits.toLocaleString("en-IN")} visits</span></span>
            {s.published && <IconButton label="Open the live page" href={s.url} target="_blank" rel="noreferrer"><ExternalLink className="size-4" /></IconButton>}
            <select className="input h-9 w-auto max-w-[220px] pr-8 text-sm" value={s.product_id || ""} aria-label={`Product for ${s.name}`}
              onChange={(e) => link(s, e.target.value ? Number(e.target.value) : null)}>
              <option value="">Not linked</option>
              {products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
            </select>
          </div>
        ))}
      </div>
    </Section>
  );
}

/* ---- modals ------------------------------------------------------------------------------------------- */
function ProductModal({ product, open, onClose, onSaved }) {
  const blank = { name: "", kind: "product", price: "", target_cpl: "", monthly_budget: "", status: "active", notes: "" };
  const [f, setF] = useState(blank);
  const [busy, run] = useAction();
  useEffect(() => { if (open) setF(product ? { ...product } : blank); }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  const num = (v) => (v === "" || v === null ? 0 : Number(v));
  const save = (e) => {
    e.preventDefault();
    const body = { name: f.name, kind: f.kind, status: f.status, notes: f.notes || "", price: num(f.price), target_cpl: num(f.target_cpl), monthly_budget: num(f.monthly_budget) };
    run(async () => { await (product ? put(`/api/products/${product.id}`, body) : post("/api/products", body)); onSaved(); onClose(); }, product ? "Saved" : "Product added");
  };
  return (
    <Modal open={open} onClose={onClose} title={product ? "Edit product" : "What do you sell?"}>
      <form onSubmit={save} className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-[1fr_140px]">
          <Field label="Name"><input className="input" value={f.name} onChange={set("name")} required minLength={2} maxLength={160} placeholder="2BHK at Skyline Towers" autoFocus /></Field>
          <Field label="Type"><select className="input" value={f.kind} onChange={set("kind")}><option value="product">Product</option><option value="service">Service</option><option value="offer">Offer</option></select></Field>
        </div>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Sale value (₹)" hint="Typical price"><input className="input" type="number" min="0" value={f.price} onChange={set("price")} /></Field>
          <Field label="Target per lead (₹)" hint="What a lead is worth"><input className="input" type="number" min="0" value={f.target_cpl} onChange={set("target_cpl")} /></Field>
          <Field label="Monthly budget (₹)" hint="Optional"><input className="input" type="number" min="0" value={f.monthly_budget} onChange={set("monthly_budget")} /></Field>
        </div>
        {product && <Field label="Status"><select className="input" value={f.status} onChange={set("status")}><option value="active">Active</option><option value="paused">Paused</option><option value="archived">Archived</option></select></Field>}
        <div className="flex items-center justify-between">
          {product ? <Button type="button" variant="danger" onClick={() => { if (confirm(`Delete “${product.name}”? Its campaigns, pages and leads are kept.`)) run(async () => { await del(`/api/products/${product.id}`); onSaved(); onClose(); }, "Deleted"); }}><Trash2 className="size-4" /> Delete</Button> : <span />}
          <Button type="submit" busy={busy}>{product ? "Save" : "Add product"}</Button>
        </div>
      </form>
    </Modal>
  );
}

function ResultsModal({ campaign, onClose, onSaved }) {
  const [f, setF] = useState({ spend: "", impressions: "", clicks: "", mode: "add", since: "" });
  const [busy, run] = useAction();
  useEffect(() => setF({ spend: "", impressions: "", clicks: "", mode: "add", since: campaign?.started_on || "" }), [campaign]);
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: e.target.value }));
  const save = (e) => {
    e.preventDefault();
    run(async () => {
      await post(`/api/campaigns/${campaign.id}/results`, { spend: Number(f.spend || 0), impressions: Number(f.impressions || 0), clicks: Number(f.clicks || 0), mode: f.mode, since: f.mode === "total" && f.since ? f.since : null });
      onSaved();
      onClose();
    }, "Results saved");
  };
  return (
    <Modal open={!!campaign} onClose={onClose} title={campaign ? `Results · ${campaign.name}` : ""}>
      {campaign && (
        <form onSubmit={save} className="space-y-4">
          <p className="text-sm text-muted">{campaign.platform === "meta" && campaign.external_id ? "Meta campaigns sync automatically; use this only to correct numbers." : "Copy today's numbers from the ad platform (or your offline spend). AIMVA works out cost per lead and trends."}</p>
          <Tabs value={f.mode} onChange={(m) => setF((x) => ({ ...x, mode: m }))} tabs={[{ value: "add", label: "Add today's numbers" }, { value: "total", label: "Set running totals" }]} />
          <div className="grid gap-3 sm:grid-cols-3">
            <Field label="Spend (₹)"><input className="input" type="number" min="0" step="0.01" required value={f.spend} onChange={set("spend")} autoFocus /></Field>
            <Field label="Impressions"><input className="input" type="number" min="0" value={f.impressions} onChange={set("impressions")} /></Field>
            <Field label="Clicks"><input className="input" type="number" min="0" value={f.clicks} onChange={set("clicks")} /></Field>
          </div>
          {f.mode === "total" && (
            <Field label="Running since" hint="So AIMVA spreads these totals over the right days instead of counting them all as today.">
              <input className="input" type="date" value={f.since} max={new Date().toISOString().slice(0, 10)} onChange={set("since")} />
            </Field>
          )}
          <p className="text-xs text-muted">Running totals now: {inr(campaign.spend)} · {campaign.impressions.toLocaleString("en-IN")} impressions · {campaign.clicks.toLocaleString("en-IN")} clicks</p>
          <div className="flex justify-end"><Button type="submit" busy={busy}>Save results</Button></div>
        </form>
      )}
    </Modal>
  );
}

function CampaignModal({ open, products, defaultProduct, onClose, onSaved }) {
  const { user } = useAuth();
  const [f, setF] = useState({ name: "", platform: "meta", daily_budget: "", product_id: "" });
  const [busy, run] = useAction();
  useEffect(() => { if (open) setF({ name: "", platform: "meta", daily_budget: "", product_id: defaultProduct || products[0]?.id || "" }); }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  const save = (e) => {
    e.preventDefault();
    run(async () => {
      const c = await post("/api/campaigns", { name: f.name, platform: f.platform, daily_budget: Number(f.daily_budget || 0), product_id: f.product_id ? Number(f.product_id) : null });
      if (f.platform === "other") await patch(`/api/campaigns/${c.id}`, { status: "active" });
      onSaved();
      onClose();
    }, "Campaign added");
  };
  return (
    <Modal open={open} onClose={onClose} title="Add a campaign">
      <form onSubmit={save} className="space-y-4">
        <Field label="Name"><input className="input" required minLength={2} maxLength={200} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Diwali leads · Instagram" autoFocus /></Field>
        <div className="grid gap-3 sm:grid-cols-3">
          <Field label="Product"><select className="input" value={f.product_id} onChange={(e) => setF({ ...f, product_id: e.target.value })}>
            <option value="">No product</option>{products.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>
          <Field label="Where it runs"><select className="input" value={f.platform} onChange={(e) => setF({ ...f, platform: e.target.value })}>
            <option value="meta">Meta</option>
            <option value="google" disabled={!adPlatformOn(user, "google")}>Google Ads{adPlatformOn(user, "google") ? "" : " (coming soon)"}</option>
            <option value="linkedin" disabled={!adPlatformOn(user, "linkedin")}>LinkedIn{adPlatformOn(user, "linkedin") ? "" : " (coming soon)"}</option>
            <option value="other">Offline / other</option></select></Field>
          <Field label="Daily budget (₹)"><input className="input" type="number" min="0" value={f.daily_budget} onChange={(e) => setF({ ...f, daily_budget: e.target.value })} /></Field>
        </div>
        <p className="text-xs text-muted">Build the ad itself on the Campaigns page, or run it elsewhere and enter its results here.</p>
        <div className="flex justify-end"><Button type="submit" busy={busy}>Add campaign</Button></div>
      </form>
    </Modal>
  );
}

/* ---- one-screen board (owner 2026-12-04: "do the same for the results page": whole screen, no scroll) ---------- */
const SRC_NAME = { meta: "Meta ads", google: "Google ads", linkedin: "LinkedIn ads", whatsapp: "WhatsApp", website: "Website form", voice: "Calls", manual: "Added by you" };
const sumBy = (campaigns, key) => {
  const n = Math.max(0, ...campaigns.map((c) => c.trend?.length || 0));
  return [...Array(n)].map((_, i) => campaigns.reduce((s, c) => s + (c.trend?.[i]?.[key] || 0), 0));
};

function Tile({ label, value, delta, tip, tone }) {
  return (
    <div className="min-w-0 rounded-xl bg-surface px-4 py-3 ring-1 ring-line" title={tip}>
      <p className="text-xs font-semibold text-muted">{label}</p>
      <p className={cx("mt-0.5 truncate font-display text-h2 font-semibold leading-tight", tone || "text-strong")}>{value}</p>
      <div className="mt-1 flex h-5 items-center truncate">{delta}</div>
    </div>
  );
}

/** Each ad on one line: its verdict, what it spent and the leads it brought. */
const byActivity = (list) => [...list].sort((a, b) => (a.status === "active") === (b.status === "active") ? (b.period_spend || 0) - (a.period_spend || 0) : a.status === "active" ? -1 : 1);
function AdRow({ c }) {
  const [P, plabel] = PLATFORM[c.platform] || PLATFORM.other;
  const [tone, hlabel] = HEALTH[c.health] || HEALTH.no_data;
  return (
    <li>
      <Link to={`/app/results?campaign=${c.id}`} className="group flex items-center gap-2.5 py-2" title={c.health_why || undefined}>
        <span className="grid size-7 shrink-0 place-items-center rounded-lg bg-surface-2 text-ink" title={plabel}><P className="size-3.5" /></span>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-semibold text-strong group-hover:underline">{c.name}</span>
          <span className="flex items-center gap-1.5 text-xs text-muted"><Chip tone={tone} className="shrink-0 !px-2 !py-0 text-xs">{hlabel}</Chip><span className="truncate">{inr(c.period_spend)} spent</span></span>
        </span>
        <span className="shrink-0 text-right text-xs tabular-nums text-muted"><b className="block text-sm font-semibold text-strong">{c.leads} lead{c.leads === 1 ? "" : "s"}</b>{c.cpl ? `${inr(c.cpl)} each` : "—"}</span>
      </Link>
    </li>
  );
}

function Board({ onShort, f, data, days, actions, business, campaigns, onDetail, details }) {
  const charts = useApi(`/api/analytics/overview?days=${days}`);
  const [campRef, campFit] = useFit(52);
  const [readRef, readFit] = useFit(54);
  const plan = data.plan;
  const p = f.prev;
  const prevPerLead = p.per_lead || null;
  const pc = (a, b) => (a != null && b ? ((a - b) / b) * 100 : null);
  const tgt = targetTone(f.per_lead, productTarget(data.products));
  const tiles = [
    { label: "Spent on ads", value: f.has_ads ? (f.spend_tracked ? inr(f.spend) : "Not tracked") : "—", tip: "Ad money spent in these days.",
      delta: f.spend_tracked ? <RDelta now={f.spend} before={p.spend} invert days={f.days} /> : <span className="text-xs text-muted">{f.has_ads ? "connect ads" : "no ads yet"}</span>, tone: f.spend_tracked ? TONE[deltaTone(pc(f.spend, p.spend), "down")].text : null },
    { label: "Cost per lead", value: f.per_lead ? inr(f.per_lead) : "—", tip: "Ad spend divided by the real leads your ads brought. Fake leads and leads that came on their own don't count. Green at or under your target, yellow up to 10% over, red beyond.", tone: tgt ? TONE[tgt].text : f.per_lead ? TONE[deltaTone(pc(f.per_lead, prevPerLead), "down")].text : null,
      delta: f.per_lead && prevPerLead ? <RDelta now={f.per_lead} before={prevPerLead} invert days={f.days} /> : <span className="text-xs text-muted">{f.per_lead ? "none before" : "none from these ads yet"}</span> },
    { label: "Cost per customer", value: f.per_booking ? inr(f.per_booking) : "—", tip: "Ad spend divided by the people from your ads who booked or bought.", tone: f.per_booking ? TONE[deltaTone(pc(f.per_booking, p.per_booking), "down")].text : null,
      delta: f.per_booking && p.per_booking ? <RDelta now={f.per_booking} before={p.per_booking} invert days={f.days} /> : <span className="text-xs text-muted">{f.booked ? "none before" : "no bookings yet"}</span> },
    { label: "Leads", value: f.leads.toLocaleString("en-IN"), tip: "Everyone who sent their details in these days. Fake leads are left out.",
      delta: <RDelta now={f.leads} before={p.leads} days={f.days} />, tone: TONE[deltaTone(pc(f.leads, p.leads), "up")].text },
  ];
  const rows = byActivity(campaigns);
  const shown = rows.slice(0, Math.min(campFit, 12));
  const series = charts.data?.series || [];
  const src = charts.data?.by_source || [];
  const maxSrc = Math.max(1, ...src.map((x) => x.count));
  const card = "flex min-h-0 flex-col overflow-hidden rounded-xl bg-surface p-4 ring-1 ring-line";

  return (
    <div className="flex flex-col gap-4">
      <div className="flex shrink-0 items-end justify-between gap-4">
        <div className="min-w-0">
          <button type="button" onClick={onShort} className="mb-1 text-sm font-medium text-brand hover:underline">← Short view</button>
          <Headline f={f} project={business} />
        </div>
        {actions}
      </div>
      <div className="grid shrink-0 grid-cols-4 gap-3">{tiles.map((t) => <Tile key={t.label} {...t} />)}</div>

      <div className="grid h-[33rem] grid-cols-3 gap-3">
        <div className={cx(card, "gap-5")}>
          {f.leads > 0 ? <Journey f={f} /> : <p className="text-sm text-muted">No leads in these {f.days} days.</p>}
          <div ref={readRef} className="min-h-0 flex-1 overflow-hidden">
            <Reading items={f.reading.slice(0, Math.max(1, readFit - 1))} recs={data.recommendations.length + Math.max(0, f.reading.length - Math.max(1, readFit - 1))} onForYou={() => window.dispatchEvent(new CustomEvent("aimva:foryou"))} />
          </div>
          {plan.leads_next_7 != null && (
            <button type="button" onClick={() => onDetail("budget")} className="shrink-0 border-t border-line pt-3 text-left [@media(max-height:960px)]:hidden">
              <span className="text-xs font-semibold text-muted">Next 7 days, at this pace</span>
              <span className="mt-1 grid grid-cols-3 gap-2">
                {[["Leads", plan.leads_next_7 < 1 && plan.leads_next_7 > 0 ? "Under 1" : String(Math.round(plan.leads_next_7 || 0))], ["Spend", inr(plan.spend_next_7 || 0)], ["Per lead", plan.cpl_next_7 && plan.leads_next_7 ? inr(plan.cpl_next_7) : "—"]].map(([l, v]) => (
                  <span key={l} className="min-w-0"><span className="block text-xs text-muted">{l}</span><span className="block truncate font-display text-title font-semibold tabular-nums text-strong">{v}</span></span>
                ))}
              </span>
            </button>
          )}
        </div>

        <section aria-labelledby="bc-h" className={card}>
          <div className="mb-1 flex items-baseline justify-between gap-3">
            <h3 id="bc-h" className="text-sm font-semibold text-strong">Campaigns</h3>
            <button type="button" onClick={() => onDetail("campaigns")} className="text-xs font-medium text-brand hover:underline">Manage all {campaigns.length}</button>
          </div>
          {rows.length ? (
            <ul ref={campRef} className="min-h-0 flex-1 divide-y divide-line overflow-hidden">
              {shown.map((c) => <AdRow key={c.id} c={c} />)}
            </ul>
          ) : <p className="py-2 text-sm text-muted">No campaigns yet.</p>}
          {rows.length > shown.length && <button type="button" onClick={() => onDetail("campaigns")} className="mt-1 shrink-0 text-left text-sm font-medium text-brand hover:underline">See all {rows.length} campaigns</button>}
          {charts.data && (<>
            <h4 className="mt-3 shrink-0 border-t border-line pt-3 text-xs font-semibold text-muted">Where the leads came from</h4>
            <ul className="mt-1.5 shrink-0 space-y-1.5">
              {src.slice(0, 4).map((s) => (
                <li key={s.source} className="grid grid-cols-[6.5rem_minmax(0,1fr)_2.5rem] items-center gap-2.5 text-sm">
                  <span className="truncate text-ink">{SRC_NAME[s.source] || s.source}</span>
                  <span className="h-2 overflow-hidden rounded-full bg-surface-2"><span className="block h-full rounded-full bg-brand" style={{ width: `${(s.count / maxSrc) * 100}%` }} /></span>
                  <span className="text-right text-xs font-semibold tabular-nums text-strong">{s.count}</span>
                </li>
              ))}
              {!src.length && <li className="text-sm text-muted">No leads in these days.</li>}
            </ul>
          </>)}
        </section>

        <section aria-label="Leads over time" className={card}>
          {!charts.data ? <div className="flex-1 animate-pulse rounded-lg bg-surface-2" /> : (
              <LeadsChart points={series} before={charts.data.prev_series} className="min-h-0 flex-1" plotClassName="min-h-24 flex-1"
                action={<button type="button" onClick={() => onDetail("charts")} className="text-xs font-medium text-brand hover:underline">All charts</button>} />
          )}
        </section>
      </div>

      <nav aria-label="Details" className="grid shrink-0 grid-cols-5 gap-3">
        {details.map((d) => (
          <button key={d.id} type="button" onClick={() => onDetail(d.id)} className="min-w-0 rounded-xl bg-surface px-4 py-2.5 text-left ring-1 ring-line hover:ring-line-strong">
            <span className="flex items-center justify-between gap-2 text-sm font-semibold text-strong">{d.title}<ChevronRight className="size-4 shrink-0 text-muted" aria-hidden /></span>
            <span className="block truncate text-xs text-muted">{d.summary}</span>
          </button>
        ))}
      </nav>
    </div>
  );
}

/** The trend beside the ads and the leads on wide screens; phones find it under Charts. */
function LeadsOverTime({ days }) {
  const { data } = useApi(`/api/analytics/overview?days=${days}`);
  return data ? <LeadsChart points={data.series} before={data.prev_series} plotClassName="h-44" /> : <div className="h-56 animate-pulse rounded-lg bg-surface-2" aria-hidden />;
}

/* ---- page -------------------------------------------------------------------------------------------- */
const CAMP_COLS = [
  { key: "name", label: "Campaign" }, { key: "platform", label: "Platform" }, { key: "product_name", label: "Product" }, { key: "status", label: "Status" },
  { key: "period_spend", label: "Spent (₹)", pdf: (v) => inr(v) }, { key: "leads", label: "Leads" }, { key: "cpl", label: "Cost per lead (₹)", pdf: (v) => inr(v) },
  { key: "target_cpl", label: "Target cost per lead (₹)", pdf: (v) => inr(v) }, { key: "ctr", label: "Click rate %", pdf: (v) => pct(v) },
  { key: "health", label: "Health", get: (c) => HEALTH[c.health]?.[1] || c.health },
];
const PROD_COLS = [{ key: "name", label: "Product" }, { key: "campaigns", label: "Campaigns", get: (p) => p.campaigns?.length || 0 }, { key: "pages", label: "Pages", get: (p) => p.pages?.length || 0 }];

export default function Command() {
  const { user } = useAuth();
  const business = user?.workspace?.name || user?.company || user?.name || "";
  // Home counts 7 days and links here with &days=7, so the numbers it showed are the numbers that open.
  const [days, setDays] = useState(() => { const d = new URLSearchParams(window.location.search).get("days"); return ["7", "90"].includes(d) ? d : "30"; });
  const { data, loading, reload, error } = useApi(`/api/command/overview?days=${days}`);
  const [productModal, setProductModal] = useState({ open: false, product: null });
  const [results, setResults] = useState(null);
  const [adding, setAdding] = useState(false);
  const [filter, setFilter] = useState("all");
  const details = useDetails();
  const wide = useMedia("(min-width: 1024px)");
  const [sheet, setSheet] = useState(null);  // the board opens a Details part in a window instead of unfolding it

  // Arriving from For you with #campaigns, #product-3 or #charts: open that part of Details and scroll there.
  const { hash } = useLocation();
  useEffect(() => {
    if (!data || !hash) return undefined;
    const part = hash.startsWith("#product") ? "products" : hash.slice(1);
    details.show(part);
    if (wide) { setSheet(part); return undefined; }
    const t = setTimeout(() => document.querySelector(hash)?.scrollIntoView({ behavior: "smooth", block: "start" }), 260);
    return () => clearTimeout(t);
  }, [data, hash]); // eslint-disable-line react-hooks/exhaustive-deps
  const selectProduct = (pid) => {
    setFilter((f) => (f === pid ? "all" : pid));
    details.show("campaigns");
    if (wide) { setSheet("campaigns"); return; }
    setTimeout(() => document.getElementById("campaigns")?.scrollIntoView({ behavior: "smooth" }), 260);
  };

  const products = data?.products || [];
  const campaigns = useMemo(() => (data ? [...products.flatMap((p) => p.campaigns), ...data.unassigned.campaigns] : []), [data]); // eslint-disable-line react-hooks/exhaustive-deps
  const pages = useMemo(() => (data ? [...products.flatMap((p) => p.pages), ...data.unassigned.pages] : []), [data]); // eslint-disable-line react-hooks/exhaustive-deps
  const f = data?.funnel;
  // Nothing to report at all: no leads ever, no ads, nothing you sell. A period that is only quiet is handled below.
  const empty = f && !f.any_leads && !f.has_ads && !products.length;
  const quiet = f && !empty && !f.leads && !f.spend;
  // ?campaign=ID: open on that one campaign's overview (after Launch, "See results", Home's "Live now").
  const [urlParams, setUrl] = useUrlState();
  const focusId = Number(urlParams.get("campaign")) || null;
  const focus = focusId ? campaigns.find((c) => c.id === focusId) : null;
  const attention = campaigns.filter((c) => ["attention", "untracked"].includes(c.health)).length;
  const live = pages.filter((p) => p.published).length;

  const parts = !data ? [] : [
    { id: "campaigns", title: "Campaigns",
      summary: campaigns.length ? `${campaigns.length} campaign${campaigns.length === 1 ? "" : "s"}${attention ? ` · ${attention} need${attention === 1 ? "s" : ""} attention` : " · all on track"}` : "None yet",
      body: (<>
        <div className="mb-5">
          <AgentSwitch kind="autopilot" title="Pause ads that waste money" modes={{ suggest: "Just tell me", auto: "Do it for me" }}
            text="Looks at your ads every morning. Tell me: it puts what to fix under the bell. Fix it for me: it pauses ads that waste money and trims overspending by itself. It never raises a budget." />
        </div>
        <Campaigns campaigns={campaigns} products={products} pages={pages} filter={filter} setFilter={setFilter}
          onChanged={reload} onResults={setResults} onAdd={() => setAdding(true)} />
        {data.decisions.length > 0 && <div className="mt-6 max-w-xl"><Decisions items={data.decisions} /></div>}
      </>) },
    { id: "products", title: "What you sell",
      summary: products.length ? `${products.length} item${products.length === 1 ? "" : "s"}, each with its own spend and leads` : "Nothing added yet",
      body: (<>
        <div className="mb-3 flex justify-end"><Button size="sm" onClick={() => setProductModal({ open: true, product: null })}><Plus className="size-3.5" /> Add</Button></div>
        {products.length ? (
          <motion.div variants={stagger} initial="hidden" animate="show" className="grid grid-cols-[minmax(0,1fr)] gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {products.map((p) => <ProductCard key={p.id} p={p} selected={filter === p.id} onSelect={selectProduct} onEdit={(prod) => setProductModal({ open: true, product: prod })} />)}
          </motion.div>
        ) : <p className="text-sm text-muted">Add a product, service or offer to see its spend, leads and cost per lead on its own.</p>}
      </>) },
    { id: "budget", title: "Budget and the week ahead",
      summary: data.plan.leads_next_7 ? `At this pace: about ${Math.round(data.plan.leads_next_7) || "under 1"} lead${Math.round(data.plan.leads_next_7) === 1 ? "" : "s"} next week` : "No pace yet",
      body: (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-5 sm:grid-cols-2">
          <WeekAhead plan={data.plan} typical={data.account_cpl} />
          <Pacing products={products} />
        </div>) },
    { id: "charts", title: "Charts", summary: "Leads over time, where they came from, spend per campaign", body: <AnalyticsCharts days={days} campaigns={campaigns} /> },
    ...(pages.length ? [{ id: "pages", title: "Landing pages", summary: `${live} live of ${pages.length}`, body: <Pages pages={pages} products={products} onChanged={reload} /> }] : []),
  ];
  const actions = (
    <div className="flex flex-wrap items-center gap-2">
      {data?.ads_manager && (
        <a href={data.ads_manager} target="_blank" rel="noopener noreferrer" aria-label="Every number in Meta Ads Manager" title="Every number in Meta Ads Manager"
          className="grid size-9 place-items-center rounded-full text-muted hover:bg-ink/[0.05] hover:text-strong"><ExternalLink className="size-4" /></a>
      )}
      <DownloadMenu name="Results" disabled={!data || empty}
        excel={() => [{ name: "Campaigns", columns: CAMP_COLS, rows: campaigns }, { name: "Products", columns: PROD_COLS, rows: products }]}
        pdf={async (filename) => (await import("../../lib/reports/results")).resultsReport({ data, days, business, filename })} />
      <Tabs value={days} onChange={setDays} tabs={[{ value: "7", label: "7 days" }, { value: "30", label: "30 days" }, { value: "90", label: "90 days" }]} />
    </div>
  );
  // The page opens on one message (owner, 2026-12-23). Every number on one board is one tap away (?view=all), and links to
  // a part of the details (#campaigns, #charts) open there too.
  const canBoard = wide && data && !empty && !quiet && !focus;
  const board = canBoard && (urlParams.get("view") === "all" || !!sheet);
  const open = parts.find((d) => d.id === sheet);

  if (board) return (
    <>
      <Board onShort={() => { setSheet(null); setUrl({ view: null }); }} f={f} data={data} days={days} actions={actions} business={business} campaigns={campaigns} onDetail={setSheet} details={parts} />
      <Modal open={!!open} onClose={() => setSheet(null)} title={open?.title || ""} wide="xl">{open?.body}</Modal>
      <ProductModal open={productModal.open} product={productModal.product} onClose={() => setProductModal({ open: false, product: null })} onSaved={reload} />
      <ResultsModal campaign={results} onClose={() => setResults(null)} onSaved={reload} />
      <CampaignModal open={adding} products={products} defaultProduct={typeof filter === "number" ? filter : null} onClose={() => setAdding(false)} onSaved={reload} />
    </>
  );

  return (
    <div className="max-w-[96rem]">
      <PageHeader title="Results" actions={canBoard ? null : actions} />
      {focus && <div className="mb-10"><CampaignFocus c={focus} days={days} onAll={() => setUrl({ campaign: null })} /></div>}

      {!data && error ? <LoadError error={error} what="your results" onRetry={reload} />
        : loading || !data ? <div className="grid h-60 place-items-center"><Spinner className="size-6" /></div> : empty ? (
        <Empty title="No results yet"
          text="When an ad or your page brings in enquiries, this page tells you how many came, how many booked, what it cost and what to do next."
          action={<Link to="/app/campaigns?view=prompt" className="btn-primary"><Plus className="size-4" /> Create a campaign</Link>}
          secondary={<Button variant="ghost" onClick={() => setProductModal({ open: true, product: null })}>Add what you sell</Button>} />
      ) : (
        <div className="space-y-8">
          {focus && <h2 className="border-t border-line pt-6 text-sm font-semibold text-strong">All results</h2>}
          {quiet ? (
            <Empty filtered title={`No leads in the last ${days} days`} text={f.reading[0]}
              action={days !== "90" ? <Button variant="ghost" onClick={() => setDays("90")}>Show the last 90 days</Button> : null} />
          ) : (
            <>
              {canBoard ? <div className="flex items-start justify-between gap-6"><Headline f={f} project={business} /><div className="shrink-0">{actions}</div></div> : <Headline f={f} project={business} />}
              <NextStep next={f.next} />
              <KeyNumbers f={f} />
              <div className="grid grid-cols-[minmax(0,1fr)] gap-8 lg:grid-cols-2 lg:gap-12">
                {campaigns.length > 0 && (
                  <section aria-labelledby="ads-h">
                    <h3 id="ads-h" className="text-sm font-semibold text-strong">What your ads did</h3>
                    <ul className="mt-1 divide-y divide-line">{byActivity(campaigns).slice(0, 3).map((c) => <AdRow key={c.id} c={c} />)}</ul>
                  </section>
                )}
                {f.leads > 0 && <Journey f={f} />}
                {canBoard && f.leads > 0 && <LeadsOverTime days={days} />}
                <Reading title="Also worth knowing" items={f.reading.slice(1)} recs={data.recommendations.length} onForYou={() => window.dispatchEvent(new CustomEvent("aimva:foryou"))} />
              </div>
            </>
          )}

          {canBoard ? (
            <button type="button" onClick={() => { setUrl({ view: "all" }); document.getElementById("app-scroll")?.scrollTo(0, 0); }}
              className="flex w-full items-center gap-3 border-y border-line py-3.5 text-left hover:bg-surface-2/60">
              <span className="font-semibold text-strong">See all the numbers</span>
              <span className="flex-1 truncate text-sm text-muted">Every campaign, where leads came from, budgets, what you sell and your pages</span>
              <ChevronRight className="size-4 shrink-0 text-muted" aria-hidden />
            </button>
          ) : <div>
            <h2 className="border-b border-line pb-2 text-sm font-semibold text-strong">All the numbers</h2>
            {parts.map((d) => (
              <Detail key={d.id} id={d.id} title={d.title} summary={d.summary} open={details.open.has(d.id)} onToggle={() => details.toggle(d.id)}>{d.body}</Detail>
            ))}
          </div>}
        </div>
      )}

      <ProductModal open={productModal.open} product={productModal.product} onClose={() => setProductModal({ open: false, product: null })} onSaved={reload} />
      <ResultsModal campaign={results} onClose={() => setResults(null)} onSaved={reload} />
      <CampaignModal open={adding} products={products} defaultProduct={typeof filter === "number" ? filter : null} onClose={() => setAdding(false)} onSaved={reload} />
    </div>
  );
}
