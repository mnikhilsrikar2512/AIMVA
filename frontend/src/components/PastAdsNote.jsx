import { useT } from "../lib/i18n";
import { readUiLang, setupCopy } from "../lib/setupCopy";

/** Shown wherever an owner connects Meta: AIMVA reads their past ads (backend app/ad_history.py). Owner, 2026-12-27. */
export function PastAdsNote() {
  useT();  // follow a language change at once
  return <p className="mt-1 text-xs text-muted">{setupCopy(readUiLang()).guide.pastAds}</p>;
}
