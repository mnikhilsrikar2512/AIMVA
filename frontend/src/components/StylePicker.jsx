// Looks for new pictures and videos (owner 2026-11-30: "/animation, /cinematic... just like the skills in Claude").
// Typing "/" at the start of a word opens the list; the style button opens the same list for people who'd never type
// "/". The pick shows as a chip in the box and goes with the request. The list comes from the API (app/gen_styles.py).
import { useEffect, useMemo, useState } from "react";
import { Sparkles, X } from "lucide-react";
import { get } from "../lib/api";
import { cx } from "./ui";

const cache = {};
export function useStyles(kind) {
  const [list, setList] = useState(cache[kind] || []);
  useEffect(() => {
    if (!kind || cache[kind]) return undefined;
    let live = true;
    get(`/api/content/styles?kind=${kind}`).then((d) => { cache[kind] = d || []; if (live) setList(cache[kind]); }).catch(() => {});
    return () => { live = false; };
  }, [kind]);
  return list;
}

/** The "/word" being typed right before the caret, or null: {start, end, query}. */
export function slashAt(text, caret) {
  const m = /(^|\s)\/([\w&-]*)$/.exec(text.slice(0, caret));
  return m ? { start: caret - m[2].length - 1, end: caret, query: m[2].toLowerCase() } : null;
}

export function matchStyles(list, query) {
  const q = (query || "").replace(/[\s_-]/g, "");
  if (!q) return list;
  const norm = (s) => s.toLowerCase().replace(/[\s_&-]/g, "");
  const starts = list.filter((s) => norm(s.name).startsWith(q) || s.id.replace(/_/g, "").startsWith(q));
  const rest = list.filter((s) => !starts.includes(s) && (norm(s.name).includes(q) || norm(s.hint).includes(q)));
  return [...starts, ...rest];
}

/** The open list. `active` is the highlighted row (arrow keys move it in the textarea). */
export function StyleMenu({ items, active, onPick, onHover, id }) {
  return (
    <ul id={id} role="listbox" aria-label="Styles" className="absolute inset-x-2 bottom-full z-20 mb-2 max-h-72 overflow-y-auto rounded-xl bg-surface p-1 shadow-xl ring-1 ring-line-strong [scrollbar-width:none]">
      {items.length === 0 && <li className="px-3 py-2 text-sm text-muted">No style with that name.</li>}
      {items.map((s, i) => (
        <li key={s.id} id={`${id}-${s.id}`} role="option" aria-selected={i === active}
          onMouseDown={(e) => { e.preventDefault(); onPick(s); }} onMouseEnter={() => onHover(i)}
          className={cx("flex cursor-pointer items-baseline gap-3 rounded-lg px-3 py-2", i === active && "bg-surface-2")}>
          <span className="text-sm font-medium text-strong">{s.name}</span>
          <span className="truncate text-xs text-muted">{s.hint}</span>
        </li>
      ))}
    </ul>
  );
}

export function StyleChip({ style, onClear }) {
  return (
    <span className="flex items-center gap-1.5 rounded-full bg-brand/10 py-1 pl-2.5 pr-1.5 text-sm font-medium text-brand">
      <Sparkles className="size-3.5" /> {style.name}
      <button type="button" onClick={onClear} aria-label={`Remove the ${style.name} style`} className="rounded-full p-0.5 hover:bg-brand/15"><X className="size-3.5" /></button>
    </span>
  );
}

/** Menu state for one textarea: open by "/" or by the button, filtered by what follows the "/". */
export function useStyleMenu(list) {
  const [slash, setSlash] = useState(null);  // {start, end, query} while typing "/word"
  const [button, setButton] = useState(false);  // opened by the style button
  const [active, setActive] = useState(0);
  const items = useMemo(() => matchStyles(list, slash?.query), [list, slash?.query]);
  useEffect(() => setActive(0), [slash?.query, button]);
  const open = list.length > 0 && (!!slash || button);
  return { open, items, active, setActive, slash, setSlash, button, setButton, close: () => { setSlash(null); setButton(false); } };
}
