import { useEffect, useState } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { AudioLines, ChevronRight, Globe, Image as ImageIcon, Megaphone, MessageCircle, Phone, Plus, Search, Sparkles, User, Video } from "lucide-react";
import { Modal, Stat, cx } from "../../components/ui";
import { useOnboarding, useProjectsContext } from "../../components/AppLayout";
import { FirstLeadPath } from "../../components/Onboarding";
import { patch, post } from "../../lib/api";
import { useLeadEvents } from "../../lib/live";
import { useAuth } from "../../lib/auth";
import { projectKey } from "../../lib/projects";
import { timeAgo, useApi, useVideoOn } from "../../lib/hooks";
import { LaunchCard } from "../../components/Agents";
import { answersFrom } from "../../lib/onboardingAnswers";
import { LoadErrorBar } from "../../components/LoadError";
import { AskBox } from "../../components/AskBox";
import { readSetup } from "../../lib/setupResume";

export const SOURCE_TONE = { website: "pink", meta: "blue", google: "green", linkedin: "cyan", whatsapp: "green", voice: "violet", manual: "slate" };

export function ChartTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-line-strong bg-surface-2 px-3 py-2 text-xs shadow-xl">
      <p className="text-muted">{label}</p>
      {payload.map((p) => (
        <p key={p.dataKey} className="font-semibold text-strong">{p.value} {p.name}</p>
      ))}
    </div>
  );
}

