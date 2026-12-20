import { useEffect, useRef, useState } from "react";
import { FileText, Paperclip, Trash2, UploadCloud, X } from "lucide-react";
import { toast } from "sonner";
import { Spinner, cx } from "./ui";
import { api, del } from "../lib/api";

export const ACCEPT_IMAGES = "image/png,image/jpeg,image/webp,image/gif";
export const ACCEPT_ALL = `${ACCEPT_IMAGES},application/pdf,.docx,.txt,.md,.csv`;
const MAX_MB = 15;
export const MAX_PROMPT_FILES = 10;  // backend app/routers/references.py MAX_PROMPT_FILES
const AT_ONCE = 3;  // uploads in flight together

/**
 * Files attached to one prompt, the way AI chat apps do it: pick many, drop them on the box or paste them; each shows
 * at once as a chip (a preview for pictures) that fills in when its upload finishes, and can be removed any time.
 * Returns { items, refs, uploading, add(files), remove(key), clear(), full }. `refs` holds only finished uploads
 * ({id, ref, kind, url, filename}); `accept` "images" skips documents with a short note.
 */
export function useAttachments(accept = "all", limit = MAX_PROMPT_FILES) {
  const [items, setItems] = useState([]);  // {key, file?, name, kind, preview, ref?, status: "up" | "done"}
  const live = useRef(true);
  const itemsRef = useRef(items);
  itemsRef.current = items;
  useEffect(() => () => { live.current = false; itemsRef.current.forEach((i) => i.preview?.startsWith("blob:") && URL.revokeObjectURL(i.preview)); }, []);
  const patch = (key, next) => live.current && setItems((all) => all.map((i) => (i.key === key ? { ...i, ...next } : i)));
  const drop = (key) => live.current && setItems((all) => {
    const gone = all.find((i) => i.key === key);
    if (gone?.preview?.startsWith("blob:")) URL.revokeObjectURL(gone.preview);
    return all.filter((i) => i.key !== key);
  });
  const add = (list) => {
    let files = [...(list || [])].filter((f) => f && f.size !== undefined);
    if (!files.length) return;
    const isImage = (f) => /^image\//.test(f.type);
    if (accept === "images") {
      const docs = files.filter((f) => !isImage(f));
      if (docs.length) toast.error(docs.length === 1 ? `${docs[0].name}: only pictures can be used here.` : "Only pictures can be used here, so the other files were left out.");
      files = files.filter(isImage);
    }
    const big = files.filter((f) => f.size > MAX_MB * 1024 * 1024);
    if (big.length) toast.error(big.length === 1 ? `${big[0].name} is over ${MAX_MB} MB.` : `${big.length} files are over ${MAX_MB} MB and were left out.`);
    files = files.filter((f) => f.size <= MAX_MB * 1024 * 1024);
    const now = itemsRef.current;
    const sig = (f) => `${f.name}:${f.size}:${f.lastModified}`;
    const have = new Set(now.map((i) => i.sig));
    files = files.filter((f) => !have.has(sig(f)));  // the same file twice is attached once
    const room = Math.max(0, limit - now.length);
    if (files.length > room) toast.error(`Up to ${limit} files can go with one message${room ? `, so the first ${room} were added` : ""}.`);
    files = files.slice(0, room);
    if (!files.length) return;
    const fresh = files.map((f, n) => ({ key: `${Date.now()}-${n}-${Math.random().toString(36).slice(2, 7)}`, sig: sig(f), file: f,
      name: f.name || "Pasted picture", kind: isImage(f) ? "image" : "document", preview: isImage(f) ? URL.createObjectURL(f) : "", status: "up" }));
    setItems((all) => [...all, ...fresh]);
    const queue = [...fresh];
    const worker = async () => {
      for (let it = queue.shift(); it; it = queue.shift()) {
        const form = new FormData();
        form.append("file", it.file, it.name);
        try {
          const r = await api("/api/references", { method: "POST", form });
          patch(it.key, { ref: r, kind: r.kind, status: "done", file: null });
        } catch (e) {
          toast.error(`${it.name}: ${e.message}`);
          drop(it.key);
        }
      }
    };
    for (let n = 0; n < Math.min(AT_ONCE, fresh.length); n += 1) worker();
  };
  const clear = () => { itemsRef.current.forEach((i) => i.preview?.startsWith("blob:") && URL.revokeObjectURL(i.preview)); setItems([]); };
  return { items, refs: items.filter((i) => i.status === "done").map((i) => i.ref), uploading: items.some((i) => i.status === "up"),
    add, remove: drop, clear, full: items.length >= limit };
}

/** Files from a paste (screenshots, copied pictures), or [] when the paste is only text. */
export function pastedFiles(e) {
  return [...(e.clipboardData?.items || [])].filter((i) => i.kind === "file").map((i) => i.getAsFile()).filter(Boolean);
}

/** Drag files onto an element: returns [over, handlers]. Ignores drags of text or links. */
export function useFileDrop(onFiles, enabled = true) {
  const [over, setOver] = useState(false);
  const depth = useRef(0);
  const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes("Files");
  const handlers = enabled ? {
    onDragEnter: (e) => { if (!hasFiles(e)) return; e.preventDefault(); depth.current += 1; setOver(true); },
    onDragOver: (e) => { if (!hasFiles(e)) return; e.preventDefault(); e.dataTransfer.dropEffect = "copy"; },
    onDragLeave: (e) => { if (!hasFiles(e)) return; depth.current = Math.max(0, depth.current - 1); if (!depth.current) setOver(false); },
    onDrop: (e) => { if (!hasFiles(e)) return; e.preventDefault(); depth.current = 0; setOver(false); onFiles([...e.dataTransfer.files]); },
  } : {};
  return [over, handlers];
}

