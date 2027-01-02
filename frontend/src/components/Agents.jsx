import { useEffect, useState } from "react";
import { tr } from "../lib/i18n";
import { Link } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import { ArrowRight, Bot, Check, CircleDashed, Clock, Globe, Minus, Rocket, X } from "lucide-react";
import { toast } from "sonner";
import { Button, Card, Chip, cx, Select } from "./ui";
import { get, post, put } from "../lib/api";
import { LoadErrorBar } from "./LoadError";
import { parseServerDate, timeAgo, useApi } from "../lib/hooks";
import { useAgentEvents } from "../lib/live";
import { ease } from "./Motion";
import { useAuth } from "../lib/auth";
import { adPlatformOn } from "../lib/modules";

/*
 * The work agents (backend: app/agents) show up where their work lands rather than on a page of their own:
 * the Launch card and activity feed on the Dashboard, the Concierge switch in Leads, Autopilot in Command Center.
 */

const STEP_ICON = { done: [Check, "bg-success text-white"], skipped: [Minus, "bg-surface-2 text-muted"], failed: [X, "bg-danger/100 text-white"] };

function Steps({ steps, running }) {
  return (
    <ol className="space-y-2.5">
      <AnimatePresence initial={false}>
        {steps.map((s, i) => {
          const [Icon, tone] = STEP_ICON[s.status] || STEP_ICON.done;
          return (
            <motion.li key={i} initial={{ opacity: 0, x: -8 }} animate={{ opacity: 1, x: 0 }} transition={{ duration: 0.35, ease }} className="flex gap-3">
              <span className={cx("mt-0.5 grid size-5 shrink-0 place-items-center rounded-full", tone)}><Icon className="size-3" strokeWidth={3} /></span>
              <span className="min-w-0 text-sm">
                <span className="font-medium text-strong">{s.label}</span>
                {s.detail && <span className="block text-xs text-muted">{s.detail}</span>}
              </span>
            </motion.li>
          );
        })}
      </AnimatePresence>
      {running && (
        <li className="flex items-center gap-3 text-sm text-muted">
          <CircleDashed className="size-5 text-brand" /> Working on the next step…
        </li>
      )}
    </ol>
  );
}

const PLATFORMS = [["meta", "Meta"], ["google", "Google"], ["linkedin", "LinkedIn"]];

