import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import { answered, get } from "./api";

// Load JSON from the API with loading/error state and a reload() handle.
/** One of our own pictures at preview size (480, 640 or 960 wide) instead of the full file. Anything else is left alone. */
export const previewSize = (url, w) => (/^\/api\/files\/[^?]+\.(jpe?g|png|webp)$/i.test(url || "") ? `${url}?w=${w}` : url);

export function useApi(path, initial = null) {
  const [first] = useState(() => answered(path));  // asked while the page opened, and already here
  const [data, setData] = useState(first ?? initial);
  const [loading, setLoading] = useState(!first);
  const [error, setError] = useState(null);
  const loaded = useRef(!!first);
  const skip = useRef(!!first);

  // Spinner only on the first load; later reloads (filters, live updates) swap data in place.
  const reload = useCallback(async () => {
    if (!path) { setLoading(false); return; }
    if (!loaded.current) setLoading(true);
    try {
      setData(await get(path));
      loaded.current = true;
      setError(null);
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [path]);

  useEffect(() => {
    if (skip.current) { skip.current = false; return; }
    reload();
  }, [reload]);

  return { data, setData, loading, error, reload };
}

// Run an async action with busy state and toast on error.
export function useAction() {
  const [busy, setBusy] = useState(false);
  const run = useCallback(async (fn, successMsg) => {
    setBusy(true);
    try {
      const out = await fn();
      const msg = typeof successMsg === "function" ? successMsg(out) : successMsg;
      if (msg) toast.success(msg);
      return out;
    } catch (e) {
      toast.error(e.message || "Something went wrong");
      return undefined;
    } finally {
      setBusy(false);
    }
  }, []);
  return [busy, run];
}

/**
 * Server times are UTC without a zone and with microseconds ("2026-11-06T18:59:21.701117"). Older Safari can't
 * parse more than 3 fraction digits, so trim them and add the Z here, once, for every browser.
 */
export function parseServerDate(iso) {
  if (!iso) return new Date(NaN);
  let s = String(iso).trim().replace(" ", "T").replace(/(\.\d{3})\d+/, "$1");
  if (!/[zZ]|[+-]\d\d:?\d\d$/.test(s)) s += "Z";
  return new Date(s);
}

export const timeAgo = (iso) => {
  const s = (Date.now() - parseServerDate(iso).getTime()) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
};


/** true once a video engine is switched on for this account, false when none is, null while checking. Home and the
 *  Ask box never suggest a video when it's false (layman walkthrough 2026-11-29: the chip led to a dead end). */
export function useVideoOn() {
  const { data, loading } = useApi("/api/providers/options?kind=video", []);
  if (loading) return null;
  return (data || []).some((o) => o.available);
}

/** How many rows of `rowPx` fit in the element's height right now, so a panel shows more on taller screens and never
 *  half a row (owner 2026-12-04: one screen, no scroll, and use the whole screen). */
export function useFit(rowPx, min = 1) {
  const [el, ref] = useState(null);  // a callback ref: the list mounts only once its data has loaded
  const [n, setN] = useState(min);
  useEffect(() => {
    if (!el || typeof ResizeObserver === "undefined") return undefined;
    const ro = new ResizeObserver(() => setN(Math.max(min, Math.floor(el.clientHeight / rowPx))));
    ro.observe(el);
    return () => ro.disconnect();
  }, [el, rowPx, min]);
  return [ref, n];
}

/** True while the media query matches (re-renders when it changes). */
export function useMedia(query) {
  const [on, setOn] = useState(() => typeof window !== "undefined" && window.matchMedia(query).matches);
  useEffect(() => {
    const m = window.matchMedia(query);
    const fn = () => setOn(m.matches);
    m.addEventListener("change", fn);
    return () => m.removeEventListener("change", fn);
  }, [query]);
  return on;
}