/** The attached files as a row of chips: picture previews or a document icon, a spinner while uploading, remove. */
export function AttachmentChips({ items, onRemove, className }) {
  if (!items.length) return null;
  return (
    // One swipeable row on phones (ten files would otherwise push the box up the screen), wrapping on wider screens.
    <ul className={cx("flex gap-2 overflow-x-auto [scrollbar-width:none] sm:flex-wrap sm:overflow-visible", className)} aria-label="Attached files">
      {items.map((i) => (
        <li key={i.key} className="group relative flex shrink-0 items-center gap-2 rounded-lg bg-surface-2 py-1 pl-1 pr-2 text-sm text-ink" aria-busy={i.status === "up"}>
          <span className="relative grid size-8 shrink-0 place-items-center overflow-hidden rounded bg-surface">
            {i.kind === "image" && (i.preview || i.ref?.url)
              ? <img src={i.preview || i.ref.url} alt="" className={cx("size-8 object-cover", i.status === "up" && "opacity-50")} />
              : <FileText className="size-4 text-muted" />}
            {i.status === "up" && <span className="absolute inset-0 grid place-items-center"><Spinner className="size-4 text-brand" /></span>}
          </span>
          <span className="max-w-[10rem] truncate">{i.name}</span>
          <button type="button" onClick={() => onRemove(i.key)} aria-label={`Remove ${i.name}`} title="Remove" className="text-muted hover:text-strong"><X className="size-3.5" /></button>
        </li>
      ))}
    </ul>
  );
}

/** Upload one or more reference files. Calls onUploaded(ref) for each success; shows clear errors otherwise. */
export function useReferenceUpload(onUploaded) {
  const [busy, setBusy] = useState(false);
  const upload = async (files) => {
    setBusy(true);
    for (const file of files) {
      if (file.size > MAX_MB * 1024 * 1024) {
        toast.error(`${file.name}: files must be ${MAX_MB} MB or smaller.`);
        continue;
      }
      const form = new FormData();
      form.append("file", file);
      try {
        const r = await api("/api/references", { method: "POST", form });
        onUploaded?.(r);
        toast.success(`${file.name} added${r.kind === "document" ? ` (${r.chars.toLocaleString()} characters read)` : ""}`);
      } catch (e) {
        toast.error(`${file.name}: ${e.message}`);
      }
    }
    setBusy(false);
  };
  return [busy, upload];
}

export function UploadTile({ accept = ACCEPT_ALL, onUploaded, label = "Upload", className }) {
  const input = useRef(null);
  const [busy, upload] = useReferenceUpload(onUploaded);
  return (
    <button type="button" onClick={() => input.current?.click()} disabled={busy} aria-label={label}
      className={cx("grid shrink-0 place-items-center rounded-xl border-2 border-dashed border-line-strong text-xs font-medium text-muted transition hover:border-brand hover:text-brand", className)}>
      {busy ? <Spinner className="size-4" /> : <span className="flex flex-col items-center gap-0.5"><UploadCloud className="size-4" />{label}</span>}
      <input ref={input} type="file" hidden multiple accept={accept} onChange={(e) => { upload([...e.target.files]); e.target.value = ""; }} />
    </button>
  );
}

export function ReferenceDropzone({ accept = ACCEPT_ALL, onUploaded, hint }) {
  const input = useRef(null);
  const [over, setOver] = useState(false);
  const [busy, upload] = useReferenceUpload(onUploaded);
  return (
    <button type="button" onClick={() => input.current?.click()}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); upload([...e.dataTransfer.files]); }}
      className={cx("flex w-full flex-col items-center justify-center gap-1 rounded-2xl border-2 border-dashed px-4 py-5 text-center transition",
        over ? "border-brand bg-accent-soft" : "border-line-strong bg-surface-2/40 hover:border-brand/50")}>
      {busy ? <Spinner className="size-5 text-brand" /> : <Paperclip className="size-5 text-brand" />}
      <span className="text-sm font-semibold text-strong">Drop reference files or click to upload</span>
      <span className="text-xs text-muted">{hint || `Images, PDF, Word (.docx), .txt, .md, .csv · up to ${MAX_MB} MB each`}</span>
      <input ref={input} type="file" hidden multiple accept={accept} onChange={(e) => { upload([...e.target.files]); e.target.value = ""; }} />
    </button>
  );
}

/** Select uploaded documents (PDF/Word/text) to brief the AI writer. value: number[] of reference ids. */
export function DocumentPicker({ docs, value, onChange, onDeleted }) {
  if (!docs.length) return null;
  return (
    <ul className="space-y-1.5">
      {docs.map((d) => {
        const on = value.includes(d.id);
        return (
          <li key={d.id} className={cx("flex items-center gap-3 rounded-xl px-3 py-2 text-sm", on ? "bg-accent-soft/70" : "bg-surface-2/60")}>
            <input type="checkbox" className="size-4 accent-brand" checked={on} aria-label={`Use ${d.filename}`}
              onChange={() => onChange(on ? value.filter((x) => x !== d.id) : value.length < 10 ? [...value, d.id] : value)} />
            <FileText className="size-4 shrink-0 text-muted" />
            <span className="min-w-0 flex-1">
              <span className="block truncate font-medium text-strong">{d.filename}</span>
              <span className="block truncate text-xs text-muted">{d.excerpt}</span>
            </span>
            <button type="button" className="btn-subtle btn-sm" aria-label={`Delete ${d.filename}`}
              onClick={async () => { await del(`/api/references/${d.id}`); onDeleted(d.id); }}><Trash2 className="size-3.5" /></button>
          </li>
        );
      })}
    </ul>
  );
}
