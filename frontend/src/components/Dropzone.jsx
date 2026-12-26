import { useRef, useState } from "react";
import { Plus, UploadCloud, X } from "lucide-react";
import { Spinner, cx } from "./ui";

/** A drop-or-tap box for brand pictures (logo, product photos). Used by the Brand Kit and the sign-up checklist. */
export function Dropzone({ onFiles, busy, label, hint = "PNG, JPG or WebP · up to 5 MB", compact, multiple = true, accept = "image/png,image/jpeg,image/webp" }) {
  const input = useRef(null);
  const [over, setOver] = useState(false);
  return (
    <button
      type="button"
      onClick={() => input.current?.click()}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); onFiles([...e.dataTransfer.files]); }}
      className={cx(
        "flex w-full cursor-pointer flex-col items-center justify-center gap-1.5 rounded-2xl border-2 border-dashed text-center transition",
        compact ? "h-28" : "h-36",
        over ? "border-brand bg-accent-soft" : "border-line-strong bg-surface-2/50 hover:border-brand/50 hover:bg-accent-soft/50"
      )}
    >
      {busy ? <Spinner className="size-5 text-brand" /> : <UploadCloud className="size-5 text-brand" />}
      <span className="text-sm font-semibold text-strong">{label}</span>
      <span className="text-xs text-muted">{hint}</span>
      <input ref={input} type="file" accept={accept} multiple={multiple} hidden
        onChange={(e) => { onFiles([...e.target.files]); e.target.value = ""; }} />
    </button>
  );
}

/** Sign-up's uploader and what has been uploaded, as one panel: where to add on top, the pictures in their own grid below.
 *  `pending` are files on their way ({key, name, url, error}): shown at once from the device, and kept with the reason if refused. */
export function Uploads({ title, items, pending = [], max, contain, onFiles, onRemove, onDismiss, label, hint, removeLabel, children }) {
  const input = useRef(null);
  const [over, setOver] = useState(false);
  const count = items.length + pending.filter((p) => !p.error).length;
  const left = max - count;
  const any = items.length + pending.length > 0;
  const add = (files) => { if (files.length && left > 0) onFiles([...files].slice(0, left)); };
  const tile = "relative aspect-square overflow-hidden rounded-xl";
  const close = "absolute right-1.5 top-1.5 grid size-8 place-items-center rounded-full bg-surface text-ink shadow-soft hover:text-danger";
  return (
    <section aria-label={title} className="overflow-hidden rounded-2xl bg-surface ring-1 ring-line-strong"
      onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOver(false); }}
      onDrop={(e) => { e.preventDefault(); setOver(false); add(e.dataTransfer.files); }}>
      {left > 0 && (
        <div className="p-3">
          <button type="button" onClick={() => input.current?.click()}
            className={cx("flex w-full items-center gap-3 rounded-xl border-2 border-dashed px-4 text-left transition-colors", any ? "py-3" : "py-6",
              over ? "border-brand bg-accent-soft" : "border-line-strong bg-surface-2/50 hover:border-brand hover:bg-accent-soft/50")}>
            <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full bg-accent-soft text-brand"><UploadCloud className="size-5" /></span>
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-semibold text-strong">{label}</span>
              <span className="block text-xs text-muted">{hint}</span>
            </span>
            <span aria-hidden className="grid size-9 shrink-0 place-items-center rounded-full bg-strong text-white"><Plus className="size-4" /></span>
          </button>
          <input ref={input} type="file" accept="image/png,image/jpeg,image/webp" multiple={max > 1} hidden
            onChange={(e) => { add(e.target.files); e.target.value = ""; }} />
        </div>
      )}
      {any && (
        <div className={cx("px-3 pb-3", left > 0 ? "border-t border-line pt-3" : "pt-3")}>
          <div className="mb-2 flex items-center justify-between text-sm">
            <h2 className="font-semibold text-strong">{title}</h2>
            {max > 1 && <span className="tabular-nums text-muted">{items.length > max ? items.length : `${items.length} / ${max}`}</span>}
          </div>
          <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {items.map((a) => (
              <li key={a.id} className={cx(tile, contain ? "bg-surface p-4 ring-1 ring-inset ring-line-strong" : "bg-surface-2")} style={{ animation: "fade 300ms ease-out" }}>
                <img src={a.url} alt={a.filename} className={cx("h-full w-full", contain ? "object-contain" : "object-cover")} />
                <button type="button" aria-label={`${removeLabel}: ${a.filename}`} onClick={() => onRemove(a)} className={close}><X className="size-4" /></button>
              </li>
            ))}
            {pending.map((p) => (
              <li key={p.key} className={cx(tile, p.error ? "flex flex-col justify-end bg-danger/5 p-2.5 text-xs ring-1 ring-inset ring-danger" : "bg-surface-2")} aria-busy={!p.error}>
                {!p.error && <img src={p.url} alt={p.name} className="h-full w-full object-cover opacity-40" />}
                {p.error ? (
                  <>
                    <p className="truncate font-semibold text-strong">{p.name}</p>
                    <p role="alert" className="text-danger">{p.error}</p>
                    <button type="button" aria-label={`${removeLabel}: ${p.name}`} onClick={() => onDismiss(p)} className={close}><X className="size-4" /></button>
                  </>
                ) : <span className="absolute inset-0 grid place-items-center"><Spinner className="size-6 text-brand" /></span>}
              </li>
            ))}
          </ul>
          {children}
        </div>
      )}
    </section>
  );
}
