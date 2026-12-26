// /start (design.md 6.1), the sign-up checklist (owner, 2026-12-21): You, Business, Brand.
// Business opens with what the owner already has, yes or no. What they give is read on screen, in one box, and
// nothing is made from it before they say it is right (owner, 2026-12-26). With nothing to read, they tell us the idea.
// Business is the idea, at most two questions for what's missing and the customers' number; Brand is a yes/no on a logo
// (yes: upload it and its colours start the kit; no: pick colours), then photos. The page is made after Brand, so it wears
// them. Every part can be skipped and finished later from Home (?section=you|brand). One question per screen. Nothing on screen says what was understood or how; the reveal shows the result.
// Motion means work: the scan line crosses a thing only while it is being read, and stops when that answer comes.
import { useEffect, useRef, useState } from "react";
import { Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeft, ArrowRight, Check, X } from "lucide-react";
import { toast } from "sonner";
import { Logo } from "../components/Logo";
import { Dropzone } from "../components/Dropzone";
import { Pill, Services, Swatches, YesNo, capFirst } from "../components/SetupFields";
import { SetupCard } from "../components/SetupCard";
import { SetupPreview } from "../components/SetupPreview";
import { Found, HaveList, SOCIAL_NAME, ScanBox, factsOf, useScan } from "../components/SignupScan";
import { Button, Field, cx } from "../components/ui";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "../components/shadcn/sheet";
import { api, del, get, patch, post, put } from "../lib/api";
import { useAuth } from "../lib/auth";
import { useAgentEvents, LiveProvider } from "../lib/live";
import { MODULE_LABEL, MODULE_ROUTES } from "../lib/projects";
import { UI_LANGS, readUiLang, saveUiLang, setupCopy } from "../lib/setupCopy";
import { clearSetup, readSetup, saveSetup } from "../lib/setupResume";

const LANGS = [["te-IN", "Telugu"], ["hi-IN", "Hindi"], ["en", "English"], ["hi-Latn", "Hinglish"], ["ta-IN", "Tamil"], ["kn-IN", "Kannada"],
  ["ml-IN", "Malayalam"], ["mr-IN", "Marathi"], ["bn-IN", "Bengali"], ["gu-IN", "Gujarati"], ["pa-IN", "Punjabi"], ["od-IN", "Odia"], ["ur-IN", "Urdu"]];
const MAX_LANGS = 5;
// Who replies and whether they run ads are asked later: at sign-up only what the page and posts need (owner, 2026-12-23).
const GAP_ORDER = ["business_name", "services", "customer_area", "customer_languages"];
const MAX_GAPS = 3;
// Ready colour pairs for an owner with no logo: main colour first, then the accent. Each main colour holds white text.
// These are brand colours an owner can pick for their own business, not AIMVA's UI colours, so they can't be tokens.
const PALETTES = [["#0f766e", "#f59e0b"], ["#1e3a8a", "#f97362"], ["#166534", "#ca8a04"], ["#6b21a8", "#ec4899"], ["#1f2937", "#d4a017"], ["#b91c1c", "#57534e"]];  // design-check: allow
const BLANK = "#ffffff";  // design-check: allow (an empty colour picker)
const SECTIONS = ["you", "business", "brand"];
const SECTION_OF = { lang: "you", have: "business", scan: "business", idea: "business", phone: "business", logo: "brand", colors: "brand", photos: "brand" };
const sectionOf = (step) => SECTION_OF[step] || (GAP_ORDER.includes(step) ? "business" : "end");
const PHONE = /^\+?[0-9][0-9 -]{6,18}$/;

/** One gap question. `value` is the answer so far; Enter or the arrow continues. */
function GapStep({ gap, value, onChange, t, names = [], choices = [], draft }) {
  if (gap === "customer_languages") {
    const picked = value || [];
    return (
      <div className="flex flex-wrap gap-2" role="group" aria-label="Languages">
        {LANGS.map(([code, name]) => {
          const on = picked.includes(code);
          return <Pill key={code} on={on} disabled={!on && picked.length >= MAX_LANGS}
            onClick={() => onChange(on ? picked.filter((c) => c !== code) : [...picked, code])}>{name}</Pill>;
        })}
      </div>
    );
  }
  if (gap === "business_name") {
    return (
      <div className="space-y-4">
        <input className="input max-w-md" value={value || ""} onChange={(e) => onChange(e.target.value)} maxLength={120} autoFocus
          placeholder={t.namePlaceholder} aria-label={t.business_name} />
        {names.length > 0 && (
          <div>
            <p className="mb-2 text-sm text-muted">{t.pickName}</p>
            <div className="flex flex-wrap gap-2">{names.map((n) => <Pill key={n} on={value === n} onClick={() => onChange(value === n ? "" : n)}>{n}</Pill>)}</div>
          </div>
        )}
      </div>
    );
  }
  if (gap === "customer_area") {
    return (
      <div className="space-y-3">
        <input className="input max-w-md" value={value || ""} onChange={(e) => onChange(e.target.value)} maxLength={200} autoFocus
          placeholder="Kukatpally, Hyderabad" aria-label="City or area" />
        <div className="flex flex-wrap gap-2">
          {["All of India", "Online only"].map((v) => <Pill key={v} on={value === v} onClick={() => onChange(value === v ? "" : v)}>{t.areas[v]}</Pill>)}
        </div>
      </div>
    );
  }
  return <Services value={value || []} choices={choices} onChange={onChange} draft={draft} t={t} />;
}

/** The first module's real progress: the Launch job's steps decide the width, and only the result finishes it. */
function useJob(jobId) {
  const [job, setJob] = useState(null);
  useAgentEvents((d) => { if (jobId && d.job?.id === jobId) setJob(d.job); });
  useEffect(() => {
    if (!jobId) return undefined;
    let stop = false;
    const tick = () => get(`/api/agents/jobs/${jobId}`).then((j) => { if (!stop) setJob(j); }).catch(() => {});
    tick();
    const t = setInterval(() => { if (!stop) tick(); }, 3000);
    return () => { stop = true; clearInterval(t); };
  }, [jobId]);
  const running = !job || job.status === "queued" || job.status === "running";
  return { job, running };
}

