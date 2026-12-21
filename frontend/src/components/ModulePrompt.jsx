// Every module starts from one prompt (design.md 5.1): the first visit shows only the prompt, already written from
// the business profile, with one line saying what will come out. Pressing Enter as is works.
import { useEffect, useRef, useState } from "react";
import { ArrowRight, Paperclip, Sparkles } from "lucide-react";
import { get } from "../lib/api";
import { Button, cx } from "./ui";
import { Mascot, stageSize } from "./Mascot";
import { LimitStage, UsageNote, useLimitReached } from "./Usage";
import { ACCEPT_ALL, ACCEPT_IMAGES, AttachmentChips, pastedFiles, useAttachments, useFileDrop } from "./References";
import { StyleChip, StyleMenu, slashAt, useStyleMenu, useStyles } from "./StylePicker";

const AUTO_KEY = "aimva_autorun";
/** Home calls this before opening a module with ?prompt=: that module then runs the sentence without a second press. */
/** Home asked for this: run it on arrival, with any files attached there. */
export function markAutoRun(prompt, refs = []) { try { sessionStorage.setItem(AUTO_KEY, JSON.stringify({ p: prompt, refs })); } catch { /* storage blocked */ } }
function takeAutoRun() {
  try {
    const v = sessionStorage.getItem(AUTO_KEY); sessionStorage.removeItem(AUTO_KEY);
    if (!v) return null;
    try { const o = JSON.parse(v); return typeof o === "object" && o ? o : { p: v, refs: [] }; } catch { return { p: v, refs: [] }; }
  } catch { return null; }
}

/** The pre-written prompt for a module key, unless the page was opened with one (?prompt= from Home or the reveal). */
export function useModulePrompt(key, given) {
  const [state, setState] = useState({ prompt: given || "", line: "", loading: !given });
  useEffect(() => {
    let live = true;
    get(`/api/modules/${key}/prompt`)
      .then((d) => { if (live) setState((s) => ({ prompt: s.prompt || d.prompt || "", line: d.outcome_line || "", loading: false })); })
      .catch(() => { if (live) setState((s) => ({ ...s, loading: false })); });
    return () => { live = false; };
  }, [key]);
  return [state, (prompt) => setState((s) => ({ ...s, prompt }))];
}

/**
 * The empty state of a module. `outcome` says what you'll get. `onSubmit(prompt)` runs it. `secondary` is a quiet
 * second way in (fill in the details yourself). The run button is the screen's one Vivid Cyan action (design.md v3 7.3).
 */
/**
 * `attach`: what the paperclip takes ("all": pictures and documents, "images", or false for none). The files go to
 * onSubmit(prompt, refs) as uploaded reference files ({id, ref, kind, url, filename}): pictures guide what is made,
 * documents brief the AI writer (owner, 2026-11-29: "no upload feature in the input box").
 * `styles`: "image" or "video" adds the look picker ("/" in the box, or the style button); the pick goes to
 * onSubmit(prompt, refs, styleId).
 */
