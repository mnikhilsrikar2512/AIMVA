// Campaigns (design.md v3 7.3): one prompt drafts the campaign (budget, area, people, ad and where it sends them);
// the ad and its settings fill the canvas, and the changes panel takes every change after that. Each setting can also
// be edited in place. Nothing is spent until Launch, which always asks first because it spends money.
import { useEffect, useMemo, useRef, useState } from "react";
import { useUrlView } from "../../lib/nav";
import { Link, Navigate, NavLink, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { MoreHorizontal, Pause, Play, Plus, RefreshCw, Trash2, X, BarChart3 } from "lucide-react";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "../../components/shadcn/dropdown-menu";
import { LanguageVersion } from "../../components/LanguageVersion";
import { Tooltip } from "../../components/shadcn/tooltip";
import { Button, Chip, IconButton, ListSkeleton, Modal, PageHeader, cx } from "../../components/ui";
import { LoadError } from "../../components/LoadError";
import { ModulePrompt } from "../../components/ModulePrompt";
import { ChangesPanel, CompareText, ModuleFrame, ToolbarTitle, usePanelOpen } from "../../components/ModuleChanges";
import AdPlacements from "../../components/AdPlacements";
import { Outcome } from "../../components/Story";
import AdInsights from "../../components/AdInsights";
import { del, get, patch, post } from "../../lib/api";
import { useAction, useApi } from "../../lib/hooks";
import { useAuth } from "../../lib/auth";
import { adPlatformOn } from "../../lib/modules";
import { claimWarnings } from "../../lib/claims";
import { tr, useT } from "../../lib/i18n";
import { AdPicture } from "../../components/AdPicture";
import { PastAdsNote } from "../../components/PastAdsNote";

const PLATFORMS = { meta: "Meta", google: "Google", linkedin: "LinkedIn" };
const STATUS = { draft: "Draft", paused: "Paused", active: "Running" };
const FIELD_LABEL = { full_name: "Name", email: "Email", phone_number: "Phone", city: "City", company_name: "Company", job_title: "Job title" };
const rupees = (n) => `₹${Number(n || 0).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;

/** A setting shown as plain words that becomes a text box when clicked. */
function Setting({ label, value, shown, onSave, type = "text", placeholder, multiline = false, locked = false }) {
  const [draft, setDraft] = useState(null);
  const save = () => { const v = (draft ?? "").trim(); setDraft(null); if (v !== String(value ?? "")) onSave(v); };
  return (
    <div className="grid grid-cols-[9rem_1fr] items-start gap-3 border-b border-line py-2.5 text-sm">
      <dt className="pt-1 text-muted">{label}</dt>
      <dd className="min-w-0">
        {locked ? (  // live on Meta: what it shows is what's running, and a change wouldn't reach it
          <p className={cx("whitespace-pre-wrap px-2 py-1", value ? "text-strong" : "text-muted")}>{shown ?? (value || placeholder || "—")}</p>
        ) : draft !== null && multiline ? (
          <textarea autoFocus aria-label={label} value={draft} placeholder={placeholder} onChange={(e) => setDraft(e.target.value)} onBlur={save}
            rows={Math.min(5, Math.max(2, draft.split("\n").length + 1))}
            onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); save(); } if (e.key === "Escape") setDraft(null); }}
            className="block w-full resize-none rounded-md bg-surface px-2 py-1 text-strong ring-2 ring-brand/40 focus:outline-none" />
        ) : draft !== null ? (
          <input autoFocus type={type} aria-label={label} value={draft} placeholder={placeholder} onChange={(e) => setDraft(e.target.value)} onBlur={save}
            onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); save(); } if (e.key === "Escape") setDraft(null); }}
            className="block w-full rounded-md bg-surface px-2 py-1 text-strong ring-2 ring-brand/40 focus:outline-none" />
        ) : (
          <button type="button" title="Click to edit" onClick={() => setDraft(String(value ?? ""))}
            className={cx("w-full whitespace-pre-wrap rounded-md px-2 py-1 text-left hover:bg-surface-2", value ? "text-strong" : "text-muted")}>{shown ?? (value || placeholder || "Add…")}</button>
        )}
      </dd>
    </div>
  );
}

// "IN" reads as a typo to owners: country codes are shown by name ("India").
const COUNTRY = (() => { try { return new Intl.DisplayNames(["en"], { type: "region" }); } catch { return null; } })();
const placeNames = (v) => String(v).split(",").map((x) => x.trim()).map((x) => (/^[A-Z]{2}$/.test(x) && COUNTRY?.of(x)) || x).join(", ");

export default function Ads() {
  const { platform = "meta" } = useParams();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const { data: campaigns, setData, loading, reload, error } = useApi(`/api/campaigns?platform=${platform}`, []);
  const { data: integrations, reload: reloadInteg } = useApi("/api/integrations", []);
  const { data: sites } = useApi("/api/sites", []);
  const { data: kit } = useApi("/api/brand");
  const { user } = useAuth();
  const given = useRef(params.get("prompt") || "");
  const [media, setMedia] = useState(null);  // a picture or video from "Use in a campaign"
  const [view, setView, selId, setSelId, setUrl] = useUrlView(null);  // prompt | work | all, in the address (plan S7)
  const sel = campaigns.find((c) => c.id === selId) || null;
  const { data: versions, reload: reloadVersions, loading: vLoading } = useApi(sel ? `/api/versions/campaign/${sel.id}` : null, []);
  const [busy, setBusy] = useState(false);
  const [panelOpen, togglePanel] = usePanelOpen();
  const [comparing, setComparing] = useState(null);
  const [launching, setLaunching] = useState(false);
  const [removing, setRemoving] = useState(false);
  const [accounts, setAccounts] = useState(null);
  const [langCopy, setLangCopy] = useState(false);
  const [fbPages, setFbPages] = useState(null);
  const [acting, act] = useAction();
  useT();  // Launch, Resume and the Launch step follow the app language
  // What Launch still needs on Meta (login, ad account, page, payment), finished inside the Launch step (design.md 12.1).
  const { data: ready, reload: reloadReady, loading: readyLoading } = useApi(launching && platform === "meta" ? "/api/campaigns/meta/ready" : null, null);
  useEffect(() => {  // back from "Connect Meta" inside Launch: open Launch again on the same ad
    if (params.get("launch") && sel && !launching) { setLaunching(true); reloadInteg(); }
  }, [sel?.id]);  // eslint-disable-line react-hooks/exhaustive-deps
  const connectMeta = () => act(async () => {
    const here = new URL(window.location.href);
    here.searchParams.set("launch", "1"); here.searchParams.delete("connected");
    window.location.href = (await get(`/api/integrations/meta/connect?back=${encodeURIComponent(here.pathname + here.search)}`)).url;
  });
  const integ = integrations.find((i) => i.provider === platform);
  const live = sites.find((s) => s.published);
  const logo = kit?.logos?.find((l) => l.is_primary) || kit?.logos?.[0];
  const preview = useMemo(() => ({
    brand: kit?.name || user.workspace?.name || user.company || user.name, logo: logo?.url,
    domain: live ? (live.custom_domain || (() => { try { return new URL(live.deploy_url || live.url).host; } catch { return undefined; } })()) : undefined,
    connected: new Set(integrations.filter((i) => i.connected).map((i) => i.provider)),
  }), [kit, user, logo, live, integrations]);

  useEffect(() => {  // a picture or video sent here from Pictures or Videos
    const image = params.get("image"), video = params.get("video");
    if (image || video) {
      get(`/api/content/assets?kind=${image ? "image" : "video"}`).then((all) => {
        const a = all.find((x) => String(x.id) === (image || video));
        if (a) setMedia(a);
      }).catch(() => {});
      setView("prompt");
    }
    if (image || video || params.get("prompt")) setUrl({ image: null, video: null, prompt: null }, { replace: true });
  }, []);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (PLATFORMS[platform]) try { localStorage.setItem("aimva_campaigns_platform", platform); } catch { /* storage blocked */ } }, [platform]);
  const firstPlatform = useRef(platform);
  useEffect(() => {  // switching platform starts that platform fresh (not on first load: the address may name an open campaign)
    if (firstPlatform.current === platform) return;
    firstPlatform.current = platform;
    setSelId(null); if (view !== "prompt" || !media) setView(null);
  }, [platform]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {  // first visit: the prompt; with campaigns, the newest one
    if (loading || view) return;
    if (!given.current && campaigns.length) { setSelId(campaigns[0].id); setView("work"); } else setView("prompt");
  }, [loading, view, campaigns]);
  useEffect(() => {  // the address names a campaign from another platform (Back, a tab, an old link): open this platform's own
    if (loading || view !== "work" || sel) return;
    if (campaigns.length) setSelId(campaigns[0].id); else setView("prompt");
  }, [loading, view, sel, campaigns]);  // eslint-disable-line react-hooks/exhaustive-deps

  const replace = (c) => { setData((all) => (all.some((x) => x.id === c.id) ? all.map((x) => (x.id === c.id ? c : x)) : [c, ...all])); setSelId(c.id); reloadVersions(); };
  const draft = async (prompt, refs = []) => {
    setBusy(true);
    try {
      const c = await post("/api/campaigns/draft", { prompt, platform, asset_id: media?.id ?? null, references: refs.map((r) => r.id) });
      replace(c); setMedia(null); setView("work"); given.current = "";
    } catch (e) { toast.error(e.message); } finally { setBusy(false); }
  };
  const change = async (request) => {
    setBusy(true);
    try {
      const { not_done: notDone = [], ...c } = await post(`/api/campaigns/${sel.id}/change`, { request });
      replace(c);
      // Say what wasn't done and why, instead of skipping it quietly (layman walkthrough 2026-11-29).
      if (notDone.length) toast(`Done, except: ${notDone.map((n) => `"${n.ask}"`).join(", ")}`, { description: notDone.map((n) => n.why).filter((w, i, a) => a.indexOf(w) === i).join(" "), duration: 12000 });
      return true;
    }
    catch (e) { toast.error(e.message); return false; } finally { setBusy(false); }
  };
  const save = async (fields) => { try { replace(await patch(`/api/campaigns/${sel.id}`, fields)); } catch (e) { toast.error(e.message); } };
  const setCreative = (k) => (v) => save({ creative: { ...sel.creative, [k]: v } });
  const setTarget = (fields) => save({ targeting: { ...sel.targeting, ...fields } });
  const restore = async (v) => { try { replace(await post(`/api/versions/${v.id}/restore`)); toast(`Back to v${v.number}.`); } catch (e) { toast.error(e.message); } };
  const compare = async (v) => {
    setComparing({ v, before: null });
    try { setComparing({ v, before: (await get(`/api/versions/${v.id}`)).data }); } catch (e) { toast.error(e.message); setComparing(null); }
  };
  const plain = (c) => c && ({ "Shows on": (c.targeting?.placements?.length ? c.targeting.placements : ["facebook", "instagram"]).join(", "), Budget: `${rupees(c.daily_budget)} a day`, Where: [c.targeting?.locations, c.targeting?.radius_km ? `${c.targeting.radius_km} km around` : ""].filter(Boolean).join(", "),
    Who: [c.targeting?.interests, `ages ${c.targeting?.age_min || 18}–${c.targeting?.age_max || 65}`].filter(Boolean).join(", "),
    Headline: c.creative?.headline, Text: c.creative?.text, Button: c.creative?.cta });

  const launch = () => act(async () => {
    let c = sel;
    if (!c.external_id) {
      c = await post(`/api/campaigns/${c.id}/publish`);
      if (c.notes?.length) toast(c.notes.join(" "), { duration: 8000 });  // e.g. an interest Meta doesn't know
    }
    c = await patch(`/api/campaigns/${c.id}`, { status: "active" });
    replace(c); setLaunching(false);
    navigate(`/app/results?campaign=${c.id}`);  // straight to this campaign's overview (owner, 2026-11-21)
    return c;
  }, `Launched on ${PLATFORMS[platform]}.`);
  const remove = () => {
    if (sel.external_id) { setRemoving(true); return; }
    const gone = sel, keep = campaigns;
    setData((all) => all.filter((x) => x.id !== gone.id));
    const next = campaigns.find((x) => x.id !== gone.id);
    setSelId(next?.id ?? null);
    if (!next) setView("prompt");
    let undone = false;
    const t = setTimeout(() => { if (!undone) del(`/api/campaigns/${gone.id}`).catch((e) => { toast.error(e.message); reload(); }); }, 5000);
    toast("Draft deleted.", { duration: 5000, action: { label: "Undo", onClick: () => { undone = true; clearTimeout(t); setData(keep); setSelId(gone.id); setView("work"); } } });
  };

  // V1 is Meta only (owner, 2026-12-22): platforms not switched on aren't shown at all, not even as "Coming soon",
  // and with only Meta on there are no tabs.
  const onPlatforms = Object.keys(PLATFORMS).filter((k) => adPlatformOn(user, k));
  const tabs = onPlatforms.length > 1 && (
    <nav aria-label="Platform" className="flex shrink-0 gap-1">
      {Object.entries(PLATFORMS).filter(([k]) => onPlatforms.includes(k)).map(([k, l]) => adPlatformOn(user, k) ? (
        <NavLink key={k} to={`/app/campaigns/${k}`} state={{ rail: true }} className={({ isActive }) => cx("rounded-md px-2.5 py-1 text-sm font-medium", isActive ? "bg-accent-soft text-strong" : "text-muted hover:bg-surface-2 hover:text-strong")}>{l}</NavLink>
      ) : (
        <span key={k} aria-disabled="true" className="flex cursor-not-allowed items-center gap-1.5 rounded-md px-2.5 py-1 text-sm font-medium text-muted">{l}<Chip>Coming soon</Chip></span>
      ))}
    </nav>
  );

  if (!PLATFORMS[platform] || !adPlatformOn(user, platform)) return <Navigate to="/app/campaigns/meta" replace />;  // no such ad platform: never a blank page
  // Switching platform: the tabs stay put while that platform's campaigns load (no back link, no full-page flash).
  if (view === null || (view === "work" && !sel)) return <><PageHeader title="Campaigns" /><div className="mb-6">{tabs}</div><ListSkeleton /></>;
  if (error && !campaigns.length && view !== "prompt") return <><PageHeader title="Campaigns" /><LoadError error={error} what="your campaigns" onRetry={reload} /></>;

  if (view === "prompt") {
    return (
      <div>
        <PageHeader title="Campaigns" />
        <div className="mb-6">{tabs}</div>
        {media && (
          <div className="mb-4 flex max-w-3xl items-center gap-3 text-sm text-muted">
            {media.kind === "video" ? <video src={media.url} muted className="h-12 w-12 rounded-md bg-strong object-cover" /> : <img src={media.url} alt="" className="size-12 rounded-md object-cover" />}
            <span className="flex-1">The ad uses this {media.kind === "video" ? "video" : "picture"}.</span>
            <IconButton label="Don't use it" onClick={() => setMedia(null)}><X className="size-4" /></IconButton>
          </div>
        )}
        <ModulePrompt key={platform} moduleKey="campaigns" given={given.current} busy={busy} submitLabel="Make the ad" onSubmit={draft}
          outcome={`You'll get a ${PLATFORMS[platform]} campaign with the ad, the area and a daily budget. Nothing is spent until you press Launch.`}
          secondary={campaigns.length > 0 && <button type="button" className="font-medium text-brand hover:underline" onClick={() => { setSelId(sel?.id || campaigns[0].id); setView("work"); }}>Back to my campaigns</button>} />
        <AdInsights />
      </div>
    );
  }

  if (view === "all") {
    return (
      <div>
        <PageHeader title="Campaigns" />
        <div className="mb-6 flex items-center justify-between gap-3">{tabs}<Button variant="ghost" onClick={() => setView("prompt")}><Plus className="size-4" /> New campaign</Button></div>
        <table className="w-full text-sm">
          <thead className="bg-surface-2 text-left text-xs text-muted"><tr><th className="px-3 py-2 font-medium">Campaign</th><th className="px-3 py-2 font-medium">Budget</th><th className="hidden px-3 py-2 font-medium sm:table-cell">Spent</th><th className="px-3 py-2 font-medium">State</th></tr></thead>
          <tbody>
            {campaigns.map((c) => (
              <tr key={c.id} onClick={() => { setSelId(c.id); setView("work"); }} className="cursor-pointer border-b border-line hover:bg-surface-2/60">
                <td className="px-3 py-2.5"><button type="button" className="text-left font-medium text-strong" onClick={() => { setSelId(c.id); setView("work"); }}>{c.name}</button></td>
                <td className="px-3 py-2.5 tabular-nums">{rupees(c.daily_budget)} a day</td>
                <td className="hidden px-3 py-2.5 tabular-nums sm:table-cell">{rupees(c.spend)}</td>
                <td className="px-3 py-2.5 text-muted">{STATUS[c.status] || c.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-3 text-xs text-muted">{campaigns.length} campaign{campaigns.length === 1 ? "" : "s"}</p>
      </div>
    );
  }

  const t = sel?.targeting || {}, cr = sel?.creative || {};
  const locked = platform === "meta" && !!sel?.external_id;  // Meta takes only budget changes for a launched ad
  // The preview shows the words and button exactly as Meta carries them (hashtags added, the button Meta allows).
  const shownCr = platform === "meta" && sel?.shown ? { ...cr, headline: sel.shown.headline, text: sel.shown.text || cr.text, cta: sel.shown.button } : cr;
  const connected = !!integ?.connected;
  const toolbar = (
    <>
      <ToolbarTitle status={sel ? STATUS[sel.status] || sel.status : null}>{sel?.name || "Campaign"}</ToolbarTitle>
      {tabs}
      {sel && (
        <span className="flex items-center gap-1">
          {sel.external_id && <IconButton label="Get the latest results" busy={acting} onClick={() => act(async () => replace(await post(`/api/campaigns/${sel.id}/sync`)))}><RefreshCw className="size-4" /></IconButton>}
          {sel.external_id && sel.status === "active" && <IconButton label="Pause" onClick={() => act(async () => replace(await patch(`/api/campaigns/${sel.id}`, { status: "paused" })), "Paused.")}><Pause className="size-4" /></IconButton>}
          <IconButton label="Delete" danger onClick={remove}><Trash2 className="size-4" /></IconButton>
        </span>
      )}
      <DropdownMenu>
        <Tooltip content="More"><DropdownMenuTrigger asChild><button type="button" className="btn-subtle btn-sm w-8 px-0" aria-label="More"><MoreHorizontal className="size-4" /></button></DropdownMenuTrigger></Tooltip>
        <DropdownMenuContent align="end">
          {campaigns.length < 2 && <DropdownMenuItem onSelect={() => setView("all")}>All campaigns</DropdownMenuItem>}
          {sel && <DropdownMenuItem onSelect={() => setLangCopy(true)}>Make a language version</DropdownMenuItem>}
          {connected && platform === "meta" && <DropdownMenuItem onSelect={() => act(async () => setAccounts(await get("/api/campaigns/meta/ad-accounts")))}>Choose the ad account</DropdownMenuItem>}
          {connected && platform === "meta" && <DropdownMenuItem onSelect={() => act(async () => setFbPages(await get("/api/campaigns/meta/pages")))}>Choose the Facebook page</DropdownMenuItem>}
        </DropdownMenuContent>
      </DropdownMenu>
      {campaigns.length > 1 && <Button variant="ghost" size="sm" onClick={() => setView("all")}>All {campaigns.length} ads</Button>}
      <Button variant="ghost" size="sm" onClick={() => setView("prompt")}><Plus className="size-3.5" /> New</Button>
      {sel && sel.status !== "draft" && <Link to={`/app/results?campaign=${sel.id}`} className="btn-ghost btn-sm"><BarChart3 className="size-3.5" /> See results</Link>}
      {sel && sel.status !== "active" && (connected || platform === "meta"
        ? <Button variant="accent" size="sm" onClick={() => setLaunching(true)}>{sel.status === "paused" ? <><Play className="size-3.5" /> {tr("Resume")}</> : tr("Launch")}</Button>
        : <Link to={`/app/settings?tab=integrations&connect=${platform}`} className="btn-ghost btn-sm">{tr("Connect {name} to launch", { name: PLATFORMS[platform] })}</Link>)}
    </>
  );

  return (
    <>
      <PageHeader title="Campaigns" />
      <ModuleFrame toolbar={toolbar} panel={
        <ChangesPanel kind="campaign" open={panelOpen} onToggle={togglePanel} versions={versions} loading={vLoading} onSend={sel ? change : null} sending={busy}
          placeholder="Change anything: “₹800 a day”, “within 5 km”, “shorter headline”" onRestore={restore} onCompare={compare} />
      }>
        {sel?.spend > 0 && (
          <p className="mb-5 text-sm text-ink"><b className="font-semibold text-strong">{rupees(sel.spend)}</b> spent so far · <Outcome kind="campaign" id={sel.id} className="!text-sm font-medium" /></p>
        )}
        {sel && (
          <div className="grid grid-cols-[minmax(0,1fr)] gap-8 xl:grid-cols-[300px_minmax(0,1fr)]">
            <div className="min-w-0"><AdPlacements creative={shownCr} platform={platform} places={platform === "meta" ? t.placements : undefined} still {...preview} />
              {!locked && !cr.video_url && <AdPicture key={sel.id} url={cr.image_url} about={cr.picture_for || cr.headline} missing={!!cr.picture_for} brand={preview.brand}
                onPick={(url) => save({ creative: { ...cr, image_url: url, picture_for: "" } })} />}
            </div>
            <div className="min-w-0 max-w-2xl border-t border-line">
              {sel.status === "draft" && !locked && <p className="border-b border-line py-3 text-sm text-muted">AIMVA filled these in for you. Click any line to change it.</p>}
              <dl>
              <Setting label="Budget" type="number" value={sel.daily_budget} shown={`${rupees(sel.daily_budget)} a day · about ${rupees(sel.daily_budget * 30)} a month`}
                onSave={(v) => { const n = Number(v); if (n >= 0) save({ daily_budget: n }); }} />
              <Setting locked={locked} label="Where" value={t.locations ? `${t.radius_km ? `${t.radius_km} km around ` : ""}${placeNames(t.locations)}` : ""} placeholder="A city or area, like “8 km around Kukatpally”"
                onSave={(v) => { const m = v.match(/^\s*(\d{1,3})\s*km\s*(?:around|of|from)?\s*(.*)$/i); setTarget(m ? { radius_km: Number(m[1]), locations: m[2].trim() } : { radius_km: 0, locations: v }); }} />
              <div className="grid grid-cols-[9rem_1fr] items-center gap-3 border-b border-line py-2.5 text-sm">
                <dt className="text-muted">Shown to</dt>
                <dd><div className="flex gap-1.5" role="radiogroup" aria-label="Shown to">
                  {[["Everyone", []], ["Women", [2]], ["Men", [1]]].map(([l, g]) => {
                    const on = JSON.stringify(t.genders || []) === JSON.stringify(g);
                    return <button key={l} type="button" role="radio" aria-checked={on} disabled={locked && !on} onClick={() => !on && !locked && setTarget({ genders: g })}
                      className={cx("h-7 rounded-full px-3 text-sm", on ? "bg-accent-soft font-medium text-brand ring-1 ring-brand" : "text-ink ring-1 ring-line hover:ring-line-strong")}>{l}</button>;
                  })}
                </div></dd>
              </div>
              {platform === "meta" && (() => {  // Facebook, Instagram or both; at least one stays on
                const places = t.placements?.length ? t.placements : ["facebook", "instagram"];
                return (
                  <div className="grid grid-cols-[9rem_1fr] items-center gap-3 border-b border-line py-2.5 text-sm">
                    <dt className="text-muted">Shows on</dt>
                    <dd><div className="flex gap-1.5" role="group" aria-label="Shows on">
                      {[["facebook", "Facebook"], ["instagram", "Instagram"]].map(([k, l]) => {
                        const on = places.includes(k), only = on && places.length === 1;
                        return <button key={k} type="button" aria-pressed={on} disabled={locked || only} title={only ? "The ad needs at least one place to show" : undefined}
                          onClick={() => setTarget({ placements: on ? places.filter((p) => p !== k) : ["facebook", "instagram"].filter((p) => p === k || places.includes(p)) })}
                          className={cx("h-7 rounded-full px-3 text-sm", on ? "bg-accent-soft font-medium text-brand ring-1 ring-brand" : "text-ink ring-1 ring-line hover:ring-line-strong")}>{l}</button>;
                      })}
                    </div></dd>
                  </div>
                );
              })()}
              <Setting locked={locked} label="Who" value={t.interests} placeholder="Anyone" onSave={(v) => setTarget({ interests: v })} />
              <Setting locked={locked} label="Ages" value={`${t.age_min || 18}-${t.age_max || 65}`} shown={`${t.age_min || 18} to ${t.age_max || 65}`}
                onSave={(v) => { const m = v.match(/(\d{2})\D+(\d{2})/); if (m) setTarget({ age_min: Number(m[1]), age_max: Number(m[2]) }); }} />
              <Setting locked={locked} label="Headline" value={cr.headline} onSave={setCreative("headline")} />
              {platform === "meta" && !cr.video_url && (
                <Setting locked={locked} label="Other headlines" multiline value={(cr.headlines || []).join("\n")} placeholder="Up to 4 more, one per line. The ad tries each and keeps the best."
                  onSave={(v) => save({ creative: { ...cr, headlines: v.split(/\n|;/).map((h) => h.trim()).filter(Boolean).slice(0, 4) } })} />
              )}
              <Setting locked={locked} label="Text" value={cr.text} onSave={setCreative("text")} />
              {platform === "meta" && (
                <Setting locked={locked} label="Hashtags" value={(cr.hashtags || []).join(" ")} placeholder="Added for you at launch"
                  onSave={(v) => save({ creative: { ...cr, hashtags: v.split(/[\s,]+/).map((h) => h.replace(/^#*/, "")).filter(Boolean).slice(0, 8).map((h) => `#${h}`) } })} />
              )}
              {platform === "google" && (
                <Setting locked={locked} label="Search words" value={(cr.keywords || []).join(", ")} placeholder="Added for you at launch"
                  onSave={(v) => save({ creative: { ...cr, keywords: v.split(",").map((k) => k.trim()).filter(Boolean).slice(0, 20) } })} />
              )}
              <Setting locked={locked} label="Button" value={cr.cta} shown={platform === "meta" && sel.shown ? sel.shown.button : undefined} onSave={setCreative("cta")} />
              <div className="grid grid-cols-[9rem_1fr] gap-3 border-b border-line py-2.5 text-sm">
                <dt className="text-muted">Sends people to</dt>
                <dd className="px-2 text-strong">{cr.destination === "whatsapp" ? "Your WhatsApp" : cr.link ? <a href={cr.link} target="_blank" rel="noreferrer" className="text-brand hover:underline">Your page</a>
                  : !locked && sites.some((s) => s.published)
                    // A live page exists but this ad isn't pointed at one yet (publishing would refuse): pick it here.
                    ? <select className="h-8 rounded-md bg-transparent text-sm text-brand hover:bg-surface-2 focus:bg-surface-2 focus:outline-none" value="" aria-label="Page this ad sends people to"
                        onChange={(e) => { const s = sites.find((x) => String(x.id) === e.target.value); if (s) save({ creative: { ...cr, link: `${s.deploy_url || s.url}?aimva_c=${sel.id}` } }); }}>
                        <option value="" disabled>Pick your page</option>
                        {sites.filter((s) => s.published).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                      </select>
                    : <span className="text-muted">Your page, once you make one. <Link to="/app/pages" className="font-medium text-brand hover:underline">Make a page</Link></span>}</dd>
              </div>
              <div className="grid grid-cols-[9rem_1fr] gap-3 border-b border-line py-2.5 text-sm">
                <dt className="text-muted">Form asks for</dt>
                {locked || platform !== "meta"
                  ? <dd className="px-2 text-strong">{(sel.lead_form?.fields || []).map((f) => FIELD_LABEL[f] || f).join(", ") || "Name, Phone"}</dd>
                  : (() => {  // name and phone always stay: AIMVA answers every lead by phone or WhatsApp
                    const on = sel.lead_form?.fields?.length ? sel.lead_form.fields : ["full_name", "phone_number"];
                    return (
                      <dd>
                        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Form asks for">
                          {Object.entries(FIELD_LABEL).map(([k, l]) => {
                            const always = k === "full_name" || k === "phone_number", picked = always || on.includes(k);
                            return <button key={k} type="button" aria-pressed={picked} disabled={always} title={always ? "Always asked, so you can reply" : undefined}
                              onClick={() => save({ lead_form: { ...(sel.lead_form || {}), fields: Object.keys(FIELD_LABEL).filter((f) => f === "full_name" || f === "phone_number" || (f === k ? !picked : on.includes(f))) } })}
                              className={cx("h-7 rounded-full px-3 text-sm", picked ? "bg-accent-soft font-medium text-brand ring-1 ring-brand" : "text-ink ring-1 ring-line hover:ring-line-strong")}>{l}</button>;
                          })}
                        </div>
                        {on.length > 2 && <p className="mt-1.5 text-xs text-muted">Each extra question means fewer people finish the form.</p>}
                      </dd>
                    );
                  })()}
              </div>
              {platform === "meta" && (
                <div className="grid grid-cols-[9rem_1fr] gap-3 border-b border-line py-2.5 text-sm">
                  <dt className="text-muted">Call backs</dt>
                  <dd className="flex flex-wrap items-center gap-x-3 gap-y-1 px-2">
                    <span className="text-strong">{sel.lead_form?.call_back
                      ? "The form asks “Can we call you back?” and your assistant calls those who say yes"
                      : "Off: leads get a WhatsApp message, no call"}</span>
                    {!locked && <button type="button" className="text-xs font-medium text-brand hover:underline"
                      onClick={() => save({ lead_form: { ...(sel.lead_form || {}), call_back: !sel.lead_form?.call_back } })}>
                      {sel.lead_form?.call_back ? "Turn off" : "Turn on"}
                    </button>}
                  </dd>
                </div>
              )}
              {platform === "meta" && (
                <div className="grid grid-cols-[9rem_1fr] gap-3 border-b border-line py-2.5 text-sm">
                  <dt className="text-muted">Reach more people</dt>
                  <dd className="flex flex-wrap items-center gap-x-3 gap-y-1 px-2">
                    <span className="text-strong">{t.widen
                      ? "On: your area stays, and ads can also reach people outside the ages and interests you picked if they are likely to reply"
                      : "Off: ads show only to the ages and interests you picked"}</span>
                    {!locked && <button type="button" className="text-xs font-medium text-brand hover:underline" onClick={() => setTarget({ widen: !t.widen })}>
                      {t.widen ? "Turn off" : "Turn on"}
                    </button>}
                  </dd>
                </div>
              )}
              {sel.lead_form?.variant_results?.headlines?.length > 1 && (
                <div className="grid grid-cols-[9rem_1fr] gap-3 border-b border-line py-2.5 text-sm">
                  <dt className="text-muted">What's working</dt>
                  <dd className="space-y-1 px-2">
                    {sel.lead_form.variant_results.headlines.map((h, i) => (
                      <div key={i} className="flex justify-between gap-3">
                        <span className={i === 0 ? "font-medium text-strong" : "text-strong"}>{h.text || "Headline"}</span>
                        <span className="shrink-0 text-muted">{h.leads} leads · {h.clicks} clicks · {rupees(h.spend)}</span>
                      </div>
                    ))}
                  </dd>
                </div>
              )}
              {cr.video_url && (
                <div className="grid grid-cols-[9rem_1fr] gap-3 border-b border-line py-2.5 text-sm">
                  <dt className="text-muted">Video</dt>
                  <dd className="px-2"><video src={cr.video_url} controls className="max-h-40 rounded-md bg-strong" /></dd>
                </div>
              )}
              </dl>
              {sel.meta_notes?.length > 0 && (  // what Meta changed from the settings above when it was launched
                <p className="border-b border-line py-3 text-sm text-muted">{sel.meta_notes.join(" ")}</p>
              )}
              {locked && <p className="border-b border-line py-3 text-sm text-muted">Live on Meta: only the budget can change here. For other changes, pause it and make a new campaign.</p>}
              {sel.meta_health && !["ok", "paused"].includes(sel.meta_health.state) && (
                <p className={cx("border-b border-line py-3 text-sm", ["rejected", "payment", "account_disabled", "issues", "deleted_on_meta"].includes(sel.meta_health.state) ? "text-danger" : "text-muted")}>
                  <b className="font-medium">{sel.meta_health.label}.</b> {sel.meta_health.why}
                </p>
              )}
              {sel.external_id && (
                <p className="py-3 text-sm text-muted"><span className="tabular-nums text-strong">{rupees(sel.spend)}</span> spent · <span className="tabular-nums text-strong">{sel.clicks}</span> clicks · <span className="tabular-nums text-strong">{sel.impressions}</span> views</p>
              )}
            </div>
          </div>
        )}
      </ModuleFrame>
      <CompareText open={!!comparing} onClose={() => setComparing(null)} title={comparing ? `v${comparing.v.number} and now` : ""}
        before={plain(comparing?.before)} after={plain(sel)} />
      {sel && <LanguageVersion open={langCopy} onClose={() => setLangCopy(false)} endpoint={`/api/campaigns/${sel.id}/translate`} what="ad"
        onDone={(c) => replace(c)} />}
      <Modal open={launching} onClose={() => setLaunching(false)} title={platform === "meta" ? tr(sel?.status === "paused" ? "Resume on Meta?" : "Launch on Meta?") : `${sel?.status === "paused" ? "Resume" : "Launch"} on ${PLATFORMS[platform]}?`}>
        {sel && (
          <>
            {platform !== "meta" && <p className="text-sm text-ink">This starts spending up to <b className="tabular-nums text-strong">{rupees(sel.daily_budget)} a day</b> (about <span className="tabular-nums">{rupees(sel.daily_budget * 30)}</span> a month) from your {PLATFORMS[platform]} account. You can pause it any time.</p>}
            {platform === "meta" && <MetaSteps ready={ready} loading={readyLoading} busy={acting} onConnect={connectMeta} onRecheck={reloadReady}
              onAccount={() => act(async () => setAccounts(await get("/api/campaigns/meta/ad-accounts")))}
              onPage={() => act(async () => setFbPages(await get("/api/campaigns/meta/pages")))} />}
            {/* Pilot rule (owner, 2026-12-22, design.md 12.1): what Meta really charges, line by line, before approving. */}
            {platform === "meta" && <Charges daily={sel.daily_budget} />}
            {platform === "meta" && (
              <p className="mt-3 text-sm text-muted">{tr("It shows on {where}, and you'll find it in your own Meta Ads Manager.", { where: (t.placements?.length ? t.placements : ["facebook", "instagram"]).map((p) => p === "facebook" ? "Facebook" : "Instagram").join(` ${tr("and")} `) })}</p>
            )}
            {(() => {
              const warn = claimWarnings(sel.creative?.headline, sel.creative?.text, sel.creative?.description);
              return warn.length > 0 && (
                <div role="note" className="mt-4 rounded-lg bg-warm-soft px-4 py-3 text-sm text-warm">
                  <p className="font-semibold">Check these claims before you launch</p>
                  <ul className="mt-1 list-disc space-y-1 pl-5">{warn.map((w) => <li key={w}>{w}</li>)}</ul>
                  <p className="mt-1">You're responsible for what your ad says. Edit the ad if you can't back it up.</p>
                </div>
              );
            })()}
            <div className="mt-5 flex justify-end gap-2">
              <Button variant="subtle" onClick={() => setLaunching(false)}>{tr("Not now")}</Button>
              <Button variant="accent" busy={acting} disabled={platform === "meta" && !metaReady(ready)} onClick={launch}>{tr("Spend {amount} a day", { amount: rupees(platform === "meta" ? Math.round(sel.daily_budget * 1.18) : sel.daily_budget) })}</Button>
            </div>
          </>
        )}
      </Modal>
      <Modal open={removing} onClose={() => setRemoving(false)} title="Delete this campaign?">
        <p className="text-sm text-ink">{sel?.external_id
          ? `It's running on ${PLATFORMS[platform]}, so AIMVA stops it there first and it stops spending. It stays in your ${PLATFORMS[platform]} account as a paused ad, and disappears from AIMVA.`
          : `It was never launched on ${PLATFORMS[platform]}, so nothing changes there. It's only removed from AIMVA.`}</p>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="subtle" onClick={() => setRemoving(false)}>Keep it</Button>
          <Button variant="danger" busy={acting} onClick={() => act(async () => { await del(`/api/campaigns/${sel.id}`); setRemoving(false); setSelId(null); await reload(); setView(null); }, "Deleted.")}>Delete</Button>
        </div>
      </Modal>
      <Modal open={!!accounts} onClose={() => setAccounts(null)} title="Choose the Meta ad account">
        <ul className="divide-y divide-line">
          {(accounts || []).map((a) => (
            <li key={a.id}><button type="button" className="flex w-full items-center justify-between py-2.5 text-left text-sm hover:bg-surface-2" onClick={() => act(async () => {
              await patch("/api/integrations/meta/meta", { meta: { ad_account_id: a.id } }); setAccounts(null); reloadInteg(); if (launching) reloadReady();
            }, "Ad account chosen.")}><span className="text-strong">{a.name}</span><span className="text-xs text-muted">{a.id} · {a.currency}</span></button></li>
          ))}
          {accounts?.length === 0 && <li className="py-2 text-sm text-muted">No ad accounts on this Meta login.</li>}
        </ul>
      </Modal>
      <Modal open={!!fbPages} onClose={() => setFbPages(null)} title="Choose the Facebook page">
        <p className="mb-2 text-sm text-muted">Your ads and lead forms run from this page.</p>
        <ul className="divide-y divide-line">
          {(fbPages || []).map((pg) => (
            <li key={pg.id}><button type="button" className="flex w-full items-center justify-between py-2.5 text-left text-sm hover:bg-surface-2" onClick={() => act(async () => {
              await patch("/api/integrations/meta/meta", { meta: { page_id: pg.id, page_name: pg.name } }); setFbPages(null); reloadInteg(); if (launching) reloadReady();
            }, "Page chosen.")}><span className="text-strong">{pg.name}</span>{integ?.meta?.page_id === pg.id && <span className="text-xs text-muted">In use</span>}</button></li>
          ))}
          {fbPages?.length === 0 && <li className="py-2 text-sm text-muted">This Meta login has no Facebook pages. Make one for your business on Facebook first.</li>}
        </ul>
      </Modal>
    </>
  );
}

const GST = 0.18;

/** Launch can go ahead on Meta: logged in, an ad account and a page chosen. A missing card only nudges: prepaid UPI
 *  balances can look unfunded to Meta's API, and Meta's own refusal is explained in plain words if it really is. */
const metaReady = (r) => Boolean(r?.connected && r.ad_account && r.page);

/** Ad spend, GST, AIMVA's fee and Meta's total, each on its own line (design.md 12.1, 13.8). */
function Charges({ daily }) {
  const gst = Math.round(daily * GST), total = daily + gst;
  const row = (label, value, strong) => (
    <div className={cx("flex justify-between gap-4 py-1.5", strong && "border-t border-line pt-2 font-semibold text-strong")}>
      <dt>{label}</dt><dd className="tabular-nums">{value}</dd>
    </div>
  );
  return (
    <>
      <dl className="mt-1 text-sm text-ink">
        {row(tr("Ad spend"), tr("{amount}/day", { amount: rupees(daily) }))}
        {row("GST (18%)", tr("{amount}/day", { amount: rupees(gst) }))}
        {row(tr("AIMVA fee"), tr("Included in your plan"))}
        {row(tr("Charged by Meta"), tr("{amount}/day", { amount: rupees(total) }), true)}
      </dl>
      <p className="mt-2 text-sm text-muted">{tr("Meta bills your own card or UPI, about {month} a month. Pause anytime.", { month: rupees(total * 30) })}</p>
    </>
  );
}

/** Only what's still missing before Launch, each with the one button that fixes it. Nothing shows once all is set. */
function MetaSteps({ ready, loading, busy, onConnect, onRecheck, onAccount, onPage }) {
  if (loading && !ready) return <p className="mb-3 text-sm text-muted">{tr("Checking your Meta account…")}</p>;
  if (!ready) return null;
  if (ready.connected && ready.setting_up) return (
    <p className="mb-3 flex items-center justify-between gap-3 text-sm text-muted">
      <span>{tr("Setting up your ad account on Meta…")}</span>
      <Button size="sm" variant="subtle" onClick={onRecheck}>{tr("Check again")}</Button>
    </p>
  );
  const steps = !ready.connected
    ? [[ready.problem ? tr(ready.problem) : tr("Connect your Meta account so the ad runs from it."), <Button key="c" size="sm" variant="accent" busy={busy} onClick={onConnect}>{tr("Connect Meta")}</Button>]]
    : [
        !ready.ad_account && [ready.problem ? tr(ready.problem) : tr("Choose the ad account it runs from."), <Button key="a" size="sm" variant="subtle" onClick={onAccount}>{tr("Choose")}</Button>],
        !ready.page && [tr("Choose the Facebook page it shows as."), <Button key="p" size="sm" variant="subtle" onClick={onPage}>{tr("Choose")}</Button>],
        ready.payment === false && [tr("Meta shows no card or UPI on this account yet. Add one there, or go ahead if you use prepaid balance."), <span key="b" className="flex gap-2">
          <a href={ready.billing_url} target="_blank" rel="noreferrer" className="btn-accent btn-sm">{tr("Add in Meta")}</a>
          <Button size="sm" variant="subtle" onClick={onRecheck}>{tr("Done")}</Button></span>],
        ready.lead_terms === false && [tr("Accept Meta's lead ads terms for your page. It's one tap."), <span key="t" className="flex gap-2">
          <a href={ready.lead_terms_url} target="_blank" rel="noreferrer" className="btn-accent btn-sm">{tr("Accept in Meta")}</a>
          <Button size="sm" variant="subtle" onClick={onRecheck}>{tr("Done")}</Button></span>],
      ].filter(Boolean);
  if (!steps.length) return null;
  return (
    <ul className="mb-4 space-y-2 rounded-lg bg-surface-2 p-3 text-sm text-ink">
      {steps.map(([text, action]) => <li key={text} className="flex items-center justify-between gap-3"><span>{text}</span>{action}</li>)}
      {!ready.connected && <li><PastAdsNote /></li>}
    </ul>
  );
}
