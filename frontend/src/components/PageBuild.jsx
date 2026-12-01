// Owner 2026-11-30: "agentic build" (watch the page being made) and motion styles / finishes for pages.
// BuildStage: while a new page is being made, a page outline assembles block by block with what AIMVA is doing now;
// once the real page exists it plays in a frame, block by block (server: /api/sites/{id}/preview?build=1), and says
// "built" when done. FinishMotionDialog: the owner changes the page's finish (Glass, Soft...) and motion style.
import { useEffect, useRef, useState } from "react";
import { Check } from "lucide-react";
import { toast } from "sonner";
import { get, patch } from "../lib/api";
import { parseServerDate } from "../lib/hooks";
import { Button, Modal, cx } from "./ui";

const PHASES = [
  [0, "Reading about your business"],
  [7, "Writing the headline and offer"],
  [16, "Choosing pictures and colours"],
  [24, "Laying out the sections"],
  [32, "Adding the lead form"],
  [39, "Checking it on a phone"],
];
// The outline's blocks and when each appears (seconds), so the wait shows the page taking shape.
const BLOCKS = [
  { at: 1, h: "h-6", w: "w-full", kind: "bar" },
  { at: 5, h: "h-24", w: "w-full", kind: "hero" },
  { at: 14, h: "h-16", w: "w-full", kind: "cards" },
  { at: 22, h: "h-14", w: "w-full", kind: "band" },
  { at: 30, h: "h-20", w: "w-2/3 mx-auto", kind: "form" },
];

function useElapsed(startedAt) {
  const [t0] = useState(() => (startedAt ? parseServerDate(startedAt).getTime() : Date.now()));
  const [now, setNow] = useState(Date.now());
  useEffect(() => { const i = setInterval(() => setNow(Date.now()), 500); return () => clearInterval(i); }, []);
  return Math.max(0, (now - t0) / 1000);
}

function Outline({ elapsed }) {
  return (
    <div className="space-y-2 p-3">
      {BLOCKS.map((b) => (
        <div key={b.kind} className={cx(b.h, b.w, "rounded-lg bg-surface-2 transition-all duration-700 ease-out motion-reduce:transition-none",
          elapsed >= b.at ? "translate-y-0 opacity-100" : "translate-y-3 opacity-0")}>
          {b.kind === "hero" && <div className="space-y-2 p-3"><div className="h-3 w-1/2 rounded bg-line-strong/60" /><div className="h-2 w-1/3 rounded bg-line" /><div className="mt-3 h-5 w-24 rounded-full bg-brand/40" /></div>}
          {b.kind === "cards" && <div className="grid h-full grid-cols-3 gap-2 p-2">{[0, 1, 2].map((i) => <div key={i} className="rounded-md bg-surface ring-1 ring-line" />)}</div>}
          {b.kind === "form" && <div className="space-y-1.5 p-3"><div className="h-3 rounded bg-surface ring-1 ring-line" /><div className="h-3 rounded bg-surface ring-1 ring-line" /><div className="h-4 w-20 rounded-full bg-brand/40" /></div>}
        </div>
      ))}
    </div>
  );
}

