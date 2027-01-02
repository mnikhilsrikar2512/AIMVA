import { LEAD_TONE } from "../lib/tone";
import { tr } from "../lib/i18n";
import { cx } from "./ui";

/** A lead's colour, its word and the reason. Nothing for lost, opted-out and test leads. */
export function LeadMark({ q, className }) {
  const t = LEAD_TONE[q?.colour];
  if (!t) return null;
  return (
    <span className={cx("inline-flex min-w-0 items-center gap-1.5 text-xs", className)}>
      <span aria-hidden className={cx("size-2 shrink-0 rounded-full transition-colors duration-500", t.dot)} />
      <span className="min-w-0 truncate"><span className="font-semibold text-strong">{tr(t.word)}</span><span className="text-muted"> · {tr(q.why)}</span></span>
    </span>
  );
}