const inr = (v) => `₹${Number(v).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
const SOURCE_WORD = { website: "your page", meta: "Meta ads", google: "Google ads", linkedin: "LinkedIn ads", whatsapp: "WhatsApp", voice: "calls", manual: "added by hand" };
const plural = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;

/** When the owner last opened Home, kept in this browser. Read once per visit, then moved to now. */
function useLastVisit(user) {
  const [since] = useState(() => {
    const key = projectKey(user, "aimva.home.seen");  // per project: Home's "since you were here" is about this business
    let prev = null;
    try { prev = localStorage.getItem(key); localStorage.setItem(key, new Date().toISOString()); } catch { /* private window */ }
    // A visit a minute ago says nothing: look back at least an hour.
    return prev && Date.now() - Date.parse(prev) > 3600e3 ? prev : new Date(Date.now() - 24 * 3600e3).toISOString();
  });
  return since;
}

function sinceWords(iso, firstVisit) {
  const d = new Date(iso);
  if (Date.now() - d.getTime() <= 24.5 * 3600e3 && firstVisit) return "In the last 24 hours";
  const day = d.toDateString() === new Date().toDateString() ? "today" : d.toLocaleDateString(undefined, { weekday: "long" });
  return `Since you were last here (${day}, ${d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" })})`;
}

/** What came in, who is waiting, what AIMVA does by itself later. The 30-day numbers live on Results. */
const arrow = (pct) => (pct == null ? "" : pct > 0 ? `↑ ${pct}%` : pct < 0 ? `↓ ${Math.abs(pct)}%` : "→ same");
const vsLastWeek = (pct) => (pct == null ? "no data for last week" : `${arrow(pct)} vs last week`);
const daysSince = (iso) => (iso ? Math.max(0, Math.floor((Date.now() - Date.parse(iso.endsWith("Z") ? iso : iso + "Z")) / 864e5)) : 0);
const SOURCE_ICON = { website: Globe, meta: Megaphone, google: Search, linkedin: Megaphone, whatsapp: MessageCircle, voice: Phone, manual: User };
const PLATFORM = { meta: "Meta", google: "Google", linkedin: "LinkedIn" };
const HEALTH = {
  great: ["Doing well", "bg-success"], ok: ["OK", "bg-brand"], learning: ["Learning", "bg-muted"], attention: ["Needs a look", "bg-warm"],
  paused: ["Paused", "bg-line-strong"], no_data: ["No data yet", "bg-line-strong"], untracked: ["Not tracked", "bg-line-strong"], draft: ["Draft", "bg-line-strong"],
};
const VERDICT = { scale: ["Spend more", "bg-success/10 text-success"], pause: ["Pause it", "bg-warm-soft text-warm"], fix: ["Fix it", "bg-warm-soft text-warm"] };
const verdictOf = (c) => VERDICT[c.verdict] || (c.health === "attention" ? ["Needs a look", "bg-warm-soft text-warm"] : ["learning", "no_data", "untracked"].includes(c.health) ? ["Too early", "bg-surface-2 text-muted"] : ["Keep going", "bg-surface-2 text-muted"]);
const mins = (m) => (m == null ? "—" : m < 1 ? "under a minute" : m < 60 ? `${Math.round(m)} min` : m < 1440 ? `${Math.round(m / 60)} h` : `${Math.round(m / 1440)} days`);
const SOURCE_NAME = { meta: "Meta ads", google: "Google ads", linkedin: "LinkedIn ads", whatsapp: "WhatsApp", website: "Website form", voice: "Calls", manual: "Added by you" };
const STAGES = [["new", "New"], ["contacted", "Contacted"], ["qualified", "Qualified"], ["won", "Won"]];
const STAGE_FILL = ["bg-brand/25", "bg-brand/50", "bg-brand/75", "bg-success"];

/** A tiny 7-day line in the brand colour (no chart library). */
function Spark({ values, label }) {
  const v = (values || []).map((x) => x || 0);
  if (v.length < 2 || !v.some(Boolean)) return null;
  const max = Math.max(...v), w = 64, h = 20;
  const pts = v.map((x, i) => `${(i / (v.length - 1)) * w},${h - 2 - (x / max) * (h - 4)}`).join(" ");
  return <svg viewBox={`0 0 ${w} ${h}`} className="mt-2 h-5 w-16 text-brand" role="img" aria-label={label}><polyline points={pts} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" strokeLinecap="round" /></svg>;
}

function Row({ children }) { return <li className="flex flex-col gap-2.5 py-3 sm:flex-row sm:items-center">{children}</li>; }
function Act({ x }) {
  return x.to
    ? <Link to={x.to} className={cx(x.primary ? "btn-primary" : "btn-subtle", "btn-sm shrink-0")}>{x.icon && <x.icon className="size-3.5" />}{x.label}</Link>
    : <button type="button" onClick={x.onClick} className="btn-subtle btn-sm shrink-0">{x.label}</button>;
}
function H({ id, children, right }) {
  return <div className="mb-1 flex items-baseline justify-between gap-3"><h2 id={id} className="text-sm font-semibold text-strong">{children}</h2>{right}</div>;
}

/** Home for a running owner (owner 2026-12-03: see where things stand and decide; v2 after "too vague and simple"):
 *  a specific status line, concrete decisions, this week with trends, the pipeline, and what is running. */
function Today({ t, error, onRetry, isClient }) {
  const ov = useApi(isClient ? null : "/api/command/overview?days=7");
  const all = useApi(isClient ? null : "/api/leads?sort=newest", []);
  const [paused, setPaused] = useState({});
  if (error && !t) return <LoadErrorBar what="today" onRetry={onRetry} className="max-w-3xl" />;
  if (!t) return <div className="space-y-3" aria-label="Loading">{[0, 1].map((i) => <div key={i} className="h-6 max-w-xl animate-pulse rounded-full bg-surface-2" />)}</div>;
  const k = ov.data?.kpis || {};
  const campList = ov.data ? [...(ov.data.products || []).flatMap((p) => p.campaigns || []), ...(ov.data.unassigned?.campaigns || [])] : [];
  const attention = campList.filter((c) => c.status === "active" && !paused[c.id] && (c.verdict === "pause" || c.verdict === "fix" || c.health === "attention"))
    .sort((a, b) => (b.period_spend || 0) - (a.period_spend || 0));
  const w = t.waiting;
  const oldest = Math.max(0, ...w.leads.map((l) => daysSince(l.waiting_since)));

  const decisions = [];
  if (w.count) decisions.push({ key: "reply", tone: "danger", short: `${plural(w.count, "person", "people")} waiting${oldest ? `, oldest ${plural(oldest, "day")}` : ""}` });
  if (!isClient) attention.slice(0, 2).forEach((c) => decisions.push({ key: `c${c.id}`, tone: "attention", c, short: `${c.name} needs a look` }));
  if (t.welcome_not_sent.count > 0 && !isClient) decisions.push({ key: "welcome", tone: "attention", short: `${plural(t.welcome_not_sent.count, "welcome")} not sent` });
  const shown = decisions.slice(0, 3);
  const urgent = shown.some((d) => d.tone === "danger");
  const tone = !shown.length ? "success" : urgent ? "danger" : "warm";

  // Last 24 hours, in one sentence with real numbers.
  const n = t.new.count;
  const sources = Object.entries(t.new.by_source).map(([s, c]) => `${c} from ${SOURCE_WORD[s] || s}`);
  const firstVisit = Math.abs(Date.parse(t.since + "Z") - (Date.now() - 24 * 3600e3)) < 120e3;
  const day = [n ? `${plural(n, "new lead")} (${sources.join(", ")})` : "no new leads", t.won.count > 0 && `${plural(t.won.count, "sale")}${t.won.value ? ` worth ${inr(t.won.value)}` : ""}`,
    t.calls > 0 && `${plural(t.calls, "call")} answered for you`].filter(Boolean);

  // This week: per-day leads (from leads) and spend (from campaign snapshots) for the sparklines.
  const days7 = [...Array(7)].map((_, i) => new Date(Date.now() - (6 - i) * 864e5).toISOString().slice(0, 10));
  const leadsByDay = days7.map((d) => (all.data || []).filter((l) => (l.created_at || "").slice(0, 10) === d).length);
  const spendByDay = days7.map((d) => campList.reduce((s, c) => s + ((c.trend || []).find((x) => x.day === d)?.spend || 0), 0));
  const prevSpend = campList.reduce((s, c) => s + (c.prev_spend || 0), 0);
  const prevLeads = k.leads_change != null && k.leads ? k.leads / (1 + k.leads_change / 100) : null;
  const prevCpl = prevLeads && prevSpend ? prevSpend / prevLeads : null;
  const cplChange = k.cpl && prevCpl ? Math.round((k.cpl - prevCpl) / prevCpl * 100) : null;
  const targets = (ov.data?.products || []).map((p) => p.target_cpl).filter(Boolean);
  const target = targets.length ? targets.reduce((a, b) => a + b, 0) / targets.length : null;
  const cplByDay = days7.map((d, i) => (leadsByDay[i] ? spendByDay[i] / leadsByDay[i] : 0));
  const cost = k.spend > 0
    ? { label: "Cost per lead", value: k.cpl ? inr(k.cpl) : "—", spark: cplByDay, goodDown: true,
        tone: target && k.cpl ? (k.cpl <= target ? "text-success" : "text-warm") : "text-strong",
        sub: k.cpl ? `${vsLastWeek(cplChange)}${target ? ` · target ${inr(target)}` : ""}` : "no leads from ads yet" }
    : { label: "Sales", value: (k.won || 0).toLocaleString("en-IN"), sub: k.revenue ? `${inr(k.revenue)} earned` : "none yet" };

  // Pipeline: how far leads have got (lost ones counted apart).
  const leads = all.data || [];
  const at = STAGES.map(([s]) => leads.filter((l) => l.stage === s).length);
  const total = at.reduce((a, b) => a + b, 0);
  const reached = at.map((_, i) => at.slice(i).reduce((a, b) => a + b, 0));
  let drop = -1, worst = 0;
  for (let i = 0; i < 3; i++) { const lossShare = reached[i] ? 1 - reached[i + 1] / reached[i] : 0; if (reached[i] >= 3 && lossShare > worst) { worst = lossShare; drop = i; } }
  const lost = leads.filter((l) => l.stage === "lost").length;
  const conv = [0, 1, 2].map((i) => (reached[i] ? Math.round((reached[i + 1] / reached[i]) * 100) : null));

  // Source mix this week: leads by source, cost per lead where an ad platform's spend is known.
  const week = leads.filter((l) => (l.created_at || "").slice(0, 10) >= days7[0]);
  const spendBy = campList.reduce((m, c) => ({ ...m, [c.platform]: (m[c.platform] || 0) + (c.period_spend || 0) }), {});
  const mix = Object.entries(week.reduce((m, l) => ({ ...m, [l.source]: (m[l.source] || 0) + 1 }), {}))
    .map(([src, cnt]) => ({ src, n: cnt, cpl: spendBy[src] ? spendBy[src] / cnt : null })).sort((a, b) => b.n - a.n).slice(0, 6);
  const mixMax = Math.max(1, ...mix.map((m) => m.n));
  const sp = t.speed;

  // What is running: live ads first (worst health first), then published pages.
  const pages = ov.data ? [...(ov.data.products || []).flatMap((p) => p.pages), ...(ov.data.unassigned?.pages || [])].filter((p) => p.published) : [];
  const running = [
    ...campList.filter((c) => c.status === "active" && !paused[c.id]).sort((a, b) => (b.period_spend || 0) - (a.period_spend || 0)).map((c) => ({
      key: `c${c.id}`, to: `/app/results?campaign=${c.id}`, title: c.name, health: c.health, verdict: verdictOf(c), why: c.health_why,
      meta: `${PLATFORM[c.platform] || "Ad"} · ${plural(c.leads || 0, "lead")} · ${c.cpl ? `${inr(c.cpl)} a lead` : `${inr(c.period_spend || 0)} spent`}` })),
    ...pages.map((p) => ({ key: `p${p.id}`, to: `/app/pages?site=${p.id}`, title: p.name, health: null,
      meta: `Page${pages.filter((o) => o.name === p.name).length > 1 && p.slug ? ` /${p.slug}` : ""} · ${plural(p.visits || 0, "visit")}` })),
  ];
  const later = [t.later.follow_ups && [MessageCircle, `Send ${plural(t.later.follow_ups, "follow-up")} on WhatsApp`],
    t.later.calls && [Phone, `Ring ${plural(t.later.calls, "lead")} once it's 9am where they are`]].filter(Boolean);

  return (
    <div className="grid grid-cols-1 gap-10 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)] xl:gap-14">
      <div className="min-w-0 space-y-9">
        <section aria-labelledby="status-h">
          <h2 id="status-h" className={cx("flex flex-wrap items-center gap-x-2.5 text-h2 font-semibold", { success: "text-success", danger: "text-danger", warm: "text-warm" }[tone])}>
            <span className={cx("size-2.5 shrink-0 rounded-full", { success: "bg-success", danger: "bg-danger", warm: "bg-warm" }[tone])} aria-hidden />
            {shown.length ? `${decisions.length === 1 ? "1 thing needs" : `${decisions.length} things need`} you` : "On track"}
            {shown.length > 0 && <span className="font-normal text-strong">· {shown.map((d) => d.short).join(" · ")}</span>}
          </h2>
          <p className="mt-1.5 text-body-lg text-muted">{sinceWords(t.since + "Z", firstVisit)}: <span className="text-ink">{day.join(", ")}.</span>{!shown.length && " Nobody is waiting and nothing needs fixing."}</p>
        </section>

        <section aria-labelledby="decide-h">
          <H id="decide-h">Decide now</H>
          {!shown.length ? <p className="border-y border-line py-3.5 text-sm text-muted">Nothing needs you right now. New leads and ads that need a look land here first.</p> : (
            <div className="space-y-6">
              {shown.map((d) => d.key === "reply" ? (
                <div key="reply">
                  <p className="flex items-center gap-2 text-sm font-semibold text-strong"><span className="size-2 rounded-full bg-danger" aria-hidden />
                    {plural(w.count, "person is", "people are")} waiting for a reply{k.hot ? <span className="chip border-transparent bg-danger/10 text-danger">{k.hot} hot</span> : null}</p>
                  <ul className="mt-1 divide-y divide-line border-y border-line">
                    {w.leads.slice(0, 3).map((l) => { const Ico = SOURCE_ICON[l.source] || User; return (
                      <Row key={l.id}>
                        <Link to={`/app/leads?lead=${l.id}`} className="flex min-w-0 flex-1 items-start gap-3">
                          <span className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-full bg-surface-2 text-muted" title={SOURCE_WORD[l.source] || l.source}><Ico className="size-3.5" /></span>
                          <span className="min-w-0">
                            <span className="flex flex-wrap items-center gap-x-2 text-sm">
                              <span className="font-semibold text-strong hover:underline">{l.name}</span>
                              {l.score >= 70 && <span className="chip border-transparent bg-danger/10 text-danger">Hot</span>}
                              <span className="text-xs text-warm">waiting {plural(daysSince(l.waiting_since), "day")}</span>
                              {l.language_name && <span className="text-xs text-muted">{l.language_name}</span>}
                            </span>
                            {l.message && <span className="line-clamp-1 text-sm text-muted">{l.message}</span>}
                          </span>
                        </Link>
                        {!isClient && l.phone && <div className="pl-10 sm:pl-0"><Act x={{ label: "Reply", to: `/app/leads?lead=${l.id}&reply=1`, primary: true, icon: MessageCircle }} /></div>}
                      </Row>
                    ); })}
                  </ul>
                  {w.count > 3 && <Link to="/app/leads" className="mt-2 inline-block text-sm font-medium text-brand hover:underline">See all {w.count} waiting</Link>}
                </div>
              ) : d.c ? (
                <div key={d.key}>
                  <p className="flex items-center gap-2 text-sm font-semibold text-strong"><span className="size-2 rounded-full bg-warm" aria-hidden />{d.c.verdict === "pause" ? "An ad is spending without leads" : d.c.verdict === "fix" ? "An ad's leads cost too much" : "An ad needs a look"}</p>
                  <ul className="mt-1 border-y border-line"><Row>
                    <div className="min-w-0 flex-1">
                      <p className="text-sm font-semibold text-strong">{d.c.name} <span className="font-normal text-muted">· {PLATFORM[d.c.platform] || "Ad"}</span></p>
                      <p className="text-sm text-muted">{d.c.health_why}</p>
                      <p className="mt-0.5 text-xs tabular-nums text-muted">{inr(d.c.period_spend || 0)} spent this week · {plural(d.c.leads || 0, "lead")}{d.c.cpl ? ` · ${inr(d.c.cpl)} a lead` : ""}</p>
                    </div>
                    <div className="flex gap-2">
                      <Act x={{ label: "Fix", to: `/app/results?campaign=${d.c.id}`, primary: true }} />
                      <Act x={{ label: "Pause it", onClick: async () => { await patch(`/api/campaigns/${d.c.id}`, { status: "paused" }); setPaused((p) => ({ ...p, [d.c.id]: true })); } }} />
                    </div>
                  </Row></ul>
                </div>
              ) : (
                <div key="welcome">
                  <p className="flex items-center gap-2 text-sm font-semibold text-strong"><span className="size-2 rounded-full bg-warm" aria-hidden />{t.welcome_not_sent.count === 1 ? "A welcome didn't go out" : `${t.welcome_not_sent.count} welcomes didn't go out`}</p>
                  <ul className="mt-1 border-y border-line"><Row>
                    <p className="min-w-0 flex-1 text-sm text-muted">{t.welcome_not_sent.why || "The first message to a new lead failed."}</p>
                    {/connected/i.test(t.welcome_not_sent.why)
                      ? <Act x={{ label: "Connect WhatsApp", to: "/app/settings?tab=integrations", primary: true }} />
                      : <Act x={{ label: "Send it yourself", to: `/app/leads?lead=${t.welcome_not_sent.lead_id}`, primary: true }} />}
                  </Row></ul>
                </div>
              ))}
            </div>
          )}
        </section>

        {!isClient && (
          <section aria-labelledby="week-h">
            <H id="week-h" right={<Link to="/app/results#charts" className="text-xs font-medium text-brand hover:underline">Charts</Link>}>This week</H>
            {ov.data ? (
              <div className="grid grid-cols-3 divide-x divide-line border-y border-line">
                {[{ label: "Leads", value: (k.leads || 0).toLocaleString("en-IN"), sub: vsLastWeek(k.leads_change), spark: leadsByDay }, cost,
                  { label: "Spent", value: inr(k.spend || 0), sub: vsLastWeek(k.spend_change), spark: spendByDay, neutral: true }].map((s, i) => (
                  <div key={s.label} className={cx("min-w-0 py-3", i ? "pl-4 sm:pl-6" : "pr-4")}>
                    <p className="text-xs font-medium text-muted">{s.label}</p>
                    <p className={cx("mt-1 text-h2 font-semibold tabular-nums", s.tone || "text-strong")}>{s.value}</p>
                    <p className={cx("mt-0.5 text-xs", s.neutral || !/[↑↓]/.test(s.sub) ? "text-muted" : /↑/.test(s.sub) === !s.goodDown ? "text-success" : "text-danger")}>{s.sub}</p>
                    <Spark values={s.spark} label={`${s.label}, last 7 days`} />
                  </div>
                ))}
              </div>
            ) : <div className="h-24 animate-pulse rounded-lg bg-surface-2" aria-label="Loading" />}
          </section>
        )}

        {!isClient && mix.length > 0 && (
          <section aria-labelledby="src-h">
            <H id="src-h">Where leads came from this week</H>
            <ul className="space-y-2 border-y border-line py-3">
              {mix.map((m) => (
                <li key={m.src} className="grid grid-cols-[7.5rem_minmax(0,1fr)_auto] items-center gap-3 text-sm">
                  <span className="truncate text-ink">{SOURCE_NAME[m.src] || m.src}</span>
                  <span className="h-2 overflow-hidden rounded-full bg-surface-2"><span className="block h-full rounded-full bg-brand" style={{ width: `${(m.n / mixMax) * 100}%` }} /></span>
                  <span className="text-right text-xs tabular-nums text-muted"><b className="font-semibold text-strong">{m.n}</b>{m.cpl ? ` · ${inr(m.cpl)} a lead` : ""}</span>
                </li>
              ))}
            </ul>
          </section>
        )}

        {!isClient && sp && sp.this_week.leads > 0 && (
          <section aria-labelledby="speed-h">
            <H id="speed-h">How fast leads hear back</H>
            <div className="grid grid-cols-2 divide-x divide-line border-y border-line">
              <div className="py-3 pr-4">
                <p className="text-xs font-medium text-muted">Typical first reply</p>
                <p className="mt-1 text-h2 font-semibold tabular-nums text-strong">{mins(sp.this_week.median_min)}</p>
                <p className="mt-0.5 text-xs text-muted">{sp.last_week.median_min != null ? `last week ${mins(sp.last_week.median_min)}` : "no replies last week to compare"}</p>
              </div>
              <div className="py-3 pl-4 sm:pl-6">
                <p className="text-xs font-medium text-muted">Answered within 5 minutes</p>
                <p className={cx("mt-1 text-h2 font-semibold tabular-nums", sp.this_week.within_5_pct >= 80 ? "text-success" : sp.this_week.within_5_pct >= 50 ? "text-strong" : "text-warm")}>{sp.this_week.within_5_pct}%</p>
                <p className="mt-0.5 text-xs text-muted">{sp.this_week.answered} of {plural(sp.this_week.leads, "lead")} answered{sp.last_week.within_5_pct != null && sp.last_week.leads ? ` · last week ${sp.last_week.within_5_pct}%` : ""}</p>
              </div>
            </div>
          </section>
        )}

        {!isClient && total > 0 && (
          <section aria-labelledby="pipe-h">
            <H id="pipe-h" right={<Link to="/app/leads" className="text-xs font-medium text-brand hover:underline">All leads</Link>}>Pipeline</H>
            <div className="flex h-9 overflow-hidden rounded-lg">
              {STAGES.map(([s, label], i) => at[i] > 0 && (
                <Link key={s} to={`/app/leads?stage=${s}`} style={{ flexGrow: at[i] }} title={`${label}: ${at[i]}`}
                  className={cx("flex min-w-10 basis-0 items-center justify-center text-xs font-semibold tabular-nums hover:opacity-80", STAGE_FILL[i], i >= 2 ? "text-white" : "text-strong")}>{at[i]}</Link>
              ))}
            </div>
            <div className="mt-1.5 grid grid-cols-4 text-xs text-muted">{STAGES.map(([s, label], i) => <span key={s}><b className="font-semibold tabular-nums text-strong">{at[i]}</b> {label}{i > 0 && conv[i - 1] != null && <span className="block tabular-nums">{conv[i - 1]}% moved on</span>}</span>)}</div>
            <p className="mt-2 text-sm text-muted">
              {drop >= 0 ? <>Biggest leak: <b className="font-semibold text-strong">{STAGES[drop][1]} → {STAGES[drop + 1][1]}</b>. Only {conv[drop]}% move on ({reached[drop] - reached[drop + 1]} of {reached[drop]} stop there).</> : "Too few leads yet to see where they stop."}
              {lost > 0 && ` ${lost} marked lost.`}
            </p>
          </section>
        )}
      </div>

      {!isClient && (
        <aside className="min-w-0 space-y-9 lg:pt-1" aria-label="What's running and coming up">
          <section aria-labelledby="run-h">
            <H id="run-h">What's running</H>
            {!ov.data ? <div className="h-32 animate-pulse rounded-lg bg-surface-2" aria-label="Loading" /> : running.length ? (
              <ul className="divide-y divide-line border-y border-line">
                {running.slice(0, 5).map((r) => { const [hl, dot] = r.health ? HEALTH[r.health] || HEALTH.no_data : ["Live", "bg-success"]; return (
                  <li key={r.key}>
                    <Link to={r.to} className="group flex items-center gap-3 py-2.5">
                      <span className="min-w-0 flex-1">
                        <span className="flex items-center gap-2"><span className="truncate text-sm font-medium text-strong group-hover:underline">{r.title}</span>
                          {r.verdict && <span className={cx("chip shrink-0 border-transparent", r.verdict[1])}>{r.verdict[0]}</span>}</span>
                        <span className="flex items-center gap-1.5 truncate text-xs text-muted"><span className={cx("size-1.5 shrink-0 rounded-full", dot)} aria-hidden />{hl} · {r.meta}</span>
                        {r.why && <span className="block truncate text-xs text-muted" title={r.why}>{r.why}</span>}
                      </span>
                      <ChevronRight className="size-4 shrink-0 text-muted group-hover:text-strong" aria-hidden />
                    </Link>
                  </li>
                ); })}
              </ul>
            ) : <p className="border-y border-line py-3 text-sm text-muted">Nothing is live yet. Pages and ads show here the moment they go live.</p>}
            <Link to="/app/results" className="mt-2 inline-block text-sm font-medium text-brand hover:underline">See all on Results</Link>
          </section>

          <section aria-labelledby="next-h">
            <H id="next-h">Coming up</H>
            {later.length ? (
              <ul className="divide-y divide-line border-y border-line">
                {later.map(([Ico, text]) => <li key={text} className="flex items-center gap-2.5 py-2.5 text-sm text-ink"><Ico className="size-4 shrink-0 text-muted" aria-hidden />{text}</li>)}
              </ul>
            ) : <p className="border-y border-line py-3 text-sm text-muted">Nothing scheduled for later today.</p>}
            <p className="mt-2 text-xs text-muted">AIMVA does these for you. Nothing to do.</p>
          </section>
        </aside>
      )}
    </div>
  );
}

const STARTS = [
  { to: "/app/pages?view=prompt", label: "New page", icon: Globe, hint: "A landing page with a lead form" },
  { to: "/app/pictures?view=prompt", label: "New picture", icon: ImageIcon, hint: "An ad picture or poster" },
  { to: "/app/videos?view=prompt", label: "New video", icon: Video, hint: "A short promo video" },
  { to: "/app/calls?view=prompt", label: "Call assistant", icon: AudioLines, hint: "Calls back every new lead" },
];

/** A brand-new account's first screen: no side bar, one clear way in (owner, 2026-11-29). The side bar comes once
 *  they start something; "Show all pages" opens it straight away for anyone who wants to look around. */
function StartScreen({ first, onLaunch, onBrowse }) {
  const videoOn = useVideoOn();
  const starts = STARTS.filter((x) => videoOn === true || !x.to.startsWith("/app/videos"));
  return (
    <div className="mx-auto flex min-h-[calc(100dvh-9rem)] max-w-3xl flex-col justify-center py-6">
      <h1 className="text-center text-h1 font-semibold leading-tight text-strong">What do you want to start, {first}?</h1>
      <p className="mt-2 text-center text-body-lg text-muted">Pick one, or just describe it below. You can attach a picture or a document.</p>
      <div className="mt-8 flex justify-center">
        <Link to="/app/campaigns?view=prompt" className="btn-primary h-12 px-6 text-base"><Plus className="size-5" /> Create new campaign</Link>
      </div>
      <div className={cx("mt-6 grid grid-cols-2 gap-3", starts.length === 4 ? "sm:grid-cols-4" : "sm:grid-cols-3")}>
        {starts.map((x) => (
          <Link key={x.to} to={x.to} className="group rounded-xl bg-surface p-4 ring-1 ring-line hover:ring-line-strong">
            <x.icon className="size-5 text-muted group-hover:text-strong" />
            <span className="mt-3 block text-sm font-semibold text-strong">{x.label}</span>
            <span className="mt-0.5 block text-xs text-muted">{x.hint}</span>
          </Link>
        ))}
      </div>
      <div className="mt-10 lg:w-2/3 lg:pr-10"><AskBox hasPage={false} waiting={0} modules={[]} /></div>
      <div className="mt-6 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-sm">
        <button type="button" onClick={onLaunch} className="inline-flex items-center gap-1.5 font-medium text-brand hover:underline"><Sparkles className="size-4" /> Let AIMVA set it all up from my website</button>
        <button type="button" onClick={onBrowse} className="font-medium text-muted hover:text-strong hover:underline">Show all pages</button>
      </div>
    </div>
  );
}

/** Setup left half-way (tab closed after the first answer): Home sends the owner back to the same question. */
export default function DashboardGate() {
  const { user } = useAuth();
  const [resume] = useState(() => !!readSetup(user?.id)?.start);
  return resume ? <Navigate to="/start" replace /> : <Dashboard />;
}

function Dashboard() {
  const { user } = useAuth();
  const [params, setParams] = useSearchParams();
  const onboarding = useOnboarding();
  const ob = onboarding?.data;
  const steps = Object.fromEntries((ob?.steps || []).map((s) => [s.key, s.done]));
  // The 4-step path is only for accounts from before /start (design.md 3.3: new projects get the reveal instead).
  // Getting started until the first lead exists or the person skips the guide. Data decides, not a setting.
  const { active, loading: projectsLoading } = useProjectsContext();
  const starting = !!ob && !projectsLoading && !ob.dismissed && !steps.lead && !active?.set_up;
  const isClient = user?.workspace?.role === "client";
  const since = useLastVisit(user);
  const { data, reload, error } = useApi(starting || !ob || projectsLoading ? null : `/api/today?since=${encodeURIComponent(since)}`);
  const sites = useApi("/api/sites", []);
  useLeadEvents(() => { reload(); });
  const [launch, setLaunch] = useState(false);
  useEffect(() => { if (params.get("launch")) { setLaunch(true); params.delete("launch"); setParams(params, { replace: true }); } }, [params, setParams]);

  const hour = new Date().getHours();
  const greet = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
  const first = (user.name || "").split(" ")[0];

  if (ob && ob.started === false && !isClient) {
    return (
      <>
        <StartScreen first={first} onLaunch={() => setLaunch(true)}
          onBrowse={async () => { onboarding.setData({ ...ob, started: true }); }} />
        <Modal open={launch} onClose={() => setLaunch(false)} title="Launch something new" wide>
          <p className="-mt-1 mb-4 text-sm text-muted">One link or sentence. AIMVA builds the page, ad drafts, call-back assistant and follow-ups. Ads always wait for you.</p>
          <LaunchCard />
        </Modal>
      </>
    );
  }
  return (
    <div className="max-w-6xl">
    <div className="min-w-0">
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm text-muted">{new Date().toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" })}</p>
          <h1 className="mt-1 text-h1 font-semibold leading-tight text-strong">{starting ? `Welcome, ${first}` : `${greet}, ${first}`}</h1>
        </div>
      </div>

      {!isClient && ob && !projectsLoading && starting && (
        <div className="mb-10">
          <AskBox hasPage={(sites.data || []).length > 0} waiting={data?.waiting?.count || 0} modules={active?.modules || []} />
        </div>
      )}

      {!ob && onboarding?.error ? (
        <LoadErrorBar what="your home page" onRetry={onboarding.reload} className="max-w-3xl" />
      ) : !ob || projectsLoading ? (
        <div className="space-y-3" aria-label="Loading">{[0, 1, 2].map((i) => <div key={i} className="h-10 max-w-3xl animate-pulse rounded-lg bg-surface-2" style={{ opacity: 1 - i * 0.25 }} />)}</div>
      ) : starting ? (
        <>
          <FirstLeadPath status={ob} sites={sites.data} website={answersFrom(ob).website} onStatus={(s) => { onboarding.setData(s); sites.reload(); }} launch={<LaunchCard initialWhat={answersFrom(ob).website || ""} />} />
          <p className="mt-6 max-w-3xl text-xs text-muted">
            Know your way around already?{" "}
            <button type="button" className="font-medium text-brand hover:underline"
              onClick={async () => onboarding.setData(await post("/api/onboarding/dismiss", { dismissed: true }))}>Skip the guide</button>
            {" "}· Press <kbd>⌘K</kbd> to jump anywhere.
          </p>
        </>
      ) : (
        <>
          <Today t={data} error={error} onRetry={reload} isClient={isClient} />
          {!isClient && <div className="mt-10 lg:w-2/3 lg:pr-10"><AskBox hasPage={(sites.data || []).length > 0} waiting={data?.waiting?.count || 0} modules={active?.modules || []} chips={false} /></div>}
        </>
      )}

    </div>
      <Modal open={launch} onClose={() => setLaunch(false)} title="Launch something new" wide>
        <p className="-mt-1 mb-4 text-sm text-muted">One link or sentence. AIMVA builds the page, ad drafts, call-back assistant and follow-ups. Ads always wait for you.</p>
        <LaunchCard />
      </Modal>
    </div>
  );
}
