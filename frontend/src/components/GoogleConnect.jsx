// The owner's own Google: leads copied to a Sheet in their Drive, and (once switched on) bookings in their Calendar.
// One Google connection per project; each part asks Google only for its own narrow access when it's turned on.
import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { toast } from "sonner";
import { CalendarDays, ExternalLink, FileSpreadsheet, RefreshCw, X } from "lucide-react";
import { Button, IconButton, cx } from "./ui";
import { del, get, patch, post } from "../lib/api";
import { timeAgo, useAction } from "../lib/hooks";
import { projectKey } from "../lib/projects";

/** Opens Google's consent page for one part ("sheets" | "calendar"), coming back to `back` (an /app/... path). */
export async function connectGoogle(want, back = "") {
  const q = new URLSearchParams({ want, ...(back ? { back } : {}) });
  window.location.href = (await get(`/api/integrations/google/connect?${q}`)).url;
}

function Row({ icon: Icon, title, text, warn, children }) {
  return (
    <div className="flex items-center justify-between gap-4 py-4">
      <div className="flex min-w-0 items-start gap-3">
        <Icon className="mt-0.5 size-5 shrink-0 text-warm" aria-hidden />
        <div className="min-w-0">
          <p className="font-semibold text-strong">{title}</p>
          <p className={cx("mt-0.5 text-xs", warn ? "text-warm" : "text-muted")}>{text}</p>
        </div>
      </div>
      <div className="flex shrink-0 items-center gap-1">{children}</div>
    </div>
  );
}

/** Settings and the Leads page. `google` is the /api/integrations row for provider "google". */
export function GoogleCards({ google, reload, back = "" }) {
  const [busy, run] = useAction();
  if (!google) return null;
  const sheets = google.sheets || {};
  const cal = google.calendar || {};
  const configured = google.app_configured;
  const reconnect = google.connected && google.meta?.needs_reconnect;
  const who = google.email ? ` (${google.email})` : "";

  const sheetText = !configured ? "Not available yet." :
    reconnect ? "Google access was removed. Connect again to keep the sheet up to date." :
      sheets.on ? (sheets.url ? `Every lead goes to your sheet${who}${sheets.last_synced_at ? `, updated ${timeAgo(sheets.last_synced_at)}` : ""}.`
        : "Making your sheet. It appears in your Google Drive within a minute.") :
        "A copy of every lead in a Google Sheet in your own Drive. It updates by itself.";
  return (
    <div className="divide-y divide-line">
      <Row icon={FileSpreadsheet} title="Leads in Google Sheets" text={sheetText} warn={reconnect || sheets.problem}>
        {sheets.on && !reconnect ? (
          <>
            {sheets.url && <IconButton label="Open the sheet" href={sheets.url} target="_blank" rel="noreferrer"><ExternalLink className="size-4" /></IconButton>}
            <IconButton label="Update now" busy={busy} onClick={() => run(async () => { await post("/api/integrations/google/sheets/sync"); reload(); }, "Sheet updated")}><RefreshCw className="size-4" /></IconButton>
            <IconButton label="Stop updating the sheet" onClick={() => confirm("Stop copying leads to the sheet? The sheet stays in your Drive as it is.") && run(async () => { await patch("/api/integrations/google/meta", { meta: { sheets_on: false } }); reload(); }, "Sheet updates stopped")}><X className="size-4" /></IconButton>
          </>
        ) : (
          <Button size="sm" busy={busy} disabled={!configured} onClick={() => run(() => connectGoogle("sheets", back))}>
            {reconnect ? "Connect again" : "Connect Google Sheets"}
          </Button>
        )}
      </Row>
      {cal.available && (
        <Row icon={CalendarDays} title="Bookings in Google Calendar"
          text={cal.on ? `Visits and call backs appear in your Google Calendar${who}, in a calendar called Bookings.` : "Every visit AIMVA books shows up in your Google Calendar."}>
          {cal.on ? (
            <IconButton label="Stop adding bookings" onClick={() => run(async () => { await patch("/api/integrations/google/meta", { meta: { calendar_on: false } }); reload(); }, "Calendar updates stopped")}><X className="size-4" /></IconButton>
          ) : (
            <Button size="sm" variant="ghost" busy={busy} disabled={!configured} onClick={() => run(() => connectGoogle("calendar", back))}>Connect</Button>
          )}
        </Row>
      )}
      {google.connected && !google.ads_available && (
        <p className="py-3 text-xs text-muted">
          Connected to Google{who}.{" "}
          <button type="button" className="underline underline-offset-2 hover:text-strong"
            onClick={() => confirm("Disconnect Google? AIMVA stops updating your sheet and calendar. Nothing is deleted in your Google account.") && run(async () => { await del("/api/integrations/google"); reload(); }, "Google disconnected")}>
            Disconnect
          </button>
        </p>
      )}
    </div>
  );
}

/** One nudge, after the project's first lead: offered once, gone for good when dismissed or used. */
export function SheetsNudge({ user, google, leadCount }) {
  const key = projectKey(user, "aimva.sheetsNudge");
  const [hidden, setHidden] = useState(() => { try { return localStorage.getItem(key) === "1"; } catch { return false; } });
  const [busy, run] = useAction();
  useEffect(() => { try { setHidden(localStorage.getItem(key) === "1"); } catch { /* private mode */ } }, [key]);
  if (hidden || !leadCount || !google?.app_configured || google.sheets?.on) return null;
  const hide = () => { setHidden(true); try { localStorage.setItem(key, "1"); } catch { /* private mode */ } };
  return (
    <div className="mb-4 flex items-center gap-3 rounded-2xl bg-surface-2/60 px-4 py-3 text-sm">
      <FileSpreadsheet className="size-5 shrink-0 text-warm" aria-hidden />
      <p className="min-w-0 flex-1 text-ink">Keep a copy of your leads in your own Google Sheet. It updates by itself.</p>
      <Button size="sm" busy={busy} onClick={() => run(() => { hide(); return connectGoogle("sheets", "/app/leads"); })}>Connect</Button>
      <IconButton label="Not now" onClick={hide}><X className="size-4" /></IconButton>
    </div>
  );
}

const BACK_SAYS = {
  connected: { google_sheets: "Google Sheets connected. Your sheet appears in your Drive within a minute.",
    google_calendar: "Google Calendar connected. Bookings will show up there." },
  error: { google_sheets_unticked: "Google didn't give access to the sheet. Connect again and leave the Google Drive box ticked.",
    google_calendar_unticked: "Google didn't give access to the calendar. Connect again and leave the Calendar box ticked." },
};

/** Coming back from Google's page: say once how it went, then tidy the address bar. */
export function useGoogleReturn(onDone) {
  const [params, setParams] = useSearchParams();
  const ok = params.get("connected"), bad = params.get("error");
  useEffect(() => {
    const good = BACK_SAYS.connected[ok], wrong = BACK_SAYS.error[bad];
    if (!good && !wrong) return;
    good ? toast.success(good) : toast.error(wrong);
    onDone?.();
    setParams((p) => { const n = new URLSearchParams(p); n.delete("connected"); n.delete("error"); return n; }, { replace: true });
  }, [ok, bad]);  // eslint-disable-line react-hooks/exhaustive-deps
}
