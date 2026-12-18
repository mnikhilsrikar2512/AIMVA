import { useEffect, useState } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { AudioLines, ChevronRight, Globe, Image as ImageIcon, Megaphone, MessageCircle, Phone, Plus, Search, Sparkles, User, Video } from "lucide-react";
import { Modal, Stat, cx } from "../../components/ui";
import { useOnboarding, useProjectsContext } from "../../components/AppLayout";
import { FirstLeadPath } from "../../components/Onboarding";
import { patch, post } from "../../lib/api";
import { useLeadEvents } from "../../lib/live";
import { useAuth } from "../../lib/auth";
import { moduleHref, projectKey } from "../../lib/projects";
import { timeAgo, useApi, useFit, useVideoOn } from "../../lib/hooks";
import { LaunchCard } from "../../components/Agents";
import { answersFrom } from "../../lib/onboardingAnswers";
import { LoadErrorBar } from "../../components/LoadError";
import { AskBox } from "../../components/AskBox";
import { markAutoRun } from "../../components/ModulePrompt";
import { Mascot, homeLine, useMascotCue } from "../../components/Mascot";
import { TONE, campaignTone } from "../../lib/tone";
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
const daysSince = (iso) => (iso ? Math.max(0, Math.floor((Date.now() - Date.parse(iso.endsWith("Z") ? iso : iso + "Z")) / 864e5)) : 0);
const SOURCE_ICON = { website: Globe, meta: Megaphone, google: Search, linkedin: Megaphone, whatsapp: MessageCircle, voice: Phone, manual: User };
const PLATFORM = { meta: "Meta", google: "Google", linkedin: "LinkedIn" };
const HEALTH = {
  great: ["Doing well", "bg-success"], ok: ["OK", "bg-warm"], learning: ["Learning", "bg-warm"], attention: ["Needs a look", "bg-danger"],
  paused: ["Paused", "bg-line-strong"], no_data: ["No data yet", "bg-line-strong"], untracked: ["Not tracked", "bg-line-strong"], draft: ["Draft", "bg-line-strong"],
};
// Green = making money, red = losing it, yellow = neither yet (lib/tone.js).
const VERDICT = { scale: "Spend more", pause: "Pause it", fix: "Fix it" };
const verdictOf = (c) => [VERDICT[c.verdict] || (c.health === "attention" ? "Needs a look" : ["learning", "no_data", "untracked"].includes(c.health) ? "Too early" : "Keep going"), TONE[campaignTone(c.health, c.verdict)].chip];

function Act({ x }) {
  return x.to
    ? <Link to={x.to} className={cx(x.primary ? "btn-primary" : "btn-subtle", "btn-sm shrink-0")}>{x.icon && <x.icon className="size-3.5" />}{x.label}</Link>
    : <button type="button" onClick={x.onClick} className={cx(x.primary ? "btn-primary" : "btn-subtle", "btn-sm shrink-0")}>{x.icon && <x.icon className="size-3.5" />}{x.label}</button>;
}
function H({ id, children, right }) {
  return <div className="mb-1 flex items-baseline justify-between gap-3"><h2 id={id} className="text-sm font-semibold text-strong">{children}</h2>{right}</div>;
}

/** Home for a running owner (owner 2026-12-03: see where things stand and decide; v2 after "too vague and simple"):
 *  a specific status line, concrete decisions, this week with trends, the pipeline, and what is running. */
