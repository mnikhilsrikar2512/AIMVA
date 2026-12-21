import { useEffect, useState } from "react";
import { Globe, RefreshCw, X } from "lucide-react";
import { toast } from "sonner";
import { Button, Card } from "./ui";
import { del, get, post } from "../lib/api";

// For businesses already online: paste your website once and everything we make matches it (app/presence.py).
// Optional, never part of setup. Shows what we found and what customers would miss, in plain words.
export function OnlinePresence({ onLearned }) {
  const [p, setP] = useState(null);
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => { get("/api/presence").then(setP).catch(() => setP(false)); }, []);
  if (p === false || p === null) return null;

  const learn = async (link) => {
    setBusy(true);
    try {
      setP(await post("/api/presence", { url: link }));
      onLearned?.();
      toast.success("Got it. What you make now matches your website.");
    } catch (e) {
      toast.error(e.message);
    } finally {
      setBusy(false);
    }
  };

  if (!p.known) {
    return (
      <Card className="mt-8">
        <h2 className="flex items-center gap-2 text-base font-bold text-strong"><Globe className="size-4" /> Already online?</h2>
        <p className="mt-0.5 text-sm text-muted">Paste your website so your pictures, pages, ads and replies match the business you already are.</p>
        <form className="mt-4 flex gap-2" onSubmit={(e) => { e.preventDefault(); if (url.trim()) learn(url.trim()); }}>
          <input className="input flex-1" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="yourbusiness.com" aria-label="Your website" />
          <Button type="submit" size="sm" busy={busy} disabled={!url.trim()}>Read it</Button>
        </form>
      </Card>
    );
  }

  const f = p.facts || {};
  const rows = [["Sells", (f.services || []).join(", ") || f.offer], ["Prices", f.price_from], ["Area", f.location_line || f.address],
    ["Sounds", f.tone]].filter(([, v]) => v);
  return (
    <Card className="mt-8">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-base font-bold text-strong"><Globe className="size-4" /> Your website</h2>
          <p className="mt-0.5 truncate text-sm text-muted">{p.url}</p>
        </div>
        <div className="flex items-center gap-1">
          <button type="button" className="btn-ghost btn-sm" title="Read it again" disabled={busy} onClick={() => learn(p.url)}><RefreshCw className="size-4" /></button>
          <button type="button" className="btn-ghost btn-sm" title="Forget it" onClick={async () => { setP(await del("/api/presence")); onLearned?.(); }}><X className="size-4" /></button>
        </div>
      </div>
      {rows.length > 0 && (
        <dl className="mt-4 divide-y divide-line text-sm">
          {rows.map(([k, v]) => <div key={k} className="flex gap-4 py-2"><dt className="w-24 shrink-0 text-muted">{k}</dt><dd className="min-w-0 text-ink">{v}</dd></div>)}
        </dl>
      )}
      {p.links.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {p.links.map((l) => <a key={l.key} href={l.url} target="_blank" rel="noreferrer noopener" className="rounded-full bg-surface-2 px-3 py-1 text-xs text-ink hover:text-strong">{l.label}</a>)}
        </div>
      )}
      {p.gaps.length > 0 && (
        <div className="mt-5">
          <p className="text-sm font-semibold text-strong">What customers might miss</p>
          <ul className="mt-2 space-y-1.5 text-sm text-ink">{p.gaps.map((g) => <li key={g.key}>• {g.text}</li>)}</ul>
        </div>
      )}
    </Card>
  );
}
