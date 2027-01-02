// What a call was about, in the owner's language, whatever language the caller spoke (app/call_notes.py).
// The notes lead; the conversation word for word, as it was said, stays one tap away.
import { useState } from "react";
import { cx } from "./ui";
import { tr as tr18 } from "../lib/i18n";
import { useTranslations } from "../lib/translations";

export function callHeadline(c) {
  return c?.notes?.wanted || c?.notes?.outcome || "";
}

export function CallNotes({ notes, transcript = [], compact = false, onWhatsApp }) {
  const [open, setOpen] = useState(false);
  const n = notes || {};
  const details = n.details || [];
  const said = transcript.filter((t) => t && t.text);
  const tr = useTranslations(said.map((t) => t.text), open);
  return (
    <div className={cx("space-y-2", compact ? "text-sm" : "text-body-lg")}>
      {n.wanted && <p className="font-medium text-strong">{n.wanted}</p>}
      {details.length > 0 && (
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          {details.map((d, i) => (
            <div key={`${d.label}-${i}`} className="contents">
              <dt className="text-muted">{d.label}</dt><dd className="min-w-0 break-words text-strong">{d.value}</dd>
            </div>
          ))}
        </dl>
      )}
      {(n.outcome || n.whatsapp || n.next) && (
        <p className="text-ink">
          {[n.outcome, n.whatsapp && tr18(n.whatsapp)].filter(Boolean).join(" ")}{(n.outcome || n.whatsapp) && n.next ? " " : ""}
          {n.next && <span className="font-medium text-strong">Next: {n.next}</span>}
        </p>
      )}
      {n.whatsapp_ready && onWhatsApp && <button type="button" className="text-sm font-medium text-brand hover:underline" onClick={onWhatsApp}>{tr18("Open the WhatsApp message")}</button>}
      {said.length > 0 && (
        <>
          <button type="button" className="text-xs font-medium text-brand hover:underline" aria-expanded={open}
            onClick={() => setOpen((o) => !o)}>
            {open ? "Hide the conversation" : "Show the conversation, word for word"}
          </button>
          {open && (
            <div className="space-y-1 rounded-2xl bg-surface-2/60 p-3 text-xs">
              {said.map((t, i) => (
                <p key={i}><b className="text-brand">{t.role === "agent" ? "Assistant" : "Caller"}:</b> <span className="text-ink">{t.text}</span>
                  {tr[t.text] && <span className="block pl-4 text-muted">{tr[t.text]}</span>}</p>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
