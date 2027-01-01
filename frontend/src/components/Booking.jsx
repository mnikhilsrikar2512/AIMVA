// Shared pieces of booking: the free-time picker, the "Book a time" dialog and the weekly hours editor.
// Times come from the server in UTC; they are shown in the business's time zone (the server sends its offset).
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Plus, X } from "lucide-react";
import { Button, Field, Modal, Spinner, cx, Select } from "./ui";
import { patch, post } from "../lib/api";
import { useApi } from "../lib/hooks";

export const DAY_KEYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
export const DAY_NAMES = { mon: "Monday", tue: "Tuesday", wed: "Wednesday", thu: "Thursday", fri: "Friday", sat: "Saturday", sun: "Sunday" };
export const KIND_LABEL = { visit: "Visit", callback: "Call back" };

/** A Date shifted into business time: read it with getUTC*(). */
export const local = (iso, offset = 330) => new Date(new Date(iso).getTime() + offset * 60000);
export const dayKey = (iso, offset) => local(iso, offset).toISOString().slice(0, 10);
export const timeText = (iso, offset) => {
  const d = local(iso, offset);
  let h = d.getUTCHours();
  const m = String(d.getUTCMinutes()).padStart(2, "0");
  const ap = h >= 12 ? "pm" : "am";
  h = h % 12 || 12;
  return `${h}:${m} ${ap}`;
};

/** Free times as day tabs and time buttons. `value` is the chosen ISO time. */
export function SlotPicker({ kind = "visit", service = "", skip, phone = "", value, onChange }) {
  const qs = new URLSearchParams({ kind, days: "14", ...(skip ? { skip: String(skip) } : {}), ...(phone ? { phone } : {}), ...(service ? { service } : {}) });
  const { data, loading } = useApi(`/api/bookings/slots?${qs}`, { enabled: true, days: [] });
  const [day, setDay] = useState(null);
  const days = data?.days || [];
  const current = days.find((d) => d.date === day) || days[0];
  useEffect(() => { setDay(null); }, [kind]);
  if (loading) return <div className="grid h-28 place-items-center"><Spinner /></div>;
  if (data && data.enabled === false) return <p className="py-6 text-center text-sm text-muted">Set your hours in <Link to="/app/calendar" className="underline">Calendar</Link> first, so bookings only land on times you're open.</p>;
  if (!days.length) return <p className="py-6 text-center text-sm text-muted">No free times in the next two weeks. Open more hours or remove a closed day.</p>;
  return (
    <div>
      <div className="no-scrollbar -mx-1 flex gap-1.5 overflow-x-auto px-1 pb-2 pt-1" role="tablist" aria-label="Day">
        {days.map((d) => (
          <button key={d.date} role="tab" aria-selected={current?.date === d.date} onClick={() => setDay(d.date)}
            className={cx("shrink-0 rounded-lg px-3 py-1.5 text-xs font-medium ring-1 transition",
              current?.date === d.date ? "bg-strong text-surface ring-strong" : "text-ink ring-field hover:bg-surface-2")}>
            {d.label}<span className="ml-1 text-xs opacity-70">{d.times.length}</span>
          </button>
        ))}
      </div>
      <div className="grid grid-cols-3 gap-1.5 sm:grid-cols-4">
        {current?.times.map((t) => (
          <button key={t.at} onClick={() => onChange(t.at)} aria-pressed={value === t.at}
            className={cx("h-9 rounded-lg text-sm tabular-nums ring-1 transition",
              value === t.at ? "bg-brand text-white ring-brand" : "text-ink ring-line hover:ring-field hover:bg-surface-2")}>
            {t.time}
          </button>
        ))}
      </div>
    </div>
  );
}

/**
 * Book a time for a lead (or someone who phoned in), or move an existing booking (`booking`).
 * onDone(booking) is called with the saved booking.
 */
