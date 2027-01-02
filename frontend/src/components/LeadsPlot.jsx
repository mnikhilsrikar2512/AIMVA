// The drawing inside LeadsChart. Its own file because the chart library is as big as the rest of the page: the numbers
// around it show first and the line follows.
import { Area, CartesianGrid, ComposedChart, Line, ReferenceDot, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

const dayLabel = (iso) => new Date(`${iso}T00:00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
const leadsWord = (n) => `${n.toLocaleString("en-IN")} lead${n === 1 ? "" : "s"}`;

export default function LeadsPlot({ data, ticks, sum, last, compare, withSpend }) {
  return (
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
  );
}
