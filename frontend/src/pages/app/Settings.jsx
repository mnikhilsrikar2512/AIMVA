import { lazy, Suspense, useEffect, useRef, useState } from "react";
import { APP_LANGS, useT } from "../../lib/i18n";
import { saveUiLang } from "../../lib/setupCopy";
import { PastAdsNote } from "../../components/PastAdsNote";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { BellRing, CheckCircle2, Download, ExternalLink, KeyRound, Link2, Settings as SettingsIcon, Trash2, Unplug } from "lucide-react";
import { toast } from "sonner";
import { Button, Card, Chip, Field, Modal, PageHeader, Switch, Tabs, ListSkeleton, cx } from "../../components/ui";
import { DEV_KEY, devTools } from "../../lib/modules";
import { LoadError } from "../../components/LoadError";
import { del, get, patch, post, put } from "../../lib/api";
import { useAuth, useIsClient } from "../../lib/auth";
import { useAction, useApi } from "../../lib/hooks";
import { useOnboarding, useProjectsContext } from "../../components/AppLayout";
// Owner-only, and its own chunk: customers never download the AI providers screen.
const ProvidersPanel = lazy(() => import("../../components/ProvidersPanel"));
import { TeamPanel } from "../../components/Team";
import { PlanPicker } from "../../components/PlanPicker";
import { UsageMeters } from "../../components/Usage";
import { refreshUsage } from "../../lib/usage";
import { AgentSwitch } from "../../components/Agents";
import { connectWhatsAppOneTap, prepareWhatsAppOneTap } from "../../lib/whatsappOneTap";
import WebsiteForm from "../../components/WebsiteForm";
import { GoogleCards, useGoogleReturn } from "../../components/GoogleConnect";
import { currentDevice, needsInstall, pushSupported, turnOffPhoneAlerts, turnOnPhoneAlerts } from "../../lib/push";

/** Turn on a phone notification for every new lead, on this device. */
function PhoneAlerts() {
  const [on, setOn] = useState(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => { currentDevice().then((s) => setOn(!!s)).catch(() => setOn(false)); }, []);
  if (!pushSupported()) return null;
  const toggle = async () => {
    setBusy(true);
    try {
      if (on) { await turnOffPhoneAlerts(); setOn(false); toast.success("Phone alerts are off on this device."); }
      else { await turnOnPhoneAlerts(); setOn(true); toast.success("Done. New leads now pop up on this device."); }
    } catch (e) { toast.error(e.message); } finally { setBusy(false); }
  };
  return (
    <p className="flex flex-wrap items-center gap-x-2 gap-y-1 px-1 text-xs text-muted">
      <BellRing className="size-3.5 shrink-0" />
      {needsInstall() ? <span className="min-w-0 flex-1">On iPhone, first tap Share, then <b className="text-strong">Add to Home Screen</b>, and open AIMVA from there to get alerts.</span>
        : on ? <>New leads pop up on this device.</> : <>Get a notification on this device too, even when AIMVA is closed.</>}
      {!needsInstall() && on !== null && <button type="button" disabled={busy} onClick={toggle} className="font-medium text-brand hover:underline disabled:opacity-50">{on ? "Turn off here" : "Turn on here"}</button>}
    </p>
  );
}

/** The language this person reads customers' words in (their own or English). AIMVA replies to each lead in the
 *  lead's language either way; this only decides the translation shown next to what customers wrote and said. */
