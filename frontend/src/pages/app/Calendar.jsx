import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { CalendarDays, CalendarOff, CalendarPlus, Check, ChevronLeft, ChevronRight, Copy, MoveRight, Phone, Plus, Settings2, Trash2, UserX, X } from "lucide-react";
import { Button, Chip, Empty, Field, IconButton, Modal, PageHeader, ListSkeleton, cx, Select } from "../../components/ui";
import { LoadError } from "../../components/LoadError";
import { BookDialog, HoursEditor, KIND_LABEL, dayKey, hoursSummary, local, timeText } from "../../components/Booking";
import { del, get, patch, post, put } from "../../lib/api";
import { useAction, useApi } from "../../lib/hooks";
import { useUrlState } from "../../lib/nav";
import { useIsClient } from "../../lib/auth";
import { useBookingEvents } from "../../lib/live";
import { CalendarRow, useGoogleReturn } from "../../components/GoogleConnect";

const STATUS = { booked: null, done: ["Done", "green"], no_show: ["Didn't come", "amber"], cancelled: ["Cancelled", "slate"] };
const SOURCE = { whatsapp: "Booked on WhatsApp", page: "Booked on your booking page", app: "Booked by your team", call: "Booked on a call" };
const SLOT_TEXT = (m) => (m < 60 ? `${m} minutes` : m === 60 ? "1 hour" : `${m / 60} hours`);

// ---- month and week views (owner, 2026-11-29: "there is no calendar view") -----------------------------------
const DAY_MS = 86400000;
const WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const keyOf = (d) => d.toISOString().slice(0, 10);               // dates here are business-local days held as UTC midnight
const dayAt = (k) => new Date(`${k}T00:00:00Z`);
const addDays = (k, n) => keyOf(new Date(dayAt(k).getTime() + n * DAY_MS));
const mondayOf = (k) => addDays(k, -((dayAt(k).getUTCDay() + 6) % 7));
const firstOfMonth = (k) => `${k.slice(0, 7)}-01`;
const minutesOf = (iso, offset) => { const d = local(iso, offset); return d.getUTCHours() * 60 + d.getUTCMinutes(); };
const KIND_TONE = { visit: "bg-accent-soft text-brand", callback: "bg-accent-soft text-strong" };

/** The range a view shows, as business-local day keys: [first, number of days]. */
export function viewRange(mode, anchor) {
  if (mode === "week") return [mondayOf(anchor), 7];
  if (mode === "month") return [mondayOf(firstOfMonth(anchor)), 42];
  return [anchor, 21];
}

/** "demo class" -> "demo classes", "appointment" -> "appointments". */
const plural = (w = "") => (/(s|sh|ch|x)$/.test(w) ? `${w}es` : `${w}s`);

function Pill({ b, offset, onOpen, className }) {
  return (
    <button type="button" onClick={() => onOpen(b)} title={`${timeText(b.starts_at, offset)} ${b.name || b.phone || ""}`}
      className={cx("block w-full truncate rounded px-1.5 py-0.5 text-left text-xs font-medium", KIND_TONE[b.kind] || KIND_TONE.visit,
        b.status === "done" && "opacity-60", className)}>
      <span className="tabular-nums">{timeText(b.starts_at, offset)}</span> {b.name || b.phone || "Lead"}
    </button>
  );
}

