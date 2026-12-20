import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Share2 } from "lucide-react";
import { Button, Field, IconButton, Modal } from "./ui";
import { get, post } from "../lib/api";
import { useAction } from "../lib/hooks";

/** Post a picture or video to the business's Facebook page and Instagram, now or later (backend: app/social.py). */
export function PostButton({ url, words = "" }) {
  const [open, setOpen] = useState(false);
  if (!url?.startsWith("/api/files/")) return null;
  return (
    <>
      <IconButton label="Post to Facebook and Instagram" onClick={() => setOpen(true)}><Share2 className="size-4" /></IconButton>
      <PostDialog open={open} onClose={() => setOpen(false)} url={url} words={words} />
    </>
  );
}

const TARGETS = [["instagram", "Instagram"], ["facebook", "Facebook page"]];

export function PostDialog({ open, onClose, url, words }) {
  const [f, setF] = useState({ caption: "", targets: ["instagram", "facebook"], when: "" });
  const [result, setResult] = useState(null);
  const [busy, run] = useAction();
  const webm = /\.webm$/i.test(url || "");
  useEffect(() => {
    if (!open) return;
    setResult(null);
    if (webm) setF((x) => ({ ...x, targets: x.targets.filter((t) => t !== "instagram") })); // Instagram takes MP4/MOV only
    get("/api/social/caption").then(({ hashtags }) => setF((x) => ({ ...x, caption: x.caption || `${words ? words + "\n\n" : ""}${hashtags.join(" ")}`.trim() })))
      .catch(() => {});
  }, [open]); // eslint-disable-line react-hooks/exhaustive-deps
  const toggle = (t) => setF((x) => ({ ...x, targets: x.targets.includes(t) ? x.targets.filter((y) => y !== t) : [...x.targets, t] }));
  const video = /\.(mp4|mov|webm)$/i.test(url || "");
  return (
    <Modal open={open} onClose={onClose} title="Post it">
      <form className="space-y-4" onSubmit={(e) => {
        e.preventDefault();
        run(async () => {
          const p = await post("/api/social/posts", { media_url: url, caption: f.caption, targets: f.targets, post_at: f.when || null });
          if (f.when) { onClose(); return "planned"; }
          // Posting now takes a few seconds; check once so the owner hears how it went.
          await new Promise((ok) => setTimeout(ok, video ? 8000 : 4000));
          const all = await get("/api/social/posts");
          setResult(all.find((x) => x.id === p.id) || p);
          return null;
        }, (out) => (out === "planned" ? "Post planned" : null));
      }}>
        {video ? <video src={url} className="mx-auto max-h-48 rounded-lg" muted playsInline /> : <img src={url} alt="" className="mx-auto max-h-48 rounded-lg" />}
        <Field label="Caption">
          <textarea className="input min-h-24" maxLength={2200} value={f.caption} onChange={(e) => setF({ ...f, caption: e.target.value })} />
        </Field>
        <div className="flex flex-wrap items-center gap-4 text-sm">
          {TARGETS.map(([t, label]) => (
            <label key={t} className="flex items-center gap-2"><input type="checkbox" checked={f.targets.includes(t)} disabled={webm && t === "instagram"} onChange={() => toggle(t)} /> {label}</label>
          ))}
          <label className="flex items-center gap-2 text-muted">Post later
            <input className="input h-9 w-auto text-sm" type="datetime-local" aria-label="Post later (leave empty to post now)" value={f.when} onChange={(e) => setF({ ...f, when: e.target.value })} />
          </label>
        </div>
        {result && (
          <p className={result.status === "posted" ? "text-sm text-brand" : "text-sm text-muted"}>
            {result.status === "posted" ? "Posted." : result.status === "partly" ? `Posted to ${result.done.join(" and ")}. ${result.error}` :
              result.status === "failed" ? result.error : "Still posting. It will show on your page in a minute."}
            {result.error?.includes("Settings") && <> <Link className="font-medium text-brand hover:underline" to="/app/settings?tab=integrations">Open Settings</Link></>}
          </p>
        )}
        {result && result.status !== "failed"
          ? <Button type="button" onClick={onClose}>Done</Button> /* posted or on its way: a second press would post it twice */
          : <Button type="submit" busy={busy} disabled={!f.targets.length}>{f.when ? "Plan post" : result ? "Try again" : "Post now"}</Button>}
      </form>
    </Modal>
  );
}
