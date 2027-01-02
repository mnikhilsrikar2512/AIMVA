import { useEffect, useState } from "react";
import { BellRing, Pencil } from "lucide-react";
import { Button, Field, Modal, cx } from "./ui";
import { tr } from "../lib/i18n";
import { del, get, patch, put } from "../lib/api";
import { parseServerDate } from "../lib/hooks";
import { LOST_WHY } from "../lib/tone";

/** What to show for a lead who is waiting: a follow-up day the owner picked says so. */
export const dueToday = (l) => l.reminder?.due;

/** Asked when a lead is closed: what the sale was worth, or why it was lost. Both can be left empty.
 *  stage "again" is one more sale to a customer, which needs its amount. */
export function CloseLead({ lead, stage, onClose, onDone }) {
  const again = stage === "again";
  const [amount, setAmount] = useState(again ? "" : lead.value || "");
  const [coupons, setCoupons] = useState(lead.coupons || []);
  const [coupon, setCoupon] = useState("");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const won = stage === "won" || again;
  useEffect(() => {  // the list of leads doesn't carry the coupons each one got
    if (won && !lead.coupons) get(`/api/leads/${lead.id}`).then((l) => setCoupons(l.coupons || [])).catch(() => {});
  }, [lead.id, lead.coupons, won]);
  const save = async (e) => {
    e.preventDefault();
    setBusy(true);
    const ok = await onDone(again ? { amount: Number(amount), ...(coupon && { coupon }) } : { stage, ...(coupon && { coupon }), ...(won ? (amount !== "" && { value: Number(amount) }) : (reason && { lost_reason: reason })) });
    setBusy(false);
    if (ok) onClose();
  };
  return (
    <Modal open onClose={onClose} title={tr(again ? "They bought again" : won ? "They bought" : "Why didn't they buy?")}>
      <form className="space-y-4" onSubmit={save}>
        {won ? <>
          <Field label={tr("How much was the sale? (₹)")} hint={tr("Your results use this to show what your ads earned.")}>
            <input className="input" type="number" inputMode="decimal" min={again ? "0.01" : "0"} required={again} step="any" autoFocus value={amount} onChange={(e) => setAmount(e.target.value)} />
          </Field>
          {coupons.length > 0 && (
            <div role="group" aria-label={tr("Did they use a coupon?")}>
              <p className="label">{tr("Did they use a coupon?")}</p>
              <div className="flex flex-wrap gap-2">
                {coupons.map((c) => (
                  <button key={c} type="button" aria-pressed={coupon === c} onClick={() => setCoupon(coupon === c ? "" : c)}
                    className={cx("min-h-10 rounded-lg border px-3 text-sm", coupon === c ? "border-strong bg-surface-2 font-medium text-strong" : "border-line text-ink hover:border-line-strong")}>{c}</button>
                ))}
              </div>
            </div>
          )}
        </> : (
          <div role="radiogroup" aria-label={tr("Why didn't they buy?")} className="flex flex-wrap gap-2">
            {Object.entries(LOST_WHY).map(([k, label]) => (
              <button key={k} type="button" role="radio" aria-checked={reason === k} onClick={() => setReason(reason === k ? "" : k)}
                className={cx("min-h-10 rounded-lg border px-3 text-sm", reason === k ? "border-strong bg-surface-2 font-medium text-strong" : "border-line text-ink hover:border-line-strong")}>{tr(label)}</button>
            ))}
          </div>
        )}
        <Button type="submit" busy={busy}>{tr(again ? "Add this sale" : won ? "Mark as won" : "Mark as lost")}</Button>
      </form>
    </Modal>
  );
}

const inDays = (n) => { const d = new Date(); d.setDate(d.getDate() + n); return [d.getFullYear(), d.getMonth() + 1, d.getDate()].map((x) => String(x).padStart(2, "0")).join("-"); };

