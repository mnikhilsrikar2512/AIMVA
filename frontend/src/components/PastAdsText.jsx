import { useT } from "../lib/i18n";
import { setupCopy } from "../lib/setupCopy";
import { readUiLang } from "../lib/uiLang";

export default function PastAdsText() {
  useT();  // follow a language change at once
  return <p className="mt-1 text-xs text-muted">{setupCopy(readUiLang()).guide.pastAds}</p>;
}