export function BookDialog({ open, onClose, lead, booking, team = [], services = [], onDone }) {
  const moving = Boolean(booking);
  const [kind, setKind] = useState(booking?.kind || "visit");
  const [at, setAt] = useState(null);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [note, setNote] = useState("");
  const [who, setWho] = useState("");
  const [service, setService] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  useEffect(() => { if (open) { setAt(null); setError(""); setService(""); setKind(booking?.kind || "visit"); } }, [open, booking]);

  const save = async () => {
    setBusy(true);
    setError("");
    try {
      const out = moving
        ? await patch(`/api/bookings/${booking.id}`, { at })
        : await post("/api/bookings", { at, kind, lead_id: lead?.id, name: lead ? "" : name, phone: lead ? "" : phone, note, service: kind === "visit" ? service : "",
          assigned_to: who ? Number(who) : null });
      onDone?.(out);
      onClose();
    } catch (e) {
      setError(e.message);
      setAt(null);
    } finally {
      setBusy(false);
    }
  };
  const forWho = lead?.name || booking?.name || "";
  return (
    <Modal open={open} onClose={onClose} title={moving ? `Move ${forWho || "booking"}` : forWho ? `Book a time for ${forWho}` : "Book a time"}>
      {!moving && (
        <div className="mb-4 inline-flex rounded-lg bg-surface-2 p-0.5 text-sm" role="radiogroup" aria-label="Kind">
          {Object.entries(KIND_LABEL).map(([k, l]) => (
            <button key={k} role="radio" aria-checked={kind === k} onClick={() => { setKind(k); setAt(null); }}
              className={cx("rounded-md px-3 py-1", kind === k ? "bg-surface font-medium text-strong shadow-sm" : "text-muted")}>{l}</button>
          ))}
        </div>
      )}
      {!moving && !lead && (
        <div className="mb-4 grid gap-3 sm:grid-cols-2">
          <Field label="Name"><input className="input" value={name} onChange={(e) => setName(e.target.value)} maxLength={160} /></Field>
          <Field label="Phone"><input className="input" value={phone} onChange={(e) => setPhone(e.target.value)} inputMode="tel" maxLength={40} /></Field>
        </div>
      )}
      {!moving && kind === "visit" && services.length > 0 && (
        <Field label="Service" className="mb-4">
          <Select value={service} onChange={(e) => { setService(e.target.value); setAt(null); }}>
            <option value="">Not listed</option>
            {services.map((x) => <option key={x.name} value={x.name}>{x.name}</option>)}
          </Select>
        </Field>
      )}
      <SlotPicker kind={kind} service={kind === "visit" ? service : ""} skip={booking?.id} phone={lead?.phone || booking?.phone || phone} value={at} onChange={setAt} />
      {!moving && (
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <Field label="Note (optional)"><input className="input" value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} /></Field>
          {team.length > 1 && (
            <Field label="Who takes it">
              <Select  value={who} onChange={(e) => setWho(e.target.value)}>
                <option value="">Whoever is least busy</option>
                {team.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </Select>
            </Field>
          )}
        </div>
      )}
      {error && <p className="mt-3 text-sm text-danger">{error}</p>}
      {lead?.phone && <p className="mt-3 text-xs text-muted">{forWho.split(" ")[0] || "They"} get the confirmation on WhatsApp, or it waits on the lead for you to send.</p>}
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="subtle" onClick={onClose}>Cancel</Button>
        <Button disabled={!at || (!moving && !lead && !name.trim() && !phone.trim())} busy={busy} onClick={save}>{moving ? "Move" : "Book"}</Button>
      </div>
    </Modal>
  );
}

/** Weekly hours: each day open or closed, with up to three opening times (for a lunch break). */
export function HoursEditor({ hours, onChange }) {
  const set = (d, wins) => onChange({ ...hours, [d]: wins });
  return (
    <div className="divide-y divide-line">
      {DAY_KEYS.map((d) => {
        const wins = hours?.[d] || [];
        const open = wins.length > 0;
        return (
          <div key={d} className="flex flex-wrap items-center gap-x-3 gap-y-2 py-2">
            <label className="flex w-32 items-center gap-2 text-sm">
              <input type="checkbox" className="size-4 accent-[var(--color-brand)]" checked={open}
                onChange={(e) => set(d, e.target.checked ? [["10:00", "19:00"]] : [])} />
              <span className={open ? "text-strong" : "text-muted"}>{DAY_NAMES[d]}</span>
            </label>
            {!open && <span className="text-sm text-muted">Closed</span>}
            <div className="flex flex-wrap items-center gap-2">
              {wins.map((w, i) => (
                <span key={i} className="inline-flex items-center gap-1 text-sm">
                  <input type="time" aria-label={`${DAY_NAMES[d]} opens`} className="input h-8 w-[7.75rem] px-2" value={w[0]}
                    onChange={(e) => set(d, wins.map((x, j) => (j === i ? [e.target.value, x[1]] : x)))} />
                  <span className="text-muted">to</span>
                  <input type="time" aria-label={`${DAY_NAMES[d]} closes`} className="input h-8 w-[7.75rem] px-2" value={w[1]}
                    onChange={(e) => set(d, wins.map((x, j) => (j === i ? [x[0], e.target.value] : x)))} />
                  {wins.length > 1 && <button className="btn-subtle btn-sm px-1" aria-label="Remove these hours" title="Remove"
                    onClick={() => set(d, wins.filter((_, j) => j !== i))}><X className="size-3.5" /></button>}
                </span>
              ))}
              {open && wins.length < 3 && <button className="btn-subtle btn-sm px-1.5" title="Add hours (after a break)" aria-label={`Add hours on ${DAY_NAMES[d]}`}
                onClick={() => set(d, [...wins, ["16:00", "19:00"]])}><Plus className="size-3.5" /></button>}
            </div>
          </div>
        );
      })}
    </div>
  );
}

/** Sorted, readable summary of the week ("Mon to Sat, 10:00 to 19:00"). */
export function hoursSummary(hours) {
  const open = DAY_KEYS.filter((d) => (hours?.[d] || []).length);
  if (!open.length) return "Closed every day";
  const same = open.every((d) => JSON.stringify(hours[d]) === JSON.stringify(hours[open[0]]));
  const wins = (hours[open[0]] || []).map((w) => `${w[0]} to ${w[1]}`).join(", ");
  const run = open.length === DAY_KEYS.indexOf(open[open.length - 1]) - DAY_KEYS.indexOf(open[0]) + 1;
  const days = run && open.length > 2 ? `${DAY_NAMES[open[0]].slice(0, 3)} to ${DAY_NAMES[open[open.length - 1]].slice(0, 3)}` : open.map((d) => DAY_NAMES[d].slice(0, 3)).join(", ");
  return same ? `${days}, ${wins}` : `${days}, hours vary`;
}