function ProgressLine({ steps = [], running }) {
  // Six steps is the Launch job's usual length; the line never reaches the end until the job is done.
  const done = steps.filter((s) => s.status !== "running").length;
  const pct = running ? Math.min(90, 8 + (done / 6) * 82) : 100;
  return (
    <span className="block h-0.5 w-32 overflow-hidden rounded-full bg-surface-2" role="progressbar" aria-label="Making it now" aria-valuenow={Math.round(pct)} aria-valuemin={0} aria-valuemax={100}>
      <span className="block h-full bg-brand transition-[width] duration-500" style={{ width: `${pct}%` }} />
    </span>
  );
}

function EditDetails({ open, onClose, start, onSaved }) {
  const [f, setF] = useState({ name: "", area: "", langs: [] });
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (open) setF({ name: start.profile.name || "", area: start.profile.area || start.profile.city || "", langs: start.profile.customer_languages || [] });
  }, [open, start]);
  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      if (f.name.trim().length >= 2 && f.name.trim() !== start.profile.name) await patch(`/api/projects/${start.project_id}`, { name: f.name.trim() });
      await post("/api/onboarding/answers", { answers: { customer_area: f.area.trim(), ...(f.langs.length ? { customer_languages: f.langs } : {}) } });
      onSaved({ name: f.name.trim() || start.profile.name, area: f.area.trim(), customer_languages: f.langs });
      onClose();
    } catch (err) { toast.error(err.message); } finally { setBusy(false); }
  };
  return (
    <Sheet open={open} onOpenChange={(v) => { if (!v) onClose(); }}>
      <SheetContent className="max-w-[400px]">
        <div className="border-b border-line px-5 py-4 pr-12">
          <SheetTitle>Business details</SheetTitle>
          <SheetDescription className="sr-only">Change your business name, area and customer languages.</SheetDescription>
        </div>
        <form onSubmit={save} className="flex-1 space-y-5 overflow-y-auto px-5 py-5">
          <Field label="Business name"><input className="input" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} maxLength={160} /></Field>
          <Field label="Where your customers are"><input className="input" value={f.area} onChange={(e) => setF({ ...f, area: e.target.value })} maxLength={200} placeholder="Kukatpally, Hyderabad" /></Field>
          <div>
            <span className="label">Languages your customers speak</span>
            <GapStep gap="customer_languages" value={f.langs} onChange={(langs) => setF({ ...f, langs })} />
          </div>
          <Button type="submit" busy={busy}>Save</Button>
        </form>
      </SheetContent>
    </Sheet>
  );
}

function Reveal({ start, setStart, t }) {
  const navigate = useNavigate();
  const [editing, setEditing] = useState(false);
  const { job, running } = useJob(start.job_id);
  const first = start.modules[0];
  const failed = job?.status === "failed";
  const siteId = job?.result?.site_id;
  const where = [start.profile.area, start.profile.city].filter((v) => v && !(start.profile.name || "").includes(v)).filter((v, i, a) => !a.some((w, k) => k < i && w.includes(v))).join(", ");
  const title = [start.profile.name, where].filter(Boolean).join(", ") || "Your workspace";
  const openFirst = () => {
    if (first?.key === "page") navigate(siteId ? `/app/pages?site=${siteId}` : "/app/pages", { replace: true });
    else navigate(MODULE_ROUTES[first?.key] || "/app", { replace: true });
  };
  const state = (m, i) => {
    if (i === 0 && start.job_id) {
      if (failed) return <span className="text-sm text-danger">Didn't finish. Open it to try again.</span>;
      if (running) return <span className="flex items-center gap-3 text-sm text-muted">Making it now <ProgressLine steps={job?.steps} running /></span>;
      return <span className="text-sm text-brand">Ready</span>;
    }
    if (m.key === "campaigns" && start.modules.some((x) => x.key === "page")) return <span className="text-sm text-muted">After your page is live</span>;
    return <span className="text-sm text-muted">Ready when you are</span>;
  };
  if (start.job_id && !failed) return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <p className="text-sm text-muted">{title}</p>
        <button type="button" className="text-sm font-medium text-brand hover:underline" onClick={() => setEditing(true)}>Edit details</button>
      </div>
      <h1 className="serif-moment mt-6 text-h1 leading-tight text-strong sm:text-display">Here's how you'll look</h1>
      {running && <p className="mt-3 flex items-center gap-3 text-sm text-muted">Making it now <ProgressLine steps={job?.steps} running /></p>}
      <SetupPreview busy={running} details={start.profile} t={t} />
      <EditDetails open={editing} onClose={() => setEditing(false)} start={start}
        onSaved={(p) => setStart((s) => ({ ...s, profile: { ...s.profile, ...p } }))} />
    </div>
  );
  return (
    <div>
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <p className="text-sm text-muted">{title}</p>
        <button type="button" className="text-sm font-medium text-brand hover:underline" onClick={() => setEditing(true)}>Edit details</button>
      </div>
      <h1 className="serif-moment mt-6 text-h1 leading-tight text-strong sm:text-display">Your workspace</h1>
      <ul className="mt-8 border-t border-line">
        {start.modules.map((m, i) => (
          <li key={m.key} className="border-b border-line">
            <button type="button" onClick={() => (i === 0 ? openFirst() : navigate(MODULE_ROUTES[m.key] || "/app", { replace: true }))}
              className="flex w-full flex-col gap-1 py-4 text-left hover:bg-surface-2/50 sm:flex-row sm:items-center sm:gap-6">
              <span className="flex items-center gap-3 sm:w-44 sm:shrink-0">
                <span aria-hidden className={cx("size-2 rounded-full", i === 0 ? "bg-brand" : "ring-1 ring-field")} />
                <span className="text-body-lg font-medium text-strong">{MODULE_LABEL[m.key] || m.key}</span>
              </span>
              <span className="min-w-0 flex-1 pl-5 text-sm text-ink sm:pl-0">{m.line}</span>
              <span className="pl-5 sm:shrink-0 sm:pl-0">{state(m, i)}</span>
            </button>
          </li>
        ))}
      </ul>
      <div className="mt-6 flex flex-wrap items-center justify-between gap-4">
        <p className="text-sm text-muted">Leads and Results are always in the menu.</p>
        <button type="button" className="text-sm font-medium text-brand hover:underline" onClick={() => { navigate("/app", { replace: true }); setTimeout(() => window.dispatchEvent(new CustomEvent("aimva:palette")), 300); }}>All tools</button>
      </div>
      <div className="mt-10 flex justify-end">
        <Button variant="accent" onClick={openFirst} disabled={first?.key === "page" && start.job_id && running}>
          {first?.key === "page" ? "Open my page" : `Open ${(MODULE_LABEL[first?.key] || "it").toLowerCase()}`}
        </Button>
      </div>
      <EditDetails open={editing} onClose={() => setEditing(false)} start={start}
        onSaved={(p) => setStart((s) => ({ ...s, profile: { ...s.profile, ...p } }))} />
    </div>
  );
}


