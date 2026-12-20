// What's used of pictures, videos and call minutes (GET /api/usage), shared by every screen that shows it.
// Account-wide: one owner's projects count together. Refreshed after work that is counted, when a limit stops a
// request, when the window regains focus, and at the moment a limit opens up again.
import { useEffect, useSyncExternalStore } from "react";
import { get } from "./api";

let state = null;
let loading = null;
let timer = null;
const subs = new Set();
const emit = () => subs.forEach((f) => f());

export function refreshUsage() {
  if (loading) return loading;
  loading = get("/api/usage").then((d) => { state = d; schedule(d); emit(); return d; }, () => null).finally(() => { loading = null; });
  return loading;
}

// Look again just after the nearest limit opens up, so a screen that said "more at 4:30 PM" opens at 4:30 PM.
function schedule(d) {
  clearTimeout(timer);
  const soon = (d?.meters || []).filter((m) => m.level === "out" && m.resets_at).map((m) => new Date(m.resets_at).getTime() - Date.now())
    .filter((ms) => ms > 0 && ms < 24 * 3600 * 1000);
  if (soon.length) timer = setTimeout(refreshUsage, Math.min(...soon) + 5000);
}

if (typeof window !== "undefined") {
  let wait;
  window.addEventListener("aimva:usage", (e) => {
    const limit = e.detail?.limit;
    if (limit && state) {  // show the stop at once, then confirm with the server
      state = { ...state, meters: state.meters.map((m) => (m.meter === limit.meter ? { ...m, ...limit, others: m.others } : m)) };
      emit();
    }
    clearTimeout(wait);
    wait = setTimeout(refreshUsage, 600);
  });
  window.addEventListener("focus", () => { if (state) refreshUsage(); });
}

/** The whole usage answer, or null while it loads. */
export function useUsage() {
  const data = useSyncExternalStore((f) => { subs.add(f); return () => subs.delete(f); }, () => state, () => null);
  useEffect(() => { if (!state) refreshUsage(); }, []);
  return data;
}

/** One meter ("images", "videos", "voice_minutes"), or null. */
export function useMeter(meter) {
  const data = useUsage();
  return meter ? data?.meters?.find((m) => m.meter === meter) || null : null;
}
