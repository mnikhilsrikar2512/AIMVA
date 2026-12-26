import { Card, Spinner } from "../../components/ui";
import { useApi } from "../../lib/hooks";
import { DownloadMenu } from "../../components/DownloadMenu";
import { useLeadEvents } from "../../lib/live";
import { useAuth } from "../../lib/auth";
import { LeadsChart } from "../../components/LeadsChart";
import { LoadError } from "../../components/LoadError";

const SOURCE = { website: "Your page", meta: "Facebook and Instagram ads", google: "Google ads", linkedin: "LinkedIn ads", whatsapp: "WhatsApp", voice: "Calls", manual: "Added by hand" };

// Results and Analytics are one page (owner, 2026-11-29): spend, leads and bookings per campaign stay on top of
// Results, and these charts sit below them as a section. /app/analytics sends you to /app/results.
export function AnalyticsCharts({ days, campaigns = [] }) {
  const { user } = useAuth();
  const business = user?.workspace?.name || user?.company || user?.name || "";
  const { data, reload, error } = useApi(`/api/analytics/overview?days=${days}`);
  useLeadEvents(() => reload());
  const k = data?.kpis;
  // Spend in the same days as everything else on Results (the campaign rows' period spend), not since each campaign began.
  const spend = campaigns.filter((c) => c.period_spend > 0).map((c) => ({ id: c.id, name: c.name, spend: Math.round(c.period_spend), leads: c.leads }))
    .sort((a, b) => b.spend - a.spend);
  const top = spend[0]?.spend || 1;

  return (
    <section className="scroll-mt-6">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">All charts cover the last {days} days.</p>
        <DownloadMenu name="Charts" disabled={!k || (!k.leads && !data.series.some((x) => x.leads > 0))}
            excel={() => [
              { name: "Leads per day", columns: [{ key: "date", label: "Date" }, { key: "leads", label: "Leads" }], rows: data.series },
              { name: "Sources", columns: [{ key: "source", label: "Source" }, { key: "count", label: "Leads" }], rows: data.by_source },
            ]}
            pdf={async (filename) => (await import("../../lib/reports/analytics")).analyticsReport({ data, days, business, filename })} />
      </div>
      {!k && error ? <Card><LoadError error={error} what="your charts" onRetry={reload} /></Card>
        : !k ? <div className="grid h-60 place-items-center"><Spinner className="size-6" /></div> : (
        <div className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <LeadsChart points={data.series} before={data.prev_series} plotClassName="h-56" />
            </Card>
            <Card>
              <h3 className="mb-4 font-semibold text-strong">Where leads came from</h3>
              {data.by_source.length === 0 ? <p className="text-sm text-muted">No leads in these days.</p> : (
                <ul className="space-y-2.5 text-sm">
                  {data.by_source.map((s) => (
                    <li key={s.source}>
                      <div className="flex items-center justify-between"><span className="text-ink">{SOURCE[s.source] || s.source}</span><span className="font-semibold tabular-nums text-strong">{s.count}</span></div>
                      <span className="mt-1 block h-1.5 overflow-hidden rounded-full bg-ink/[0.06]" aria-hidden>
                        <span className="block h-full rounded-full bg-brand" style={{ width: `${Math.round((s.count / k.leads) * 100)}%` }} />
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Card>
          </div>
          {spend.length > 0 && (
            <Card>
              <h3 className="mb-1 font-semibold text-strong">Spend per campaign</h3>
              <p className="mb-4 text-xs text-muted">Longest bar spent the most. Leads and cost per lead beside each.</p>
              {/* Horizontal bars with the full name and the amount written out: easier to read than columns with cut-off names. */}
              <ul className="space-y-4">
                {spend.map((c) => (
                  <li key={c.id}>
                    <div className="flex items-baseline justify-between gap-3 text-sm">
                      <span className="min-w-0 text-ink">{c.name}</span>
                      <span className="shrink-0 font-semibold tabular-nums text-strong">₹{c.spend.toLocaleString("en-IN")}</span>
                    </div>
                    <span className="mt-1.5 block h-2.5 overflow-hidden rounded-full bg-ink/[0.06]" aria-hidden>
                      <span className="block h-full rounded-full bg-brand" style={{ width: `${Math.max(2, Math.round((c.spend / top) * 100))}%` }} />
                    </span>
                    <p className="mt-1 text-xs text-muted">
                      {c.leads ? `${c.leads} lead${c.leads === 1 ? "" : "s"} · ₹${Math.round(c.spend / c.leads).toLocaleString("en-IN")} per lead` : "No leads yet from this spend"}
                    </p>
                  </li>
                ))}
              </ul>
            </Card>
          )}
        </div>
      )}
    </section>
  );
}
