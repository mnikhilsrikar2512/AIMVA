import { Area, CartesianGrid, ComposedChart, Line, ReferenceDot, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { cx } from "./ui";

const dayLabel = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
const leadsWord = (n) => `${n.toLocaleString("en-IN")} lead${n === 1 ? "" : "s"}`;

/** Whole-number steps, at least 0 to 4, so one lead never looks like a full chart. */
function scale(max) {
  const step = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000].find((s) => s * 4 >= max) || Math.ceil(max / 4);
  return [0, 1, 2, 3, 4].map((i) => i * step);
}

/**
 * Leads adding up over the period, as one line (owner, 2026-12-24: not bars). A small business gets 0, 1 or 2 leads a
 * day, which draws as noise; the running total shows the growth. A dashed line shows the same days of the period before,
 * and the tooltip gives the day's own count. The same chart on Results, on its board, in Charts and on one campaign.
 * `points`: [{ date, leads, spend? }], oldest first. `before`: leads per day in the period before, same length.
 */
export function LeadsChart({ points, before, heading: H = "h3", action, className, plotClassName = "h-48" }) {
  let sum = 0, prevSum = 0;
  const compare = !!before?.some(Boolean);
  const data = points.map((p, i) => {
    sum += p.leads || 0;
    if (compare) prevSum += before[i] || 0;
    return { ...p, day: p.leads || 0, total: sum, label: dayLabel(p.date), ...(compare && { prev: prevSum }) };
  });
  const n = points.length;
  const ticks = scale(Math.max(sum, prevSum));
  const withSpend = points.some((p) => p.spend !== undefined);
  const last = data[n - 1];
  const sub = sum ? `${leadsWord(sum)} in ${n} days${compare ? `, ${prevSum.toLocaleString("en-IN")} in the ${n} days before` : ""}` : `No leads in these ${n} days`;
  return (
    <figure className={cx("flex min-w-0 flex-col", className)}>
      <figcaption className="mb-3 shrink-0">
        <span className="flex items-baseline justify-between gap-3"><H className="text-sm font-semibold text-strong">Leads adding up</H>{action}</span>
        <span className="mt-0.5 block text-xs text-muted">{sub}</span>
        {compare && (
          <span className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink" aria-hidden>
            <span className="flex items-center gap-1.5"><span className="h-0.5 w-4 rounded-full bg-brand" />These {n} days</span>
            <span className="flex items-center gap-1.5"><span className="w-4 border-t-2 border-dashed border-muted" />The {n} days before</span>
          </span>
        )}
      </figcaption>
      <div className={cx("w-full", plotClassName)} role="img" aria-label={`Leads adding up. ${sub}.`}>
        <ResponsiveContainer>
          <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }} accessibilityLayer={false}>
            <CartesianGrid vertical={false} stroke="var(--color-line)" />
            <XAxis dataKey="date" tickFormatter={dayLabel} tickLine={false} axisLine={{ stroke: "var(--color-line-strong)" }} interval="equidistantPreserveStart" minTickGap={28} tickMargin={6}
              tick={{ fontSize: 12, fill: "var(--color-muted)" }} />
            <YAxis ticks={ticks} domain={[0, ticks[4]]} tickLine={false} axisLine={false} width={ticks[4] > 999 ? 40 : 28} tick={{ fontSize: 12, fill: "var(--color-muted)" }} />
            <Tooltip isAnimationActive={false} cursor={{ stroke: "var(--color-line-strong)" }} content={({ active, payload }) => {
              if (!active || !payload?.length) return null;
              const p = payload[0].payload;
              return (
                <div className="rounded-md bg-surface px-3 py-2 text-xs shadow-[var(--shadow-lift)] ring-1 ring-line">
                  <p className="text-muted">{p.label}</p>
                  <p className="font-semibold text-strong">{leadsWord(p.total)} so far</p>
                  <p className="text-ink">{p.day ? `${p.day} came this day` : "None came this day"}</p>
                  {compare && <p className="text-muted">{p.prev} by this point before</p>}
                  {withSpend && <p className="text-muted">₹{Math.round(p.spend || 0).toLocaleString("en-IN")} spent this day</p>}
                </div>
              );
            }} />
            {compare && <Line type="monotone" dataKey="prev" stroke="var(--color-muted)" strokeWidth={1.5} strokeDasharray="5 4" dot={false} activeDot={false} isAnimationActive={false} />}
            <Area type="monotone" dataKey="total" stroke="var(--color-brand)" strokeWidth={2} strokeLinecap="round" fill="var(--color-brand)" fillOpacity={0.1} dot={false}
              activeDot={{ r: 4, fill: "var(--color-brand)", stroke: "var(--color-surface)", strokeWidth: 2 }} isAnimationActive={false} />
            {sum > 0 && <ReferenceDot x={last.date} y={last.total} r={4.5} fill="var(--color-brand)" stroke="var(--color-surface)" strokeWidth={2} />}
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </figure>
  );
}