/** A colour pair, large enough to judge. The card beside it wears the pair at once. */
function ColourTile({ on, colors, label, onClick }) {
  return (
    <button type="button" aria-pressed={on} aria-label={label || colors.join(" and ")} onClick={onClick}
      className={cx("flex w-28 flex-col overflow-hidden rounded-2xl bg-surface text-left text-xs transition-shadow", on ? "ring-2 ring-brand" : "ring-1 ring-field hover:ring-strong")}>
      <span aria-hidden className="relative flex h-16 w-full">
        {colors.map((c, i) => <span key={c} className={i ? "flex-1" : "flex-[2]"} style={{ background: c }} />)}
        {on && <span className="absolute left-2 top-2 grid size-5 place-items-center rounded-full bg-brand text-white ring-2 ring-surface"><Check className="size-3" strokeWidth={3} /></span>}
      </span>
      {label && <span className="block w-full px-2 py-2 font-medium text-strong [overflow-wrap:anywhere]">{label}</span>}
    </button>
  );
}

/** The checklist above the question: each part's bar fills as its questions are answered, and ticks when it's done. */
const PART_STEPS = { you: 1, business: 6, brand: 3 };  // the longest each part gets, so a bar never runs backwards much
function Parts({ parts, current, step, marks, t }) {
  return (
    <ol className="flex gap-2 text-sm" aria-label="Setup">
      {parts.map((p) => {
        const on = p === current;
        const past = parts.indexOf(p) < parts.indexOf(current);
        const done = !on && (past || !!marks[p]);
        return (
          <li key={p} aria-current={on ? "step" : undefined} className={cx("flex-1", on ? "font-semibold text-strong" : "text-muted")}>
            <span aria-hidden className="mb-2 block h-1.5 overflow-hidden rounded-full bg-line-strong">
              <span className="block h-full rounded-full bg-brand transition-[width] duration-500" style={{ width: done ? "100%" : on ? `${Math.min(90, (100 * (step + 0.5)) / PART_STEPS[p])}%` : 0 }} />
            </span>
            <span className="flex items-center gap-1.5">{done && marks[p] !== "skipped" && <Check className="size-4 text-brand" strokeWidth={3} aria-hidden />}{t.sections[p]}</span>
          </li>
        );
      })}
    </ol>
  );
}

