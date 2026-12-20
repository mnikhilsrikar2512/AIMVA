// Usage limits as owners see them (owner 2026-12-20: "show the usage limit and the whole flow, just like Claude").
// Three places, nothing more: the Plan and usage tab in Settings (every meter), a one-line note above the prompt box
// once a limit is close, and the mascot's resting stage in place of the prompt box when a limit is reached, with when
// it opens up again and the way out (a plan, or a note to us). Counts are account-wide: every business together.
import { Link, useNavigate } from "react-router-dom";
import { Mascot, stageSize } from "./Mascot";
import { Button, cx } from "./ui";
import { Tooltip } from "./shadcn/tooltip";
import { useMeter, useUsage } from "../lib/usage";
import { atText, limitWords, untilText } from "../lib/limits";

const PLAN_WINDOWS = new Set(["plan", "trial"]);
const SHORT = { day: "today", month: "this month", plan: "this month", trial: "of your trial" };

/** The way out of a reached limit: a plan when the plan stopped it, otherwise wait or write to us. */
function WayOut({ m, usage, className }) {
  const navigate = useNavigate();
  if (!m) return null;
  if (PLAN_WINDOWS.has(m.window)) {
    if (usage && !usage.pays_here) return <p className={cx("text-sm text-muted", className)}>The owner of this business looks after the plan.</p>;
    return (
      <div className={cx("flex flex-wrap items-center justify-center gap-3", className)}>
        <Button size="sm" onClick={() => navigate(usage?.payments_enabled ? "/app/settings?tab=usage&pick=1" : "/pricing")}>Choose a plan</Button>
        <Link to="/app/settings?tab=usage" className="text-sm font-medium text-brand hover:underline">See usage</Link>
      </div>
    );
  }
  return (
    <div className={cx("flex flex-wrap items-center justify-center gap-x-5 gap-y-2 text-sm", className)}>
      <Link to="/app/settings?tab=usage" className="font-medium text-brand hover:underline">See usage</Link>
      <Link to="/contact" className="font-medium text-brand hover:underline">Need more? Write to us</Link>
    </div>
  );
}

/** Centre stage when a limit is reached: the mascot rests (or points at the plan), the words say when more opens up. */
export function LimitStage({ meter, m: given, compact = false }) {
  const usage = useUsage();
  const live = useMeter(meter);
  const m = given || live;
  if (!m) return null;
  const { title, line } = limitWords({ ...m, level: "out" });
  const until = m.window === "day" ? untilText(m.resets_at) : "";
  return (
    <div className="flex flex-col items-center gap-3 text-center" role="status">
      <Mascot stage={!compact} mood={PLAN_WINDOWS.has(m.window) ? "pointing" : "sit"} size={compact ? 96 : stageSize(200, 130)} />
      <p className="text-body-lg font-semibold text-strong">{title}</p>
      <p className="max-w-md text-sm leading-relaxed text-ink">{line}{until && <span className="text-muted"> That's {until}.</span>}</p>
      <WayOut m={m} usage={usage} className="mt-1" />
    </div>
  );
}

/** A small round progress ring once a limit is close (owner 2026-12-20: "a progressive round bar like Claude"):
 *  the ring fills with the percent used, the details sit in the tooltip, a tap opens Plan and usage. */
export function UsageNote({ meter, className }) {
  const m = useMeter(meter);
  if (!m || m.level !== "low") return null;
  const r = 7, c = 2 * Math.PI * r;
  return (
    <Tooltip content={limitWords(m).line}>
      <Link to="/app/settings?tab=usage" aria-label={limitWords(m).line}
        className={cx("inline-flex shrink-0 items-center gap-1.5 rounded-md px-1.5 py-1 text-xs font-medium tabular-nums text-warm hover:bg-surface-2", className)}>
        <svg viewBox="0 0 18 18" className="size-[18px] -rotate-90" aria-hidden>
          <circle cx="9" cy="9" r={r} fill="none" strokeWidth="2.5" className="stroke-surface-2" />
          <circle cx="9" cy="9" r={r} fill="none" strokeWidth="2.5" strokeLinecap="round" className="stroke-warm transition-[stroke-dashoffset] duration-700"
            strokeDasharray={c} strokeDashoffset={c * (1 - (m.pct ?? 0) / 100)} />
        </svg>
        {m.pct}%
      </Link>
    </Tooltip>
  );
}

/** Is this meter at its limit right now? */
export const useLimitReached = (meter) => useMeter(meter)?.level === "out";

/** Every meter, for Settings → Plan and usage: thin bars on hairline rows, the nearest limit first. */
export function UsageMeters() {
  const usage = useUsage();
  if (!usage) return <div className="h-40" aria-busy="true" />;
  return (
    <div>
      <ul className="divide-y divide-line">
        {usage.meters.map((m) => {
          const pct = m.pct ?? 0;  // percentages only, never counts (owner 2026-12-20)
          const when = atText(m.resets_at);
          const label = m.label[0].toUpperCase() + m.label.slice(1);
          return (
            <li key={m.meter} className="py-3.5">
              <div className="flex items-baseline justify-between gap-3">
                <p className="text-sm font-medium text-strong">{label}</p>
                <p className={cx("text-sm tabular-nums", m.level === "out" ? "text-danger" : m.level === "low" ? "text-warm" : "text-muted")}>
                  {pct}% used {SHORT[m.window]}
                </p>
              </div>
              <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-2" role="progressbar" aria-label={`${label} used ${SHORT[m.window]}`}
                aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}>
                <div className={cx("h-full rounded-full transition-[width] duration-700", m.level === "out" ? "bg-danger" : m.level === "low" ? "bg-warm" : "bg-brand")} style={{ width: `${pct}%` }} />
              </div>
              <p className="mt-1.5 text-xs text-muted">
                {m.level === "out" ? (m.window === "trial" ? "Choose a plan to keep going." : when ? `More ${when}.` : "")
                  : m.window === "trial" ? "Until your trial ends." : when ? (m.window === "day" ? `Next one frees up ${when}.` : `Renews ${when}.`) : ""}
                {m.others.filter((o) => o.left <= Math.max(Math.ceil(o.limit * 0.2), 1)).map((o) => ` ${o.pct}% used ${SHORT[o.window]}.`).join("")}
              </p>
            </li>
          );
        })}
      </ul>
      <p className="mt-2 text-xs text-muted">Every business you run counts together. Pictures, videos or calls that fail aren't counted, and replying to leads is never limited.</p>
    </div>
  );
}

/** A dot on the account button when something is close to or at its limit (never decorative). */
export function UsageDot({ className }) {
  const usage = useUsage();
  const worst = usage?.meters?.some((m) => m.level === "out") ? "out" : usage?.meters?.some((m) => m.level === "low") ? "low" : null;
  if (!worst) return null;
  return <span aria-hidden className={cx("absolute right-1 top-1 size-2 rounded-full ring-2 ring-surface", worst === "out" ? "bg-danger" : "bg-warm", className)} />;
}
