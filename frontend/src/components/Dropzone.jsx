import { useRef, useState } from "react";
import { UploadCloud } from "lucide-react";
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