/** One link, brochure or sentence → product, page, ad drafts, voice assistant and follow-ups (the Launch Agent). */
export function LaunchCard({ initialWhat = "", bare = false } = {}) {
  const { data: docs } = useApi("/api/references?kind=document", []);
  const { user } = useAuth();
  // One box first (owner, 2026-12-13): brochure, budget and platforms wait under "More options"; the page goes live by
  // default so the owner ends with a link to share. Ads still never go live without them.
  const [f, setF] = useState({ what: initialWhat, reference_id: "", monthly_budget: "", platforms: ["meta"], publish: true });
  const [more, setMore] = useState(false);
  const [job, setJob] = useState(null);
  const [busy, setBusy] = useState(false);
  useAgentEvents((d) => { if (job && d.job.id === job.id) setJob(d.job); });
  useEffect(() => {  // coming back to a launch that's running (or just finished) shows it again
    get("/api/agents/jobs?kind=launch&limit=1").then(([j]) => {
      const fresh = j && Date.now() - parseServerDate(j.created_at).getTime() < 15 * 60 * 1000;
      if (j && (j.status === "queued" || j.status === "running" || fresh)) setJob(j);
    }).catch(() => {});
  }, []);

  const isUrl = /^(https?:\/\/)?[\w-]+(\.[\w-]+)+(\/\S*)?$/i.test(f.what.trim());
  const start = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      const j = await post("/api/agents/launch", {
        url: isUrl ? f.what.trim() : "", description: isUrl ? "" : f.what.trim(), reference_id: f.reference_id ? Number(f.reference_id) : null,
        monthly_budget: Number(f.monthly_budget) || 0, platforms: f.platforms, publish: f.publish,
      });
      setJob(j);
    } catch (err) { toast.error(err.message); } finally { setBusy(false); }
  };
  const running = job && (job.status === "queued" || job.status === "running");
  useEffect(() => {  // live events update the steps; polling covers a dropped connection
    if (!running) return;
    const t = setInterval(() => get(`/api/agents/jobs/${job.id}`).then(setJob).catch(() => {}), 3000);
    return () => clearInterval(t);
  }, [running, job?.id]);

  return (
    <Card className="relative overflow-hidden">
      {!bare && <div className="relative flex items-start gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-md bg-surface-2 text-strong"><Rocket className="size-5" /></span>
        <div className="min-w-0">
          <h2 className="font-semibold text-strong">Launch from a link or a sentence</h2>
          <p className="text-sm text-muted">Paste your website or describe what you sell. AIMVA builds the landing page, ad drafts, call-back assistant and follow-ups for you.</p>
        </div>
      </div>}

      {!job ? (
        <form onSubmit={start} className={cx("relative space-y-3", !bare && "mt-4")}>
          <div className="relative">
            <Globe className="pointer-events-none absolute left-3.5 top-3.5 size-4 text-muted" />
            <textarea className="input min-h-[52px] pl-10" rows={2} required={!f.reference_id} maxLength={1000} value={f.what}
              onChange={(e) => setF({ ...f, what: e.target.value })}
              placeholder="yourwebsite.com, or “3 BHK flats in Kokapet from ₹1.2 Cr, ready by 2027”" />
          </div>
          {more && <div className="grid gap-3 sm:grid-cols-3">
            <Select  value={f.reference_id} onChange={(e) => setF({ ...f, reference_id: e.target.value })} aria-label="Brochure">
              <option value="">No brochure</option>
              {docs.map((d) => <option key={d.id} value={d.id}>{d.filename}</option>)}
            </Select>
            <input className="input" type="number" min="0" inputMode="numeric" placeholder="Monthly ad budget (₹)" value={f.monthly_budget}
              onChange={(e) => setF({ ...f, monthly_budget: e.target.value })} aria-label="Monthly ad budget" />
            <div className="flex flex-wrap items-center gap-1.5">
              {PLATFORMS.map(([v, l]) => {
                const on = f.platforms.includes(v);
                if (!adPlatformOn(user, v)) return (  // not tested live yet: shown, not selectable
                  <span key={v} aria-disabled="true" className="flex cursor-not-allowed items-center gap-1.5 rounded-full bg-surface-2 px-3 py-1.5 text-xs font-medium text-muted">{l}<Chip>Coming soon</Chip></span>
                );
                return (
                  <button key={v} type="button" aria-pressed={on} onClick={() => setF({ ...f, platforms: on ? f.platforms.filter((x) => x !== v) : [...f.platforms, v] })}
                    className={cx("rounded-full px-3 py-1.5 text-xs font-medium transition", on ? "bg-strong text-white" : "bg-surface-2 text-ink hover:bg-accent-soft")}>{l}</button>
                );
              })}
            </div>
          </div>}
          {more && <div className="flex flex-wrap items-center justify-between gap-3">
            <label className="flex items-center gap-2 text-sm text-ink">
              <input type="checkbox" className="size-4 accent-brand" checked={f.publish} onChange={(e) => setF({ ...f, publish: e.target.checked })} />
              Put the page live straight away <span className="text-muted">(ads always wait for you)</span>
            </label>
          </div>}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <button type="button" className="text-sm font-medium text-muted hover:text-strong hover:underline" aria-expanded={more} onClick={() => setMore((m) => !m)}>{more ? "Fewer options" : "More options"}</button>
            <Button type="submit" busy={busy}><Bot className="size-4" /> Do it for me</Button>
          </div>
        </form>
      ) : (
        <div className="relative mt-5">
          <Steps steps={job.steps || []} running={running} />
          {job.status === "done" && job.result?.live && job.result?.site_url && <LiveLink url={job.result.site_url} />}
          {job.status === "done" && job.result?.next?.length > 0 && (
            <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease }} className="mt-5 rounded-2xl bg-surface-2/70 p-4">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted">Left for you</p>
              <ul className="space-y-1.5">
                {job.result.next.map((n) => (
                  <li key={n.title}>
                    <Link to={n.link} className="group flex items-center justify-between gap-3 rounded-xl px-2 py-1.5 text-sm hover:bg-white">
                      <span><b className="font-semibold text-strong">{n.title}</b> <span className="text-muted">{n.detail}</span></span>
                      <ArrowRight className="size-4 shrink-0 text-muted transition group-hover:translate-x-0.5 group-hover:text-brand" />
                    </Link>
                  </li>
                ))}
              </ul>
            </motion.div>
          )}
          {!running && <button type="button" className="btn-ghost btn-sm mt-4" onClick={() => setJob(null)}>Launch something else</button>}
        </div>
      )}
    </Card>
  );
}

/** The launch's payoff: the page is live, here is the link to share (WhatsApp first: where owners' customers are). */
function LiveLink({ url }) {
  const copy = async () => { try { await navigator.clipboard.writeText(url); toast("Link copied."); } catch { toast.error("Couldn't copy. Select the link and copy it."); } };
  return (
    <div className="mt-5 rounded-2xl bg-success/10 p-4 ring-1 ring-success/30">
      <p className="font-semibold text-strong">You're live. Share this link</p>
      <p className="mt-1 break-all text-sm"><a href={url} target="_blank" rel="noreferrer" className="font-medium text-brand hover:underline">{url}</a></p>
      <div className="mt-3 flex flex-wrap gap-2">
        <a className="btn-primary btn-sm" href={`https://wa.me/?text=${encodeURIComponent(url)}`} target="_blank" rel="noreferrer">Share on WhatsApp</a>
        <button type="button" className="btn-subtle btn-sm" onClick={copy}>Copy link</button>
      </div>
    </div>
  );
}

