import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { toast } from "sonner";
import { CalendarDays, CalendarOff, Check, Copy, MoveRight, Phone, Plus, Settings2, Trash2, UserX, X } from "lucide-react";
import { Button, Chip, Empty, Field, IconButton, Modal, PageHeader, ListSkeleton, cx } from "../../components/ui";
import { LoadError } from "../../components/LoadError";
import { BookDialog, HoursEditor, KIND_LABEL, dayKey, hoursSummary, local, timeText } from "../../components/Booking";
import { del, patch, post, put } from "../../lib/api";
import { useAction, useApi } from "../../lib/hooks";
import { useUrlState } from "../../lib/nav";
import { useIsClient } from "../../lib/auth";
import { useBookingEvents } from "../../lib/live";

const STATUS = { booked: null, done: ["Done", "green"], no_show: ["Didn't come", "amber"], cancelled: ["Cancelled", "slate"] };
const SOURCE = { whatsapp: "Booked on WhatsApp", page: "Booked on your booking page", app: "Booked by your team", call: "Booked on a call" };
const SLOT_TEXT = (m) => (m < 60 ? `${m} minutes` : m === 60 ? "1 hour" : `${m / 60} hours`);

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
          <select className="input" value={slot} onChange={(e) => setSlot(Number(e.target.value))}>
            {settings.slot_choices.map((m) => <option key={m} value={m}>{SLOT_TEXT(m)}</option>)}
          </select>
        </Field>
        <Button busy={busy} onClick={save}><Check className="size-4" /> These are my hours</Button>
      </div>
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
    label: s.label, callback_by: s.callback_by, assignees: s.assignees,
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
            <select className="input" value={s.slot_minutes} onChange={(e) => set("slot_minutes", Number(e.target.value))}>
              {settings.slot_choices.map((m) => <option key={m} value={m}>{SLOT_TEXT(m)}</option>)}
            </select>
          </Field>
          <Field label="People at the same time" hint="More than 1 for a clinic with several doctors, or tables.">
            <input type="number" min={1} max={50} className="input" value={s.capacity} onChange={(e) => set("capacity", Math.max(1, Number(e.target.value) || 1))} />
          </Field>
          <Field label="Earliest booking">
            <select className="input" value={s.notice_minutes} onChange={(e) => set("notice_minutes", Number(e.target.value))}>
              {[[0, "Any time"], [60, "1 hour from now"], [120, "2 hours from now"], [240, "4 hours from now"], [1440, "Tomorrow onwards"]].map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </Field>
          <Field label="Call backs are made by" hint={s.callback_by === "ai" ? "It calls at the time the lead picked, if your call assistant is on." : "Whoever takes it is reminded 10 minutes before."}>
            <select className="input" value={s.callback_by} onChange={(e) => set("callback_by", e.target.value)}>
              <option value="team">Your team</option>
              <option value="ai">Your AI call assistant</option>
            </select>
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
          <span className={cx("text-xs", b.kind === "callback" ? "text-warm" : "text-brand")}>{b.kind === "callback" ? KIND_LABEL.callback : what}</span>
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
  const { data, loading, error, reload } = useApi("/api/bookings?days=21", { bookings: [], blocks: [] });
  const [params, setParams] = useUrlState();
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
        <IconButton label="Hours and booking" onClick={() => setParams({ settings: 1 })}><Settings2 className="size-4" /></IconButton>
        <Button onClick={() => setBooking(true)}><Plus className="size-4" /> Book</Button>
      </>} />
      <p className="mb-4 text-sm text-muted">
        {hoursSummary(settings.hours)} · {settings.label_shown}s of {SLOT_TEXT(settings.slot_minutes)}.{" "}
        <a href={settings.page_url} target="_blank" rel="noreferrer" className="underline hover:text-ink">Your booking page</a>
      </p>
      {loading ? <ListSkeleton /> : error ? <LoadError error={error} what="your bookings" onRetry={reload} /> : days.length === 0 ? (
        <Empty icon={CalendarDays} title="Nothing booked yet"
          text="When a lead asks for a visit or a call back on WhatsApp, AIMVA offers your free times and books the one they pick. Share your booking page too."
          action={!isClient && <Button onClick={copyLink}><Copy className="size-4" /> Copy booking page link</Button>} />
      ) : (
        <div className="space-y-6">
          {days.map(([k, items]) => (
            <section key={k}>
              <h3 className={cx("text-xs font-semibold uppercase tracking-wider", k === todayKey ? "text-brand" : "text-faint")}>{dayTitle(k)}</h3>
              <ul className="divide-y divide-line">
                {items.map((b) => <Item key={b.id} b={b} offset={offset} onAct={act} busy={busy} readOnly={isClient}
                  what={settings.label_shown.charAt(0).toUpperCase() + settings.label_shown.slice(1)} solo={settings.team.length <= 1} />)}
              </ul>
            </section>
          ))}
        </div>
      )}
      {cancelledCount > 0 && (
        <button className="mt-6 text-xs text-faint underline hover:text-ink" onClick={() => setShowCancelled((v) => !v)}>
          {showCancelled ? "Hide cancelled" : `Show ${cancelledCount} cancelled`}
        </button>
      )}
      <BookDialog open={booking} onClose={() => setBooking(false)} team={settings.team} onDone={(out) => done(out, "Booked")} />
      <BookDialog open={Boolean(moving)} booking={moving} onClose={() => setMoving(null)} team={settings.team} onDone={(out) => done(out, "Moved")} />
      {params.get("settings") && <SettingsDialog open onClose={() => setParams({ settings: null })} settings={settings} blocks={data.blocks}
        onSaved={(s) => { setSettings(s); reload(); }} reload={reload} />}
    </div>
  );
}