function StartFlow() {
  const { user, setUser } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const isNew = params.get("new") === "1";
  const only = ["you", "brand"].includes(params.get("section")) ? params.get("section") : null;  // finishing one part later
  const [lang, setLang] = useState(readUiLang);
  const t = setupCopy(lang);
  useEffect(() => { document.documentElement.lang = lang; }, [lang]);
  const [saved] = useState(() => (isNew || only ? null : readSetup(user?.id)));
  const [idea, setIdea] = useState(saved?.idea || "");
  const [link, setLink] = useState(saved?.link || "");
  const [have, setHave] = useState(saved?.have || {});             // website, social, brochure -> yes or no
  const [socials, setSocials] = useState(saved?.socials || {});    // {instagram: "@name", ...} in the order they were tapped
  const [missing, setMissing] = useState("");                      // the "yes" that still needs its address or file
  const [edits, setEdits] = useState(saved?.edits || {});          // what the owner changed in what the scan found
  const [files, setFiles] = useState(saved?.files || []);          // brochures: [{id, filename}]
  const [reading, setReading] = useState(false);                   // a brochure is uploading
  const [trades, setTrades] = useState(null);                      // kinds of business to tap, when the message was too short
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [start, setStart] = useState(saved?.start || null);      // the /api/start reply
  const [answers, setAnswers] = useState(saved?.answers || {});
  const [marks, setMarks] = useState(saved?.marks || {});          // part -> "done" | "skipped"
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState(user?.name || "");
  const [kit, setKit] = useState(null);                           // GET /api/brand, loaded when Brand begins
  const [hasLogo, setHasLogo] = useState(saved?.hasLogo ?? null);
  const [hasPhotos, setHasPhotos] = useState(null);
  const [logoColors, setLogoColors] = useState(saved?.logoColors || []);
  const [colors, setColors] = useState(saved?.colors || null);
  const [uploading, setUploading] = useState("");
  const serviceDraft = useRef("");
  const field = useRef(null);
  useEffect(() => { document.title = "Start · AIMVA"; return () => { document.title = "AIMVA"; }; }, []);

  const gaps = start ? GAP_ORDER.filter((g) => start.gaps.includes(g)).slice(0, MAX_GAPS) : [];
  // Only what has a "yes" beside it, as it is sent to be read.
  const gave = { link: have.website ? link.trim() : "", files: have.brochure ? files : [],
    socials: Object.fromEntries(have.social ? Object.entries(socials).map(([k, v]) => [k, v.trim()]).filter(([, v]) => v) : []) };
  const scan = useScan({ ...gave, saved: saved?.scan });
  const found = factsOf(scan.results);
  const useful = !!(found.services?.length || found.offer || found.about);  // enough to make a page without asking for the idea
  const given = have.website || have.social || have.brochure;
  const [at, setAt] = useState(saved?.at || (only === "brand" ? "logo" : isNew ? "have" : "lang"));
  const steps = [
    ...(!isNew && only !== "brand" ? ["lang"] : []),
    ...(!only ? ["have", ...(given ? ["scan"] : []), ...(!useful || at === "idea" ? ["idea"] : []), ...gaps, ...(start && !start.profile?.phone ? ["phone"] : [])] : []),
    ...(only !== "you" ? ["logo", "colors", "photos"] : []),
    "end",
  ];
  const parts = SECTIONS.filter((p) => steps.some((s) => sectionOf(s) === p));
  const part = sectionOf(at);
  useEffect(() => { window.scrollTo(0, 0); }, [at]);  // a long step must not leave the next one scrolled down
  const revealing = at === "end" && !!start && !only;

  // Keep the place (and the words typed so far) so a closed tab comes back to it; leaving the summary ends setup.
  useEffect(() => {
    if (isNew || only) return;
    if (idea || link || files.length || start || at !== steps[0]) saveSetup(user?.id, { at, idea, link, files, have, socials, edits, scan: scan.save, start, answers, marks, hasLogo, logoColors, colors });
  });
  useEffect(() => () => { if (!isNew && !only) clearSetup(user?.id); }, [isNew, only, user?.id]);
  // Brand starts from what the project already knows: its colours (setup, its trade) and any logo or photos.
  useEffect(() => {
    if (part !== "brand" || kit) return;
    get("/api/brand").then((k) => {
      setKit(k);
      if (k.logos?.length && hasLogo === null) setHasLogo(true);
    }).catch(() => setKit({ colors: [], logos: [], images: [] }));
  }, [part, kit, hasLogo]);

  // Awaited before the page is made: both save the project's setup answers, and the later save must see this one.
  const mark = (p, how) => {
    setMarks((m) => ({ ...m, [p]: how }));
    return post("/api/onboarding/answers", { answers: { checklist: { [p]: how } } }).catch(() => {});
  };
  /** Leaving the checklist: the page waits for Brand, so make it now; then the reveal (or Home when finishing a part). */
  const finish = async () => {
    if (only) { navigate("/app", { replace: true }); return; }
    if (start && !start.job_id) {
      try {
        const d = await post("/api/start/name", { name: "", launch: true, project_id: start.project_id });
        setStart((s) => ({ ...s, profile: { ...s.profile, ...d.profile }, job_id: d.job_id || s.job_id }));
      } catch (err) { toast.error(err.message); }
    }
    if (!start) navigate(isNew ? "/app/projects" : "/app", { replace: true });
  };
  const go = async (to) => {
    const from = sectionOf(at), next = sectionOf(to);
    if (from !== next && from !== "end" && !marks[from]) await mark(from, "done");
    if (to === "end") { setSaving(true); await finish(); setSaving(false); }
    setAt(to);
  };
  const forward = () => go(steps[Math.min(steps.indexOf(at) + 1, steps.length - 1)]);
  const back = () => setAt(steps[Math.max(steps.indexOf(at) - 1, 0)]);
  const skipPart = async () => {
    const to = steps.find((s, i) => i > steps.indexOf(at) && sectionOf(s) !== part) || "end";
    setSaving(true);
    await mark(part, "skipped");
    if (to === "end") await finish();
    setSaving(false);
    setAt(to);
  };

  const pickLang = (code) => {
    setLang(code); saveUiLang(code);
    // The language picked here is also the one customers' messages are shown in (changeable in Settings).
    const language = { en: "en", hi: "hi-IN", te: "te-IN", ta: "ta-IN" }[code] || "en";
    put("/api/auth/reading-language", { language }).then((d) => setUser({ ...user, ...d.user })).catch(() => {});
  };

  const submit = async (e, trade = "") => {
    e?.preventDefault();
    if (at === "idea" && !idea.trim()) { field.current?.focus(); return; }
    setBusy(true);
    setError("");
    try {
      const d = await post("/api/start", { idea: at === "idea" ? idea.trim() : "", link: scan.results.website?.facts ? link.trim() : "",
        reference_ids: scan.results.brochure?.facts ? files.map((f) => f.id) : [], trade, hold: true });
      if (d.gaps[0] === "trade") { setTrades(d.trades); setAt("idea"); return; }  // the message didn't say what the business is: let them tap it
      setTrades(null);
      setStart(d);
      const g = GAP_ORDER.filter((x) => d.gaps.includes(x)).slice(0, MAX_GAPS);
      setAnswers({ ...(g.includes("customer_languages") && { customer_languages: d.profile.customer_languages || [] }),
        ...(g.includes("services") && { services: d.profile.services || [] }) });
      setUser({ ...user, industry: d.profile.industry || user.industry || "other" });  // set up: sign-ins now go to the app
      const to = g[0] || (d.profile?.phone ? "logo" : "phone");
      if (sectionOf(to) !== "business") await mark("business", "done");
      setAt(to);
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  };

  const addBrochures = async (picked) => {
    setReading(true);
    setMissing("");
    for (const file of picked.slice(0, 5 - files.length)) {
      const form = new FormData();
      form.append("file", file);
      try {
        const r = await api("/api/references", { method: "POST", form });
        setFiles((x) => [...x, { id: r.id, filename: r.filename }]);
      } catch (err) { toast.error(`${file.name}: ${err.message}`); }
    }
    setReading(false);
  };
  /** Yes or no to the logo read from their website or brochure. Yes needs nothing more, so it moves on. */
  const answerFound = async (use) => {
    setSaving(true);
    try {
      const r = await post("/api/brand/found-logo", { use });
      setKit((k) => ({ ...k, found_logo: null, logos: r.asset ? [r.asset] : k.logos }));
      if (r.suggested_colors?.length) { setLogoColors(r.suggested_colors.slice(0, 3)); setColors(r.suggested_colors.slice(0, 3)); }
      if (use) { setHasLogo(true); await forward(); }
    } catch (err) { toast.error(err.message); }
    setSaving(false);
  };

  const uploadFiles = async (files, kind) => {
    setUploading(kind);
    for (const file of files) {
      const form = new FormData();
      form.append("file", file);
      form.append("kind", kind);
      try {
        const r = await api("/api/brand/assets", { method: "POST", form });
        setKit((k) => ({ ...k, [kind === "logo" ? "logos" : "images"]: [...((k || {})[kind === "logo" ? "logos" : "images"] || []), r.asset] }));
        if (r.suggested_colors?.length) { setLogoColors(r.suggested_colors.slice(0, 3)); setColors(r.suggested_colors.slice(0, 3)); }
      } catch (err) { toast.error(`${file.name}: ${err.message}`); }
    }
    setUploading("");
  };
  const removeAsset = async (a, kind) => {
    try {
      const k = await del(`/api/brand/assets/${a.id}`);
      setKit((x) => ({ ...x, logos: k.logos, images: k.images }));
      if (kind === "logo" && !k.logos.length) setLogoColors([]);
    } catch (err) { toast.error(err.message); }
  };

  /** The answer on screen, saved; then the next step. Skip moves on without saving. */
  const next = async (skip = false) => {
    if (at === "lang") {
      if (!skip && name.trim() && name.trim() !== user?.name) {
        setSaving(true);
        try { const d = await patch("/api/auth/profile", { name: name.trim() }); setUser({ ...user, ...d.user }); }
        catch (err) { toast.error(err.message); setSaving(false); return; }
        setSaving(false);
      }
      return forward();
    }
    if (at === "phone") {
      const v = (answers.phone || "").trim();
      if (!skip && answers.has_phone && v) {
        if (!PHONE.test(v)) { toast.error(t.phoneBad); return; }
        setSaving(true);
        try {
          await post("/api/onboarding/answers", { answers: { business_phone: v } });
          setStart((s) => ({ ...s, profile: { ...s.profile, phone: v } }));
        } catch (err) { toast.error(err.message); setSaving(false); return; }
        setSaving(false);
      }
      return forward();
    }
    if (at === "have") {
      const empty = (have.website && !link.trim() && "website") || (have.social && !Object.keys(gave.socials).length && "social") || (have.brochure && !files.length && "brochure");
      if (empty) { setMissing(empty); return; }
      setSaving(true);
      try {
        await post("/api/onboarding/answers", { answers: { has_website: !!have.website } });
        if (await scan.begin()) setEdits({});
      } catch (err) { toast.error(err.message); setSaving(false); return; }
      setSaving(false);
      return setAt(given ? "scan" : "idea");
    }
    if (at === "scan") {
      const typed = capFirst(serviceDraft.current.trim());  // typed but not added: Continue keeps it
      const said = { ...found, ...edits, ...(typed && { services: [...(edits.services || found.services), typed].slice(0, 8) }) };
      const phone = (said.phone || "").replace(/[().]/g, " ").trim();
      if (phone && !PHONE.test(phone)) { toast.error(t.phoneBad); return; }
      serviceDraft.current = "";
      const shown = Object.fromEntries(["business", "services", "offer", "location_line", "phone", "price_from"].filter((k) => found[k]?.length).map((k) => [k, said[k]]));
      if ("phone" in shown) shown.phone = phone;
      setSaving(true);
      try { if (Object.keys(shown).length) await post("/api/start/confirm", shown); if (useful) await submit(); else setAt("idea"); } catch (err) { toast.error(err.message); }
      setSaving(false);
      return;
    }
    if (at === "logo") return kit?.found_logo && !skip ? undefined : forward();  // the found logo wants a yes or no
    if (at === "colors") {
      const chosen = colors || kit?.colors?.slice(0, 2);
      if (!skip && chosen?.length && kit) {
        setSaving(true);
        try {
          // Brand Kit saves every field: send back what it already holds, with the colours picked here.
          const k = await put("/api/brand", { name: kit.name || start?.profile?.name || "", tagline: kit.tagline || "", colors: chosen,
            voice: kit.voice || "friendly", voice_notes: kit.voice_notes || "", style: kit.style || [], audience: kit.audience || "", avoid: kit.avoid || "" });
          setKit((x) => ({ ...x, ...k }));
        } catch (err) { toast.error(err.message); setSaving(false); return; }
        setSaving(false);
      }
      return forward();
    }
    if (at === "photos") return forward();
    const gap = at;
    const typed = gap === "services" && !skip ? capFirst(serviceDraft.current.trim()) : "";
    const v = typed ? [...(answers.services || []), typed].slice(0, 8) : answers[gap];
    if (typed) { setAnswers((a) => ({ ...a, services: v })); serviceDraft.current = ""; }
    const has = Array.isArray(v) ? v.length > 0 : !!(v && String(v).trim());
    if (gap === "business_name") {
      if (!skip && has) {
        setSaving(true);
        try {
          const d = await post("/api/start/name", { name: v.trim(), project_id: start.project_id, launch: false });
          setStart((s) => ({ ...s, profile: { ...s.profile, ...d.profile } }));
        } catch (err) { toast.error(err.message); setSaving(false); return; }
        setSaving(false);
      }
      return forward();
    }
    if (!skip && has) {
      setSaving(true);
      try {
        await post("/api/onboarding/answers", { answers: { [gap]: typeof v === "string" ? v.trim() : v } });
        if (gap === "customer_languages") setStart((s) => ({ ...s, profile: { ...s.profile, customer_languages: v } }));
        if (gap === "customer_area") setStart((s) => ({ ...s, profile: { ...s.profile, area: v.trim() } }));
      } catch (err) { toast.error(err.message); setSaving(false); return; }
      setSaving(false);
    }
    return forward();
  };
  useEffect(() => {
    if (at === "idea" || at === "end") return undefined;
    // Enter means "continue", except on a button, link or list: there it does what that control says (Back goes back).
    const onKey = (e) => {
      if (e.key !== "Enter" || e.shiftKey || e.isComposing || e.target.closest?.("textarea, button, a, select, summary, [role=button]")) return;
      e.preventDefault();
      next();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const title = { lang: t.youTitle, have: t.have, scan: scan.running ? t.scanning : useful ? t.scanDone : t.scanNothing, phone: t.phone, logo: kit?.found_logo ? t.foundLogo : t.logo, colors: t.colours, photos: t.photos }[at] || t[at];
  const suggested = (kit?.colors || []).slice(0, 2);
  const chosen = colors || suggested;
  const sameColors = (a, b) => a.length > 0 && a.join() === b.join();
  const inPart = steps.indexOf(at) - steps.findIndex((s) => sectionOf(s) === part);
  const firstOfPart = inPart === 0;
  // The card beside the question: the answer being typed first, then what is saved, then what was read.
  const p = start?.profile || {};
  const said = { ...found, ...edits };
  const online = [gave.link.replace(/^https?:\/\/(www\.)?/, "").split("/")[0], ...Object.keys(gave.socials).map((k) => SOCIAL_NAME[k])].filter(Boolean);
  const pictures = (kit?.images || []).map((im) => im.url);
  const card = {
    name: answers.business_name || p.name || said.business, services: answers.services?.length ? answers.services : p.services?.length ? p.services : said.services,
    offer: said.offer, area: answers.customer_area || p.area || p.city || said.location_line,
    phone: (answers.has_phone && answers.phone) || p.phone || said.phone,
    online: online.length || have.website !== false || have.social !== false ? online : null,  // null: they said no, so it isn't missing
    logo: kit?.logos?.[0]?.url || (hasLogo === false ? null : ""), colours: colors || kit?.colors?.slice(0, 3) || scan.results.website?.colors,
    photos: pictures.length || hasPhotos !== false ? pictures : null, cover: scan.results.website?.cover,
  };
  const asking = at !== "end";
  const beside = asking && !only;

  return (
    <div className={cx("min-h-dvh bg-bg", beside && "lg:grid lg:grid-cols-[minmax(0,1fr)_23rem]")}>
      <div className="min-w-0">
      <header className="flex min-h-14 flex-wrap items-center justify-between gap-x-6 gap-y-2 px-4 py-2 sm:px-8">
        <Logo to="/app" />
        {!revealing && at !== "end" && (
          <span className="flex flex-wrap items-center gap-4 text-sm text-muted">
            {at !== "lang" && (
              <select className="h-8 rounded-md bg-transparent px-1 text-sm text-ink hover:bg-surface-2 focus:bg-surface-2 focus:outline-none" aria-label={t.language}
                value={lang} onChange={(e) => pickLang(e.target.value)}>
                {UI_LANGS.map(([c, n]) => <option key={c} value={c}>{n}</option>)}
              </select>
            )}
            {at === steps[0] && isNew && <button type="button" className="font-medium text-brand hover:underline" onClick={() => navigate("/app/projects", { replace: true })}>{t.cancel}</button>}
          </span>
        )}
      </header>
      <main className={cx("mx-auto px-4 sm:px-8", revealing ? "max-w-5xl pt-8" : "max-w-2xl pt-2", "pb-10")}>
        {asking && parts.length > 1 && <div className="mb-8 sm:mb-12"><Parts parts={parts} current={part} step={inPart} marks={marks} t={t} /></div>}
        {at === "idea" && trades && (
          <div>
            <h1 className="serif-moment text-h1 leading-tight text-strong sm:text-display">{t.trade}</h1>
            <div className="mt-5 flex flex-wrap gap-2" role="group" aria-label={t.trade}>
              {trades.map((x) => <Pill key={x} disabled={busy} onClick={() => submit(null, x)}>{t.trades?.[x] || x}</Pill>)}
            </div>
            {busy && <p className="mt-4 text-sm text-muted" role="status">{t.settingUp}</p>}
            {error && <p role="alert" className="mt-3 text-sm text-danger">{error}</p>}
            <button type="button" className="btn-subtle mt-10" disabled={busy} onClick={() => setTrades(null)}><ArrowLeft className="size-4" /> {t.back}</button>
          </div>
        )}
        {at === "idea" && !trades && (
          <form onSubmit={submit}>
            <h1 className="serif-moment text-h1 leading-tight text-strong sm:text-display">{t.idea}</h1>
            <div className="mt-5 rounded-[10px] bg-surface ring-1 ring-field focus-within:ring-2 focus-within:ring-brand">
              <textarea ref={field} className="block min-h-[96px] w-full resize-none rounded-t-[10px] bg-transparent px-4 py-3.5 text-base text-strong placeholder:text-muted focus:outline-none"
                value={idea} onChange={(e) => setIdea(e.target.value)} maxLength={1000} autoFocus disabled={busy} aria-label="Your idea"
                onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) submit(e); }}
                placeholder={t.ideaPlaceholder} />
              <div className="flex px-3 pb-3">
                <Button type="submit" variant="accent" className="ml-auto w-10 px-0" disabled={busy || !idea.trim()} aria-label="Continue">
                  <ArrowRight className="size-4" />
                </Button>
              </div>
            </div>
            {busy ? (
              <div className="mt-3" role="status">
                <span className="block h-0.5 w-full overflow-hidden rounded-full bg-surface-2"><span className="block h-full w-1/3 animate-pulse bg-brand" /></span>
                <p className="mt-2 text-sm text-muted">{t.settingUp}</p>
              </div>
            ) : error ? (
              <p role="alert" className="mt-3 text-sm text-danger">{error}</p>
            ) : (
              <p className="mt-3 text-sm text-muted">{t.ideaHint}</p>
            )}
            <div className="mt-6 flex items-center gap-3">
              {steps.indexOf(at) > 0 && <button type="button" className="btn-subtle" onClick={back}><ArrowLeft className="size-4" /> {t.back}</button>}
              {!isNew && <button type="button" className="btn-subtle ml-auto" onClick={skipPart} disabled={busy}>{t.skipPart}</button>}
            </div>
          </form>
        )}

        {at !== "idea" && at !== "end" && (
          <div key={at} style={{ animation: "rise 300ms ease-out" }}>
            <h1 className="serif-moment text-h1 leading-tight text-strong sm:text-display">{title}</h1>
            <div className="mt-5">
              {at === "lang" && (
                <div className="space-y-4">
                  <input className="input max-w-md" value={name} onChange={(e) => setName(e.target.value)} maxLength={120} autoFocus autoComplete="name" aria-label={t.youTitle} />
                  <div>
                    <span className="label">{t.readIn}</span>
                    <div className="flex flex-wrap gap-2" role="radiogroup" aria-label={t.readIn}>
                      {UI_LANGS.map(([c, n]) => <Pill key={c} on={lang === c} onClick={() => pickLang(c)}>{n}</Pill>)}
                    </div>
                  </div>
                </div>
              )}
              {GAP_ORDER.includes(at) && <GapStep key={at} gap={at} names={start?.names} choices={start?.services} draft={serviceDraft} value={answers[at]} onChange={(v) => setAnswers((a) => ({ ...a, [at]: v }))} t={t} />}
              {at === "have" && <HaveList have={have} setHave={(k, v) => { setMissing(""); setHave((h) => ({ ...h, [k]: v })); }} link={link} setLink={setLink} socials={socials} setSocials={(f) => { setMissing(""); setSocials(f); }}
                files={files} addFiles={addBrochures} removeFile={(id) => setFiles((x) => x.filter((f) => f.id !== id))} reading={reading} missing={missing} t={t} />}
              {at === "scan" && (
                <div className="space-y-4">
                  {!scan.running && Object.keys(found).length > 0 && <Found key="found" facts={{ ...found, ...edits }} found={found} onChange={(k, v) => setEdits((e) => ({ ...e, [k]: v }))} draft={serviceDraft} t={t} />}
                  <ScanBox key="box" scan={scan} {...gave} t={t} />
                  {error && <p role="alert" className="text-sm text-danger">{error}</p>}
                </div>
              )}
              {at === "phone" && (
                <div className="space-y-4">
                  <YesNo big label={t.phone} value={answers.has_phone} onChange={(v) => { setAnswers((a) => ({ ...a, has_phone: v })); if (!v) forward(); }} t={t} />
                  {answers.has_phone && (
                    <input className="input max-w-xs" type="tel" inputMode="tel" autoComplete="tel" autoFocus value={answers.phone || ""} maxLength={20}
                      onChange={(e) => setAnswers((a) => ({ ...a, phone: e.target.value }))} placeholder={t.phonePlaceholder} aria-label={t.phone} />
                  )}
                </div>
              )}
              {at === "logo" && (
                kit?.found_logo ? (
                <div className="space-y-5">
                  <div className="grid h-28 max-w-md place-items-center rounded-2xl bg-surface p-4 ring-1 ring-line">
                    <img src={kit.found_logo.url} alt={t.foundLogo} className="max-h-20 max-w-[80%] object-contain" />
                  </div>
                  <YesNo big label={t.foundLogo} onChange={(v) => !saving && answerFound(v)} t={t} />
                </div>
                ) : (
                <div className="space-y-4">
                  <YesNo big label={t.logo} value={hasLogo} onChange={(v) => { setHasLogo(v); if (!v) forward(); }} t={t} />
                  {hasLogo && (kit?.logos?.length ? (
                    <div className="flex flex-wrap items-center gap-4">
                      {kit.logos.slice(0, 3).map((l) => (
                        <div key={l.id} className="group relative grid size-24 place-items-center rounded-2xl bg-surface p-2.5 ring-1 ring-line">
                          <img src={l.url} alt={l.filename} className="max-h-full max-w-full object-contain" />
                          <button type="button" aria-label="Remove" title="Remove" onClick={() => removeAsset(l, "logo")}
                            className="absolute -right-2 -top-2 grid size-6 place-items-center rounded-full bg-surface text-muted shadow ring-1 ring-line hover:text-danger"><X className="size-3.5" /></button>
                        </div>
                      ))}
                      {logoColors.length > 0 && <span className="flex items-center gap-2 text-sm text-muted">{t.logoColours} <Swatches colors={logoColors} /></span>}
                    </div>
                  ) : (
                    <div className="max-w-md"><Dropzone busy={uploading === "logo"} label={t.logoDrop} hint={t.fileHint} multiple={false} onFiles={(f) => uploadFiles(f.slice(0, 1), "logo")} /></div>
                  ))}
                </div>
                )
              )}
              {at === "colors" && (
                <div className="space-y-4">
                  <div className="flex flex-wrap items-start gap-3" role="group" aria-label={t.colours}>
                    {logoColors.length > 0 && <ColourTile on={sameColors(chosen, logoColors)} colors={logoColors} label={t.fromLogo} onClick={() => setColors(logoColors)} />}
                    {suggested.length > 0 && !sameColors(suggested, logoColors) && <ColourTile on={sameColors(chosen, suggested)} colors={suggested} label={t.suggested} onClick={() => setColors(suggested)} />}
                    {PALETTES.filter((p) => !sameColors(p, suggested)).map((p) => (
                      <ColourTile key={p.join()} on={sameColors(chosen, p)} colors={p} onClick={() => setColors(p)} />
                    ))}
                  </div>
                  <div className="flex items-center gap-3 text-sm text-muted">
                    <span>{t.own}</span>
                    {[0, 1].map((i) => (
                      <label key={i} className="cursor-pointer">
                        <span className="block size-9 rounded-xl ring-1 ring-line" style={{ background: chosen[i] || BLANK }} />
                        <input type="color" className="sr-only" aria-label={`${t.own} ${i + 1}`} value={chosen[i] || BLANK}
                          onChange={(e) => { const c = [...chosen]; c[i] = e.target.value; setColors(c.filter(Boolean)); }} />
                      </label>
                    ))}
                  </div>
                </div>
              )}
              {at === "photos" && (
                <div className="space-y-4">
                  <YesNo big label={t.photos} value={hasPhotos ?? (kit?.images?.length ? true : null)} onChange={setHasPhotos} t={t} />
                  {(hasPhotos ?? (kit?.images?.length > 0)) && (
                    <div className="grid max-w-xl grid-cols-3 gap-3 sm:grid-cols-4">
                      {(kit?.images || []).map((im) => (
                        <div key={im.id} className="relative aspect-square overflow-hidden rounded-2xl bg-surface-2">
                          <img src={im.url} alt={im.filename} className="h-full w-full object-cover" />
                          <button type="button" aria-label="Remove" title="Remove" onClick={() => removeAsset(im, "image")}
                            className="absolute right-1.5 top-1.5 grid size-6 place-items-center rounded-full bg-surface text-muted shadow hover:text-danger"><X className="size-3.5" /></button>
                        </div>
                      ))}
                      {(kit?.images || []).length < 8 && (
                        <div className={(kit?.images || []).length ? "aspect-square" : "col-span-3 sm:col-span-4"}>
                          <Dropzone compact busy={uploading === "image"} label={t.photosDrop} hint={t.fileHint} onFiles={(f) => uploadFiles(f.slice(0, 8), "image")} />
                        </div>
                      )}
                    </div>
                  )}
                  {hasPhotos === false && <p className="text-sm text-muted">{t.photosNo}</p>}
                </div>
              )}
            </div>
            <div className={cx("sticky bottom-0 z-10 -mx-4 mt-6 flex items-center gap-1 sm:gap-3 border-t border-line bg-bg px-4 py-3", at === "have" || at === "scan" ? "sm:mx-0 sm:px-0" : "sm:static sm:mx-0 sm:border-0 sm:p-0")}>
              {steps.indexOf(at) > 0 && (
                <button type="button" className="btn-subtle shrink-0 max-sm:px-2.5" onClick={back}><ArrowLeft className="size-4" /> <span className="max-sm:sr-only">{t.back}</span></button>
              )}
              <span className="ml-auto flex min-w-0 items-center gap-1 sm:gap-3">
                {at === "scan" ? null : at === "lang" || at === "have" || at === "logo" || at === "colors" || at === "photos"
                  ? <button type="button" className="btn-subtle min-w-0 max-sm:px-2 max-sm:whitespace-normal max-sm:leading-tight" onClick={skipPart} disabled={saving || !!uploading}>{t.skipPart}</button>
                  : <button type="button" className="btn-subtle" onClick={() => next(true)} disabled={saving}>{t.skip}</button>}
                {!(at === "logo" && kit?.found_logo) && <Button className="max-sm:whitespace-normal max-sm:leading-tight sm:shrink-0" busy={saving} disabled={!!uploading || reading || (at === "scan" && scan.running)} onClick={() => next()}>{at === "scan" && useful ? t.rightGo : t.continue} <ArrowRight className="size-4" /></Button>}
              </span>
            </div>
            {at === steps[0] && firstOfPart && <p className="mt-3 text-right text-xs text-muted">{t.later}</p>}
          </div>
        )}

        {revealing && <Reveal start={start} setStart={setStart} t={t} />}
        {at === "end" && !revealing && <div className="grid h-40 place-items-center" role="status" aria-label="Loading"><span className="size-6 animate-spin rounded-full border-2 border-line-strong border-t-strong" /></div>}
      </main>
      </div>
      {beside && (
        // On a phone the card follows the short questions; the long ones (what they have, the scan) already fill the screen.
        <aside className={cx("bg-surface-2 px-4 py-6 sm:px-6 lg:border-l lg:border-line", (at === "have" || at === "scan") && "max-lg:hidden")}>
          <div className="mx-auto max-w-md lg:sticky lg:top-6"><SetupCard d={card} t={t} /></div>
        </aside>
      )}
    </div>
  );
}

export default function Start() {
  const { user } = useAuth();
  const [params] = useSearchParams();
  // Accounts that are already set up skip /start (design.md 3, owner decision 2026-11-15), unless starting a new project
  // or finishing a part of the checklist they skipped (?section=you|brand, from Home).
  // Decided once on arrival: finishing the idea screen sets the account up, and that must not bounce the reveal away.
  const [skip] = useState(() => !!user?.industry && params.get("new") !== "1" && !["you", "brand"].includes(params.get("section"))
    && !readSetup(user?.id)?.start);
  if (skip) return <Navigate to="/app" replace />;
  return <LiveProvider><StartFlow /></LiveProvider>;
}