/** The live build view. `onBuilt` runs once the real page has finished assembling (or straight away if it can't play). */
export function BuildStage({ job, onBuilt }) {
  const elapsed = useElapsed(job?.created_at);
  const siteId = job?.result?.site_id;
  const doneRef = useRef(false);
  const finish = () => { if (!doneRef.current) { doneRef.current = true; onBuilt?.(); } };
  useEffect(() => {
    if (!siteId) return undefined;
    const onMsg = (e) => { if (e.data && e.data.aimva === "built") finish(); };
    window.addEventListener("message", onMsg);
    const t = setTimeout(finish, 9000);  // never hold the owner back if the frame can't say it finished
    return () => { window.removeEventListener("message", onMsg); clearTimeout(t); };
  }, [siteId]);  // eslint-disable-line react-hooks/exhaustive-deps
  const phase = siteId ? "Putting your page together" : [...PHASES].reverse().find(([s]) => elapsed >= s)[1];
  const steps = (job?.steps || []).filter((s) => s.status === "done").slice(-3);
  return (
    <div className="w-full">
      <div className="overflow-hidden rounded-xl bg-surface ring-1 ring-line shadow-sm">
        <div className="flex items-center gap-1.5 border-b border-line px-3 py-2">
          <span className="size-2 rounded-full bg-line-strong" /><span className="size-2 rounded-full bg-line-strong" /><span className="size-2 rounded-full bg-line-strong" />
          <span className="ml-2 truncate text-xs text-muted" aria-live="polite">{phase}…</span>
        </div>
        <div className="h-[340px] sm:h-[420px]">
          {siteId
            ? <iframe title="Your page being built" src={`/api/sites/${siteId}/preview?build=1`} sandbox="allow-scripts" className="h-full w-full border-0" />
            : <Outline elapsed={elapsed} />}
        </div>
      </div>
      {steps.length > 0 && (
        <ul className="mt-3 space-y-1 text-xs text-muted">
          {steps.map((s, i) => <li key={i} className="flex items-center gap-1.5"><Check className="size-3.5 text-brand" /> {s.label}</li>)}
        </ul>
      )}
    </div>
  );
}

function Pick({ items, value, onChange, label }) {
  return (
    <div role="radiogroup" aria-label={label} className="grid gap-1.5 sm:grid-cols-2">
      {items.map((x) => (
        <button key={x.id} type="button" role="radio" aria-checked={value === x.id} onClick={() => onChange(x.id)}
          className={cx("rounded-xl px-3 py-2 text-left ring-1 transition", value === x.id ? "bg-surface-2 ring-strong" : "ring-line hover:bg-surface-2")}>
          <span className="block text-sm font-medium text-strong">{x.name}</span>
          <span className="block text-xs text-muted">{x.hint}</span>
        </button>
      ))}
    </div>
  );
}

/** Change the page's finish and motion. Saved at once (the page's words and layout don't change), with a live preview. */
export function FinishMotionDialog({ site, open, onClose, onSaved }) {
  const [lists, setLists] = useState({ finishes: [], motions: [] });
  const [finish, setFinish] = useState(site.brief?.finish || "clean");
  const [motion, setMotion] = useState(site.brief?.motion || "calm");
  const [busy, setBusy] = useState(false);
  const [v, setV] = useState(0);
  useEffect(() => {
    if (!open || lists.finishes.length) return;
    Promise.all([get("/api/sites/finishes"), get("/api/sites/motion-styles")]).then(([finishes, motions]) => setLists({ finishes, motions })).catch(() => {});
  }, [open]);  // eslint-disable-line react-hooks/exhaustive-deps
  const save = async (change) => {
    setBusy(true);
    try { onSaved(await patch(`/api/sites/${site.id}`, change)); setV((x) => x + 1); } catch (e) { toast.error(e.message); } finally { setBusy(false); }
  };
  return (
    <Modal open={open} onClose={onClose} title="Finish and motion" wide>
      <div className="grid gap-5 lg:grid-cols-[1fr_1.1fr]">
        <div className="space-y-5">
          <div>
            <p className="label">Finish</p>
            <Pick label="Finish" items={lists.finishes} value={finish} onChange={(id) => { setFinish(id); save({ finish: id }); }} />
          </div>
          <div>
            <p className="label">Motion</p>
            <Pick label="Motion" items={lists.motions} value={motion} onChange={(id) => { setMotion(id); save({ motion: id }); }} />
            <p className="mt-2 text-xs text-muted">Motion turns itself off on slow phones and for visitors who ask for less motion, so the page always opens fast.</p>
          </div>
        </div>
        <div className="overflow-hidden rounded-xl ring-1 ring-line">
          <iframe key={v} title="Preview" src={`/api/sites/${site.id}/preview?v=${v}`} sandbox="allow-scripts" className="h-[420px] w-full border-0" />
        </div>
      </div>
      <div className="mt-4 flex justify-end"><Button onClick={onClose} busy={busy}>Done</Button></div>
    </Modal>
  );
}
