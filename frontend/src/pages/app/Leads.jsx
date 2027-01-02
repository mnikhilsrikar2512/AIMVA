import { Suspense, lazy, useEffect, useState } from "react";
import { tr, useT } from "../../lib/i18n";
import { Link, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { SlidersHorizontal, BadgeCheck, FileSpreadsheet, LayoutGrid, List, MessageCircle, Phone, Plus, RefreshCw, Search, Users, Cloud, Volume2, Square } from "lucide-react";
import { Button, Chip, Empty, Field, Modal, PageHeader, cx, ListSkeleton, IconButton, Pager, usePaged } from "../../components/ui";
import { LoadError, LoadErrorBar } from "../../components/LoadError";
import { AgentSwitch } from "../../components/Agents";
import { del, get, patch, post } from "../../lib/api";
import { parseServerDate, timeAgo, useAction, useApi } from "../../lib/hooks";
import { LeadMark } from "../../components/LeadMark";
import { CloseLead, dueToday } from "../../components/LeadActions";
import { LeadCalls } from "../../components/LeadCalls";
import { afterFirstPaint } from "../../components/marketing/later";
import { LEAD_TONE, LOST_WHY, fromList } from "../../lib/tone";
import { DownloadMenu } from "../../components/DownloadMenu";
import { useLeadEvents } from "../../lib/live";
import { useAuth, useIsClient } from "../../lib/auth";
import { StoryLine } from "../../components/Story";
import { adPlatformOn } from "../../lib/modules";
import WebsiteForm from "../../components/WebsiteForm";
import { GoogleCards, SheetsNudge, useGoogleReturn } from "../../components/GoogleConnect";

// The source filter in plain words. Ad platforms switched off for this install ("Coming soon") aren't offered.
const SOURCE_LABEL = { website: "Your page", meta: "Meta ads", google: "Google ads", linkedin: "LinkedIn ads",
  whatsapp: "WhatsApp", voice: "Calls", manual: "Added by hand", import: "Your customer list" };

const STAGES = ["new", "contacted", "qualified", "won", "lost"];
const STAGE_LABEL = { new: "New", contacted: "Contacted", qualified: "Qualified", won: "Won", lost: "Lost" };
// The window on one lead and the list import open on a press, so they load once the list is on screen.
const loadPanel = () => import("../../components/LeadPanel");
const LeadPanel = lazy(loadPanel);
const CustomerList = lazy(() => import("../../components/CustomerList").then((m) => ({ default: m.CustomerList })));

const SOURCES = ["website", "meta", "google", "linkedin", "whatsapp", "voice", "manual", "import"];
const SORT_KEY = "aimva:leads-sort";  // also read in scripts/first-load.mjs
const MOST = 5000;  // routers/leads.list_leads
const VIEW_KEY = "aimva:leads-view";  // "cards" (default, owner 2026-12-07) or "list"
const FILTER = "h-8 rounded-md bg-transparent px-2 text-sm text-ink hover:bg-surface-2 focus:bg-surface-2 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand";
const readSort = () => { try { return localStorage.getItem(SORT_KEY) || "needs"; } catch { return "needs"; } };

/** Whether the automatic WhatsApp welcome really reached them. Silent when there was none to send. */
function WelcomeNote({ w }) {
  if (!w) return null;
  const ok = { sent: "Welcome sent", delivered: "Welcome delivered", read: "Welcome read" }[w.status];
  if (ok) return <span title="AIMVA sent this on WhatsApp for you">· {ok}</span>;
  return <span className="font-semibold text-warm" title={w.note || "Open the lead to send it yourself"}>· Welcome not sent{w.note ? `: ${w.note}` : ""}</span>;
}

/** Last night's summary ("Today ₹400 spent, 9 new leads: 7 real, 2 fake"), which the owner can hear aloud. */
function DaySummary() {
  const { data } = useApi("/api/leads/summary", { summary: null });
  const [playing, setPlaying] = useState(null);
  const s = data?.summary;
  if (!s) return null;
  const stop = () => { if (playing?.pause) playing.pause(); else window.speechSynthesis?.cancel(); setPlaying(null); };
  const play = () => {
    if (playing) return stop();
    if (s.audio_url) {
      const a = new Audio(s.audio_url);
      a.onended = () => setPlaying(null);
      a.play().then(() => setPlaying(a)).catch(() => setPlaying(null));
    } else if (window.speechSynthesis) {
      const u = new SpeechSynthesisUtterance(s.language === "en" ? s.text : s.english);
      u.lang = "en-IN";
      u.onend = () => setPlaying(null);
      window.speechSynthesis.speak(u);
      setPlaying(true);
    }
  };
  const canHear = s.audio_url || (typeof window !== "undefined" && window.speechSynthesis);
  return (
    <div className="mb-4 flex items-center gap-2 text-sm text-ink">
      {canHear && <IconButton label={playing ? "Stop" : "Hear it"} onClick={play} className="shrink-0">{playing ? <Square className="size-4" /> : <Volume2 className="size-4" />}</IconButton>}
      <p className="min-w-0"><span className="text-muted">Your day · </span>{s.text}</p>
    </div>
  );
}

/** "Waiting 14m": how long a lead has been waiting on the business. */
export const waited = (iso) => {
  const t = timeAgo(iso);
  return t === "just now" ? "Waiting, just now" : `Waiting ${t.replace(" ago", "")}`;
};

function SyncPanel({ integrations, reload, integError }) {
  const [busy, run] = useAction();
  const google = integrations.find((i) => i.provider === "google");
  const ms = integrations.find((i) => i.provider === "microsoft");

  const Target = ({ integ, icon: Icon, title, target, children }) => (
    <div className="rounded-2xl bg-surface-2/60 p-4">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2.5"><Icon className="size-5 text-warm" /><p className="font-semibold text-strong">{title}</p></div>
        {integ?.connected ? <Chip tone="success">Connected</Chip> : <Link to={`/app/settings?tab=integrations&connect=${integ?.provider || ""}`} className="btn-ghost btn-sm">Connect</Link>}
      </div>
      {integ?.connected && (
        <div className="mt-3 space-y-3">
          {children}
          <div className="flex items-center justify-between">
            <label className="flex items-center gap-2 text-sm text-muted">
              <input type="checkbox" className="accent-amber-400" checked={!!integ.meta?.auto_sync}
                onChange={(e) => run(async () => { await patch(`/api/integrations/${integ.provider}/meta`, { meta: { auto_sync: e.target.checked } }); reload(); })} />
              Auto-sync new leads
            </label>
            <IconButton label="Sync now" busy={busy} onClick={() => run(async () => { const r = await post(`/api/leads/sync/${target}`); return r; }, "Synced")}><RefreshCw className="size-4" /></IconButton>
          </div>
        </div>
      )}
    </div>
  );

  if (integError) return <LoadErrorBar what="your connections" onRetry={reload} />;
  return (
    <div className="space-y-3">
      <div className="rounded-2xl bg-surface-2/60 px-4"><WebsiteForm /></div>
      {google && <div className="rounded-2xl bg-surface-2/60 px-4"><GoogleCards google={google} reload={reload} back="/app/leads" /></div>}
      <Target integ={ms} icon={Cloud} title="Microsoft OneDrive" target="onedrive">
        <p className="text-xs text-muted">Writes <code className="text-ink">/AIMVA/leads.csv</code> in your OneDrive.</p>
      </Target>
    </div>
  );
}

const LEAD_COLS = [
  { key: "name", label: "Name" }, { key: "phone", label: "Phone" }, { key: "email", label: "Email" }, { key: "source", label: "Source" },
  { key: "stage", label: "Stage" }, { key: "quality", label: "How ready", get: (l) => LEAD_TONE[l.quality?.colour]?.word || "" }, { key: "value", label: "Value (₹)" },
  { key: "created_at", label: "Arrived", get: (l) => (fromList(l) ? "" : l.created_at || "").replace("T", " ").slice(0, 16) }, { key: "message", label: "Message" },
];

/** A past customer or lost lead who asked for something new: marked until answered, and for a day after. */
const justBack = (l) => l.asked_again && (l.needs_reply || Date.now() - parseServerDate(l.asked_again.at).getTime() < 86400000);
const waitingText = (l) => (dueToday(l) ? tr("Follow up today") : waited(l.waiting_since));
const stageText = (l) => `${STAGE_LABEL[l.stage] || l.stage}${l.stage === "won" && l.value ? ` · ₹${Number(l.value).toLocaleString("en-IN")}` : l.stage === "lost" && l.lost_reason ? ` · ${tr(LOST_WHY[l.lost_reason])}` : ""}`;
const lastWords = (l) => (justBack(l) && l.asked_again.text) || l.message_translation || l.message;
const AskedAgain = ({ l }) => (justBack(l) ? <span className="font-semibold text-brand" title="They bought or said no before, and came back">{tr("Asked again")}</span> : null);

export default function Leads() {
  const { user } = useAuth();
  useT();
  const isClient = useIsClient();  // view-only clients don't manage sync destinations
  const business = user?.workspace?.name || user?.company || user?.name || "";
  const [q, setQ] = useState("");
  const [source, setSource] = useState(() => new URLSearchParams(window.location.search).get("source") || "");  // other screens link to "their" leads
  const [stage, setStage] = useState(() => new URLSearchParams(window.location.search).get("stage") || "");  // Home's pipeline links here
  const [sort, setSortState] = useState(readSort);
  const [view, setViewState] = useState(() => { try { return localStorage.getItem(VIEW_KEY) === "list" ? "list" : "cards"; } catch { return "cards"; } });
  const setView = (v) => { setViewState(v); try { localStorage.setItem(VIEW_KEY, v); } catch { /* private mode */ } };
  const setSort = (v) => { setSortState(v); try { localStorage.setItem(SORT_KEY, v); } catch { /* private mode */ } };
  const { data: integrations, reload: reloadInteg, error: integError } = useApi(isClient ? null : "/api/integrations", []);
  useGoogleReturn(reloadInteg);
  useEffect(() => { afterFirstPaint(loadPanel).catch(() => {}); }, []);  // opening one tries again
  const [limit, setLimit] = useState(500);
  const { data: leads, setData, loading, reload, error } = useApi(`/api/leads?q=${encodeURIComponent(q)}&source=${source}&stage=${stage}&sort=${sort}&limit=${limit}`, []);
  const older = leads.length >= limit && limit < MOST;  // more than this many: the rest load on request
  const waiting = leads.filter((l) => l.needs_reply).length;
  // Fake leads stay out of the list: one red number opens them (owner, 2026-12-26).
  const [colour, setColour] = useState(() => { const c = new URLSearchParams(window.location.search).get("colour"); return LEAD_TONE[c] ? c : ""; });  // Results links here
  const count = (c) => leads.filter((l) => l.quality?.colour === c).length;
  const fakes = count("red");
  const shown = leads.filter((l) => (colour ? l.quality?.colour === colour : l.quality?.colour !== "red"));
  // New on top, on its own (owner, 2026-12-07): waiting for an answer, or arrived in the last 24 hours. The rest is paged.
  const isNew = (l) => colour !== "red" && (l.needs_reply || justBack(l) || (l.stage === "new" && Date.now() - new Date(l.created_at).getTime() < 86400000));
  const newLeads = shown.filter(isNew);
  const earlier = usePaged(shown.filter((l) => !isNew(l)), 25, `${q}|${source}|${stage}|${sort}|${colour}`);
  const earlierCount = shown.length - newLeads.length;
  // The people come first (owner, 2026-12-23): the auto-reply switch sits under the new leads, or on top when there are none.
  const autoReply = isClient ? null : (
    <AgentSwitch kind="concierge" title={tr("Reply to new leads for me")}
      text={tr("Welcomes every new lead on WhatsApp within seconds, then follows up on day 2 and day 7 until they reply. If they reply and then go quiet, it checks in once more.")} />
  );
  const switchInList = !loading && newLeads.length > 0;
  const rows = [
    ...(newLeads.length ? [{ head: `New · ${newLeads.length}`, sub: "Waiting for an answer, or arrived today" }, ...newLeads] : []),
    ...(switchInList && autoReply ? [{ head: "auto-reply", node: autoReply }] : []),
    ...(earlierCount ? [{ head: `${colour === "red" ? "Fake" : newLeads.length ? "Earlier" : colour ? LEAD_TONE[colour].word : "All leads"} · ${earlierCount}`,
      sub: colour === "red" ? "Left out of your numbers. Is one of them real? Press Not fake." : undefined }, ...earlier.items] : []),
  ];
  const [adding, setAdding] = useState(false);
  const [list, setList] = useState(false);  // "Add lead" is showing the customer list step
  const [bought, setBought] = useState(null);  // the lead being marked as won
  const [filtersOpen, setFiltersOpen] = useState(false);  // phones: the filters fold behind one button
  const [form, setForm] = useState({ name: "", email: "", phone: "", message: "" });
  const [busy, run] = useAction();
  const [fresh, setFresh] = useState(() => new Set());
  useLeadEvents((d) => {
    reload();
    if (d.type !== "created") return;
    setFresh((s) => new Set(s).add(d.lead.id));
    setTimeout(() => setFresh((s) => { const n = new Set(s); n.delete(d.lead.id); return n; }), 6000);
  });
  const [params, setParams] = useSearchParams();
  const openId = Number(params.get("lead")) || null;
  const replying = params.get("reply") === "1";
  // J/K walk the list in the order it had when the panel opened, so replying (which re-sorts the list) doesn't skip anyone.
  const [navIds, setNavIds] = useState([]);
  const openLead = (id, reply = false, keepOrder = false) => {
    if (!keepOrder) setNavIds(shown.map((l) => l.id));
    setParams((p) => { const n = new URLSearchParams(p); n.set("lead", id); reply ? n.set("reply", "1") : n.delete("reply"); return n; });
  };
  const closeLead = () => setParams((p) => { const n = new URLSearchParams(p); n.delete("lead"); n.delete("reply"); return n; });
  // Delete with Undo instead of a confirm box: the row goes at once, the server delete waits 5 seconds.
  const removeLead = (l) => {
    setData((all) => all.filter((x) => x.id !== l.id));
    let undone = false;
    const t = setTimeout(() => { if (!undone) del(`/api/leads/${l.id}`).catch((e) => { toast.error(e.message); reload(); }); }, 5000);
    toast(`${l.name || "Lead"} deleted.`, { duration: 5000, action: { label: "Undo", onClick: () => { undone = true; clearTimeout(t); reload(); } } });
  };
  const everyone = () => (older ? get(`/api/leads?q=${encodeURIComponent(q)}&source=${source}&stage=${stage}&sort=${sort}&limit=${MOST}`) : leads);  // a file has all of them
  const sold = async (body) => {
    try { const l = await patch(`/api/leads/${bought.id}`, body); setData((all) => all.map((x) => (x.id === l.id ? l : x))); toast.success(tr("Marked as won")); return true; } catch (e) { toast.error(e.message); return false; }
  };
  const update = (id, body) => run(async () => { const l = await patch(`/api/leads/${id}`, body); setData((all) => all.map((x) => (x.id === id ? l : x))); });
  const noWhatsApp = (l) => l.quality?.why === "Not on WhatsApp. Call them";  // the call button takes the lead instead
  const notFake = (l) => l.quality?.colour === "red" && <Button variant="ghost" className="btn-sm whitespace-nowrap" disabled={busy} onClick={() => update(l.id, { fake: false })}>{tr("Not fake")}</Button>;

  return (
    <div>
      <PageHeader title="Leads"
        subtitle={waiting ? tr(isClient ? "{n} waiting for a reply. They're at the top." : "{n} waiting on you. They're at the top.", { n: `${waiting} ${waiting === 1 ? tr("lead is") : tr("leads are")}` }) : tr("Everyone who asked, from every channel, in one list.")}
        actions={<>
          <DownloadMenu name="Leads" disabled={loading || !leads.length} reason={loading ? "Loading leads…" : q || source || stage ? "No leads match these filters" : undefined} csvHref="/api/leads/export.csv"
            excel={async () => [{ name: "Leads", columns: LEAD_COLS, rows: await everyone() }]}
            pdf={async (filename) => (await import("../../lib/reports/leads")).leadsReport({ leads: await everyone(), business, filters: { q, source, stage }, filename })} />
          {!isClient && <Button onClick={() => setAdding(true)}><Plus className="size-4" /> {tr("Add lead")}</Button>}
        </>} />
      <StoryLine module="leads" className="sm:-mt-6" />
      <DaySummary />
      {!isClient && <SheetsNudge user={user} google={integrations.find((i) => i.provider === "google")} leadCount={leads.length} />}
      {!loading && !colour && !switchInList && autoReply && <div className="mb-6">{autoReply}</div>}
      {!isClient && !colour && <LeadCalls onOpen={openLead} onChanged={reload} />}
      {/* After Attio: one edge-to-edge table, no card around it; the row opens the drawer, which has its own URL. */}
      <div className="-mx-4 sm:-mx-6 lg:-mx-8">
        <div className="flex flex-wrap items-center gap-2 border-y border-line px-4 py-2 sm:px-6 lg:px-8">
          <div className="relative min-w-[10rem] flex-1">
            <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted" />
            <input className="h-8 w-full rounded-md bg-transparent pl-8 pr-2 text-sm text-strong placeholder:text-muted focus:bg-surface-2 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand" aria-label="Search leads" placeholder={tr("Search name, email, phone")} value={q} onChange={(e) => setQ(e.target.value)} />
          </div>
          <button type="button" onClick={() => setFiltersOpen((o) => !o)} aria-expanded={filtersOpen} aria-controls="lead-filters"
            className="flex h-10 items-center gap-1.5 rounded-md px-2.5 text-sm font-medium text-ink hover:bg-surface-2 sm:hidden">
            <SlidersHorizontal className="size-4" aria-hidden /> {tr("Filters")}{(source || stage) && <span className="size-2 rounded-full bg-brand" role="img" aria-label={tr("on")} />}
          </button>
          <div id="lead-filters" className={cx("w-full flex-wrap items-center gap-2 sm:contents", filtersOpen ? "flex" : "hidden")}>
          <select className={FILTER} aria-label="Filter by source" value={source} onChange={(e) => setSource(e.target.value)}>
            <option value="">{tr("All sources")}</option>
            {SOURCES.filter((s) => adPlatformOn(user, s)).map((s) => <option key={s} value={s}>{SOURCE_LABEL[s] || s}</option>)}
          </select>
          <select className={FILTER} aria-label="Filter by status" value={stage} onChange={(e) => setStage(e.target.value)}>
            <option value="">{tr("Any status")}</option>
            {STAGES.map((s) => <option key={s} value={s}>{tr(STAGE_LABEL[s])}</option>)}
          </select>
          <select className={FILTER} aria-label="Order" value={sort} onChange={(e) => setSort(e.target.value)}>
            <option value="needs">{tr("Waiting first")}</option>
            <option value="newest">{tr("Newest first")}</option>
          </select>
          <div role="group" aria-label="View" className="flex rounded-md border border-line p-0.5">
            {[["cards", "Cards", LayoutGrid], ["list", "List", List]].map(([v, label, Icon]) => (
              <button key={v} type="button" aria-pressed={view === v} onClick={() => setView(v)}
                className={cx("flex h-7 items-center gap-1.5 rounded px-2 text-xs font-medium", view === v ? "bg-surface-2 text-strong" : "text-muted hover:text-strong")}>
                <Icon className="size-3.5" aria-hidden /> {tr(label)}
              </button>
            ))}
          </div>
          </div>
        </div>
        {!loading && leads.length > 0 && (
          <div role="group" aria-label={tr("How ready each lead is")} className="flex flex-wrap items-center gap-2 border-b border-line px-4 py-3 sm:px-6 lg:px-8">
            {Object.entries(LEAD_TONE).filter(([c]) => c !== "red" || fakes || colour === "red").map(([c, t]) => (
              <button key={c} type="button" aria-pressed={colour === c} onClick={() => setColour(colour === c ? "" : c)}
                className={cx("flex min-h-10 items-center gap-2 rounded-lg border px-3 text-sm transition-colors", c === "red" && "sm:ml-auto",
                  colour === c ? "border-strong bg-surface-2" : "border-line hover:border-line-strong")}>
                <span aria-hidden className={cx("size-2.5 rounded-full", t.dot)} />
                <span className="text-ink">{tr(t.word)}</span>
                <span className={cx("font-semibold tabular-nums", c === "red" ? "text-danger" : "text-strong")}>{count(c)}{older ? "+" : ""}</span>
              </button>
            ))}
          </div>
        )}
        {!loading && error && leads.length > 0 && <LoadErrorBar what="the latest leads" onRetry={reload} />}
        {loading ? <div className="px-4 sm:px-6 lg:px-8"><ListSkeleton /></div> : error && leads.length === 0 ? (
          <div className="px-4 sm:px-6 lg:px-8"><LoadError error={error} what="your leads" onRetry={reload} /></div>
        ) : leads.length === 0 ? (
          (q || source || stage) ? (
            <Empty filtered icon={Users} title="No leads match" text="Try fewer words, or clear the filters."
              action={<Button variant="ghost" onClick={() => { setQ(""); setSource(""); setStage(""); }}>{tr("Clear filters")}</Button>} />
          ) : (
            <Empty className="px-4 sm:px-6 lg:px-8" icon={Users} title="Your leads will land here" text="Everyone who fills your page form, answers an ad form, messages on WhatsApp or talks to your call assistant shows up here, ready to call."
              action={<Link to="/app/pages" className="btn-primary">{tr("Make a page with a lead form")}</Link>}
              secondary={<Button variant="ghost" onClick={() => setAdding(true)}><Plus className="size-4" /> Add one yourself</Button>} />
          )
        ) : shown.length === 0 ? (
          <Empty filtered icon={Users} title={tr(colour ? "No leads here right now" : "Only fake leads so far")} text={tr(colour ? "Leads move between colours as they reply, book or go quiet." : "Press the red number to see them.")}
            action={colour ? <Button variant="ghost" onClick={() => setColour("")}>{tr("Show all leads")}</Button> : undefined} />
        ) : (
          <>
            {view === "list" ? (
            <table className="w-full table-fixed text-sm">
              <thead className="hidden bg-surface-2 text-left text-xs font-medium text-muted md:table-header-group">
                <tr className="h-8 border-b border-line">
                  <th scope="col" className="w-[30%] pl-4 font-medium sm:pl-6 lg:pl-8">Name</th>
                  <th scope="col" className="w-[11%] font-medium">{tr("Source")}</th>
                  <th scope="col" className="hidden w-[10%] font-medium lg:table-cell">{tr("Language")}</th>
                  <th scope="col" className="w-[13%] font-medium">{tr("Status")}</th>
                  <th scope="col" className="font-medium">{tr("Last message")}</th>
                  {!isClient && <th scope="col" className="w-[112px] pr-4 sm:pr-6 lg:pr-8"><span className="sr-only">Actions</span></th>}
                </tr>
              </thead>
              <tbody>
                {rows.map((l) => l.node ? (
                  <tr key="auto-reply" className="block border-b border-line md:table-row"><td colSpan={6} className="block px-4 py-3 sm:px-6 md:table-cell lg:px-8">{l.node}</td></tr>
                ) : l.head ? (
                  <tr key={`h-${l.head}`} className="block border-b border-line bg-bg md:table-row">
                    <th scope="rowgroup" colSpan={isClient ? 5 : 6} className="block px-4 pb-2 pt-5 text-left sm:px-6 md:table-cell lg:px-8">
                      <span className="text-sm font-semibold text-strong">{l.head}</span>
                      {l.sub && <span className="ml-2 text-xs font-normal text-muted">{l.sub}</span>}
                    </th>
                  </tr>
                ) : (
                  <tr key={l.id} onClick={() => openLead(l.id)}
                    className={cx("group flex cursor-pointer flex-wrap items-center gap-x-2 border-b border-line px-4 py-2 hover:bg-surface-2/60 md:table-row md:h-14 md:p-0", openId === l.id && "bg-accent-soft/60 hover:bg-accent-soft/60", fresh.has(l.id) && "bg-accent-soft/40")}>
                    <td className="min-w-0 flex-1 truncate md:pl-4 sm:md:pl-6 lg:pl-8">
                      <button type="button" className="max-w-full truncate text-left font-medium text-strong hover:underline" onClick={(e) => { e.stopPropagation(); openLead(l.id); }}>{l.name || l.email || l.phone || "—"}</button>
                      {l.needs_reply && <span className="ml-2 hidden text-xs font-medium text-warm md:inline" title="Nobody has answered them yet">{waitingText(l)}</span>}
                      {l.opted_out && <span className="ml-2 text-xs font-medium text-danger" title="They replied STOP: no WhatsApp or calls">{tr("Opted out")}</span>}
                      {justBack(l) && <span className="ml-2 text-xs"><AskedAgain l={l} /></span>}
                      {l.is_test && <span className="ml-2 text-xs font-medium text-muted" title="Sent to check leads reach you. Not counted anywhere.">{tr("Test")}</span>}
                      <div className="flex"><LeadMark q={l.quality} /></div>
                    </td>
                    <td className="hidden truncate text-ink md:table-cell">{l.source}</td>
                    <td className="hidden truncate text-ink lg:table-cell">{l.language_name || (l.language === "en" ? "English" : "")}</td>
                    <td className="hidden truncate md:table-cell">
                      <span className={cx(l.stage === "won" ? "font-medium text-brand" : "text-ink")}>{stageText(l)}</span>
                    </td>
                    <td className="order-3 w-full truncate text-xs text-muted md:order-none md:w-auto md:text-sm md:text-ink">
                      <span className="md:hidden">{l.needs_reply ? <span className="font-medium text-warm">{waitingText(l)}</span> : STAGE_LABEL[l.stage] || l.stage} · {fromList(l) ? tr("your list") : l.source} · </span>
                      {justBack(l) && l.asked_again.text ? l.asked_again.text : l.message_translation ? <>{l.message_translation} <span className="text-muted">· {l.message}</span></> : l.message || <span className="text-muted">{tr("No message")}</span>}
                      <span className="ml-2 text-xs text-muted">{fromList(l) ? "" : timeAgo(l.created_at)}</span>
                      <span className="ml-1 text-xs text-muted"><WelcomeNote w={l.welcome} /></span>
                    </td>
                    {!isClient && (
                      <td className="order-2 md:order-none md:pr-4 sm:md:pr-6 lg:pr-8" onClick={(e) => e.stopPropagation()}>
                        <span className="flex items-center justify-end gap-0.5">
                          {notFake(l)}
                          {/* Icons only; a lead who is waiting gets the reply icon in brand colour. */}
                          {l.phone && !l.opted_out && l.quality?.colour !== "red" && (
                            <IconButton label={l.needs_reply ? `Reply on WhatsApp${l.language_name ? ` in ${l.language_name}` : ""}` : "Message on WhatsApp"}
                              className={cx(l.needs_reply && !noWhatsApp(l) && "!text-brand")} onClick={() => openLead(l.id, true)}><MessageCircle className="size-4" strokeWidth={l.needs_reply && !noWhatsApp(l) ? 2.4 : 2} /></IconButton>)}
                          {l.phone && !l.opted_out && l.quality?.colour !== "red" && <IconButton label={`Call ${l.name || "them"}`} className={cx(noWhatsApp(l) && "!text-brand")} href={`tel:${l.phone}`}><Phone className="size-4" /></IconButton>}
                          {!["won", "lost"].includes(l.stage) && l.quality?.colour !== "red" ? <IconButton label="They bought: mark as won" onClick={() => setBought(l)}><BadgeCheck className="size-4" /></IconButton>
                            : <span aria-hidden className="w-8" />}
                        </span>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
            ) : (
              <div className="px-4 sm:px-6 lg:px-8">
                {rows.map((l) => l.node ? <div key="auto-reply" className="mt-6">{l.node}</div> : l.head ? (
                  <h2 key={`h-${l.head}`} className="mb-3 mt-6 flex items-baseline gap-2 first:mt-4">
                    <span className="text-sm font-semibold text-strong">{l.head}</span>
                    {l.sub && <span className="text-xs text-muted">{l.sub}</span>}
                  </h2>
                ) : null).reduce((out, el, i) => {
                  // Headings break the grid: cards between two headings share one grid.
                  if (el) out.push(el); else { const last = out[out.length - 1]; if (last?.cards) last.cards.push(rows[i]); else out.push({ cards: [rows[i]] }); }
                  return out;
                }, []).map((g, gi) => !g.cards ? g : (
                  <ul key={`g-${gi}`} className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
                    {g.cards.map((l) => (
                      <li key={l.id}>
                        <article onClick={() => openLead(l.id)}
                          className={cx("flex h-full cursor-pointer flex-col gap-2 rounded-lg border border-line bg-surface p-4 transition-colors hover:border-line-strong",
                            LEAD_TONE[l.quality?.colour] && ["border-l-4", LEAD_TONE[l.quality.colour].edge], openId === l.id && "bg-accent-soft/60", fresh.has(l.id) && "bg-accent-soft/40")}>
                          <div className="flex items-start justify-between gap-2">
                            <button type="button" className="min-w-0 truncate text-left font-semibold text-strong hover:underline" onClick={(e) => { e.stopPropagation(); openLead(l.id); }}>{l.name || l.email || l.phone || "—"}</button>
                            <span className="shrink-0 text-xs text-muted">{fromList(l) ? "" : timeAgo(l.created_at)}</span>
                          </div>
                          <LeadMark q={l.quality} />
                          <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
                            <AskedAgain l={l} />
                            {l.needs_reply ? <span className="font-medium text-warm">{waitingText(l)}</span>
                              : <span className={cx(l.stage === "won" ? "font-medium text-brand" : "text-ink")}>{stageText(l)}</span>}
                            <span className="text-muted">· {fromList(l) ? tr("your list") : l.source}{l.language_name ? ` · ${l.language_name}` : ""}</span>
                            {l.is_test ? <span className="font-medium text-muted">{tr("Test")}</span> : l.opted_out && <span className="font-medium text-danger">{tr("Opted out")}</span>}
                          </div>
                          <div className="flex-1">
                            <p className="line-clamp-2 text-sm text-ink">{lastWords(l) || <span className="text-muted">{tr("No message")}</span>}</p>
                            {l.message_translation && !(justBack(l) && l.asked_again.text) && <p className="truncate text-xs text-muted">{l.message}</p>}
                          </div>
                          {!isClient && (
                            <div className="-mb-1 -mr-1 flex items-center justify-between gap-1 border-t border-line pt-2" onClick={(e) => e.stopPropagation()}>
                              <span className="min-w-0 truncate text-xs text-muted"><WelcomeNote w={l.welcome} /></span>
                              <span className="flex shrink-0 items-center gap-0.5">
                                {notFake(l)}
                                {l.phone && !l.opted_out && l.quality?.colour !== "red" && (
                                  <IconButton label={l.needs_reply ? `Reply on WhatsApp${l.language_name ? ` in ${l.language_name}` : ""}` : "Message on WhatsApp"}
                                    className={cx(l.needs_reply && !noWhatsApp(l) && "!text-brand")} onClick={() => openLead(l.id, true)}><MessageCircle className="size-4" strokeWidth={l.needs_reply && !noWhatsApp(l) ? 2.4 : 2} /></IconButton>)}
                                {l.phone && !l.opted_out && l.quality?.colour !== "red" && <IconButton label={`Call ${l.name || "them"}`} className={cx(noWhatsApp(l) && "!text-brand")} href={`tel:${l.phone}`}><Phone className="size-4" /></IconButton>}
                                {!["won", "lost"].includes(l.stage) && l.quality?.colour !== "red" && <IconButton label="They bought: mark as won" onClick={() => setBought(l)}><BadgeCheck className="size-4" /></IconButton>}
                              </span>
                            </div>
                          )}
                        </article>
                      </li>
                    ))}
                  </ul>
                ))}
              </div>
            )}
            <Pager {...earlier} />
            {older && <div className="px-4 pt-3 sm:px-6 lg:px-8"><Button variant="ghost" onClick={() => setLimit(Math.min(limit + 1000, MOST))}>{tr("Show older leads")}</Button></div>}
            <p className="px-4 py-3 text-xs text-muted sm:px-6 lg:px-8">{leads.length - fakes} {leads.length - fakes === 1 ? "lead" : "leads"}{waiting ? ` · ${waiting} waiting` : ""}{fakes ? ` · ${fakes} fake, not counted` : ""}</p>
          </>
        )}
      </div>
      {!isClient && !loading && (
        <section className="mt-12 max-w-3xl">
          <h2 className="mb-3 text-base font-semibold text-strong">Where your leads go</h2>
          <SyncPanel integrations={integrations} reload={reloadInteg} integError={integError} />
        </section>
      )}
      {openId && <Suspense fallback={null}><LeadPanel leadId={openId} startReply={replying} onClose={closeLead} onChanged={reload} onDelete={(l) => { closeLead(); removeLead(l); }}
        ids={navIds.length ? navIds : shown.map((l) => l.id)} onNavigate={(id, reply) => openLead(id, reply, true)} /></Suspense>}
      {bought && <CloseLead lead={bought} stage="won" onClose={() => setBought(null)} onDone={sold} />}
      <Modal open={adding} onClose={() => { setAdding(false); setList(false); }} title={list ? tr("Add your customer list") : "Add lead"}>
        {list ? <Suspense fallback={<ListSkeleton />}><CustomerList onDone={() => { setAdding(false); setList(false); reload(); }} /></Suspense> : <>
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3 border-b border-line pb-5">
          <p className="text-sm text-ink">{tr("Have a customer list already?")}</p>
          <Button variant="ghost" onClick={() => setList(true)}><FileSpreadsheet className="size-4" aria-hidden /> {tr("Add Excel sheet")}</Button>
        </div>
        <form className="space-y-4" onSubmit={(e) => { e.preventDefault(); run(async () => { await post("/api/leads", form); setAdding(false); setForm({ name: "", email: "", phone: "", message: "" }); reload(); }, "Lead added"); }}>
          <Field label="Name"><input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Email"><input className="input" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
            <Field label="Phone"><input className="input" type="tel" inputMode="tel" autoComplete="tel" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} /></Field>
          </div>
          <Field label="Notes"><textarea className="input" rows={3} value={form.message} onChange={(e) => setForm({ ...form, message: e.target.value })} /></Field>
          <Button type="submit" busy={busy}>{tr("Add lead")}</Button>
        </form>
        </>}
      </Modal>
    </div>
  );
}
