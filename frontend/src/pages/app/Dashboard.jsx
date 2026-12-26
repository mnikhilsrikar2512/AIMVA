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
import { timeAgo, useApi, useVideoOn } from "../../lib/hooks";
import { LaunchCard } from "../../components/Agents";
import { answersFrom } from "../../lib/onboardingAnswers";
import { LoadErrorBar } from "../../components/LoadError";
import { AskBox } from "../../components/AskBox";
import { markAutoRun } from "../../components/ModulePrompt";
import { useT } from "../../lib/i18n";
import { TONE, campaignTone } from "../../lib/tone";
import { readSetup } from "../../lib/setupResume";

export const SOURCE_TONE = { website: "brand", meta: "brand", google: "success", linkedin: "brand", whatsapp: "success", voice: "brand", manual: "neutral" };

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

function sinceWords(iso, firstVisit, lang) {
  const d = new Date(iso);
  if (lang === "hi") {
    if (Date.now() - d.getTime() <= 24.5 * 3600e3 && firstVisit) return "पिछले 24 घंटों में";
    const day = d.toDateString() === new Date().toDateString() ? "आज" : d.toLocaleDateString("hi-IN", { weekday: "long" });
    return `आपकी पिछली विज़िट (${day}, ${d.toLocaleTimeString("hi-IN", { hour: "numeric", minute: "2-digit" })}) से अब तक`;
  }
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
  const metaAds = useApi(isClient ? null : "/api/campaigns?platform=meta", []);
  const { t: tr, locale, lang } = useT();
  const navigate = useNavigate();
  const [paused, setPaused] = useState({});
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
  // Until a first Meta ad has gone out, posting the ready draft is Home's main action (design.md 13.2, owner 2026-12-22).
  const metaList = metaAds.data || [];
  const draft = !metaList.some((c) => c.external_id) && metaList.filter((c) => c.status === "draft").sort((a, b) => b.id - a.id)[0];
  if (draft) decisions.push({ key: "post", tone: "attention", short: "Post your first ad" });
  if (w.count) decisions.push({ key: "reply", tone: "danger", short: `${plural(w.count, "person", "people")} waiting${oldest ? `, oldest ${plural(oldest, "day")}` : ""}` });
  if (!isClient) attention.slice(0, 2).forEach((c) => decisions.push({ key: `c${c.id}`, tone: "attention", c, short: `${c.name} needs a look` }));
  if (t.welcome_not_sent.count > 0 && !isClient) decisions.push({ key: "welcome", tone: "attention", short: `${plural(t.welcome_not_sent.count, "welcome")} not sent` });
  if (fest && !draft) decisions.push({ key: "festival", tone: "attention", short: `${fest.name} ${festWhen}` });
  const shown = decisions.slice(0, 3);
  const urgent = shown.some((d) => d.tone === "danger");
  const tone = !shown.length ? "success" : urgent ? "danger" : "warm";
  const makeFestivalAd = () => { const p = `Run an ad for our ${fest.name} offer`; markAutoRun(p); navigate(moduleHref("campaigns", p)); };

  // Last 24 hours, in one sentence with real numbers.
  const n = t.new.count;
  const sources = Object.entries(t.new.by_source).map(([s, c]) => `${c} from ${SOURCE_WORD[s] || s}`);
  const firstVisit = Math.abs(Date.parse(t.since + "Z") - (Date.now() - 24 * 3600e3)) < 120e3;
  const day = [n ? `${plural(n, "new lead")} (${sources.join(", ")})` : "no new leads", t.won.count > 0 && `${plural(t.won.count, "sale")}${t.won.value ? ` worth ${inr(t.won.value)}` : ""}`,
    t.calls > 0 && `${plural(t.calls, "call")} answered for you`].filter(Boolean);
  // This week in money, one line: what the owner pays for (spent, enquiries, cost of each).
  // Junk (a number that can't be real) isn't counted as an enquiry; say so, or "1 new lead" above and "0 enquiries" here
  // read as a contradiction.
  // Hindi: the same facts, built here (word order differs too much for one template). Claude translation: native check.
  const SRC_HI = { website: "आपके पेज", meta: "Meta विज्ञापनों", google: "Google विज्ञापनों", linkedin: "LinkedIn विज्ञापनों", whatsapp: "WhatsApp", voice: "कॉल", manual: "हाथ से जोड़ी" };
  if (lang === "hi") {
    day.splice(0, day.length, ...[n ? `${n} नई लीड (${Object.entries(t.new.by_source).map(([s, c]) => `${SRC_HI[s] || s} से ${c}`).join(", ")})` : "कोई नई लीड नहीं",
      t.won.count > 0 && `${t.won.count} बिक्री${t.won.value ? `, कुल ${inr(t.won.value)}` : ""}`, t.calls > 0 && `आपके लिए ${t.calls} कॉल का जवाब दिया गया`].filter(Boolean));
  }
  const week = lang === "hi" ? [`${k.leads || 0} पूछताछ`, k.junk > 0 && `${k.junk} नकली नहीं गिनी गईं`, k.spend > 0 && `${inr(k.spend)} खर्च`,
    k.cpl && `विज्ञापनों से हर लीड ${inr(k.cpl)}`, k.won > 0 && `${k.won} बिक्री`, k.cpw && `विज्ञापनों से हर ग्राहक ${inr(k.cpw)}`].filter(Boolean) : [plural(k.leads || 0, "enquiry", "enquiries"), k.junk > 0 && `${k.junk} fake not counted`, k.spend > 0 && `${inr(k.spend)} spent`, k.cpl && `${inr(k.cpl)} per lead from ads`, k.won > 0 && plural(k.won, "sale"), k.cpw && `${inr(k.cpw)} per customer from ads`].filter(Boolean);

  // What is running: live ads first (worst health first), then published pages.
  const pages = ov.data ? [...(ov.data.products || []).flatMap((p) => p.pages), ...(ov.data.unassigned?.pages || [])].filter((p) => p.published) : [];
  const running = [
    ...campList.filter((c) => c.status === "active" && !paused[c.id]).sort((a, b) => (b.period_spend || 0) - (a.period_spend || 0)).map((c) => ({
      key: `c${c.id}`, to: `/app/results?campaign=${c.id}&days=7`, title: c.name, health: c.health, verdict: verdictOf(c), why: c.health_why,
      meta: `${PLATFORM[c.platform] || "Ad"} · ${plural(c.leads || 0, "lead")} · ${c.cpl ? `${inr(c.cpl)} a lead` : `${inr(c.period_spend || 0)} spent`}` })),
    ...pages.map((p) => ({ key: `p${p.id}`, to: `/app/pages?site=${p.id}`, title: p.name, health: null,
      meta: `Page${pages.filter((o) => o.name === p.name).length > 1 && p.slug ? ` /${p.slug}` : ""} · ${plural(p.visits || 0, "visit")}` })),
  ];
  const later = [t.later.follow_ups && [MessageCircle, `Send ${plural(t.later.follow_ups, "follow-up")} on WhatsApp`],
    t.later.calls && [Phone, `Ring ${plural(t.later.calls, "lead")} once it's 9am where they are`]].filter(Boolean);

  const card = "rounded-xl bg-surface p-4 ring-1 ring-line";
  const firstWaiting = w.leads[0];
  const names = w.leads.slice(0, 2).map((l) => l.name).join(", ");

  // Home v3 (owner 2026-12-18, "the whole page looks like a mess"): one calm header, the ask box first, each thing to
  // do as its own card with one main button, then what's running. Lead lists live on Leads, charts on Results.
  const Task = ({ dot, title, children, actions }) => (
    <article className={cx(card, "flex flex-col")}>
      <p className="flex items-center gap-2 text-sm font-semibold text-strong"><span className={cx("size-2 shrink-0 rounded-full", dot)} aria-hidden />{title}</p>
      <div className="mt-1.5 min-w-0 flex-1 text-body-sm text-muted">{children}</div>
      <div className="mt-4 flex flex-wrap items-center gap-2">{actions}</div>
    </article>
  );

  return (
    <div className="mx-auto flex max-w-5xl flex-col gap-6">
      <section aria-labelledby="status-h">
        <p className="text-body-sm text-muted">{new Date().toLocaleDateString(locale, { weekday: "long", month: "long", day: "numeric" })} · {greeting}</p>
        <h2 id="status-h" className="mt-1 flex items-center gap-2.5 text-h2 font-semibold leading-tight text-strong">
          <span className={cx("size-2.5 shrink-0 rounded-full", { success: "bg-success", danger: "bg-danger", warm: "bg-warm" }[tone])} aria-hidden />
          {shown.length ? (shown.length === 1 ? tr("1 thing needs you today") : tr("{n} things need you today", { n: shown.length })) : tr("You're all caught up")}
        </h2>
        <p className="mt-1.5 text-body-sm text-muted">
          {sinceWords(t.since + "Z", firstVisit, lang)}: <span className="text-ink">{day.join(", ")}{lang === "hi" ? "।" : "."}</span>
          {!isClient && ov.data && <> {lang === "hi" ? "इस हफ़्ते" : "This week"}: <span className="text-ink">{week.join(", ")}{lang === "hi" ? "।" : "."}</span>{" "}
            <Link to="/app/results" className="font-medium text-brand hover:underline">{tr("See the numbers")}</Link></>}
        </p>
      </section>

      <section aria-labelledby="decide-h">
        <h2 id="decide-h" className="mb-2 text-sm font-semibold text-strong">{tr("To do")}</h2>
        {!shown.length ? (
          <p className={cx(card, "text-sm text-muted")}>{tr("Nothing needs you right now. New leads and ads that need a look show up here first.")}</p>
        ) : (
          <div className={cx("grid gap-3 sm:grid-cols-2", shown.length > 2 && "lg:grid-cols-3")}>
            {shown.map((d) => d.key === "post" ? (
              <Task key="post" dot="bg-brand" title={tr("Your ad is ready to post")}
                actions={<Act x={{ label: tr("Post my ad"), to: `/app/campaigns/meta?id=${draft.id}&launch=1`, primary: true, icon: Megaphone }} />}>
                <span className="font-medium text-ink">{draft.name}</span>. {tr("{budget} a day plus GST, on {where}.", { budget: inr(draft.daily_budget),
                  where: (draft.targeting?.placements?.length ? draft.targeting.placements : ["facebook", "instagram"]).map((x) => x === "facebook" ? "Facebook" : "Instagram").join(` ${tr("and")} `) })}{" "}
                {tr("Nothing is spent until you press Spend.")}
              </Task>
            ) : d.key === "reply" ? (
              <Task key="reply" dot="bg-danger" title={tr(w.count === 1 ? "{n} person is waiting" : "{n} people are waiting", { n: w.count })}
                actions={<>{!isClient && firstWaiting && <Act x={{ label: tr("Reply now"), to: `/app/leads?lead=${firstWaiting.id}&reply=1`, primary: true, icon: MessageCircle }} />}
                  <Act x={{ label: tr("See all"), to: "/app/leads" }} /></>}>
                {names}{w.count > 2 ? ` and ${w.count - 2} more` : ""}.{oldest ? ` Oldest waiting ${plural(oldest, "day")}.` : ""}
                {k.hot ? <span className="ml-1 chip border-transparent bg-danger/10 text-danger">{k.hot} hot</span> : null}
              </Task>
            ) : d.c ? (
              <Task key={d.key} dot="bg-danger" title={tr(d.c.verdict === "pause" ? "An ad is spending without leads" : d.c.verdict === "fix" ? "An ad's leads cost too much" : "An ad needs a look")}
                actions={<><Act x={{ label: tr("Fix it"), to: `/app/results?campaign=${d.c.id}&days=7`, primary: true }} />
                  <Act x={{ label: tr("Pause it"), onClick: async () => { await patch(`/api/campaigns/${d.c.id}`, { status: "paused" }); setPaused((p) => ({ ...p, [d.c.id]: true })); } }} /></>}>
                <span className="font-medium text-ink">{d.c.name}</span>. <span className="line-clamp-2">{d.c.health_why}</span>
              </Task>
            ) : d.key === "festival" ? (
              <Task key="festival" dot="bg-warm" title={`${fest.name} is ${festWhen}`}
                actions={<Act x={{ label: tr("Make the ad"), onClick: makeFestivalAd, primary: true, icon: Sparkles }} />}>
                {tr("A festival offer brings more enquiries. AIMVA writes the ad and you check it before it goes live.")}
              </Task>
            ) : (
              <Task key="welcome" dot="bg-warm" title={t.welcome_not_sent.count === 1 ? "A welcome didn't go out" : `${t.welcome_not_sent.count} welcomes didn't go out`}
                actions={/connected/i.test(t.welcome_not_sent.why)
                  ? <Act x={{ label: tr("Connect WhatsApp"), to: "/app/settings?tab=integrations&connect=whatsapp&back=/app", primary: true }} />
                  : <Act x={{ label: tr("Send it yourself"), to: `/app/leads?lead=${t.welcome_not_sent.lead_id}`, primary: true }} />}>
                {t.welcome_not_sent.why || "The first message to a new lead failed."}
              </Task>
            ))}
          </div>
        )}
      </section>

      {!isClient && <AskBox hasPage={hasPage} waiting={w.count} modules={modules} chips={false} compact />}
      {!isClient && (
        <Link to="/app/new" className="flex items-center gap-3 rounded-[10px] px-4 py-3 text-sm ring-1 ring-line hover:bg-surface-2/50">
          <Plus className="size-4 shrink-0 text-brand" aria-hidden />
          <span className="min-w-0 flex-1"><span className="font-medium text-strong">I have something new</span> <span className="text-muted">A website, social page or brochure you didn't have before.</span></span>
          <ChevronRight className="size-4 shrink-0 text-muted" aria-hidden />
        </Link>
      )}

      {!isClient && (
        <section aria-labelledby="run-h" className={card}>
          <H id="run-h" right={<Link to="/app/results" className="text-xs font-medium text-brand hover:underline">{tr("See all")}</Link>}>{tr("What's running")}</H>
          {!ov.data ? <div className="h-16 animate-pulse rounded-lg bg-surface-2" aria-label="Loading" /> : running.length ? (
            <ul className="grid gap-x-6 sm:grid-cols-2">
              {running.slice(0, 6).map((r) => { const [hl, dot] = r.health ? HEALTH[r.health] || HEALTH.no_data : ["Live", "bg-success"]; return (
                <li key={r.key} className="border-b border-line last:border-0 sm:[&:nth-last-child(2):nth-child(odd)]:border-0">
                  <Link to={r.to} className="group flex items-center gap-2 py-2.5" title={r.why || undefined}>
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
          ) : <p className="py-2 text-sm text-muted">{tr("Nothing is live yet. Pages and ads show here the moment they go live.")}</p>}
          <p className="mt-2 border-t border-line pt-2 text-xs text-muted">
            {later.length ? <>Later today, AIMVA will {later.map(([, text]) => text.charAt(0).toLowerCase() + text.slice(1)).join(" and ")}.</> : tr("Nothing scheduled for later today.")}
          </p>
        </section>
      )}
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
      <h2 className="text-center text-h1 font-semibold leading-tight text-strong">Let's get you customers, {first}</h2>
      <p className="mt-2 text-center text-body-lg text-muted">Paste your website or Instagram link, or say what you sell in one line. AIMVA builds your page, ad drafts, call-back assistant and follow-ups.</p>
      <div className="mt-8"><LaunchCard bare /></div>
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

/** Parts of the sign-up checklist the owner skipped, one quiet line each, until they finish them (owner, 2026-12-21).
 *  Accounts from before the checklist have no record of it, so they never see this. */
const LEFT = {
  brand: ["Add your logo and colours", "so your pictures, ads and pages look like you."],
  you: ["Add your name and language", "so AIMVA greets you and shows customers' messages in your language."],
};
function FinishSetup({ checklist, className }) {
  const left = Object.keys(LEFT).filter((k) => checklist?.[k] === "skipped");
  if (!left.length) return null;
  return (
    <ul className={cx("mb-6 divide-y divide-line rounded-[10px] ring-1 ring-line", className)}>
      {left.map((k) => (
        <li key={k}>
          <Link to={`/start?section=${k}`} className="flex items-center gap-3 px-4 py-3 text-sm hover:bg-surface-2/50">
            <span aria-hidden className="size-2 shrink-0 rounded-full ring-1 ring-brand" />
            <span className="min-w-0 flex-1"><span className="font-medium text-strong">{LEFT[k][0]}</span> <span className="text-muted">{LEFT[k][1]}</span></span>
            <ChevronRight className="size-4 shrink-0 text-muted" />
          </Link>
        </li>
      ))}
    </ul>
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
  // Closed the tab or reloaded before the checklist ended: the first page is still held, so make it now (nothing else will).
  const pendingLaunch = !!ob?.answers?.pending_launch;
  useEffect(() => {
    if (!pendingLaunch || !active?.id) return;
    post("/api/start/name", { name: "", launch: true, project_id: active.id })
      .then(() => { onboarding?.reload?.(); sites.reload?.(); }).catch(() => {});
  }, [pendingLaunch, active?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (params.get("launch")) { setLaunch(true); params.delete("launch"); setParams(params, { replace: true }); } }, [params, setParams]);

  const { t: tr } = useT();
  const hour = new Date().getHours();
  const greet = tr(hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening");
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
          <h2 className="mt-1 text-h1 font-semibold leading-tight text-strong">{starting ? tr("Welcome, {name}", { name: first }) : `${greet}, ${first}`}</h2>
        </div>
      </div>}

      {!isClient && ob && !projectsLoading && starting && (
        <div className="mb-10">
          <AskBox hasPage={(sites.data || []).length > 0} waiting={data?.waiting?.count || 0} modules={active?.modules || []} />
        </div>
      )}

      {ob && !projectsLoading && !isClient && <FinishSetup checklist={ob.answers?.checklist} className={starting ? "max-w-3xl" : "mx-auto max-w-5xl"} />}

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
