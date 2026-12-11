import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, CheckCircle2, ExternalLink, PartyPopper, Rocket, Server, XCircle } from "lucide-react";
import { Button, Field, Modal, Spinner, cx } from "./ui";
import { get, post } from "../lib/api";
import { useApi } from "../lib/hooks";
import { ShareLink, liveUrl } from "./ShareLink";
import { useAuth } from "../lib/auth";
import { devTools } from "../lib/modules";

const toSlug = (s) => s.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 50);
const TARGETS = [["aimva", "AIMVA hosting", "Free, instant"], ["netlify", "Netlify", "Your Netlify account"], ["vercel", "Vercel", "Your Vercel account"]];

export default function PublishDialog({ site, open, onClose, onPublished, beforePublish }) {
  const navigate = useNavigate();
  const dev = devTools(useAuth().user);
  const { data: integrations } = useApi("/api/integrations", []);
  const connected = new Set(integrations.filter((i) => i.connected).map((i) => i.provider));
  const [f, setF] = useState(null);
  const [checks, setChecks] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [done, setDone] = useState(null);

  useEffect(() => {
    if (!open) return;
    const brief = site.brief || {};
    setF({
      name: site.name, slug: toSlug(site.slug.replace(/-[0-9a-f]{4}$/, "")) || toSlug(site.name),
      target: site.deploy_target && site.published ? site.deploy_target : "aimva", custom_domain: site.custom_domain || "",
      seo_title: brief.seo_title || site.name, seo_description: brief.seo_description || brief.subheadline || brief.offer || "",
    });
    setDone(null);
    setError("");
    setChecks(null);
    (async () => {
      try {
        await beforePublish?.();  // save unsaved HTML edits so checks see them
        setChecks(await get(`/api/sites/${site.id}/checks`));
      } catch (e) {
        setError(e.message);
      }
    })();
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!open || !f) return null;
  const set = (k) => (e) => setF((x) => ({ ...x, [k]: k === "slug" ? toSlug(e.target.value) : e.target.value }));
  const blockers = (checks || []).filter((c) => c.level === "blocker" && !c.ok);
  const origin = window.location.origin.replace(":5173", ":8000");

  const launch = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const out = await post(`/api/sites/${site.id}/publish`, f);
      setDone(out);
      onPublished?.(out);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal open={open} onClose={onClose} title={done ? "Your page is live" : "Publish your page"} wide>
      {done ? (
        <div className="space-y-5 text-center">
          <div className="mx-auto grid size-14 place-items-center rounded-2xl bg-accent-soft text-brand"><PartyPopper className="size-7" /></div>
          <div>
            <p className="font-semibold text-strong">{done.name} is published</p>
            <p className="mt-1 text-sm text-muted">Share this link anywhere: WhatsApp, Instagram bio, Google profile.</p>
            <ShareLink url={liveUrl(done)} className="mt-3" />
            {done.custom_domain && <p className="mt-2 text-xs text-muted">Finish setting up <b>{done.custom_domain}</b> on the Web address page.</p>}
          </div>
          <div className="flex flex-wrap justify-center gap-2">
            <a className="btn-ghost" href={liveUrl(done)} target="_blank" rel="noreferrer"><ExternalLink className="size-4" /> Open live page</a>
            <Button variant="ghost" onClick={() => navigate("/app/web-address")}><Server className="size-4" /> Use your own web address</Button>
            <Button variant="subtle" onClick={onClose}>Done</Button>
          </div>
        </div>
      ) : (
        <form onSubmit={launch} className="space-y-5">
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Page name"><input className="input" value={f.name} onChange={set("name")} required minLength={2} maxLength={120} /></Field>
            <Field label="Web address" hint={<span className="break-all">{origin}/s/<b>{f.slug || "…"}</b></span>}>
              <input className="input font-mono text-sm" value={f.slug} onChange={set("slug")} required maxLength={50} pattern="[a-z0-9](?:[a-z0-9\-]{0,48}[a-z0-9])?" />
            </Field>
          </div>
          <div>
            <p className="label">Where to host it</p>
            <div className="grid gap-2 sm:grid-cols-3" role="radiogroup">
              {/* Owner rule: no vendor names users can see (2026-12-10). Netlify/Vercel only with developer tools on;
                  a page already hosted there keeps its target but shows a neutral label. */}
              {TARGETS.filter(([v]) => dev || v === "aimva" || v === f.target)
                .map(([v, l, note]) => (dev || v === "aimva" ? [v, l, note] : [v, "Your current hosting", "Where this page lives now"]))
                .map(([v, l, note]) => {
                const ok = v === "aimva" || connected.has(v);
                return (
                  <button key={v} type="button" role="radio" aria-checked={f.target === v} disabled={!ok} onClick={() => setF((x) => ({ ...x, target: v }))}
                    className={cx("rounded-2xl px-4 py-3 text-left transition disabled:cursor-not-allowed disabled:opacity-50",
                      f.target === v ? "bg-accent-soft ring-2 ring-brand/60" : "bg-surface-2/70 hover:bg-surface-2")}>
                    <span className="block text-sm font-semibold text-strong">{l}</span>
                    <span className="block text-xs text-muted">{ok ? note : "Connect in Settings first"}</span>
                  </button>
                );
              })}
            </div>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="SEO title" hint="≤ 70 characters"><input className="input" value={f.seo_title} onChange={set("seo_title")} maxLength={70} /></Field>
            <Field label="Custom domain (optional)" hint="e.g. offers.yourbrand.com"><input className="input" value={f.custom_domain} onChange={set("custom_domain")} maxLength={253} /></Field>
          </div>
          <Field label="Search description" hint="≤ 170 characters"><input className="input" value={f.seo_description} onChange={set("seo_description")} maxLength={170} /></Field>

          <div className="rounded-2xl bg-surface-2/60 p-4">
            <p className="mb-2 text-sm font-semibold text-strong">Pre-launch checks</p>
            {!checks ? <Spinner className="size-4 text-muted" /> : (
              <ul className="space-y-1.5 text-sm">
                {checks.map((c) => (
                  <li key={c.key} className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                    {c.ok ? <CheckCircle2 className="size-4 text-brand" /> : c.level === "blocker" ? <XCircle className="size-4 text-danger" /> : <AlertTriangle className="size-4 text-warm" />}
                    <span className={cx(c.ok ? "text-ink" : c.level === "blocker" ? "font-medium text-danger" : "text-warm")}>{c.message}</span>
                    {!c.ok && c.key === "title" && f.seo_title && <span className="text-xs text-muted">(fixed by the SEO title above)</span>}
                    {!c.ok && c.key === "description" && f.seo_description && <span className="text-xs text-muted">(fixed by the description above)</span>}
                    {!c.ok && c.level === "blocker" && (c.detail || c.fix) && (
                      <span className="basis-full pl-6 text-xs text-danger">{[c.detail, c.fix].filter(Boolean).join(" ")}</span>
                    )}
                  </li>
                ))}
              </ul>
            )}
            {blockers.length > 0 && <p className="mt-2 text-xs text-danger">{blockers.length === 1 ? "Fix the red item above, then publish." : `Fix the ${blockers.length} red items above, then publish.`}</p>}
          </div>
          {error && <p className="rounded-xl bg-danger/10 px-4 py-2 text-sm text-danger">{error}</p>}
          <div className="flex justify-end">
            <Button type="submit" busy={busy} disabled={!checks || blockers.length > 0}><Rocket className="size-4" /> {site.published ? "Republish" : "Publish now"}</Button>
          </div>
        </form>
      )}
    </Modal>
  );
}