function MonthGrid({ anchor, todayKey, byDay, offset, onOpen, onDay }) {
  const [first] = viewRange("month", anchor);
  const month = anchor.slice(0, 7);
  return (
    <div className="overflow-hidden rounded-xl ring-1 ring-line">
      <div className="grid grid-cols-7 bg-surface-2 text-center text-xs font-medium text-muted">{WEEKDAYS.map((d) => <div key={d} className="py-2">{d}</div>)}</div>
      <div className="grid grid-cols-7">
        {Array.from({ length: 42 }, (_, i) => addDays(first, i)).map((k) => {
          const items = byDay.get(k) || [];
          return (
            <div key={k} className={cx("min-h-[6.5rem] border-t border-line p-1.5 [&:not(:nth-child(7n+1))]:border-l", k.slice(0, 7) !== month && "bg-surface-2/40")}>
              <button type="button" onClick={() => onDay(k)} aria-label={`Show the week of ${k}`}
                className={cx("mb-1 grid size-6 place-items-center rounded-full text-xs tabular-nums", k === todayKey ? "bg-strong font-semibold text-white" : k.slice(0, 7) === month ? "text-strong hover:bg-surface-2" : "text-muted")}>
                {Number(k.slice(8))}
              </button>
              <div className="space-y-0.5">
                {items.slice(0, 3).map((b) => <Pill key={b.id} b={b} offset={offset} onOpen={onOpen} />)}
                {items.length > 3 && <button type="button" onClick={() => onDay(k)} className="px-1.5 text-xs font-medium text-muted hover:text-strong">+{items.length - 3} more</button>}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function WeekGrid({ anchor, todayKey, byDay, offset, onOpen }) {
  const [first] = viewRange("week", anchor);
  const keys = Array.from({ length: 7 }, (_, i) => addDays(first, i));
  const all = keys.flatMap((k) => byDay.get(k) || []);
  const from = Math.min(8, ...all.map((b) => Math.floor(minutesOf(b.starts_at, offset) / 60)));
  const to = Math.max(21, ...all.map((b) => Math.ceil(minutesOf(b.ends_at, offset) / 60)));
  const ROW = 48;  // px per hour
  return (
    <div className="overflow-x-auto rounded-xl ring-1 ring-line">
      <div className="grid min-w-[44rem] grid-cols-[3.5rem_repeat(7,minmax(0,1fr))]">
        <div className="bg-surface-2" />
        {keys.map((k) => (
          <div key={k} className={cx("border-l border-line bg-surface-2 py-2 text-center text-xs", k === todayKey ? "font-semibold text-brand" : "text-muted")}>
            {WEEKDAYS[(dayAt(k).getUTCDay() + 6) % 7]} {Number(k.slice(8))}
          </div>
        ))}
        <div className="relative" style={{ height: (to - from) * ROW }}>
          {Array.from({ length: to - from }, (_, i) => <span key={i} className="absolute right-2 text-xs tabular-nums text-muted" style={{ top: i * ROW - 7 }}>{i ? `${String(from + i).padStart(2, "0")}:00` : ""}</span>)}
        </div>
        {keys.map((k) => (
          <div key={k} className="relative border-l border-line" style={{ height: (to - from) * ROW, backgroundImage: `repeating-linear-gradient(to bottom, transparent 0 ${ROW - 1}px, var(--color-line) ${ROW - 1}px ${ROW}px)` }}>
            {(byDay.get(k) || []).map((b) => {
              const start = minutesOf(b.starts_at, offset), end = Math.max(start + 28, minutesOf(b.ends_at, offset) || start + 30);
              return (
                <div key={b.id} className="absolute inset-x-1" style={{ top: ((start - from * 60) / 60) * ROW + 1, height: ((end - start) / 60) * ROW - 2 }}>
                  <Pill b={b} offset={offset} onOpen={onOpen} className="h-full whitespace-normal" />
                </div>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
}

/** Subscribe to AIMVA bookings from Google, Apple or Outlook: one secret, read-only calendar link. */
function FeedDialog({ open, onClose, google, reload }) {
  const [feed, setFeed] = useState(null);
  useEffect(() => { if (open && !feed) get("/api/bookings/feed").then(setFeed).catch((e) => toast.error(e.message)); }, [open, feed]);
  const copy = async () => { try { await navigator.clipboard.writeText(feed.url); toast.success("Calendar link copied"); } catch { toast(feed.url); } };
  const reset = async () => {
    try { setFeed(await post("/api/bookings/feed/reset")); toast.success("New link made. The old one no longer works."); } catch (e) { toast.error(e.message); }
  };
  return (
    <Modal open={open} onClose={onClose} title="Show bookings in your own calendar">
      <CalendarRow google={google} reload={reload} back="/app/calendar" />
      <p className="text-sm text-ink">Subscribe once and every AIMVA booking appears in your calendar app, and stays up to date as bookings change. It's read-only: changes are made here.</p>
      {feed ? (
        <>
          <div className="mt-4 flex gap-2"><input readOnly className="input h-9 flex-1 text-xs" value={feed.url} onFocus={(e) => e.target.select()} aria-label="Calendar link" /><Button size="sm" onClick={copy}><Copy className="size-4" /> Copy</Button></div>
          <ol className="mt-4 list-decimal space-y-2 pl-5 text-sm text-ink">
            {!google?.calendar?.available && <li><b>Google Calendar:</b> copy the link, then open <a className="text-brand underline" href="https://calendar.google.com/calendar/r/settings/addbyurl" target="_blank" rel="noreferrer">Add calendar from URL</a> and paste it.</li>}
            <li><b>Apple Calendar or Outlook:</b> <a className="text-brand underline" href={feed.webcal}>open this link</a> and confirm the subscription.</li>
          </ol>
          <p className="mt-3 text-xs text-muted">Keep this link private: anyone with it can see your bookings. Google refreshes subscribed calendars every few hours.{" "}
            Shared it by mistake? <button type="button" onClick={reset} className="font-medium text-brand hover:underline">Make a new link</button> (you'll need to subscribe again).</p>
        </>
      ) : <ListSkeleton />}
    </Modal>
  );
}

/** First run: the owner confirms their hours once. Until then nothing is ever offered to a lead. */
function SetupHours({ settings, onSaved }) {
  const [hours, setHours] = useState(settings.hours);
  const [slot, setSlot] = useState(settings.slot_minutes);
  const [busy, run] = useAction();
  const save = () => run(() => put("/api/bookings/settings", { hours, slot_minutes: slot, confirmed: true }), "Your hours are set. AIMVA will offer only these times.").then((s) => s && onSaved(s));
  return (
    <div className="mx-auto max-w-2xl">
      <h2 className="serif-moment text-2xl text-strong sm:text-3xl">When can people book you?</h2>
      <p className="mt-2 text-sm text-muted">AIMVA offers leads only these times on WhatsApp and on your booking page, and never a time that is already taken. Change them any time.</p>
      <div className="mt-6"><HoursEditor hours={hours} onChange={setHours} /></div>
      <div className="mt-4 flex flex-wrap items-end justify-between gap-4">
        <Field label={`Each ${settings.label_shown} takes`} className="w-48">
          <Select  value={slot} onChange={(e) => setSlot(Number(e.target.value))}>
            {settings.slot_choices.map((m) => <option key={m} value={m}>{SLOT_TEXT(m)}</option>)}
          </Select>
        </Field>
        <Button busy={busy} onClick={save}><Check className="size-4" /> These are my hours</Button>
      </div>
    </div>
  );
}

/** What customers choose from on the booking page, each with its own length. None = the page asks for a time only. */
function ServicesEditor({ services, choices, slot, onChange }) {
  const set = (i, k, v) => onChange(services.map((x, j) => (j === i ? { ...x, [k]: v } : x)));
  return (
    <div>
      <p className="label mt-5">Services people can pick</p>
      <ul className="space-y-2">
        {services.map((x, i) => (
          <li key={i} className="flex items-center gap-2">
            <input className="input h-9 min-w-0 flex-1" value={x.name} maxLength={60} placeholder="Haircut" aria-label={`Service ${i + 1}`} onChange={(e) => set(i, "name", e.target.value)} />
            <Select className="w-40 shrink-0" value={x.minutes} aria-label={`How long ${x.name || "it"} takes`} onChange={(e) => set(i, "minutes", Number(e.target.value))}>
              {choices.map((m) => <option key={m} value={m}>{SLOT_TEXT(m)}</option>)}
            </Select>
            <IconButton label={`Remove ${x.name || "service"}`} onClick={() => onChange(services.filter((_, j) => j !== i))}><X className="size-4" /></IconButton>
          </li>
        ))}
      </ul>
      {services.length < 20 && <Button variant="ghost" size="sm" className="mt-2" onClick={() => onChange([...services, { name: "", minutes: slot }])}><Plus className="size-4" /> Add a service</Button>}
    </div>
  );
}

function SettingsDialog({ open, onClose, settings, onSaved, blocks, reload }) {
  const [s, setS] = useState(settings);
  const [busy, run] = useAction();
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [why, setWhy] = useState("");
  const offset = settings.tz_offset_minutes;
  const set = (k, v) => setS((x) => ({ ...x, [k]: v }));
  const save = () => run(() => put("/api/bookings/settings", {
    hours: s.hours, slot_minutes: s.slot_minutes, capacity: s.capacity, notice_minutes: s.notice_minutes, days_ahead: s.days_ahead,
    label: s.label, callback_by: s.callback_by, assignees: s.assignees, services: s.services.filter((x) => x.name.trim()),
  }), "Saved").then((out) => { if (out) { onSaved(out); onClose(); } });
  // A closed day or stretch, entered as business dates: whole days, from the start of `from` to the end of `to`.
  const toUtc = (d, endOfDay) => new Date(new Date(`${d}T00:00:00Z`).getTime() + (endOfDay ? 86400000 : 0) - offset * 60000).toISOString();
  const close = () => run(() => post("/api/bookings/blocks", { starts_at: toUtc(from, false), ends_at: toUtc(to || from, true), note: why }), (out) =>
    out.clashes?.length ? `Closed. ${out.clashes.length} booking${out.clashes.length > 1 ? "s are" : " is"} still on those days: move ${out.clashes.length > 1 ? "them" : "it"} from the list.` : "Closed")
    .then((out) => { if (out) { setFrom(""); setTo(""); setWhy(""); reload(); } });
  const toggleWho = (id) => set("assignees", s.assignees.includes(id) ? s.assignees.filter((x) => x !== id) : [...s.assignees, id]);
  return (
    <Modal open={open} onClose={onClose} title="Hours and booking" wide>
      <div className="grid gap-6 lg:grid-cols-[1fr_16rem]">
        <div>
          <p className="label">Weekly hours</p>
          <HoursEditor hours={s.hours} onChange={(h) => set("hours", h)} />
          <ServicesEditor services={s.services} choices={settings.slot_choices} slot={s.slot_minutes} onChange={(v) => set("services", v)} />
          <p className="label mt-5">Closed days</p>
          <div className="flex flex-wrap items-end gap-2">
            <Field label="From"><input type="date" className="input h-9" value={from} onChange={(e) => setFrom(e.target.value)} /></Field>
            <Field label="To"><input type="date" className="input h-9" value={to} min={from} onChange={(e) => setTo(e.target.value)} /></Field>
            <Field label="Why (only you see it)" className="min-w-40 flex-1"><input className="input h-9" value={why} maxLength={200} placeholder="Diwali" onChange={(e) => setWhy(e.target.value)} /></Field>
            <Button variant="ghost" disabled={!from} busy={busy} onClick={close}><CalendarOff className="size-4" /> Close</Button>
          </div>
          {blocks.length > 0 && (
            <ul className="mt-3 space-y-1 text-sm">
              {blocks.map((b) => (
                <li key={b.id} className="flex items-center gap-2">
                  <span className="text-ink">{local(b.starts_at, offset).toISOString().slice(0, 10)}{dayKey(b.ends_at, offset) !== dayKey(b.starts_at, offset) && ` to ${new Date(local(b.ends_at, offset).getTime() - 1).toISOString().slice(0, 10)}`}</span>
                  {b.note && <span className="text-muted">· {b.note}</span>}
                  <IconButton label="Open again" onClick={() => run(() => del(`/api/bookings/blocks/${b.id}`)).then(reload)}><X className="size-3.5" /></IconButton>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="space-y-3">
          <Field label="What people book" hint={`Shown to leads: “${s.label || settings.label_shown}”`}>
            <input className="input" value={s.label} maxLength={40} placeholder={settings.label_shown} onChange={(e) => set("label", e.target.value)} />
          </Field>
          <Field label="Each one takes">
            <Select  value={s.slot_minutes} onChange={(e) => set("slot_minutes", Number(e.target.value))}>
              {settings.slot_choices.map((m) => <option key={m} value={m}>{SLOT_TEXT(m)}</option>)}
            </Select>
          </Field>
          <Field label="People at the same time" hint="More than 1 for a clinic with several doctors, or tables.">
            <input type="number" min={1} max={50} className="input" value={s.capacity} onChange={(e) => set("capacity", Math.max(1, Number(e.target.value) || 1))} />
          </Field>
          <Field label="Earliest booking">
            <Select  value={s.notice_minutes} onChange={(e) => set("notice_minutes", Number(e.target.value))}>
              {[[0, "Any time"], [60, "1 hour from now"], [120, "2 hours from now"], [240, "4 hours from now"], [1440, "Tomorrow onwards"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </Select>
          </Field>
          <Field label="Call backs are made by" hint={s.callback_by === "ai" ? "It calls at the time the lead picked, if your call assistant is on." : "Whoever takes it is reminded 10 minutes before."}>
            <Select  value={s.callback_by} onChange={(e) => set("callback_by", e.target.value)}>
              <option value="team">Your team</option>
              <option value="ai">Your AI call assistant</option>
            </Select>
          </Field>
          {settings.team.length > 1 && (
            <div>
              <p className="label">Who takes bookings</p>
              {settings.team.map((p) => (
                <label key={p.id} className="flex items-center gap-2 py-0.5 text-sm">
                  <input type="checkbox" className="size-4" checked={!s.assignees.length || s.assignees.includes(p.id)}
                    onChange={() => toggleWho(p.id)} /> {p.name}
                </label>
              ))}
            </div>
          )}
        </div>
      </div>
      <div className="mt-6 flex justify-end gap-2">
        <Button variant="subtle" onClick={onClose}>Cancel</Button>
        <Button busy={busy} onClick={save}>Save</Button>
      </div>
    </Modal>
  );
}

function Item({ b, offset, onAct, busy, readOnly, what, solo }) {
  const st = STATUS[b.status];
  const past = new Date(b.ends_at) < new Date();
  return (
    <li className={cx("group flex items-start gap-3 py-3", b.status === "cancelled" && "opacity-60")}>
      <p className="w-16 shrink-0 pt-0.5 text-sm font-semibold tabular-nums text-strong">{timeText(b.starts_at, offset)}</p>
      <div className="min-w-0 flex-1">
        <p className="flex flex-wrap items-center gap-x-2 text-sm">
          {b.lead_id ? <Link to={`/app/leads?lead=${b.lead_id}`} className="font-medium text-strong hover:underline">{b.name || b.phone || "Lead"}</Link>
            : <span className="font-medium text-strong">{b.name || b.phone}</span>}
          <span className={cx("text-xs", b.kind === "callback" ? "text-warm" : "text-brand")}>{b.kind === "callback" ? KIND_LABEL.callback : b.service || what}</span>
          {st && <Chip tone={st[1]}>{st[0]}</Chip>}
        </p>
        <p className="mt-0.5 truncate text-xs text-muted" title={b.note}>
          {[!solo && b.assignee && `With ${b.assignee}`, SOURCE[b.source], b.note].filter(Boolean).join(" · ")}
        </p>
      </div>
      {!readOnly && b.status === "booked" && (
        <div className="flex shrink-0 items-center opacity-100 transition sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100">
          {b.phone && <IconButton label="Call" href={`tel:${b.phone}`}><Phone className="size-4" /></IconButton>}
          {past ? <>
            <IconButton label="Done" busy={busy === `done${b.id}`} onClick={() => onAct(b, "done")}><Check className="size-4" /></IconButton>
            <IconButton label="Didn't come" busy={busy === `no_show${b.id}`} onClick={() => onAct(b, "no_show")}><UserX className="size-4" /></IconButton>
          </> : <IconButton label="Move" onClick={() => onAct(b, "move")}><MoveRight className="size-4" /></IconButton>}
          <IconButton label="Cancel" danger busy={busy === `cancelled${b.id}`} onClick={() => onAct(b, "cancelled")}><Trash2 className="size-4" /></IconButton>
        </div>
      )}
    </li>
  );
}

export default function Calendar() {
  const isClient = useIsClient();
  const { data: settings, setData: setSettings, loading: sLoading, error: sError, reload: reloadSettings } = useApi("/api/bookings/settings", null);
  const [params, setParams] = useUrlState();
  const offset0 = settings?.tz_offset_minutes ?? 330;
  const todayKey0 = dayKey(new Date().toISOString(), offset0);
  const mode = ["month", "week", "list"].includes(params.get("show")) ? params.get("show") : "month";
  const anchor = /^\d{4}-\d{2}-\d{2}$/.test(params.get("d") || "") ? params.get("d") : todayKey0;
  const [rangeStart, rangeDays] = viewRange(mode, anchor);
  const startIso = new Date(dayAt(rangeStart).getTime() - offset0 * 60000).toISOString();
  const { data, loading, error, reload } = useApi(`/api/bookings?start=${encodeURIComponent(startIso)}&days=${rangeDays}`, { bookings: [], blocks: [] });
  const { data: integrations, reload: reloadInteg } = useApi(isClient ? null : "/api/integrations", []);
  const google = integrations.find((i) => i.provider === "google");
  useGoogleReturn(reloadInteg);
  const [opened, setOpened] = useState(null);
  const [feedOpen, setFeedOpen] = useState(false);
  const [booking, setBooking] = useState(false);
  const [moving, setMoving] = useState(null);
  const [showCancelled, setShowCancelled] = useState(false);
  const [busy, setBusy] = useState("");
  useBookingEvents(() => reload());
  const offset = settings?.tz_offset_minutes ?? 330;

  const days = useMemo(() => {
    const out = new Map();
    for (const b of data.bookings) {
      if (b.status === "cancelled" && !showCancelled) continue;
      const k = dayKey(b.starts_at, offset);
      if (!out.has(k)) out.set(k, []);
      out.get(k).push(b);
    }
    return [...out.entries()];
  }, [data.bookings, offset, showCancelled]);
  // Past visits nobody has marked yet: "Done" is also what sends the review request.
  const unmarked = data.bookings.filter((b) => b.kind === "visit" && b.status === "booked" && new Date(b.ends_at) < new Date()).slice(-5).reverse();
  const cancelledCount = data.bookings.filter((b) => b.status === "cancelled").length;
  const todayKey = dayKey(new Date().toISOString(), offset);
  const dayTitle = (k) => {
    const d = new Date(`${k}T00:00:00Z`);
    const diff = Math.round((d - new Date(`${todayKey}T00:00:00Z`)) / 86400000);
    const long = d.toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "short", timeZone: "UTC" });
    return diff === 0 ? `Today · ${long}` : diff === 1 ? `Tomorrow · ${long}` : long;
  };

  const act = async (b, what) => {
    if (what === "move") return setMoving(b);
    if (what === "cancelled" && !window.confirm(`Cancel ${b.name || "this booking"} on ${b.label}?${b.lead_id ? " They'll be told on WhatsApp." : ""}`)) return;
    setBusy(what + b.id);
    try {
      const out = await patch(`/api/bookings/${b.id}`, { status: what });
      toast.success({ done: "Marked done", no_show: "Marked as didn't come", cancelled: out.told === "sent" ? "Cancelled and told them on WhatsApp" : out.told === "drafted" ? "Cancelled. The message to them is waiting on the lead." : "Cancelled" }[what]);
      reload();
    } catch (e) {
      toast.error(e.message);
    } finally {
      setBusy("");
    }
  };
  const copyLink = async () => {
    try { await navigator.clipboard.writeText(settings.page_url); toast.success("Booking page link copied"); } catch { toast(settings.page_url); }
  };

  if (sLoading) return <ListSkeleton />;
  if (sError || !settings) return <LoadError error={sError} what="your calendar" onRetry={reloadSettings} />;
  if (!settings.confirmed) {
    return isClient ? <Empty icon={CalendarDays} title="No calendar yet" text="The team hasn't set its hours yet." />
      : <div className="py-4"><PageHeader title="Calendar" /><SetupHours settings={settings} onSaved={(s) => { setSettings(s); reload(); }} /></div>;
  }
  const done = (out, verb) => {
    toast.success(out.told === "sent" ? `${verb} and confirmed on WhatsApp` : out.told === "drafted" ? `${verb}. The confirmation is waiting on the lead for you to send.` : verb);
    reload();
  };
  return (
    <div>
      <PageHeader icon={CalendarDays} title="Calendar" actions={!isClient && <>
        <IconButton label="Copy your booking page link" onClick={copyLink}><Copy className="size-4" /></IconButton>
        <IconButton label="Show bookings in Google, Apple or Outlook calendar" onClick={() => setFeedOpen(true)}><CalendarPlus className="size-4" /></IconButton>
        <IconButton label="Hours and booking" onClick={() => setParams({ settings: 1 })}><Settings2 className="size-4" /></IconButton>
        <Button onClick={() => setBooking(true)}><Plus className="size-4" /> Book</Button>
      </>} />
      <p className="mb-4 text-sm text-muted">
        {hoursSummary(settings.hours)} · {plural(settings.label_shown)} of {SLOT_TEXT(settings.slot_minutes)}.{" "}
        <a href={settings.page_url} target="_blank" rel="noreferrer" className="underline hover:text-ink">Your booking page</a>
      </p>
      {google?.calendar?.available && google.app_configured && !google.calendar.on && (
        <div className="mb-4 rounded-2xl bg-surface-2/60 px-4"><CalendarRow google={google} reload={reloadInteg} back="/app/calendar" /></div>
      )}
      {!isClient && unmarked.length > 0 && (
        <section aria-labelledby="came-h" className="mb-4 rounded-2xl bg-surface-2/60 px-4 pt-3">
          <h2 id="came-h" className="text-sm font-semibold text-strong">Did they come?</h2>
          <ul className="divide-y divide-line">
            {unmarked.map((b) => (
              <li key={b.id} className="flex items-center gap-2 py-2.5">
                <div className="min-w-0 flex-1 text-sm">
                  <p className="truncate font-medium text-strong">{b.name || b.phone}</p>
                  <p className="text-xs text-muted">{[b.label, b.service].filter(Boolean).join(" · ")}</p>
                </div>
                <Button size="sm" variant="ghost" aria-label={`Yes, ${b.name || b.phone} came`} busy={busy === `done${b.id}`} onClick={() => act(b, "done")}>Yes</Button>
                <Button size="sm" variant="ghost" aria-label={`No, ${b.name || b.phone} didn't come`} busy={busy === `no_show${b.id}`} onClick={() => act(b, "no_show")}>No</Button>
              </li>
            ))}
          </ul>
        </section>
      )}
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="inline-flex rounded-lg bg-surface-2 p-0.5" role="tablist" aria-label="Calendar view">
          {[["month", "Month"], ["week", "Week"], ["list", "List"]].map(([k, l]) => (
            <button key={k} type="button" role="tab" aria-selected={mode === k} onClick={() => setParams({ show: k === "month" ? null : k })}
              className={cx("rounded-md px-3 py-1 text-sm font-medium", mode === k ? "bg-surface text-strong shadow-sm" : "text-muted hover:text-strong")}>{l}</button>
          ))}
        </div>
        {mode !== "list" && (
          <>
            <IconButton label="Earlier" onClick={() => setParams({ d: mode === "week" ? addDays(anchor, -7) : addDays(firstOfMonth(anchor), -1) })}><ChevronLeft className="size-4" /></IconButton>
            <IconButton label="Later" onClick={() => setParams({ d: mode === "week" ? addDays(anchor, 7) : addDays(firstOfMonth(anchor), 32) })}><ChevronRight className="size-4" /></IconButton>
            <Button variant="ghost" size="sm" onClick={() => setParams({ d: null })}>Today</Button>
            <h2 className="ml-1 text-base font-semibold text-strong">
              {mode === "month" ? dayAt(firstOfMonth(anchor)).toLocaleDateString("en-IN", { month: "long", year: "numeric", timeZone: "UTC" })
                : `${dayAt(rangeStart).toLocaleDateString("en-IN", { day: "numeric", month: "short", timeZone: "UTC" })} – ${dayAt(addDays(rangeStart, 6)).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" })}`}
            </h2>
          </>
        )}
      </div>
      {mode !== "list" && !loading && !error ? (() => {
        const byDay = new Map(days);
        return mode === "month"
          ? <MonthGrid anchor={anchor} todayKey={todayKey} byDay={byDay} offset={offset} onOpen={setOpened} onDay={(k) => setParams({ show: "week", d: k })} />
          : <WeekGrid anchor={anchor} todayKey={todayKey} byDay={byDay} offset={offset} onOpen={setOpened} />;
      })() : loading ? <ListSkeleton /> : error ? <LoadError error={error} what="your bookings" onRetry={reload} /> : days.length === 0 ? (
        <Empty icon={CalendarDays} title="Nothing booked yet"
          text="When a lead asks for a visit or a call back on WhatsApp, AIMVA offers your free times and books the one they pick. Share your booking page too."
          action={!isClient && <Button onClick={copyLink}><Copy className="size-4" /> Copy booking page link</Button>} />
      ) : (
        <div className="space-y-6">
          {days.map(([k, items]) => (
            <section key={k}>
              <h3 className={cx("text-xs font-semibold uppercase tracking-wider", k === todayKey ? "text-brand" : "text-muted")}>{dayTitle(k)}</h3>
              <ul className="divide-y divide-line">
                {items.map((b) => <Item key={b.id} b={b} offset={offset} onAct={act} busy={busy} readOnly={isClient}
                  what={settings.label_shown.charAt(0).toUpperCase() + settings.label_shown.slice(1)} solo={settings.team.length <= 1} />)}
              </ul>
            </section>
          ))}
        </div>
      )}
      {cancelledCount > 0 && (
        <button className="mt-6 text-xs text-muted underline hover:text-ink" onClick={() => setShowCancelled((v) => !v)}>
          {showCancelled ? "Hide cancelled" : `Show ${cancelledCount} cancelled`}
        </button>
      )}
      <Modal open={Boolean(opened)} onClose={() => setOpened(null)} title={opened ? dayTitle(dayKey(opened.starts_at, offset)) : ""}>
        {opened && <ul><Item b={opened} offset={offset} onAct={(b, what) => { setOpened(null); act(b, what); }} busy={busy} readOnly={isClient}
          what={settings.label_shown.charAt(0).toUpperCase() + settings.label_shown.slice(1)} solo={settings.team.length <= 1} /></ul>}
      </Modal>
      <FeedDialog open={feedOpen} onClose={() => setFeedOpen(false)} google={google} reload={reloadInteg} />
      <BookDialog open={booking} onClose={() => setBooking(false)} team={settings.team} services={settings.services} onDone={(out) => done(out, "Booked")} />
      <BookDialog open={Boolean(moving)} booking={moving} onClose={() => setMoving(null)} team={settings.team} onDone={(out) => done(out, "Moved")} />
      {params.get("settings") && <SettingsDialog open onClose={() => setParams({ settings: null })} settings={settings} blocks={data.blocks}
        onSaved={(s) => { setSettings(s); reload(); }} reload={reload} />}
    </div>
  );
}
