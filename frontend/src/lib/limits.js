// Plain words for usage limits (pictures, videos, call minutes). No imports, so api.js can use it too.
// The server sends `resets_at` in UTC; every time shown here is in the owner's own time zone.

const time = (d) => d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
const day = (d) => d.toLocaleDateString(undefined, { day: "numeric", month: "short" });

/** "4:30 PM", "tomorrow, 9:10 AM" or "12 Jan". */
export function whenText(iso, now = new Date()) {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const tomorrow = new Date(now); tomorrow.setDate(now.getDate() + 1);
  if (d.toDateString() === now.toDateString()) return time(d);
  if (d.toDateString() === tomorrow.toDateString()) return `tomorrow, ${time(d)}`;
  return day(d);
}

/** whenText as part of a sentence: "at 4:30 PM", "tomorrow at 9:10 AM", "on 12 Jan". */
export function atText(iso, now = new Date()) {
  const w = whenText(iso, now);
  if (!w) return "";
  if (w.startsWith("tomorrow, ")) return `tomorrow at ${w.slice(10)}`;
  return /\d:\d/.test(w) ? `at ${w}` : `on ${w}`;
}

/** "in 3 hours", "in 40 minutes", "in 5 days". */
export function untilText(iso, now = new Date()) {
  const ms = new Date(iso).getTime() - now.getTime();
  if (!iso || !(ms > 0)) return "";
  const min = Math.ceil(ms / 60000);
  if (min < 60) return `in ${min} minute${min === 1 ? "" : "s"}`;
  const h = Math.round(min / 60);
  if (h < 36) return `in ${h} hour${h === 1 ? "" : "s"}`;
  const dd = Math.round(h / 24);
  return `in ${dd} days`;
}

// Owners see percentages, never counts (owner 2026-12-20).
const WINDOW = { day: "today's", month: "this month's", plan: "your plan's", trial: "your trial's" };

/** One meter, as words. `m` is a meter from GET /api/usage (or the `limit` on a refused request). */
export function limitWords(m) {
  if (!m) return { title: "", line: "" };
  const when = atText(m.resets_at);
  if (m.level === "out") {
    if (m.window === "day") return {
      title: `That's today's ${m.label}`,
      line: `You've used all of today's ${m.label}.${when ? ` More open up ${when}.` : " More open up tomorrow."}`,
    };
    if (m.window === "month") return {
      title: `That's this month's ${m.label}`,
      line: `You've used all of this month's ${m.label}.${when ? ` They renew ${when}.` : ""} Write to us if you need more sooner.`,
    };
    if (m.window === "trial") return {
      title: `Your trial's ${m.label} are used up`,
      line: `You've used all the ${m.label} in your free trial. Choose a plan to keep going.`,
    };
    return {
      title: `Your plan's ${m.label} are used up`,
      line: `You've used all of this month's ${m.label} in your plan.${when ? ` They renew ${when},` : ""} or choose a bigger plan now.`,
    };
  }
  const tail = m.window === "day" && when ? ` · more free up ${when}` : "";
  return { title: "", line: `${m.pct ?? 0}% of ${WINDOW[m.window] || "your"} ${m.label} used${tail}` };
}

/** The message for a request a limit stopped, in the owner's time zone. */
export const limitMessage = (limit) => limitWords({ ...limit, level: "out" }).line;
