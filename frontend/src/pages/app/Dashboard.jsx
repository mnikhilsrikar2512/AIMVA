import { useEffect, useState } from "react";
import { Link, Navigate, useSearchParams } from "react-router-dom";
import { AudioLines, Globe, Image as ImageIcon, Megaphone, MessageCircle, Plus, Sparkles, Video } from "lucide-react";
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
const arrow = (pct) => (pct == null ? "" : pct > 0 ? `↑ ${pct}%` : pct < 0 ? `↓ ${Math.abs(pct)}%` : "same");
const vsLastWeek = (pct) => (pct == null ? "no data for last week" : `${arrow(pct)} vs last week`);

/** Home for a running owner (owner 2026-12-03: "this is where it is right now", decide without context everywhere):
 *  one status line, at most three decisions, this week's three numbers. Everything else lives on its own page. */
function Today({ t, error, onRetry, isClient }) {
  const ov = useApi(isClient ? null : "/api/command/overview?days=7");
  const [paused, setPaused] = useState({});
  if (error && !t) return <LoadErrorBar what="today" onRetry={onRetry} className="max-w-3xl" />;
  if (!t) return <div className="space-y-3" aria-label="Loading">{[0, 1].map((i) => <div key={i} className="h-6 max-w-xl animate-pulse rounded-full bg-surface-2" />)}</div>;
  const k = ov.data?.kpis || {};
  const camps = Object.values(ov.data?.campaigns || {}).filter((c) => c.health === "attention" && !paused[c.id]);
  const w = t.waiting;
  const decisions = [];
  if (w.count) {
    const top = w.leads[0];
    const names = w.leads.slice(0, 3).map((l) => l.name).join(", ");
    decisions.push({ key: "reply", tone: "danger", short: `${plural(w.count, "person", "people")} waiting for a reply`,
      title: `${plural(w.count, "person is", "people are")} waiting for a reply${k.hot ? ` (${k.hot} hot)` : ""}`,
      why: `${names}${w.count > 3 ? ` and ${w.count - 3} more` : ""}. ${top ? `Longest wait: ${timeAgo(top.waiting_since).replace(/ ago$/, "")}.` : ""}`,
      actions: isClient ? [] : [
        top?.phone && { label: "Reply", to: `/app/leads?lead=${top.id}&reply=1`, primary: true, icon: MessageCircle },
        { label: `See all ${w.count}`, to: "/app/leads" }].filter(Boolean) });
  }
  if (!isClient) camps.slice(0, w.count ? 1 : 2).forEach((c) => decisions.push({ key: `c${c.id}`, tone: "attention", short: "an ad needs a look",
    title: `${c.name} needs a look`, why: c.health_why || "It is spending without bringing leads.",
    actions: [{ label: "Fix", to: `/app/results?campaign=${c.id}`, primary: true },
      { label: "Pause", onClick: async () => { await patch(`/api/campaigns/${c.id}`, { status: "paused" }); setPaused((p) => ({ ...p, [c.id]: true })); } }] }));
  if (t.welcome_not_sent.count > 0 && !isClient) {
    const wa = /connected/i.test(t.welcome_not_sent.why);
    decisions.push({ key: "welcome", tone: "attention", short: "a welcome didn't go out",
      title: `${t.welcome_not_sent.count === 1 ? "One welcome" : `${t.welcome_not_sent.count} welcomes`} didn't go out`,
      why: t.welcome_not_sent.why || "The first message to a new lead failed.",
      actions: [{ label: wa ? "Connect WhatsApp" : "Send it yourself", to: wa ? "/app/settings?tab=integrations" : `/app/leads?lead=${t.welcome_not_sent.lead_id}`, primary: true }] });
  }
  const shown = decisions.slice(0, 3);
  const n = t.new.count;
  const sources = Object.entries(t.new.by_source).map(([s, c]) => `${c} from ${SOURCE_WORD[s] || s}`);
  const firstVisit = Math.abs(Date.parse(t.since + "Z") - (Date.now() - 24 * 3600e3)) < 120e3;
  const later = [t.later.follow_ups && `send ${plural(t.later.follow_ups, "follow-up")} on WhatsApp`,
    t.later.calls && `ring ${plural(t.later.calls, "lead")} once it's 9am where they are`].filter(Boolean);
  const urgent = shown.some((d) => d.tone === "danger");
  const tone = !shown.length ? "success" : urgent ? "danger" : "warm";
  return (
    <div className="space-y-8">
      <section aria-labelledby="status-h">
        <h2 id="status-h" className={cx("flex items-center gap-2.5 text-h2 font-semibold", { success: "text-success", danger: "text-danger", warm: "text-warm" }[tone])}>
          <span className={cx("size-2.5 shrink-0 rounded-full", { success: "bg-success", danger: "bg-danger", warm: "bg-warm" }[tone])} aria-hidden />
          {shown.length ? `${decisions.length === 1 ? "1 thing needs" : `${decisions.length} things need`} you` : "On track"}
        </h2>
        <p className="mt-1 text-body-lg text-muted">
          {shown.length ? `${shown.map((d) => d.short).join(", ").replace(/^./, (c) => c.toUpperCase())}.` : "Nobody is waiting and nothing needs fixing."}{" "}
          {sinceWords(t.since + "Z", firstVisit)}: <span className="text-ink">{n ? `${n} new lead${n === 1 ? "" : "s"} (${sources.join(", ")})` : "no new leads"}{t.won.count > 0 ? `, ${plural(t.won.count, "sale")}${t.won.value ? ` worth ${inr(t.won.value)}` : ""}` : ""}{t.calls > 0 ? `, ${plural(t.calls, "call")} answered` : ""}.</span>
        </p>
      </section>

      <section aria-labelledby="decide-h">
        <h2 id="decide-h" className="mb-1 text-sm font-semibold text-strong">Decisions</h2>
        {shown.length ? (
          <ul className="divide-y divide-line border-y border-line">
            {shown.map((d) => (
              <li key={d.key} className="flex flex-col gap-3 py-3.5 sm:flex-row sm:items-center">
                <div className="min-w-0 flex-1">
                  <p className="flex items-center gap-2 text-sm font-semibold text-strong"><span className={cx("size-2 shrink-0 rounded-full", d.tone === "danger" ? "bg-danger" : "bg-warm")} aria-hidden />{d.title}</p>
                  <p className="mt-0.5 line-clamp-2 pl-4 text-sm text-muted">{d.why}</p>
                </div>
                {d.actions.length > 0 && (
                  <div className="flex shrink-0 gap-2 pl-4 sm:pl-0">
                    {d.actions.map((x) => x.to
                      ? <Link key={x.label} to={x.to} className={cx(x.primary ? "btn-primary" : "btn-subtle", "btn-sm")}>{x.icon && <x.icon className="size-3.5" />}{x.label}</Link>
                      : <button key={x.label} type="button" onClick={x.onClick} className="btn-subtle btn-sm">{x.label}</button>)}
                  </div>
                )}
              </li>
            ))}
          </ul>
        ) : <p className="border-y border-line py-3.5 text-sm text-muted">Nothing needs you right now. New leads and ads that need a look land here first.</p>}
      </section>

      {!isClient && (
        <section aria-labelledby="week-h">
          <h2 id="week-h" className="mb-1 text-sm font-semibold text-strong">This week</h2>
          {ov.data ? (
            <div className="grid grid-cols-3 divide-x divide-line border-y border-line py-3">
              <Stat label="Leads" tone="neutral" value={k.leads || 0} sub={vsLastWeek(k.leads_change)} />
              <Stat label="Spent" tone="neutral" value={inr(k.spend || 0)} sub={vsLastWeek(k.spend_change)} />
              <Stat label="Sales" tone="neutral" value={k.won || 0} sub={k.revenue ? `${inr(k.revenue)} earned` : "none yet"} />
            </div>
          ) : <div className="h-20 animate-pulse rounded-lg bg-surface-2" aria-label="Loading" />}
        </section>
      )}

      <div className="space-y-2 text-sm">
        {later.length > 0 && !isClient && <p className="text-muted">Later today AIMVA will {later.join(" and ")}. Nothing for you to do.</p>}
        <Link to="/app/results" className="inline-block font-medium text-brand hover:underline">See all activity and numbers</Link>
      </div>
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
      <div className="mt-8"><AskBox hasPage={false} waiting={0} modules={[]} /></div>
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
    <div className="max-w-[44rem]">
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
          {!isClient && <div className="mt-8"><AskBox hasPage={(sites.data || []).length > 0} waiting={data?.waiting?.count || 0} modules={active?.modules || []} chips={false} /></div>}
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