const READING = [["en", "English"], ["hi-IN", "हिन्दी"], ["te-IN", "తెలుగు"], ["ta-IN", "தமிழ்"]];
function ReadingLanguage() {
  const { user, setUser } = useAuth();
  const [busy, run] = useAction();
  return (
    <Field label="Show customers' messages in" hint="AIMVA still replies to each customer in their own language.">
      <select className="input" disabled={busy} value={user.reading_language || "en"} onChange={(e) => {
        const language = e.target.value;
        run(async () => { const d = await put("/api/auth/reading-language", { language }); setUser({ ...user, ...d.user }); }, "Saved");
      }}>
        {READING.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
      </select>
    </Field>
  );
}

/** Which language the app's own screens are in (lib/i18n.js). Kept on this device, the same choice as /start's. */
function AppLanguage() {
  const { t, lang } = useT();
  return (
    <Field label={t("App screens in")} hint={t("Menus, Home, Leads and Launch follow this. Other screens are still English.")}>
      <select className="input" value={lang === "hi" ? "hi" : "en"} onChange={(e) => saveUiLang(e.target.value)}>
        {APP_LANGS.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
      </select>
    </Field>
  );
}

function Profile() {
  const { user, setUser } = useAuth();
  const onboarding = useOnboarding();
  // In a client workspace "Company" is that client's business; your name stays yours either way.
  const ws = user.workspace;
  const canRename = !ws || ["owner", "admin"].includes(ws.role);
  const [f, setF] = useState({ name: user.name, company: ws ? ws.name : user.company });
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const [busy, run] = useAction();
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <Card>
        <h2 className="mb-4 font-semibold text-strong">Profile</h2>
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); run(async () => { const d = await patch("/api/auth/profile", canRename ? f : { name: f.name }); setUser({ ...user, ...d.user, workspace: d.workspace || null }); }, "Profile updated"); }}>
          <Field label="Name"><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
          <Field label={ws ? "Business name (this project)" : "Business name"}><input className="input" value={f.company} disabled={!canRename} onChange={(e) => setF({ ...f, company: e.target.value })} /></Field>
          <Field label="Email" hint="Verified"><input className="input opacity-60" value={user.email} disabled /></Field>
          <Button type="submit" busy={busy}>Save</Button>
        </form>
        <div className="mt-4"><AppLanguage /></div>
        <div className="mt-4"><ReadingLanguage /></div>
      </Card>
      <Card>
        <h2 className="mb-4 font-semibold text-strong">Change password</h2>
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); run(async () => { await post("/api/auth/change-password", pw); setPw({ current_password: "", new_password: "" }); }, "Password changed. Other sessions were signed out."); }}>
          <Field label="Current password"><input className="input" type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} required /></Field>
          <Field label="New password" hint="At least 8 characters with letters and numbers/symbols."><input className="input" type="password" autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} required /></Field>
          <Button type="submit" busy={busy}>Update password</Button>
        </form>
      </Card>
      <YourData />
      {onboarding?.data?.dismissed && (
        <Card className="flex items-center justify-between gap-4 lg:col-span-2">
          <div><p className="font-semibold text-strong">Setup guide</p><p className="text-sm text-muted">Bring back the step-by-step checklist on your dashboard.</p></div>
          <Button variant="ghost" onClick={() => run(async () => onboarding.setData(await post("/api/onboarding/dismiss", { dismissed: false })), "Setup guide restored")}>Show again</Button>
        </Card>
      )}
    </div>
  );
}

