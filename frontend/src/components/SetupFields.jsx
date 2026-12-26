// The small answer controls sign-up shares between its questions and its scan.
import { useState } from "react";
import { Check } from "lucide-react";
import { Button, cx } from "./ui";

export function Pill({ on, children, onClick, disabled }) {
  return (
    <button type="button" aria-pressed={on} onClick={onClick} disabled={disabled}
      className={cx("inline-flex h-10 items-center justify-center gap-1.5 sm:h-9 rounded-full px-4 text-sm transition-colors disabled:opacity-40",
        on ? "bg-accent-soft font-medium text-brand ring-1 ring-brand" : "bg-surface text-ink ring-1 ring-field hover:ring-strong/30")}>
      {on && <Check className="size-3.5" strokeWidth={2.5} />}{children}
    </button>
  );
}

export const capFirst = (s) => s.slice(0, 1).toUpperCase() + s.slice(1);

/** Tick what they do. Typing is only for something the list missed. */
export function Services({ value, choices, onChange, draft, t }) {
  const [more, setMoreState] = useState("");
  const setMore = (v) => { setMoreState(v); if (draft) draft.current = v; };  // Continue keeps what was typed but not added
  const has = (s) => value.some((v) => v.toLowerCase() === s.toLowerCase());
  const add = () => { const s = capFirst(more.trim()); if (s && !has(s)) onChange([...value, s].slice(0, 8)); setMore(""); };
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2" role="group" aria-label={t.services}>
        {[...choices, ...value.filter((v) => !choices.some((c) => c.toLowerCase() === v.toLowerCase()))].map((s) => (
          <Pill key={s} on={has(s)} disabled={!has(s) && value.length >= 8} onClick={() => onChange(has(s) ? value.filter((v) => v.toLowerCase() !== s.toLowerCase()) : [...value, s])}>{s}</Pill>
        ))}
      </div>
      <div className="flex max-w-md gap-2">
        <input className="input" value={more} onChange={(e) => setMore(e.target.value)} maxLength={40} placeholder={t.addService} aria-label={t.addService}
          onKeyDown={(e) => { if (e.key === "Enter" && more.trim()) { e.preventDefault(); e.stopPropagation(); add(); } }} />
        <Button type="button" onClick={add} disabled={!more.trim()}>{t.add}</Button>
      </div>
    </div>
  );
}

export function YesNo({ value, onChange, t, label }) {
  return (
    <div className="flex shrink-0 gap-2" role="group" aria-label={label}>
      <Pill on={value === true} onClick={() => onChange(true)}>{t.yes}</Pill>
      <Pill on={value === false} onClick={() => onChange(false)}>{t.no}</Pill>
    </div>
  );
}

export function Swatches({ colors }) {
  return <span className="flex -space-x-1">{colors.map((c) => <span key={c} className="size-5 rounded-full ring-2 ring-surface" style={{ background: c }} />)}</span>;
}