export function ModulePrompt({ moduleKey, given, outcome, submitLabel, onSubmit, busy, secondary, className, disabled: off, note, minH, attach = "all", styles, meter }) {
  // A reached limit (pictures, videos) takes the stage: no asking for work that would only be refused.
  const stopped = useLimitReached(meter) && !busy;
  const disabled = off || stopped;
  const [{ prompt, line, loading }, setPrompt] = useModulePrompt(moduleKey, given);
  // Many files, like any AI chat: pick, drop on the box or paste; each shows at once and can be removed (owner 2026-12-20).
  const files = useAttachments(attach === "images" ? "images" : "all");
  const { refs, uploading } = files;
  const [dropOver, dropHandlers] = useFileDrop(files.add, !!attach && !busy && !loading && !stopped);
  const fileRef = useRef(null);
  const ref = useRef(null);
  const styleList = useStyles(styles);
  const menu = useStyleMenu(styleList);
  const [look, setLook] = useState(null);
  const pickLook = (st) => {
    if (menu.slash) {  // take the typed "/word" out of the sentence
      const { start, end } = menu.slash;
      const next = (prompt.slice(0, start) + prompt.slice(end)).replace(/^\s+/, "").replace(/\s{2,}/g, " ");
      setPrompt(next);
      requestAnimationFrame(() => { const el = ref.current; if (el) { const at = Math.min(start, next.length); el.focus(); el.setSelectionRange(at, at); } });
    } else ref.current?.focus();
    setLook(st); menu.close();
  };
  const typed = (e) => {
    setPrompt(e.target.value);
    menu.setSlash(styles ? slashAt(e.target.value, e.target.selectionStart) : null);
  };
  const menuKeys = (e) => {
    if (!menu.open) return false;
    const n = menu.items.length;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); if (n) menu.setActive((i) => (i + (e.key === "ArrowDown" ? 1 : n - 1)) % n); return true; }
    if ((e.key === "Enter" || e.key === "Tab") && n) { e.preventDefault(); pickLook(menu.items[menu.active]); return true; }
    if (e.key === "Escape") { e.preventDefault(); menu.close(); return true; }
    return false;
  };
  useEffect(() => {  // cursor at the end of the written prompt
    const el = ref.current;
    if (el && !loading) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); }
  }, [loading]);
  // When something finishes making, he is pleased for a moment (owner: "react when the result is shown").
  const [done, setDone] = useState(false);
  const wasBusy = useRef(false);
  useEffect(() => {
    if (wasBusy.current && !busy) { setDone(true); const t = setTimeout(() => setDone(false), 3200); wasBusy.current = false; return () => clearTimeout(t); }
    wasBusy.current = !!busy;
    return undefined;
  }, [busy]);
  const submit = (e) => {
    e?.preventDefault();
    if (prompt.trim() && !busy && !disabled && !uploading) { onSubmit(prompt.trim(), refs, look?.id || null); files.clear(); }
  };
  // Asked from Home: run it straight away instead of asking twice (plan S3). Only the exact sentence Home sent, once.
  // Also waits while the page is still `disabled` (e.g. its engine list is loading): before, the request went out
  // before the page knew which engine to use and failed with "isn't switched on".
  useEffect(() => {
    if (loading || !given || disabled || busy) return;
    const run = takeAutoRun();
    if (run?.p !== given) return;
    onSubmit(given.trim(), run.refs || []);
  }, [loading, disabled]);  // eslint-disable-line react-hooks/exhaustive-deps
  // Chat-style (owner 2026-11-21: "keep this at the bottom, not on the top"): what you'll get sits above, the box is
  // pinned to the bottom of the screen where people expect to type. On phones it clears the bottom tab bar.
  return (
    <form onSubmit={submit} className={cx("mx-auto flex max-w-3xl flex-col", minH || "min-h-[calc(100dvh-8rem)] md:min-h-[calc(100dvh-9.5rem)]", className)}>
      {/* He stands centre stage in the empty space above the box (owner 2026-11-23: "is there any better placement"),
          and shows his work there: a "Making it..." screen while busy, a coin burst when it's done. */}
      {stopped ? <div className="flex flex-1 flex-col items-center justify-center pb-5"><LimitStage meter={meter} /></div> : (
      <div className="flex flex-1 flex-col items-center justify-center gap-3 pb-5 text-center">
        <Mascot stage watch={!busy && !done} mood={busy ? "busy" : done ? "cheer" : "idle"} size={stageSize(200, 130)} />
        <p className="max-w-md text-body-lg leading-relaxed text-ink" role={busy || done ? "status" : undefined}>
          {busy ? "On it…" : done ? "Here it is." : (outcome || line || "Tell me what you want, the way you'd tell a friend.")}
        </p>
        {note && <p role="status" className="text-sm text-warm">{note}</p>}
        {secondary && <div className="text-sm">{secondary}</div>}
      </div>
      )}
      <div {...dropHandlers} className={cx("sticky bottom-2 z-10 rounded-[14px] bg-surface shadow-lg ring-1 ring-field focus-within:ring-2 focus-within:ring-brand md:bottom-4",
        dropOver && "ring-2 ring-brand bg-accent-soft/40")}>
        {menu.open && <StyleMenu id="look-menu" items={menu.items} active={menu.active} onPick={pickLook} onHover={menu.setActive} />}
        <textarea ref={ref} rows={2} className="block max-h-48 w-full resize-none rounded-t-[14px] bg-transparent px-4 py-3.5 text-base text-strong placeholder:text-muted focus:outline-none [field-sizing:content]"
          value={prompt} onChange={typed} maxLength={1000} disabled={busy || loading || stopped} aria-label="What should it make?"
          placeholder={loading ? "" : styles ? "Say what you want, the way you'd tell a friend. Type / for a style." : "Say what you want, the way you'd tell a friend."}
          role={styles ? "combobox" : undefined} aria-autocomplete={styles ? "list" : undefined}
          aria-controls={menu.open ? "look-menu" : undefined} aria-expanded={styles ? menu.open : undefined}
          aria-activedescendant={menu.open && menu.items[menu.active] ? `look-menu-${menu.items[menu.active].id}` : undefined}
          onBlur={() => menu.close()}
          onPaste={(e) => { if (!attach) return; const got = pastedFiles(e); if (got.length) { e.preventDefault(); files.add(got); } }}
          onKeyDown={(e) => { if (menuKeys(e)) return; if (e.key === "Enter" && !e.shiftKey) submit(e); }} />
        {look && <div className="flex px-3 pb-2"><StyleChip style={look} onClear={() => setLook(null)} /></div>}
        <AttachmentChips items={files.items} onRemove={files.remove} className="px-3 pb-2" />
        <div className="flex items-center justify-end gap-3 px-3 pb-3">
          {attach && (
            <>
              <input ref={fileRef} type="file" multiple hidden accept={attach === "images" ? ACCEPT_IMAGES : ACCEPT_ALL}
                onChange={(e) => { files.add([...e.target.files]); e.target.value = ""; }} />
              <Button type="button" variant="ghost" size="sm" disabled={busy || loading || files.full} onClick={() => fileRef.current?.click()}
                title={files.full ? "That's the most files for one message" : attach === "images" ? "Add pictures (or drop or paste them here)" : "Add files: pictures, PDF, Word or text (or drop or paste them here)"} aria-label="Attach files">
                <Paperclip className="size-4" />
              </Button>
            </>
          )}
          {styles && styleList.length > 0 && (
            <Button type="button" variant="ghost" size="sm" disabled={busy || loading} onMouseDown={(e) => e.preventDefault()}
              onClick={() => { menu.setSlash(null); menu.setButton(!menu.button); ref.current?.focus(); }}
              title={styles === "page" ? "Pick how the page moves: smooth scroll, 3D product flip, 3D gallery" : "Pick a style: cinematic, animation, anime and more"} aria-label={styles === "page" ? "Pick how the page moves" : "Pick a style"} aria-expanded={menu.open}>
              <Sparkles className="size-4" />
            </Button>
          )}
          <span className="mr-auto hidden text-xs text-muted sm:block">{uploading ? "Adding your files… · " : attach ? "Drop or paste files · " : ""}Enter to send</span>
          <UsageNote meter={meter} />
          <Button type="submit" variant="accent" busy={busy} disabled={!prompt.trim() || loading || disabled || uploading}>{submitLabel} <ArrowRight className="size-4" /></Button>
        </div>
      </div>
    </form>
  );
}