// DPDP: people can take their data with them and erase their account. Both work on the signed-in person, whatever
// workspace is active, so a view-only client can use them too.
function YourData() {
  const { setUser } = useAuth();
  const [open, setOpen] = useState(false);
  const [preview, setPreview] = useState(null);
  const [f, setF] = useState({ password: "", confirm_email: "" });
  const [busy, run] = useAction();
  const start = () => run(async () => { setPreview(await get("/api/account/delete-preview")); setF({ password: "", confirm_email: "" }); setOpen(true); });
  const n = (c) => `${c.leads} leads, ${c.sites} pages, ${c.campaigns} campaigns`;
  return (
    <Card className="lg:col-span-2">
      <h2 className="mb-1 font-semibold text-strong">Your data</h2>
      <p className="mb-4 text-sm text-muted">Download everything AIMVA holds for your account and the client workspaces you own, or delete your account for good.</p>
      <div className="flex flex-wrap gap-3">
        <a className="btn-ghost" href="/api/account/export" download><Download className="size-4" /> Download my data</a>
        <Button variant="danger" busy={busy && !open} onClick={start}><Trash2 className="size-4" /> Delete account</Button>
      </div>
      <Modal open={open} onClose={() => setOpen(false)} title="Delete your account?">
        {preview && (
          <form className="space-y-4" onSubmit={(e) => {
            e.preventDefault();
            run(async () => { await post("/api/account/delete", f); setOpen(false); setUser(null); window.location.assign("/"); }, "Your account has been deleted");
          }}>
            <p className="text-sm text-muted">This can't be undone. Download your data first if you want a copy.</p>
            <ul className="list-disc space-y-1 pl-5 text-sm text-strong">
              <li>Your own business: {n(preview.own)}.</li>
              {preview.workspaces_deleted.map((w) => <li key={w.id}>Client workspace {w.name}: {n(w)}.</li>)}
              {preview.connected.length > 0 && <li>Connected accounts are disconnected ({preview.connected.length}).</li>}
              {preview.paid_plan && <li>Your paid plan is cancelled.</li>}
            </ul>
            {preview.workspaces_kept.length > 0 && <p className="text-sm text-muted">Kept, because someone else also owns them: {preview.workspaces_kept.map((w) => w.name).join(", ")}. You just lose access.</p>}
            <Field label={`Type ${preview.email} to confirm`}><input className="input" autoComplete="off" value={f.confirm_email} onChange={(e) => setF({ ...f, confirm_email: e.target.value })} required /></Field>
            {preview.needs_password !== false && <Field label="Password"><input className="input" type="password" autoComplete="current-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} required /></Field>}
            <Button type="submit" busy={busy} disabled={f.confirm_email.trim().toLowerCase() !== preview.email.toLowerCase()} className="!bg-danger hover:!bg-danger">Delete everything</Button>
          </form>
        )}
      </Modal>
    </Card>
  );
}

/** Settings → Plan and usage (owner 2026-12-20: show usage limits like Claude does). The plan in one line, then
 *  every meter with how much is used, the nearest limit and when it opens up. ?pick=1 opens the plan picker. */
function PlanAndUsage() {
  const { data, reload } = useApi("/api/billing", null);
  const [params, setParams] = useSearchParams();
  const [picking, setPicking] = useState(false);
  useEffect(() => {
    if (params.get("pick") && data?.payments_enabled && data?.pays_here) { setPicking(true); setParams({ tab: "usage" }, { replace: true }); }
  }, [data]);  // eslint-disable-line react-hooks/exhaustive-deps
  if (!data) return <ListSkeleton rows={4} />;
  const plan = !data.enforced ? "Free during early access. Nothing is charged, and we'll tell you at least 30 days before paid plans start."
    : data.trial_days_left != null ? `${data.plan_name}: ${data.trial_days_left} day${data.trial_days_left === 1 ? "" : "s"} left.`
      : `${data.plan_name}.`;
  return (
    <div className="space-y-6">
      <Card className="p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 className="font-semibold text-strong">Your plan</h2>
            <p className="mt-1 text-sm text-ink">{plan}</p>
            {data.status === "past_due" && <p className="mt-1 text-sm text-danger">Your last payment didn't go through. Pay again to keep your plan.</p>}
          </div>
          {data.payments_enabled && data.enforced ? (
            data.pays_here
              ? <Button size="sm" onClick={() => setPicking(true)}>{data.status === "active" ? "Change plan" : "Choose a plan"}</Button>
              : <p className="text-sm text-muted">The owner of this business looks after the plan.</p>
          ) : (
            <div className="flex flex-wrap items-center gap-2">
              <Link to="/pricing" className="text-sm font-medium text-brand hover:underline">See the plans</Link>
              {!data.payments_enabled && <Chip>Online payment coming soon</Chip>}
            </div>
          )}
        </div>
      </Card>
      <Card className="px-5 pb-4 pt-5 sm:px-6">
        <h2 className="font-semibold text-strong">Usage</h2>
        <UsageMeters />
      </Card>
      {data.payments_enabled && <PlanPicker open={picking} onClose={() => setPicking(false)} billing={data} onPaid={() => { reload(); refreshUsage(); }} />}
    </div>
  );
}

function Integrations({ dev }) {
  const { data, loading, reload, error } = useApi("/api/integrations", []);
  const [keyFor, setKeyFor] = useState(null);
  const [values, setValues] = useState({});
  const [advanced, setAdvanced] = useState(false);
  const [busy, run] = useAction();
  const wa = data.find((i) => i.provider === "whatsapp");
  const google = data.find((i) => i.provider === "google");
  useGoogleReturn(reload);
  const oneTap = !!(wa?.one_tap && !wa.connected);
  useEffect(() => { if (oneTap) prepareWhatsAppOneTap().catch(() => {}); }, [oneTap]);

  const connect = (i) => {
    if (i.type === "api_key") { setValues({}); setKeyFor(i); return; }
    run(async () => { window.location.href = (await get(`/api/integrations/${i.provider}/connect`)).url; });
  };
  // "Connect WhatsApp" on another screen lands here with ?connect=whatsapp&back=/app/whatsapp: the form opens at once
  // and saving goes straight back, so connecting is one step from where the owner was (owner, 2026-12-18).
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const asked = params.get("connect"), back = params.get("back");
  const opened = useRef(false);
  useEffect(() => {
    if (opened.current || !asked || !data.length) return;
    const i = data.find((x) => x.provider === asked);
    // With one tap on, the Connect button on the WhatsApp card is the way in: Meta's popup needs the owner's own tap.
    if (i && !i.connected && !(i.provider === "whatsapp" && oneTap) && i.provider !== "google") { opened.current = true; connect(i); }
  }, [asked, data]);  // eslint-disable-line react-hooks/exhaustive-deps
  const done = () => { setKeyFor(null); reload(); if (back?.startsWith("/app")) navigate(back); };

  // One tap: Meta's own popup opens straight from the tap (nothing awaited before it); no tokens to copy.
  const connectWhatsApp = () => run(async () => {
    const ok = await connectWhatsAppOneTap();
    if (ok) { reload(); if (back?.startsWith("/app")) navigate(back); }
    return ok;
  }, (ok) => ok && `WhatsApp connected${ok.number ? `: ${ok.number}` : ""}`);

  if (loading) return <ListSkeleton />;
  if (error && !data.length) return <LoadError error={error} what="your connections" onRetry={reload} />;
  // Access keys (WhatsApp Cloud API, Twilio, hosting) are for whoever sets the business up, not for the owner: they sit
  // under Advanced, and the owner sees plain cards saying what works today (layman walkthrough 2026-11-29).
  // Owner rule: no vendor names users can see (2026-12-10). Netlify/Vercel key cards show only with developer tools on.
  const hosts = dev ? ["netlify", "vercel", "cloudflare", "github"] : ["cloudflare", "github"];
  const keyed = ["whatsapp", "twilio", ...hosts];
  const groups = [
    ["Advertising & data", ["meta", ...(google?.ads_available ? ["google"] : []), "linkedin", "microsoft"]],
    ["AIMVA engines (owner only)", data.filter((i) => i.platform).map((i) => i.provider)],
    ...(advanced ? [
      ["Messaging & voice: access keys", ["whatsapp", "twilio"]],
      ["Hosting: access keys", hosts],
    ] : [["Connected", keyed.filter((k) => data.some((i) => i.provider === k && i.connected))]]),
  ];
  const on = (k) => data.some((i) => i.provider === k && i.connected);
  return (
    <div className="space-y-8">
      <section>
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">WhatsApp and calls</h2>
        <div className="card divide-y divide-line px-5 sm:px-6">
          {[
            ["whatsapp", "Your WhatsApp number", "Welcome messages and follow-ups go out by themselves.",
              "Not connected yet. Until it is, you send replies from your own WhatsApp: open a lead and press WhatsApp."],
            ["twilio", "Phone calls to your leads", "Your call assistant rings new leads back.",
              "Not connected yet, so nobody is called. You can practise the call on the Calls page."],
          ].map(([k, label, yes, no]) => {
            const tap = k === "whatsapp" && oneTap;
            const number = k === "whatsapp" && wa?.meta?.display_phone_number;
            return (
              <div key={k} className="flex items-center justify-between gap-4 py-4">
                <div className="min-w-0">
                  <div className="flex items-center gap-2"><p className="font-semibold text-strong">{label}</p>{on(k) && <CheckCircle2 className="size-4 text-brand" />}</div>
                  <p className={cx("mt-0.5 text-xs", on(k) || tap ? "text-muted" : "text-warm")}>
                    {on(k) ? `Connected${number ? ` (${number})` : ""}. ${yes}` :
                      tap ? "Sign in with Facebook and pick your number. Takes about two minutes." : no}
                  </p>
                </div>
                {tap && <Button size="sm" busy={busy} onClick={connectWhatsApp}><Link2 className="size-3.5" /> Connect</Button>}
              </div>
            );
          })}
        </div>
      </section>
      <section id="website-form">
        <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">Your website</h2>
        <div className="card px-5 sm:px-6"><WebsiteForm /></div>
      </section>
      {google && (
        <section id="google">
          <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">Your Google</h2>
          <div className="card px-5 sm:px-6"><GoogleCards google={google} reload={reload} back="/app/settings?tab=integrations" /></div>
        </section>
      )}
      {groups.filter(([, keys]) => data.some((i) => keys.includes(i.provider))).map(([title, keys]) => (
        <section key={title}>
          <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">{title}</h2>
          <div className="card divide-y divide-line px-5 sm:px-6">
            {data.filter((i) => keys.includes(i.provider)).map((i) => (
              <div key={i.provider} className="flex items-center justify-between gap-4 py-4">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <p className="font-semibold text-strong">{i.label}</p>
                    {i.connected && <CheckCircle2 className="size-4 text-brand" />}
                  </div>
                  <p className="mt-0.5 text-xs text-muted">
                    {i.connected ? `Connected${i.meta?.display_phone_number ? ` · ${i.meta.display_phone_number}` : i.meta?.phone_number_id ? ` · number ${i.meta.phone_number_id}` : ""}` :
                      i.app_configured ? (i.type === "oauth" ? "Sign in to your account" : "Paste your access key") :
                        <span className="text-warm">Not available yet</span>}
                  </p>
                  {i.docs && <a href={i.docs} target="_blank" rel="noreferrer" className="mt-1 inline-flex items-center gap-1 text-xs text-brand hover:underline">Setup guide <ExternalLink className="size-3" /></a>}
                  {i.provider === "meta" && <PastAdsNote />}
                </div>
                {i.connected ? (
                  <Button variant="ghost" size="sm" onClick={() => confirm(`Disconnect ${i.label}? AIMVA stops using that account${i.provider === "meta" ? " and deletes what it learned from your past ads" : ""}. Nothing is deleted there, and you can connect it again any time.`) && run(async () => { await del(`/api/integrations/${i.provider}`); reload(); }, "Disconnected")}>
                    <Unplug className="size-3.5" /> Disconnect
                  </Button>
                ) : (
                  <Button size="sm" disabled={!i.app_configured} onClick={() => connect(i)}>
                    {i.type === "oauth" ? <Link2 className="size-3.5" /> : <KeyRound className="size-3.5" />} Connect
                  </Button>
                )}
              </div>
            ))}
          </div>
        </section>
      ))}
      <button type="button" className="text-sm font-medium text-muted hover:text-strong hover:underline" onClick={() => setAdvanced(!advanced)}>
        {advanced ? "Hide advanced" : "Advanced: connect with access keys"}
      </button>
      <Modal open={!!keyFor} onClose={() => setKeyFor(null)} title={`Connect ${keyFor?.label}`}>
        <form className="space-y-4" onSubmit={(e) => {
          e.preventDefault();
          run(async () => { await post(`/api/integrations/${keyFor.provider}/key`, { values }); done(); }, "Connected");
        }}>
          {keyFor?.fields.map((f) => (
            <Field key={f} label={FIELD_LABEL[f] || f.replace(/_/g, " ")} hint={keyFor.hints?.[f]}>
              <input className="input font-mono" type={/token|key|secret/.test(f) ? "password" : "text"} autoComplete="off"
                value={values[f] || ""} onChange={(e) => setValues({ ...values, [f]: e.target.value })} required />
            </Field>
          ))}
          <p className="text-xs text-muted">Keys are encrypted at rest on your AIMVA server and never sent back to the browser.</p>
          <Button type="submit" busy={busy}>Save & connect</Button>
        </form>
      </Modal>
    </div>
  );
}

// Plain names for the boxes in "Connect" (2026-12-17): owners read "account sid" as noise.
const FIELD_LABEL = { access_token: "Access key", phone_number_id: "Phone number ID", account_sid: "Account ID", auth_token: "Account key",
  from_number: "Your calling number (with +91)", api_token: "Access key", api_key: "Key", account_id: "Account ID" };

export default function Settings() {
  const [params, setParams] = useSearchParams();
  const { user } = useAuth();
  const [dev, setDev] = useState(() => devTools(user));
  const owner = dev;  // AI providers are the platform owner's business, and only with developer tools on
  const toggleDev = (on) => { try { localStorage.setItem(DEV_KEY, on ? "1" : "0"); } catch { /* storage blocked */ } setDev(on); if (!on && params.get("tab") === "providers") setParams({ tab: "profile" }); };
  const isClient = useIsClient();   // view-only clients don't manage connected accounts
  const projects = useProjectsContext();
  const tab = (params.get("tab") === "providers" && !owner ? "profile" : params.get("tab")) || "profile";
  useEffect(() => {
    // Google says it itself, in plain words (components/GoogleConnect.jsx useGoogleReturn).
    const google = (v) => (v || "").startsWith("google_");
    if (params.get("connected") && !google(params.get("connected"))) toast.success(`${params.get("connected")} connected`);
    if (params.get("error") && !google(params.get("error"))) toast.error(`Connection failed: ${params.get("error")}`);
  }, [params]);
  return (
    <div>
      <PageHeader icon={SettingsIcon} tone="neutral" title="Settings"
        subtitle={projects.list.length >= 2 && projects.active
          ? `Team, connected accounts and lead alerts here are for ${projects.active.name} only. Your plan covers all your projects.`
          : "Your profile, team and connected accounts."}
/>
      <div className="mb-6"><Tabs value={tab} onChange={(v) => setParams({ tab: v })} tabs={[{ value: "profile", label: "Profile" }, { value: "team", label: "Team" }, ...(isClient ? [] : [{ value: "usage", label: "Plan and usage" }, { value: "integrations", label: "Accounts" }]), ...(owner ? [{ value: "providers", label: "AI providers" }] : [])]} /></div>
      {tab === "profile" && !isClient && <DoesForMe />}
      {tab === "usage" && !isClient ? <PlanAndUsage /> : tab === "profile" || tab === "usage" ? <Profile /> : tab === "team" ? <TeamPanel /> : tab === "providers" ? <Suspense fallback={<ListSkeleton />}><ProvidersPanel /></Suspense> : isClient ? <Profile /> : <Integrations dev={dev} />}
      {user?.is_admin && tab === "profile" && (
        <label className="mt-8 flex items-center justify-between gap-4 rounded-lg border border-line p-4 text-sm">
          <span><span className="font-medium text-strong">Developer tools</span><span className="block text-muted">AI providers, engine, model and seed pickers. Only AIMVA admins see this switch.</span></span>
          <Switch checked={dev} onChange={toggleDev} label="Developer tools" />
        </label>
      )}
      <p className="mt-10 flex items-center gap-2 text-xs text-muted"><Chip>v1.0</Chip> AIMVA</p>
    </div>
  );
}

/** The Google review link the review ask sends (agent "review_ask", config.link). */
function ReviewLink() {
  const { data: agents, setData, loading } = useApi("/api/agents", []);
  const a = agents.find((x) => x.kind === "review_ask");
  const [link, setLink] = useState("");
  const [busy, run] = useAction();
  useEffect(() => { if (a) setLink(a.config?.link || ""); }, [a?.config?.link]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!a && !loading) return null;
  const saved = (a?.config?.link || "") === link.trim();
  return (<>
    <form className="flex items-center gap-2 px-4 max-sm:px-0" onSubmit={(e) => {
      e.preventDefault();
      run(async () => {
        const next = await put("/api/agents/review_ask", { config: { link: link.trim() } });
        setData((all) => all.map((x) => (x.kind === "review_ask" ? next : x)));
      }, "Review link saved");
    }}>
      <input className="input h-9 flex-1 text-sm" type="url" inputMode="url" value={link} onChange={(e) => setLink(e.target.value)}
        disabled={!a} placeholder="Paste your Google review link" aria-label="Google review link" />
      <Button type="submit" size="sm" busy={busy} disabled={!a || saved}>Save</Button>
    </form>
    {a?.enabled && !a.config?.link && <p className="px-4 text-xs text-muted max-sm:px-0">Nothing goes out until you add your link.</p>}
    </>
  );
}

/** How calls the owner misses reach AIMVA: their phone forwards unanswered calls to the business's phone line. */
function MissedCallSetup() {
  const { data } = useApi("/api/voice/missed-call", null);
  if (!data) return null;
  return (
    <p className="px-4 text-xs text-muted max-sm:px-0">
      {data.forward_code ? <>On the phone you take calls on, dial <span className="font-mono font-semibold text-strong">{data.forward_code}</span> and press call. Calls you don't answer then come to AIMVA. Dial <span className="font-mono">{data.cancel_code}</span> to stop.{!data.points_here && <> Then press <Link className="text-brand underline" to="/app/calls">Answer my number</Link> in Calls.</>}</>
        : <>This needs a phone line for your business. <Link className="text-brand underline" to="/app/calls">Add one in Calls</Link>.</>}
    </p>
  );
}

/** "What AIMVA does for me" (owner, 2026-12-13): every job AIMVA does by itself, named by what it does, on one list. */
function DoesForMe() {
  return (
    <section aria-labelledby="does-h" className="mb-6 space-y-2">
      <h2 id="does-h" className="text-sm font-semibold text-strong">What AIMVA does for me</h2>
      <AgentSwitch kind="concierge" title="Reply to new leads for me" text="A WhatsApp hello within seconds, then a follow-up on day 2 and day 7 until they answer." />
      <AgentSwitch kind="autopilot" title="Pause ads that waste money" modes={{ suggest: "Just tell me", auto: "Do it for me" }} text="Checks your ads every morning." />
      <AgentSwitch kind="lead_alerts" title="Tell me about every new lead" text="Email me the moment a new lead arrives, with a one-tap WhatsApp reply." />
      <AgentSwitch kind="weekly_report" title="Send me a weekly summary" text="Every Monday: enquiries, money spent and what to do next." />
      <AgentSwitch kind="page_fixer" title="Tidy every new page" text="Fixes small things like missing titles and unreadable buttons. Never changes your words or prices." />
      <AgentSwitch kind="review_ask" title="Ask every customer for a Google review" text="A couple of hours after you mark a visit as done or a lead as bought (never at night), they get one WhatsApp message with your review link. They can also reply to you privately." />
      <ReviewLink />
      <AgentSwitch kind="missed_call_text" title="Text back calls I miss" text="Callers you couldn't answer get a WhatsApp message from you right away, and show up in Leads." />
      <MissedCallSetup />
      <PhoneAlerts />
    </section>
  );
}
