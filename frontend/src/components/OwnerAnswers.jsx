import { useState } from "react";
import { MessageCircle, Send } from "lucide-react";
import { Button, cx } from "./ui";
import { tr } from "../lib/i18n";
import { del, post } from "../lib/api";

/** Questions this customer asked that AIMVA had no answer to. The owner fills in the fact; AIMVA sends it in the
 *  customer's language and, when the box is ticked, answers it by itself next time (backend: owner_answers.py). */
export function OpenQuestions({ lead, act, busy }) {
  const { items = [], from_aimva: fromAimva, wa_number: number } = lead.questions || {};
  if (!items.length || lead.opted_out) return null;
  return (
    <section aria-label={tr("Questions for you")} className="mt-4 space-y-4 rounded-xl bg-warm-soft p-4">
      {items.map((q) => <Question key={q.id} q={q} lead={lead} act={act} busy={busy} fromAimva={fromAimva} number={number} />)}
    </section>
  );
}

function Question({ q, lead, act, busy, fromAimva, number }) {
  const [answer, setAnswer] = useState("");
  const [remember, setRemember] = useState(q.general);
  const name = (lead.name || "").split(" ")[0] || tr("This customer");
  const path = `/api/leads/${lead.id}/questions/${q.id}`, key = `question${q.id}`;
  const send = (e) => {
    e.preventDefault();
    const words = answer.trim();
    if (!words) return;
    // Opened straight from the press, or the browser blocks it.
    if (!fromAimva) window.open(`https://wa.me/${number}?text=${encodeURIComponent(words)}`, "_blank", "noopener");
    act(key, () => post(path, { answer: words, remember, own_app: !fromAimva }),
      fromAimva ? tr("Sent to {name}", { name }) : tr("Opened in your WhatsApp and noted here."));
  };
  return (
    <form onSubmit={send}>
      <p className="text-sm text-ink">{tr("{name} asked something AIMVA doesn't know:", { name })}</p>
      <p className="mt-1 break-words text-sm font-semibold text-strong">{q.text}</p>
      <textarea className="input mt-2" rows={2} maxLength={600} value={answer} onChange={(e) => setAnswer(e.target.value)}
        aria-label={tr("Your answer")} placeholder={tr("Type the answer in your own words")} />
      <label className="mt-2 flex min-h-9 items-center gap-2 text-sm text-ink">
        <input type="checkbox" className="size-4" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
        {tr("Use this answer when other customers ask")}
      </label>
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <Button type="submit" size="sm" busy={busy === key} disabled={!answer.trim()}>
          {fromAimva ? <><Send className="size-3.5" /> {tr("Send answer")}</> : <><MessageCircle className="size-3.5" /> {tr("Send from my WhatsApp")}</>}
        </Button>
        <button type="button" disabled={busy === key} className="min-h-9 text-sm text-muted underline underline-offset-2 hover:text-ink"
          onClick={() => act(key, () => del(path))}>{tr("No answer needed")}</button>
      </div>
    </form>
  );
}

/** What the owner has told AIMVA so far, on the WhatsApp page: each answer can be changed or removed. */
export function SavedAnswers({ rows, onSave, busy }) {
  const [edit, setEdit] = useState(null);  // {i, a}
  if (!rows?.length) return null;
  const put = (next) => onSave(next).then((ok) => ok && setEdit(null));
  return (
    <section aria-labelledby="saved-answers" className="border-t border-line pt-4">
      <h3 id="saved-answers" className="text-sm font-semibold text-strong">{tr("Answers you gave AIMVA")}</h3>
      <p className="mt-1 text-xs text-muted">{tr("AIMVA uses these when customers ask. Change one when it is no longer true.")}</p>
      <ul className={cx("mt-2 divide-y divide-line", busy && "opacity-60")}>
        {rows.map((r, i) => (
          <li key={r.q} className="py-3 text-sm">
            <p className="break-words font-medium text-strong">{r.q}</p>
            {edit?.i === i ? (
              <form className="mt-1.5" onSubmit={(e) => { e.preventDefault(); if (edit.a.trim()) put(rows.map((x, j) => (j === i ? { ...x, a: edit.a.trim() } : x))); }}>
                <textarea autoFocus className="input" rows={2} maxLength={600} aria-label={tr("Your answer")} value={edit.a} onChange={(e) => setEdit({ i, a: e.target.value })} />
                <div className="mt-2 flex gap-2">
                  <Button type="submit" size="sm" disabled={busy || !edit.a.trim()}>{tr("Save")}</Button>
                  <Button type="button" size="sm" variant="ghost" onClick={() => setEdit(null)}>{tr("Cancel")}</Button>
                </div>
              </form>
            ) : (
              <>
                <p className="mt-0.5 whitespace-pre-wrap break-words text-ink">{r.a}</p>
                <div className="mt-1 flex gap-4 text-xs">
                  <button type="button" disabled={busy} className="min-h-9 font-medium text-brand hover:underline" onClick={() => setEdit({ i, a: r.a })}>{tr("Change")}</button>
                  <button type="button" disabled={busy} className="min-h-9 text-muted hover:text-danger hover:underline" onClick={() => put(rows.filter((_, j) => j !== i))}>{tr("Remove")}</button>
                </div>
              </>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
