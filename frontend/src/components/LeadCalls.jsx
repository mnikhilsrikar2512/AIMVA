import { useEffect, useRef, useState } from "react";
import { PhoneCall } from "lucide-react";
import { cx } from "./ui";
import { LeadMark } from "./LeadPanel";
import { LEAD_TONE } from "../lib/tone";
import { tr } from "../lib/i18n";
import { timeAgo, useApi } from "../lib/hooks";

/** The assistant's calls to leads this week: who it is talking to now, how each call went and what to do next
 *  (routers/leads.lead_calls). Nothing shows until there is a call. */
export function LeadCalls({ onOpen, onChanged }) {
  const { data: rows, reload } = useApi("/api/leads/calls", []);
  const [all, setAll] = useState(false);
  const live = rows.filter((r) => r.live).length;
  useEffect(() => {
    const t = setInterval(() => reload(), live ? 5000 : 30000);
    return () => clearInterval(t);
  }, [live, reload]);
  // A call that just ended moves its lead's colour, so the list below is read again.
  const before = useRef(0);
  useEffect(() => { if (before.current > live) onChanged(); before.current = live; }, [live, onChanged]);
  if (!rows.length) return null;
  const count = (c) => rows.filter((r) => r.mark?.colour === c).length;
  const shown = all ? rows : rows.slice(0, 2);
  return (
    <section aria-labelledby="calls-h" className="mb-6 overflow-hidden rounded-xl bg-surface ring-1 ring-line">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-line px-4 py-3 text-sm">
        <h2 id="calls-h" className="flex items-center gap-2 font-semibold text-strong"><PhoneCall className="size-4 text-brand" aria-hidden />Calls this week</h2>
        {["green", "yellow", "orange"].filter(count).map((c) => (
          <span key={c} className="inline-flex items-center gap-1.5 text-muted"><span aria-hidden className={cx("size-2 rounded-full", LEAD_TONE[c].dot)} />{LEAD_TONE[c].word} <b className="font-semibold tabular-nums text-strong">{count(c)}</b></span>
        ))}
      </div>
      <ul className="divide-y divide-line">
        {shown.map((r) => (
          <li key={r.id}>
            <button type="button" onClick={() => onOpen(r.lead_id)} className="block w-full px-4 py-3 text-left hover:bg-surface-2/50">
              <span className="flex items-baseline justify-between gap-3">
                <span className="min-w-0 truncate text-sm font-medium text-strong">{r.name}</span>
                <span className="shrink-0 text-xs text-muted">{timeAgo(r.at)}</span>
              </span>
              {r.live ? (
                <span role="status" className="mt-1 flex items-center gap-2 text-sm font-medium text-brand">
                  <span aria-hidden className="size-2 animate-pulse rounded-full bg-brand motion-reduce:animate-none" />On the call now
                </span>
              ) : r.scheduled ? <span className="mt-1 block text-sm text-muted">Will be called {r.scheduled}</span> : (
                <>
                  {r.mark ? <LeadMark q={r.mark} className="mt-1" /> : <span className="mt-1 block text-sm text-muted">{r.outcome}</span>}
                  {r.wanted && <span className="mt-1 block text-sm text-ink">{r.wanted}</span>}
                  {r.whatsapp && <span className="mt-0.5 block text-sm text-ink">{tr(r.whatsapp)}</span>}
                  {r.next && <span className="mt-0.5 block text-sm text-ink"><span className="font-medium text-strong">Next:</span> {r.next}</span>}
                </>
              )}
            </button>
            {r.whatsapp_ready && <button type="button" onClick={() => onOpen(r.lead_id, true)} className="-mt-1 mb-2 min-h-10 px-4 text-sm font-medium text-brand hover:underline">{tr("Open the WhatsApp message")}</button>}
          </li>
        ))}
      </ul>
      {rows.length > 2 && (
        <button type="button" onClick={() => setAll(!all)} aria-expanded={all} className="w-full border-t border-line px-4 py-2.5 text-left text-sm font-medium text-brand hover:underline">
          {all ? "Show fewer" : `Show all ${rows.length}`}
        </button>
      )}
    </section>
  );
}
