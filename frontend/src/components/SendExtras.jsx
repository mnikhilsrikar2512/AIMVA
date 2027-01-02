import { useRef, useState } from "react";
import { FileText, Globe, Image as ImageIcon, Paperclip, Trash2, Upload, X } from "lucide-react";
import { Button, Field, Modal, Switch } from "./ui";
import { Tooltip } from "./shadcn/tooltip";
import { api, del, patch, post } from "../lib/api";
import { useAction, useApi } from "../lib/hooks";

const ACCEPT = ".pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.txt,.csv,image/png,image/jpeg,image/webp,image/gif,.mp4,.3gp,.mov,.mp3,.m4a,.ogg,.amr";
const size = (n) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`);
const NONE = { files: [], links: [], made: [] };

/** Adds words on their own lines, below what is already typed. */
export const addLine = (text, more) => (text.trim() ? `${text.trimEnd()}\n${more}` : more);

// What a customer sent, kept privately for the owner (backend: app/wa_media.py).
const KEPT = /\n?📎 ([^\n]+)\n(\/api\/files\/\d+\/received\/[0-9a-f]{32}\.\w{2,5})\s*$/;

/** A chat message on one line, without file addresses. */
export const plainLine = (body) => String(body || "").replace(KEPT, " 📎 $1").trim();

function Received({ name, url }) {
  if (/\.(jpg|png|webp|gif)$/.test(url)) return <a href={url} target="_blank" rel="noopener noreferrer" className="mt-1 block"><img src={url} alt={name} loading="lazy" className="max-h-56 rounded-md" /></a>;
  if (/\.(ogg|mp3|m4a)$/.test(url)) return <audio controls preload="none" src={url} aria-label={name} className="mt-1 block h-10 w-60 max-w-full" />;
  return <a href={url} target="_blank" rel="noopener noreferrer" className="block font-medium text-brand underline break-words">📎 {name}</a>;
}

/** A message with its web addresses clickable. A shared file (backend: routers/share.py) shows as its name, a received
 *  photo as the photo, and a voice note as a player under its words. */
export function MessageText({ children }) {
  const text = String(children || "");
  const kept = text.match(KEPT);
  const parts = text.replace(KEPT, "").split(/(📎 .+\nhttps?:\/\/\S+|https?:\/\/[^\s<>"]+)/).map((part, i) => {
    if (i % 2 === 0) return part;
    const [name, url] = part.startsWith("📎") ? part.split("\n") : [part, part];
    return <a key={i} href={url} target="_blank" rel="noopener noreferrer" className="font-medium text-brand underline break-words">{name}</a>;
  });
  return <>{parts}{kept && <Received name={kept[1]} url={kept[2]} />}</>;
}

/** The file waiting to go with the message. */
export function AttachedFile({ file, onRemove }) {
  if (!file) return null;
  return (
    <p className="mb-2 flex items-center gap-2 rounded-md bg-surface-2 px-3 py-1.5 text-sm text-strong">
      <FileText className="size-4 shrink-0 text-muted" aria-hidden /><span className="min-w-0 flex-1 truncate">{file.filename}</span>
      <button type="button" className="shrink-0 text-muted hover:text-ink" onClick={onRemove} aria-label={`Remove ${file.filename}`}><X className="size-4" /></button>
    </p>
  );
}

/**
 * One button for everything an owner sends besides words: files, their website and booking page, and a coupon.
 * `onFile` gets a chosen file. Without it (offers, the owner's own WhatsApp) the file's link goes in the text.
 */
export function SendExtras({ onText, onFile }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Tooltip content="Add a file, coupon or link">
        <button type="button" className="btn-subtle w-9 shrink-0 px-0" aria-label="Add a file, coupon or link" onClick={() => setOpen(true)}><Paperclip className="size-4" /></button>
      </Tooltip>
      <Modal open={open} onClose={() => setOpen(false)} title="Add to your message">
        {open && <Choices onText={(t) => { onText(t); setOpen(false); }} onFile={(f) => { onFile ? onFile(f) : onText(f.text); setOpen(false); }} />}
      </Modal>
    </>
  );
}

function Choices({ onText, onFile }) {
  const { data, setData, reload, loading } = useApi("/api/share", NONE);
  const [busy, run] = useAction();
  const [coupon, setCoupon] = useState(null);
  const input = useRef(null);
  const upload = (file) => file && run(async () => {
    const form = new FormData();
    form.append("file", file, file.name);
    onFile(await api("/api/share", { method: "POST", form }));
  });
  if (coupon) return <Coupon f={coupon} setF={setCoupon} onAdd={onText} />;
  return (
    <div className="space-y-5">
      <div className="grid gap-2 sm:grid-cols-2">
        <Button type="button" busy={busy} onClick={() => input.current?.click()}><Upload className="size-4" /> Choose a file</Button>
        <Button type="button" variant="ghost" onClick={() => setCoupon({ offer: "", code: "", till: "" })}>Make a coupon</Button>
        <input ref={input} type="file" accept={ACCEPT} className="hidden" aria-label="Choose a file" onChange={(e) => { upload(e.target.files?.[0]); e.target.value = ""; }} />
      </div>
      <p className="text-xs text-muted">Brochures, vouchers, price lists, photos, videos or sound, up to 30 MB.</p>
      {data.links.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {data.links.map((l) => (
            <button key={l.url} type="button" className="chip cursor-pointer border-line text-ink hover:border-line-strong" onClick={() => onText(l.url)}><Globe className="size-3.5" aria-hidden /> {l.label}</button>
          ))}
        </div>
      )}
      {data.files.length > 0 && (
        <section aria-labelledby="share-files">
          <h3 id="share-files" className="text-sm font-semibold text-strong">Your files</h3>
          <p className="mt-0.5 text-xs text-muted">Switch one on and AIMVA sends it by itself when a customer asks for it on WhatsApp.</p>
          <ul className="mt-2 max-h-64 divide-y divide-line overflow-y-auto">
            {data.files.map((f) => (
              <li key={f.id} className="flex items-center gap-3 py-2">
                <button type="button" className="min-w-0 flex-1 text-left" onClick={() => onFile(f)}>
                  <span className="block truncate text-sm font-medium text-strong hover:underline">{f.filename}</span>
                  <span className="text-xs text-muted">{size(f.size)}{f.as_link ? " · goes as a link" : ""}</span>
                </button>
                <Switch checked={f.auto} label={`Let AIMVA send ${f.filename} when asked`} disabled={busy}
                  onChange={(auto) => run(async () => {
                    const saved = await patch(`/api/share/${f.id}`, { auto });
                    setData((d) => ({ ...d, files: d.files.map((x) => (x.id === saved.id ? saved : x)) }));
                  })} />
                <button type="button" className="text-muted hover:text-danger" disabled={busy} aria-label={`Delete ${f.filename}`}
                  onClick={() => window.confirm(`Delete ${f.filename}? Its link stops working for customers who already have it.`)
                    && run(async () => { await del(`/api/share/${f.id}`); reload(); }, "Deleted")}><Trash2 className="size-4" /></button>
              </li>
            ))}
          </ul>
        </section>
      )}
      {data.made.length > 0 && (
        <section aria-labelledby="share-made">
          <h3 id="share-made" className="text-sm font-semibold text-strong">Made in AIMVA</h3>
          <div className="mt-2 grid grid-cols-4 gap-2">
            {data.made.map((a) => (
              <button key={a.id} type="button" disabled={busy} className="grid aspect-square place-items-center overflow-hidden rounded-md bg-surface-2 ring-1 ring-line hover:ring-2 hover:ring-brand"
                aria-label={`Add ${a.kind} ${a.id}`} onClick={() => run(async () => onFile(await post(`/api/share/made/${a.id}`)))}>
                {a.kind === "image" ? <img src={a.url} alt="" loading="lazy" className="size-full object-cover" /> : <ImageIcon className="size-5 text-muted" aria-hidden />}
              </button>
            ))}
          </div>
        </section>
      )}
      {loading && <p className="text-xs text-muted">Loading your files…</p>}
    </div>
  );
}

function Coupon({ f, setF, onAdd }) {
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const today = new Date().toLocaleDateString("en-CA");
  const add = (e) => {
    e.preventDefault();
    const till = f.till && new Date(`${f.till}T00:00`).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
    onAdd([`🎁 ${f.offer.trim()}`, f.code.trim() && `Code: ${f.code.replace(/\s+/g, "").toUpperCase()}`, till && `Valid till ${till}`, "Show this message to use it."].filter(Boolean).join("\n"));
  };
  return (
    <form className="space-y-4" onSubmit={(e) => { e.stopPropagation(); add(e); }}>
      <Field label="What they get"><input className="input" autoFocus required maxLength={120} value={f.offer} onChange={set("offer")} placeholder="20% off your first visit" /></Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Code (optional)"><input className="input" maxLength={20} value={f.code} onChange={set("code")} placeholder="WELCOME20" /></Field>
        <Field label="Valid till (optional)"><input className="input" type="date" min={today} value={f.till} onChange={set("till")} /></Field>
      </div>
      <div className="flex gap-2">
        <Button type="submit" disabled={!f.offer.trim()}>Add coupon</Button>
        <button type="button" className="btn-subtle" onClick={() => setF(null)}>Back</button>
      </div>
    </form>
  );
}
