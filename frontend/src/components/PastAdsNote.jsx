import { Suspense, lazy } from "react";

// Its words sit with the long sign-up texts, so they load where the note shows, not with the whole page.
const PastAdsText = lazy(() => import("./PastAdsText"));

/** Shown wherever an owner connects Meta: AIMVA reads their past ads (backend app/ad_history.py). Owner, 2026-12-27. */
export function PastAdsNote() {
  return <Suspense fallback={<p className="mt-1 text-xs">&nbsp;</p>}><PastAdsText /></Suspense>;
}
