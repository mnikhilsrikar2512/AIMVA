// A form on the owner's own website, one AIMVA didn't make: one line of code, pasted once (backend app/web_form.py).
import { useEffect, useState } from "react";
import { Check, Copy, Globe, MessageCircle, X } from "lucide-react";
import { toast } from "sonner";
import { Button, IconButton, Modal } from "./ui";
import { Row } from "./GoogleConnect";
import { del, get, post } from "../lib/api";
import { timeAgo, useAction, useApi } from "../lib/hooks";

const TEXT = {
  new: () => "Already have a website with a form? Its entries can arrive here too.",
  found: (f) => `Almost done. Send a test entry from the form on ${f.site || "your website"}.`,
  connected: (f) => `Entries from ${f.site || "your website"} arrive here. Last one ${timeAgo(f.last_at)}.`,
  off: () => "Stopped. Entries from your website don't arrive here.",
};

/** One row, on Leads and in Settings. */
export default function WebsiteForm() {
  const { data: form, setData, error } = useApi("/api/web-form", null);
  const [open, setOpen] = useState(false);
  const [busy, run] = useAction();
  if (error || !form) return null;
  const on = form.state === "connected";
  return (
    <>
      <Row icon={Globe} title="Form on your own website" text={TEXT[form.state](form)}>
        {form.state === "off" ? <Button size="sm" busy={busy} onClick={() => run(async () => setData(await post("/api/web-form")))}>Start again</Button>
          : on ? <>
            <IconButton label="Show the line of code" onClick={() => setOpen(true)}><Copy className="size-4" /></IconButton>
            <IconButton label="Stop taking entries" busy={busy} onClick={() => confirm("Stop taking entries from your website? The form on your website keeps working.") && run(async () => setData(await del("/api/web-form")))}><X className="size-4" /></IconButton>
          </> : <Button size="sm" aria-label={form.state === "new" ? "Connect your website's form" : undefined} onClick={() => setOpen(true)}>{form.state === "new" ? "Connect" : "Finish"}</Button>}
      </Row>
      <ConnectDialog open={open} onClose={() => setOpen(false)} form={form} onForm={setData} />
    </>
  );
}

function ConnectDialog({ open, onClose, form, onForm }) {
  // While the dialog is open, look for the line and the test entry, so the owner sees it work.
  useEffect(() => {
    if (!open || form.state === "connected") return undefined;
    const t = setInterval(() => get("/api/web-form").then(onForm).catch(() => {}), 4000);
    return () => clearInterval(t);
  }, [open, form.state, onForm]);
  const note = `Please add this line to our website, just before </body> on every page that has a form. It sends a copy of each form entry to AIMVA. The form itself doesn't change.\n\n${form.code}`;
  const copy = async () => { try { await navigator.clipboard.writeText(form.code); toast.success("Copied"); } catch { toast.error("Couldn't copy. Select the line and copy it."); } };
  const steps = [
    { done: form.state !== "new", title: "Add this line to your website", body: (
      <>
        <p className="mt-1 text-sm text-muted">Paste it just before <code className="text-ink">&lt;/body&gt;</code>, or in your website builder's box for custom code.</p>
        <textarea readOnly rows={3} className="input mt-3 w-full break-all font-mono text-xs" value={form.code} onFocus={(e) => e.target.select()} aria-label="Line of code" />
        <div className="mt-2 flex flex-wrap gap-2">
          <Button size="sm" onClick={copy}><Copy className="size-4" /> Copy</Button>
          <a className="btn-ghost btn-sm" href={`https://wa.me/?text=${encodeURIComponent(note)}`} target="_blank" rel="noreferrer"><MessageCircle className="size-4" /> Send to your web person</a>
        </div>
      </>) },
    { done: form.state === "connected", title: "Send a test entry from your form", body: (
      <p className="mt-1 text-sm text-muted">Open your website and fill in the form with your own name and number. {form.state === "found" && `The line is on ${form.site}. `}This changes to a tick when it arrives.</p>) },
  ];
  return (
    <Modal open={open} onClose={onClose} title="Connect your website's form">
      <ol className="space-y-6" aria-live="polite">
        {steps.map((s, i) => (
          <li key={s.title} className="flex gap-3">
            <span className={`grid size-7 shrink-0 place-items-center rounded-full text-sm font-semibold ${s.done ? "bg-brand/15 text-brand" : "text-muted ring-1 ring-line"}`}>
              {s.done ? <Check className="size-4" aria-label="Done" /> : i + 1}
            </span>
            <div className="min-w-0 flex-1"><p className="font-semibold text-strong">{s.title}</p>{s.body}</div>
          </li>
        ))}
      </ol>
      <p className="mt-6 text-xs text-muted">Your form keeps working as it does now. Passwords and card details are never read. AIMVA messages people by itself only if your form asked them; otherwise it writes the message and you send it.</p>
    </Modal>
  );
}
