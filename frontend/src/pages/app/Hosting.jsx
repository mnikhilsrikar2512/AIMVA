import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { AlertTriangle, CheckCircle2, CloudUpload, ExternalLink, Globe2, Server } from "lucide-react";
import { Button, Card, Chip, Empty, Field, Modal, PageHeader, ListSkeleton } from "../../components/ui";
import { LoadError } from "../../components/LoadError";
import { liveUrl } from "../../components/ShareLink";
import { get, patch, post } from "../../lib/api";
import { useAction, useApi } from "../../lib/hooks";
import { useAuth } from "../../lib/auth";
import { devTools } from "../../lib/modules";

const TARGETS = [
  { id: "aimva", label: "AIMVA hosting", note: "Instant, free" },
  { id: "netlify", label: "Netlify", note: "Needs Netlify token" },
  { id: "vercel", label: "Vercel", note: "Needs Vercel token" },
];

// Web address (owner, 2026-11-29): an owner only needs "my page's link" and "use my own web address". Other hosts
// (Netlify, Vercel) are for developers, so they sit behind Advanced and nothing else on the page talks about deploys.
// Owner rule: no vendor names users can see (2026-12-10). The Advanced (Netlify/Vercel) section renders only with
// developer tools on; the web-address / own-domain flow stays for everyone.
export default function Hosting() {
  const dev = devTools(useAuth().user);
  const { data: sites, setData, loading, error: sitesError, reload } = useApi("/api/sites", []);
  const { data: integrations } = useApi("/api/integrations", []);
  const [domainSite, setDomainSite] = useState(null);
  const [advanced, setAdvanced] = useState(false);
  const [busy, run] = useAction();
  const [deploying, setDeploying] = useState("");
  const connected = new Set(integrations.filter((i) => i.connected).map((i) => i.provider));
  const update = (s) => setData((all) => all.map((x) => (x.id === s.id ? { ...x, ...s } : x)));

  return (
    <div>
      <PageHeader icon={Server} tone="brand" title="Web address" subtitle="Your page's own web address" />
      <div className="card mb-6 p-4 text-sm text-muted sm:p-5">
        <p className="font-semibold text-strong">Use your own web address</p>
        <ol className="mt-2 list-decimal space-y-1 pl-5">
          <li>Buy a web address (like <b>yourshop.in</b>) from a site such as GoDaddy or Hostinger, if you don't have one.</li>
          <li>Tap <b>Use your own web address</b> next to your page below and type it in.</li>
          <li>We show you one line to copy into your web address account. Then tap <b>Check</b>.</li>
        </ol>
        <p className="mt-2 text-xs">Your page already has a free link that works today. Your own web address is optional.</p>
      </div>
      <Card className="p-0 sm:p-0">
        {loading ? <ListSkeleton /> : sitesError && sites.length === 0 ? (
          <LoadError error={sitesError} what="your pages" onRetry={reload} />
        ) : sites.length === 0 ? (
          <Empty icon={Globe2} title="No page yet" text="Make a page first. It gets a free link, and you can give it your own web address here." action={<Link to="/app/pages" className="btn-primary">Make a page</Link>} />
        ) : (
          <ul className="divide-y divide-line">
            {sites.map((s) => (
              <li key={s.id} className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0">
                  <p className="font-semibold text-strong">{s.name}</p>
                  {s.published ? (
                    <a href={liveUrl(s)} target="_blank" rel="noreferrer" className="flex items-center gap-1 text-sm text-brand hover:underline">
                      <span className="truncate">{liveUrl(s).replace(/^https?:\/\//, "")}</span><ExternalLink className="size-3 shrink-0" /></a>
                  ) : <p className="text-sm text-muted">Not online yet. <Link to="/app/pages" className="text-brand hover:underline">Publish it from Pages</Link></p>}
                  {s.custom_domain && (
                    <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-muted">{s.custom_domain}
                      {s.domain_verified ? <Chip tone="success">Working</Chip> : <Chip tone="attention">Not working yet</Chip>}</p>
                  )}
                </div>
                <Button variant="ghost" size="sm" onClick={() => setDomainSite(s)}>
                  <Globe2 className="size-3.5" /> {s.custom_domain ? "Change web address" : "Use your own web address"}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      {dev && <div className="mt-6">
        <button type="button" className="text-sm font-medium text-muted hover:text-strong" aria-expanded={advanced} onClick={() => setAdvanced((a) => !a)}>
          {advanced ? "Hide advanced" : "Advanced: put pages on other hosts"}
        </button>
        {advanced && (
          <div className="mt-3 space-y-4">
            <p className="text-xs text-muted">For developers who already use Netlify or Vercel. You don't need this to put your page online.</p>
            <div className="card grid gap-y-3 p-4 sm:grid-cols-3 sm:divide-x sm:divide-line sm:p-5">
              {TARGETS.map((t) => (
                <div key={t.id} className="flex items-center justify-between gap-3 px-1 sm:px-5">
                  <div>
                    <p className="font-semibold text-strong">{t.label}</p>
                    <p className="text-xs text-muted">{t.note}</p>
                  </div>
                  {t.id === "aimva" || connected.has(t.id) ? <Chip tone="success">Ready</Chip> :
                    <Link to={`/app/settings?tab=integrations&connect=${t.id}&back=/app/web-address`} className="btn-ghost btn-sm">Connect</Link>}
                </div>
              ))}
            </div>
            {sites.length > 0 && (
              <Card className="p-0 sm:p-0">
                <ul className="divide-y divide-line">
                  {sites.map((s) => (
                    <li key={s.id} className="flex flex-col gap-2 px-5 py-3 sm:flex-row sm:items-center sm:justify-between">
                      <p className="text-sm"><span className="font-semibold text-strong">{s.name}</span>
                        <span className="ml-2 text-xs text-muted">{s.published ? `On ${s.deploy_target}` : "Not online"}</span></p>
                      <div className="flex flex-wrap gap-1.5">
                        {TARGETS.map((t) => (
                          <Button key={t.id} variant="ghost" size="sm" busy={deploying === `${t.id}:${s.id}`}
                            disabled={busy || (t.id !== "aimva" && !connected.has(t.id))}
                            onClick={async () => {
                              setDeploying(`${t.id}:${s.id}`);
                              await run(async () => update(await post(`/api/sites/${s.id}/deploy`, { target: t.id })), `Put on ${t.label}`);
                              setDeploying("");
                            }}>
                            <CloudUpload className="size-3.5" /> {t.label.split(" ")[0]}
                          </Button>
                        ))}
                      </div>
                    </li>
                  ))}
                </ul>
              </Card>
            )}
          </div>
        )}
      </div>}
      <DomainDialog site={domainSite} dev={dev} onClose={() => setDomainSite(null)} onChange={update} />
    </div>
  );
}

const PROVIDER_CNAME = { netlify: "<your-site>.netlify.app", vercel: "cname.vercel-dns.com" };

/** Add a domain, show the exact DNS record from the server, and run the DNS check that makes the domain go live. */
function DomainDialog({ site, dev, onClose, onChange }) {
  const [domain, setDomain] = useState("");
  const [info, setInfo] = useState(null); // GET /api/sites/{id}/domain
  const [problem, setProblem] = useState("");
  const [saving, runSave] = useAction();
  const [checking, runCheck] = useAction();
  const provider = PROVIDER_CNAME[site?.deploy_target] && site?.published ? site.deploy_target : null;
  const saved = info?.domain || "";
  const dirty = domain !== saved;

  useEffect(() => {
    if (!site) return;
    setDomain(site.custom_domain || ""); setInfo(null); setProblem("");
    get(`/api/sites/${site.id}/domain`).then(setInfo).catch(() => setProblem("Couldn't check this web address. Close and try again."));
  }, [site]);

  const sync = (d) => { setInfo(d); onChange({ id: site.id, custom_domain: d.domain, domain_verified: d.verified }); };

  const save = () => runSave(async () => {
    setProblem("");
    const s = await patch(`/api/sites/${site.id}`, { custom_domain: domain });
    onChange(s);
    setInfo(await get(`/api/sites/${site.id}/domain`));
  }, domain ? "Web address saved" : "Web address removed");

  const check = () => runCheck(async () => {
    setProblem("");
    const d = await post(`/api/sites/${site.id}/domain/verify`);
    sync(d);
    if (d.detail) setProblem(d.detail);
    else if (d.verified) toast.success(`${d.domain} is connected`);
  });

  return (
    <Modal open={!!site} onClose={onClose} title="Use your own web address">
      <div className="space-y-4">
        <Field label="Your web address" hint="e.g. yourshop.in or offers.yourshop.in">
          <div className="flex gap-2">
            <input className="input" value={domain} onChange={(e) => setDomain(e.target.value.trim().toLowerCase())} />
            <Button variant={dirty ? "primary" : "ghost"} busy={saving} disabled={!dirty} onClick={save}>{domain || !saved ? "Save" : "Remove"}</Button>
          </div>
        </Field>

        {saved && !dirty && info && (provider ? (
          <div className="rounded-2xl bg-surface-2/60 p-4 text-sm text-muted">
            <p className="mb-2 font-semibold text-ink">DNS setup</p>
            <p>At your domain registrar, add this record, then add <b>{saved}</b> in {dev ? `your ${provider === "netlify" ? "Netlify" : "Vercel"} dashboard` : "your hosting dashboard"} so it issues HTTPS:</p>
            <RecordTable records={[{ type: "CNAME", name: saved.split(".")[0], value: PROVIDER_CNAME[provider] }]} />
          </div>
        ) : info.verified ? (
          <div className="flex items-start gap-2.5 rounded-2xl bg-accent-soft p-4 text-sm text-brand">
            <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-brand" />
            <div>
              <p className="font-semibold">{saved} is working.</p>
              {info.published ? <a href={info.url} target="_blank" rel="noreferrer" className="text-brand hover:underline">Open {saved}</a>
                : <p>Publish this page from Pages and it will show at this web address.</p>}
              <p className="mt-1 text-xs">The first visit can take a minute while the padlock (https) is set up.</p>
            </div>
          </div>
        ) : info.setup_issue ? (
          <div className="flex items-start gap-2.5 rounded-2xl bg-warm-soft p-4 text-sm text-warm">
            <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warm" /><p>{info.setup_issue}</p>
          </div>
        ) : (
          <div className="rounded-2xl bg-surface-2/60 p-4 text-sm text-muted">
            <p className="mb-2 font-semibold text-ink">One step in your web address account</p>
            <p>Sign in where you bought the web address (GoDaddy, Hostinger, Cloudflare…), open its DNS settings and add this line:</p>
            <RecordTable records={info.records} />
            <p className="mt-2 text-xs">It can take up to an hour to start working. On Cloudflare, set it to DNS only (grey cloud). Then tap Check.</p>
            {!info.published && <p className="mt-1 text-xs">This page isn't online yet. Publish it from Pages so your web address has something to show.</p>}
          </div>
        ))}

        {problem && <p className="rounded-xl bg-warm-soft px-3 py-2 text-sm text-warm">{problem}</p>}

        {saved && !dirty && info?.target_ready && !provider && !info.verified && (
          <Button busy={checking} onClick={check}>Check</Button>
        )}
      </div>
    </Modal>
  );
}

function RecordTable({ records }) {
  return (
    <div className="mt-2 overflow-x-auto rounded-lg bg-black/40 p-3 text-xs text-ink">
      <table className="w-full font-mono">
        <thead className="text-left text-muted"><tr><th className="pr-4 font-normal">Type</th><th className="pr-4 font-normal">Name</th><th className="font-normal">Value</th></tr></thead>
        <tbody>{records.map((r) => (
          <tr key={`${r.type}-${r.value}`}><td className="pr-4">{r.type}</td><td className="pr-4">{r.name}</td><td className="select-all break-all">{r.value}</td></tr>
        ))}</tbody>
      </table>
    </div>
  );
}
