import { useEffect, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { Button } from "../ui";

// Page-view analytics for AIMVA's own public pages only. Off unless VITE_GA_ID is set and the visitor said yes.
// Sends the path only (no query string, no user details). Users never see the vendor's name.
const ID = (import.meta.env.VITE_GA_ID || "").trim();
const KEY = "aimva_analytics";
const PUBLIC = /^\/(tour|pricing|use-cases(\/.*)?|privacy|terms|refund|contact|login|signup)?\/?$/;

let loaded = false;
function load() {
  if (loaded) return;
  loaded = true;
  window.dataLayer = window.dataLayer || [];
  window.gtag = function () { window.dataLayer.push(arguments); };
  window.gtag("js", new Date());
  window.gtag("config", ID, { send_page_view: false, allow_google_signals: false, allow_ad_personalization_signals: false });
  const s = document.createElement("script");
  s.async = true;
  s.src = `https://www.googletagmanager.com/gtag/js?id=${encodeURIComponent(ID)}`;
  document.head.appendChild(s);
}

export default function SiteAnalytics() {
  const { pathname } = useLocation();
  const [choice, setChoice] = useState(() => { try { return localStorage.getItem(KEY) || ""; } catch { return ""; } });
  const isPublic = PUBLIC.test(pathname);

  useEffect(() => {
    if (!ID || choice !== "yes" || !isPublic) return;
    load();
    window.gtag("event", "page_view", { page_path: pathname, page_location: window.location.origin + pathname, page_title: document.title });
  }, [pathname, choice, isPublic]);

  if (!ID || choice || !isPublic) return null;
  const pick = (v) => { try { localStorage.setItem(KEY, v); } catch {} setChoice(v); };
  return (
    <div role="region" aria-label="Cookie choice" className="card fixed inset-x-3 bottom-3 z-50 mx-auto flex max-w-xl flex-wrap items-center gap-3 p-4 shadow-lg">
      <p className="text-body-sm flex-1 min-w-[14rem]">
        We'd like to use analytics cookies to see which pages help people most. Nothing personal is shared.{" "}
        <Link to="/privacy" className="underline">Privacy</Link>
      </p>
      <div className="flex gap-2">
        <Button variant="subtle" size="sm" onClick={() => pick("no")}>No thanks</Button>
        <Button size="sm" onClick={() => pick("yes")}>Allow</Button>
      </div>
    </div>
  );
}