function Today({ t, error, onRetry, isClient, greeting, hasPage, modules }) {
  const ov = useApi(isClient ? null : "/api/command/overview?days=7");
  const navigate = useNavigate();
  const [paused, setPaused] = useState({});
  const [taps, setTaps] = useState(0);
  const [leadsRef, leadFit] = useFit(53);
  const [runRef, runFit] = useFit(57);
  const cue = useMascotCue();  // a cue (busy, cheer, sorry) wins over the usual line; above the early returns (hook order)
  if (error && !t) return <LoadErrorBar what="today" onRetry={onRetry} className="max-w-3xl" />;
  if (!t) return <div className="space-y-3" aria-label="Loading">{[0, 1].map((i) => <div key={i} className="h-6 max-w-xl animate-pulse rounded-full bg-surface-2" />)}</div>;
  const k = ov.data?.kpis || {};
  const campList = ov.data ? [...(ov.data.products || []).flatMap((p) => p.campaigns || []), ...(ov.data.unassigned?.campaigns || [])] : [];
  const attention = campList.filter((c) => c.status === "active" && !paused[c.id] && (c.verdict === "pause" || c.verdict === "fix" || c.health === "attention"))
    .sort((a, b) => (b.period_spend || 0) - (a.period_spend || 0));
  const w = t.waiting;
  const oldest = Math.max(0, ...w.leads.map((l) => daysSince(l.waiting_since)));

  // Home is a short to-do list (owner, 2026-12-13): at most three cards, each done in one tap. Charts live on Results.
  const fest = !isClient && t.festival ? t.festival : null;
  const festWhen = fest ? (fest.days === 0 ? "today" : `in ${plural(fest.days, "day")}`) : "";
  const decisions = [];
  if (w.count) decisions.push({ key: "reply", tone: "danger", short: `${plural(w.count, "person", "people")} waiting${oldest ? `, oldest ${plural(oldest, "day")}` : ""}` });
  if (!isClient) attention.slice(0, 2).forEach((c) => decisions.push({ key: `c${c.id}`, tone: "attention", c, short: `${c.name} needs a look` }));
  if (t.welcome_not_sent.count > 0 && !isClient) decisions.push({ key: "welcome", tone: "attention", short: `${plural(t.welcome_not_sent.count, "welcome")} not sent` });
  if (fest) decisions.push({ key: "festival", tone: "attention", short: `${fest.name} ${festWhen}` });
  const shown = decisions.slice(0, 3);
  const urgent = shown.some((d) => d.tone === "danger");
  const tone = !shown.length ? "success" : urgent ? "danger" : "warm";
  const makeFestivalAd = () => { const p = `A ${fest.name} offer ad for my business`; markAutoRun(p); navigate(moduleHref("campaigns", p)); };

  // Last 24 hours, in one sentence with real numbers.
  const n = t.new.count;
  const sources = Object.entries(t.new.by_source).map(([s, c]) => `${c} from ${SOURCE_WORD[s] || s}`);
  const firstVisit = Math.abs(Date.parse(t.since + "Z") - (Date.now() - 24 * 3600e3)) < 120e3;
  const day = [n ? `${plural(n, "new lead")} (${sources.join(", ")})` : "no new leads", t.won.count > 0 && `${plural(t.won.count, "sale")}${t.won.value ? ` worth ${inr(t.won.value)}` : ""}`,
    t.calls > 0 && `${plural(t.calls, "call")} answered for you`].filter(Boolean);
  // This week in money, one line: what the owner pays for (spent, enquiries, cost of each).
  // Junk (a number that can't be real) isn't counted as an enquiry; say so, or "1 new lead" above and "0 enquiries" here
  // read as a contradiction.
  const week = [plural(k.leads || 0, "enquiry", "enquiries"), k.junk > 0 && `${k.junk} junk not counted`, k.spend > 0 && `${inr(k.spend)} spent`, k.cpl && `${inr(k.cpl)} each`, k.won > 0 && plural(k.won, "sale")].filter(Boolean);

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

  // The mascot greets with a line that fits the moment: a nudge when something waits, a cheer when all is well.
  const adsWaiting = shown.filter((d) => d.c).length;
  const line = cue || (!w.count && adsWaiting
    ? { mood: "pointing", say: adsWaiting === 1 ? "One ad needs a look. It's under To do." : `${adsWaiting} ads need a look. They're under To do.` }
    : homeLine({ waiting: w.count, live: running.length, leads: k.leads || 0, taps }));
  const wide = typeof window !== "undefined" && window.innerWidth >= 1024;  // phones stack and scroll: fixed counts there
  const leadRows = wide ? Math.min(leadFit, 8) : 3;
  const runRows = wide ? Math.min(runFit, 8) : 4;
  const card = "flex min-h-0 flex-col overflow-hidden rounded-xl bg-surface p-4 ring-1 ring-line";

  return (
    <div className="flex flex-col gap-4 lg:h-[calc(100dvh-8.5rem)] lg:min-h-[34rem]">
      <section aria-labelledby="status-h" className="flex shrink-0 items-center gap-4">
        <div className="min-w-0 flex-1">
          <p className="text-body-sm text-muted">{new Date().toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" })} · {greeting}</p>
          <h1 id="status-h" className={cx("mt-0.5 flex items-center gap-x-2.5 whitespace-nowrap text-h2 font-semibold leading-tight", { success: "text-success", danger: "text-danger", warm: "text-warm" }[tone])}>
            <span className={cx("size-2.5 shrink-0 rounded-full", { success: "bg-success", danger: "bg-danger", warm: "bg-warm" }[tone])} aria-hidden />
            {shown.length ? `${shown.length === 1 ? "1 thing needs" : `${shown.length} things need`} you` : "On track"}
            {shown.length > 0 && <span className="min-w-0 truncate font-normal text-strong">· {shown.map((d) => d.short).join(" · ")}</span>}
          </h1>
          <p className="mt-1 truncate text-body-sm text-muted">{sinceWords(t.since + "Z", firstVisit)}: <span className="text-ink">{day.join(", ")}.</span>{!shown.length && " Nobody is waiting and nothing needs fixing."}</p>
          {!isClient && ov.data && (
            <p className="mt-0.5 truncate text-body-sm text-muted">This week: <span className="text-ink">{week.join(", ")}.</span>{" "}
              <Link to="/app/results" className="font-medium text-brand hover:underline">See the numbers</Link></p>
          )}
        </div>
        <div className="hidden shrink-0 items-center gap-2 sm:flex">
          <p role="status" className="max-w-64 self-center rounded-xl rounded-br-sm bg-surface px-3 py-2 text-body-sm leading-snug text-strong shadow-[var(--shadow-lift)] ring-1 ring-line">{line.say}</p>
          <Mascot mood={line.mood} size={80} arrive="pop" label="AIMVA mascot" onTap={() => setTaps((x) => x + 1)} />
        </div>
      </section>

      <div className={cx("grid min-h-0 flex-1 grid-cols-1 gap-3", !isClient && "lg:grid-cols-3")}>
        <section aria-labelledby="decide-h" className={cx(card, !isClient && "lg:col-span-2")}>
          <H id="decide-h">To do</H>
          {!shown.length ? <p className="py-2 text-sm text-muted">Nothing needs you right now. New leads and ads that need a look land here first.</p> : (
            <div className="flex min-h-0 flex-1 flex-col gap-4">
              {shown.map((d) => d.key === "reply" ? (
                <div key="reply" className="flex min-h-0 flex-1 flex-col">
                  <p className="flex items-center gap-2 text-sm font-semibold text-strong"><span className="size-2 rounded-full bg-danger" aria-hidden />
                    {plural(w.count, "person is", "people are")} waiting{k.hot ? <span className="chip border-transparent bg-danger/10 text-danger">{k.hot} hot</span> : null}</p>
                  <ul ref={leadsRef} className="mt-1 min-h-0 flex-1 divide-y divide-line overflow-hidden lg:min-h-28">
                    {w.leads.slice(0, leadRows).map((l) => { const Ico = SOURCE_ICON[l.source] || User; return (
                      <li key={l.id} className="flex items-center gap-2.5 py-2">
                        <Link to={`/app/leads?lead=${l.id}`} className="flex min-w-0 flex-1 items-center gap-2.5">
                          <span className="grid size-7 shrink-0 place-items-center rounded-full bg-surface-2 text-muted" title={SOURCE_WORD[l.source] || l.source}><Ico className="size-3.5" /></span>
                          <span className="min-w-0">
                            <span className="flex items-center gap-x-2 text-sm">
                              <span className="truncate font-semibold text-strong hover:underline">{l.name}</span>
                              {l.score >= 70 && <span className="chip shrink-0 border-transparent bg-danger/10 text-danger">Hot</span>}
                            </span>
                            <span className="block truncate text-xs text-muted"><span className="text-warm">waiting {plural(daysSince(l.waiting_since), "day")}</span>{l.message ? ` · ${l.message}` : ""}</span>
                          </span>
                        </Link>
                        {!isClient && l.phone && <Act x={{ label: "Reply", to: `/app/leads?lead=${l.id}&reply=1`, primary: true, icon: MessageCircle }} />}
                      </li>
                    ); })}
                  </ul>
                  {w.count > leadRows && <Link to="/app/leads" className="shrink-0 text-sm font-medium text-brand hover:underline">See all {w.count} waiting</Link>}
                </div>
              ) : d.c ? (
                <div key={d.key} className="shrink-0">
                  <p className="flex items-center gap-2 text-sm font-semibold text-strong"><span className="size-2 rounded-full bg-danger" aria-hidden />{d.c.verdict === "pause" ? "An ad is spending without leads" : d.c.verdict === "fix" ? "An ad's leads cost too much" : "An ad needs a look"}</p>
                  <p className="mt-1 truncate text-sm font-semibold text-strong">{d.c.name} <span className="font-normal text-muted">· {PLATFORM[d.c.platform] || "Ad"}</span></p>
                  <p className="line-clamp-2 text-xs text-muted">{d.c.health_why}</p>
                  <div className="mt-2 flex flex-wrap items-center gap-2">
                    <span className="mr-auto text-xs tabular-nums text-muted">{inr(d.c.period_spend || 0)} this week · {plural(d.c.leads || 0, "lead")}</span>
                    <Act x={{ label: "Fix", to: `/app/results?campaign=${d.c.id}`, primary: true }} />
                    <Act x={{ label: "Pause it", onClick: async () => { await patch(`/api/campaigns/${d.c.id}`, { status: "paused" }); setPaused((p) => ({ ...p, [d.c.id]: true })); } }} />
                  </div>
                </div>
              ) : d.key === "festival" ? (
                <div key="festival" className="shrink-0">
                  <p className="flex items-center gap-2 text-sm font-semibold text-strong"><span className="size-2 rounded-full bg-warm" aria-hidden />{fest.name} is {festWhen}</p>
                  <div className="mt-1 flex items-center gap-2">
                    <p className="line-clamp-2 min-w-0 flex-1 text-xs text-muted">A festival offer brings more enquiries. AIMVA writes the ad, you check it before it goes live.</p>
                    <Act x={{ label: "Make the ad", onClick: makeFestivalAd, primary: true, icon: Sparkles }} />
                  </div>
                </div>
              ) : (
                <div key="welcome" className="shrink-0">
                  <p className="flex items-center gap-2 text-sm font-semibold text-strong"><span className="size-2 rounded-full bg-warm" aria-hidden />{t.welcome_not_sent.count === 1 ? "A welcome didn't go out" : `${t.welcome_not_sent.count} welcomes didn't go out`}</p>
                  <div className="mt-1 flex items-center gap-2">
                    <p className="line-clamp-2 min-w-0 flex-1 text-xs text-muted">{t.welcome_not_sent.why || "The first message to a new lead failed."}</p>
                    {/connected/i.test(t.welcome_not_sent.why)
                      ? <Act x={{ label: "Connect WhatsApp", to: "/app/settings?tab=integrations", primary: true }} />
                      : <Act x={{ label: "Send it yourself", to: `/app/leads?lead=${t.welcome_not_sent.lead_id}`, primary: true }} />}
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {!isClient && (
          <section aria-labelledby="run-h" className={card}>
            <H id="run-h" right={<Link to="/app/results" className="text-xs font-medium text-brand hover:underline">See all</Link>}>What's running</H>
            {!ov.data ? <div className="h-32 animate-pulse rounded-lg bg-surface-2" aria-label="Loading" /> : running.length ? (
              <ul ref={runRef} className="min-h-0 flex-1 divide-y divide-line overflow-hidden lg:min-h-28">
                {running.slice(0, runRows).map((r) => { const [hl, dot] = r.health ? HEALTH[r.health] || HEALTH.no_data : ["Live", "bg-success"]; return (
                  <li key={r.key}>
                    <Link to={r.to} className="group flex items-center gap-2 py-2" title={r.why || undefined}>
                      <span className="min-w-0 flex-1">
                        <span className="flex items-center gap-2"><span className="truncate text-sm font-medium text-strong group-hover:underline">{r.title}</span>
                          {r.verdict && <span className={cx("chip shrink-0 border-transparent", r.verdict[1])}>{r.verdict[0]}</span>}</span>
                        <span className="flex items-center gap-1.5 truncate text-xs text-muted"><span className={cx("size-1.5 shrink-0 rounded-full", dot)} aria-hidden />{hl} · {r.meta}</span>
                      </span>
                      <ChevronRight className="size-4 shrink-0 text-muted group-hover:text-strong" aria-hidden />
                    </Link>
                  </li>
                ); })}
              </ul>
            ) : <p className="py-2 text-sm text-muted">Nothing is live yet. Pages and ads show here the moment they go live.</p>}
            {running.length > runRows && <Link to="/app/results" className="shrink-0 text-sm font-medium text-brand hover:underline">See all {running.length} on Results</Link>}
            <p className="mt-2 flex shrink-0 items-center gap-1.5 border-t border-line pt-2 text-xs text-muted">
              {later.length ? <>Later today, AIMVA will {later.map(([, text]) => text.charAt(0).toLowerCase() + text.slice(1)).join(" and ")}.</> : "Nothing scheduled for later today."}
            </p>
          </section>
        )}
      </div>

      {!isClient && <AskBox hasPage={hasPage} waiting={w.count} modules={modules} chips={false} />}
    </div>
  );
}

const STARTS = [
  { to: "/app/pages?view=prompt", label: "A page", icon: Globe, hint: "A landing page with a lead form" },
  { to: "/app/pictures?view=prompt", label: "A picture", icon: ImageIcon, hint: "An ad picture or poster" },
  { to: "/app/videos?view=prompt", label: "A video", icon: Video, hint: "A short promo video" },
  { to: "/app/calls?view=prompt", label: "A call assistant", icon: AudioLines, hint: "Calls back every new lead" },
];

/** A brand-new account's first screen: one box (owner, 2026-12-13). A link or one sentence builds the page, ad drafts and
 *  replies, and ends on "You're live, share this link". Making just one thing stays a small link row underneath. */
function StartScreen({ first, onBrowse }) {
  const videoOn = useVideoOn();
  const starts = STARTS.filter((x) => videoOn === true || !x.to.startsWith("/app/videos"));
  return (
    <div className="mx-auto flex min-h-[calc(100dvh-9rem)] max-w-3xl flex-col justify-center py-6">
      <h1 className="text-center text-h1 font-semibold leading-tight text-strong">Let's get you customers, {first}</h1>
      <p className="mt-2 text-center text-body-lg text-muted">Paste your website or Instagram link, or say what you sell in one line. AIMVA does the rest.</p>
      <div className="mt-8"><LaunchCard /></div>
      <div className="mt-6 flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-sm">
        <span className="text-muted">Or make one thing:</span>
        {[{ to: "/app/campaigns?view=prompt", label: "An ad" }, ...starts].map((x) => (
          <Link key={x.to} to={x.to} className="font-medium text-brand hover:underline">{x.label}</Link>
        ))}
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
        <StartScreen first={first} onBrowse={async () => { onboarding.setData({ ...ob, started: true }); }} />
      </>
    );
  }
  return (
    <div className={data && !starting ? "" : "max-w-6xl"}>
    <div className="min-w-0">
      {(starting || !ob || projectsLoading) && <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-sm text-muted">{new Date().toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" })}</p>
          <h1 className="mt-1 text-h1 font-semibold leading-tight text-strong">{starting ? `Welcome, ${first}` : `${greet}, ${first}`}</h1>
        </div>
      </div>}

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
          <Today t={data} error={error} onRetry={reload} isClient={isClient} greeting={`${greet}, ${first}`}
            hasPage={(sites.data || []).length > 0} modules={active?.modules || []} />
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