/** A day to follow this lead up. That morning the owner is told and the lead goes to the top. */
export function FollowUpDay({ lead, act, busy }) {
  const [open, setOpen] = useState(false);
  const r = lead.reminder;
  const set = async (day) => { if (day && await act("remind", () => put(`/api/leads/${lead.id}/reminder`, { day }), tr("We'll remind you that morning"))) setOpen(false); };
  const day = r && parseServerDate(r.at).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short" });
  return (
    <div className="mt-2 text-sm">
      <div className="flex items-center gap-2">
        <BellRing className={cx("size-4", r?.due ? "text-warm" : "text-muted")} aria-hidden />
        {r ? <>
          <span className="flex-1 text-ink">{r.due ? tr("Follow up today") : <>{tr("Follow up")} <b className="text-strong">{day}</b></>}</span>
          <button type="button" className="text-xs text-muted underline hover:text-ink" onClick={() => setOpen((o) => !o)}>{tr("Change")}</button>
          <button type="button" disabled={busy} className="text-xs text-muted underline hover:text-ink"
            onClick={() => act("remind", () => del(`/api/leads/${lead.id}/reminder`), tr(r.due ? "Done" : "Reminder removed"))}>{tr(r.due ? "Done" : "Remove")}</button>
        </> : <button type="button" aria-expanded={open} className="flex-1 text-left text-muted hover:text-ink" onClick={() => setOpen((o) => !o)}>{tr("Remind me to follow up")}</button>}
      </div>
      {open && (
        <div className="mt-2 flex flex-wrap items-center gap-2 pl-6">
          {[[1, "Tomorrow"], [3, "In 3 days"], [7, "In a week"]].map(([n, label]) => (
            <button key={n} type="button" disabled={busy} onClick={() => set(inDays(n))} className="min-h-9 rounded-lg border border-line px-3 text-sm text-ink hover:border-line-strong">{tr(label)}</button>
          ))}
          <input type="date" aria-label={tr("Pick a day")} className="input h-9 w-40" min={inDays(1)} max={inDays(365)} disabled={busy}
            onChange={(e) => { if (e.target.validity.valid && e.target.value) set(e.target.value); }} />
        </div>
      )}
    </div>
  );
}

/** Correct a name, phone number or email. */
export function EditContact({ lead, act, busy }) {
  const [form, setForm] = useState(null);
  if (!form) return (
    <button type="button" className="inline-flex items-center gap-1.5 text-xs text-muted underline-offset-2 hover:text-ink hover:underline"
      onClick={() => setForm({ name: lead.name, phone: lead.phone, email: lead.email })}>
      <Pencil className="size-3.5" aria-hidden /> {tr(lead.phone ? "Edit contact details" : "Add a phone number to call or WhatsApp this lead")}
    </button>
  );
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const save = async (e) => {
    e.preventDefault();
    const changed = Object.fromEntries(Object.entries(form).filter(([k, v]) => v.trim() !== (lead[k] || "")).map(([k, v]) => [k, v.trim()]));
    if (!Object.keys(changed).length || await act("contact", () => patch(`/api/leads/${lead.id}`, changed), tr("Contact details saved"))) setForm(null);
  };
  return (
    <form onSubmit={save} className="space-y-2 rounded-xl bg-surface-2/60 p-3">
      <Field label={tr("Name")}><input className="input" maxLength={160} value={form.name} onChange={set("name")} /></Field>
      <Field label={tr("Phone")}><input className="input" type="tel" inputMode="tel" maxLength={40} value={form.phone} onChange={set("phone")} /></Field>
      <Field label={tr("Email")}><input className="input" type="email" value={form.email} onChange={set("email")} /></Field>
      <div className="flex gap-2"><Button type="submit" size="sm" busy={busy}>{tr("Save")}</Button><Button size="sm" variant="ghost" onClick={() => setForm(null)}>{tr("Cancel")}</Button></div>
    </form>
  );
}
