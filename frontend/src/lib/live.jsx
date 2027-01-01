import { createContext, useContext, useEffect, useRef, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { toast } from "sonner";
import { post } from "./api";
import { useIsClient } from "./auth";

/*
 * Live updates over Server-Sent Events (/api/events). Keeps the unseen-lead badge in sync,
 * shows a toast for new leads, and broadcasts a window "aimva:lead" event so open pages refresh.
 * EventSource reconnects on its own; the server re-sends the current unseen count on reconnect.
 */
const LiveContext = createContext({ unseen: 0, connected: false });
export const useLive = () => useContext(LiveContext);

const SOURCE_LABEL = { website: "landing page", meta: "Meta ads", google: "Google ads", linkedin: "LinkedIn ads",
  whatsapp: "WhatsApp", voice: "voice call", manual: "manual entry", booking: "booking page" };
const BASE_TITLE = document.title;
// The tab title names the screen ("Leads · AIMVA", WCAG 2.4.2), with the unread count in front when there is one.
let pageName = "";
let unseenNow = 0;
function applyTitle() {
  const base = pageName ? `${pageName} · AIMVA` : BASE_TITLE;
  document.title = unseenNow ? `(${unseenNow}) ${base}` : base;
}
/** Names the screen in the browser tab while it is open. */
export function usePageTitle(name) {
  useEffect(() => {
    pageName = name || "";
    applyTitle();
    return () => { pageName = ""; applyTitle(); };
  }, [name]);
}

// Subscribe a component to live lead events (refresh lists, counts, timelines).
export function useLeadEvents(handler) {
  const ref = useRef(handler);
  ref.current = handler;
  useEffect(() => {
    const fn = (e) => ref.current(e.detail);
    window.addEventListener("aimva:lead", fn);
    return () => window.removeEventListener("aimva:lead", fn);
  }, []);
}

// Subscribe to live booking changes ({type: "booked" | "moved" | "cancelled", booking}).
export function useBookingEvents(handler) {
  const ref = useRef(handler);
  ref.current = handler;
  useEffect(() => {
    const fn = (e) => ref.current(e.detail);
    window.addEventListener("aimva:booking", fn);
    return () => window.removeEventListener("aimva:booking", fn);
  }, []);
}

// Subscribe to live agent progress ({type: "progress" | "finished", job}).
export function useAgentEvents(handler) {
  const ref = useRef(handler);
  ref.current = handler;
  useEffect(() => {
    const fn = (e) => ref.current(e.detail);
    window.addEventListener("aimva:agent", fn);
    return () => window.removeEventListener("aimva:agent", fn);
  }, []);
}

export function LiveProvider({ children }) {
  const [unseen, setUnseen] = useState(0);
  const [connected, setConnected] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const isClient = useIsClient();  // clients view leads; only the team marks them seen
  const viewOnly = useRef(false);
  viewOnly.current = isClient;
  const onLeadsPage = useRef(false);
  onLeadsPage.current = location.pathname === "/app/leads";
  const path = useRef(location.pathname);
  path.current = location.pathname;

  // Visiting the Leads page marks everything as seen.
  useEffect(() => {
    if (location.pathname === "/app/leads" && !isClient) post("/api/leads/seen").then(() => setUnseen(0)).catch(() => {});
  }, [location.pathname, isClient]);

  useEffect(() => {
    if (typeof EventSource === "undefined") return;
    const es = new EventSource("/api/events", { withCredentials: true });
    es.onopen = () => setConnected(true);
    es.onerror = () => setConnected(false);
    es.addEventListener("hello", (e) => setUnseen(JSON.parse(e.data).unseen));
    es.addEventListener("seen", () => setUnseen(0));
    es.addEventListener("lead", (e) => {
      const d = JSON.parse(e.data);
      window.dispatchEvent(new CustomEvent("aimva:lead", { detail: d }));
      const name = d.lead.name || d.lead.email || d.lead.phone || "Someone";
      const open = () => navigate(`/app/leads?lead=${d.lead.id}`);
      if (d.type === "created") {
        if (onLeadsPage.current) {
          if (!viewOnly.current) post("/api/leads/seen").catch(() => {});
          setUnseen(0);
        } else {
          setUnseen(d.unseen);
        }
        if (d.source === "manual" && onLeadsPage.current) return;  // they just typed it in, and it already says "Lead added"
        toast.success(`New lead: ${name}`, {
          description: `From ${SOURCE_LABEL[d.source] || d.source} · score ${d.lead.score}`,
          action: { label: "View", onClick: open },
          duration: 8000,
        });
      } else if (d.type === "again") {
        toast.success(`${name} is back and asked again`, {
          description: `From ${SOURCE_LABEL[d.source] || d.source}`, action: { label: "View", onClick: open }, duration: 8000 });
      } else if (d.source === "whatsapp") {
        toast(`${name} messaged on WhatsApp`, { action: { label: "Open", onClick: open } });
      }
    });
    es.addEventListener("booking", (e) => {
      const d = JSON.parse(e.data);
      window.dispatchEvent(new CustomEvent("aimva:booking", { detail: d }));
      // A lead booked by themselves (WhatsApp or the booking page): worth a heads-up wherever you are.
      if (d.type === "booked" && ["whatsapp", "page"].includes(d.booking.source)) {
        toast.success(`${d.booking.name || "A lead"} booked ${d.booking.kind === "callback" ? "a call back" : "a time"}`, {
          description: d.booking.label, action: { label: "Open", onClick: () => navigate("/app/calendar") }, duration: 8000 });
      }
    });
    es.addEventListener("agent", (e) => {
      const d = JSON.parse(e.data);
      window.dispatchEvent(new CustomEvent("aimva:agent", { detail: d }));
      // Big jobs announce themselves wherever you are; small ones only show in the activity feed.
      // Not on /start or Pages, where the page being made is already on screen.
      if (d.type === "finished" && d.job.kind === "launch" && !/^\/(start|app\/websites)/.test(path.current)) {
        (d.job.status === "done" ? toast.success : toast.error)(d.job.title, { action: { label: "Open", onClick: () => navigate(d.job.result?.site_id ? `/app/pages?site=${d.job.result.site_id}` : "/app") } });
      }
    });
    // Leaving or reloading the page: let go of the live connection at once. Safari keeps only a few connections per
    // address; a stream still held by the old page made a reload wait over a minute for its scripts (2026-11-29).
    const bye = () => es.close();
    window.addEventListener("pagehide", bye);
    return () => { window.removeEventListener("pagehide", bye); es.close(); };
  }, [navigate]);

  // Show the count in the browser tab too, so it's visible from other tabs.
  useEffect(() => {
    unseenNow = unseen;
    applyTitle();
    return () => { unseenNow = 0; applyTitle(); };
  }, [unseen]);

  return <LiveContext.Provider value={{ unseen, connected }}>{children}</LiveContext.Provider>;
}