/** What a switched-on agent still needs before it can send (server: agents.waiting_for). Used by every place that says "On". */
export const WAITING = {
  whatsapp: { text: "Waiting for your WhatsApp number. Until then AIMVA writes each message and you send it from your phone.", label: "Connect WhatsApp",
    to: "/app/settings?tab=integrations&connect=whatsapp&back=" },
  template: { text: "Waiting for an approved first message. WhatsApp needs one before a business can write first.", label: "Add your template",
    to: "/app/whatsapp?templates=1" },
};
export const waitingLink = (w) => (w.to.endsWith("back=") ? w.to + encodeURIComponent(window.location.pathname) : w.to);

/** On/off (and suggest/auto) for one agent, shown on the page whose work it does. */
export function AgentSwitch({ kind, title, text, modes }) {
  const { data: agents, setData, loading, error, reload } = useApi("/api/agents", []);
  const found = agents.find((x) => x.kind === kind);
  const a = found || {};  // while it loads the row keeps its place, with nothing chosen and nothing to press
  const [saving, setSaving] = useState(false);
  if (!found && error) return <LoadErrorBar what={`the ${title} switch`} onRetry={reload} />;
  if (!found && !loading) return null;
  const save = async (patch) => {
    setSaving(true);
    try {
      const next = await put(`/api/agents/${kind}`, patch);
      setData((all) => all.map((x) => (x.kind === kind ? next : x)));
    } catch (e) { toast.error(e.message); } finally { setSaving(false); }
  };
  const state = !found ? null : !a.enabled ? "off" : modes ? a.mode : "on";
  const options = modes ? [["off", "Off"], ["suggest", modes.suggest], ["auto", modes.auto]] : [["off", tr("Off")], ["on", tr("On")]];
  const wait = a.enabled ? WAITING[a.waiting_for] : null;
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 sm:flex-nowrap rounded-2xl bg-surface px-4 py-3 shadow-[var(--shadow-soft)] max-sm:-mx-4 max-sm:rounded-none max-sm:shadow-[0_-1px_0_var(--color-line),0_1px_0_var(--color-line)]">
      <div className="flex min-w-0 items-center gap-3">
        <span className={cx("grid size-9 shrink-0 place-items-center rounded-xl", wait ? "bg-warm-soft text-warm" : a.enabled ? "bg-brand/15 text-brand" : "bg-surface-2 text-muted")}>
          <Bot className="size-4" />
        </span>
        <span className="min-w-0">
          <span className="block text-sm font-semibold text-strong">{title}</span>
          {wait ? (
            <span className="block text-xs text-warm">{tr(wait.text)}{" "}
              <Link to={waitingLink(wait)} className="font-semibold text-brand underline">{tr(wait.label)}</Link></span>
          ) : <span className="block text-xs text-muted">{text}{a.last_run_at && <> · <Clock className="inline size-3" /> last ran {timeAgo(a.last_run_at)}</>}</span>}
        </span>
      </div>
      <div role="radiogroup" aria-label={title} aria-busy={!found || undefined} className={cx("flex shrink-0 rounded-full bg-surface-2 p-0.5", (saving || !found) && "opacity-60")}>
        {options.map(([v, l]) => (
          <button key={v} type="button" role="radio" aria-checked={state === v} disabled={saving || !found}
            onClick={() => save(v === "off" ? { enabled: false } : modes ? { enabled: true, mode: v } : { enabled: true })}
            className={cx("rounded-full px-3 py-1 text-xs font-semibold transition", state === v ? "bg-white text-strong shadow-sm" : "text-muted hover:text-ink")}>{l}</button>
        ))}
      </div>
    </div>
  );
}

/** The concierge's planned follow-ups for one lead. */
export function FollowUps({ leadId }) {
  const { data, error, reload } = useApi(`/api/agents/leads/${leadId}/follow-ups`, []);
  if (error && !data.length) return <LoadErrorBar what="planned follow-ups" onRetry={reload} className="mb-0" />;
  if (!data.length) return null;
  const label = { welcome: "Welcome", day2: "Day-2 follow-up", day7: "Day-7 follow-up", quiet: "Check-in if they go quiet" };
  const done = { sent: "Sent", drafted: "Not sent yet", failed: "Not sent" };
  return (
    <div className="rounded-2xl bg-surface-2/60 px-3 py-2.5 text-xs">
      <p className="mb-1 flex items-center gap-1.5 font-semibold text-strong"><Bot className="size-3.5 text-brand" /> Reply to new leads for me</p>
      <ul className="space-y-0.5 text-muted">
        {data.map((f) => (
          <li key={f.step} className="flex justify-between gap-2">
            <span>{label[f.step]}</span>
            <span title={f.step === "welcome" ? f.note || undefined : undefined}
              className={cx(f.status === "sent" && "text-brand", ["drafted", "failed"].includes(f.status) && "text-warm", f.status === "skipped" && "text-muted")}>
              {f.status === "pending" ? parseServerDate(f.due_at).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" })
                : done[f.status] ? done[f.status] + (f.status !== "sent" && f.note ? `: ${f.note}` : "") : f.note || "Skipped"}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}
