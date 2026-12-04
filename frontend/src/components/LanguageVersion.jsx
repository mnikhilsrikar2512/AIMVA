// "Make a Telugu, Hindi or Tamil version" of a page or an ad (owner, 2026-12-03). The original stays as it is; the copy
// is a draft in the chosen language, with the same design, audience and pictures.
import { useState } from "react";
import { toast } from "sonner";
import { Button, Field, Modal } from "./ui";
import { post } from "../lib/api";

export const LANGUAGE_CHOICES = [
  ["te-IN", "Telugu"], ["hi-IN", "Hindi"], ["ta-IN", "Tamil"], ["kn-IN", "Kannada"], ["ml-IN", "Malayalam"], ["mr-IN", "Marathi"],
  ["bn-IN", "Bengali"], ["gu-IN", "Gujarati"], ["pa-IN", "Punjabi"], ["od-IN", "Odia"], ["en-IN", "English"],
];

/** `endpoint`: the translate URL; `what`: "page" or "ad"; onDone(newItem) opens the copy. */
export function LanguageVersion({ open, onClose, endpoint, what, onDone }) {
  const [lang, setLang] = useState("te-IN");
  const [busy, setBusy] = useState(false);
  const name = LANGUAGE_CHOICES.find(([k]) => k === lang)?.[1];
  const make = async () => {
    setBusy(true);
    try {
      const out = await post(endpoint, { language: lang });
      toast.success(`${name} version made. Your original ${what} is unchanged.`);
      onDone?.(out);
      onClose();
    } catch (e) { toast.error(e.message); } finally { setBusy(false); }
  };
  return (
    <Modal open={open} onClose={() => !busy && onClose()} title={`Make a language version of this ${what}`}>
      <p className="text-sm text-ink">
        A copy of this {what} with every word in the language you pick. The design{what === "ad" ? ", audience, budget and picture" : " and lead form"} stay the
        same, and the original isn't changed. {what === "ad" ? "Nothing is spent until you launch it." : "It starts as a draft for you to check."}
      </p>
      <Field label="Language" className="mt-4">
        <select className="input" value={lang} onChange={(e) => setLang(e.target.value)} disabled={busy}>
          {LANGUAGE_CHOICES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}
        </select>
      </Field>
      <div className="mt-5 flex justify-end gap-2">
        <Button variant="subtle" onClick={onClose} disabled={busy}>Cancel</Button>
        <Button busy={busy} onClick={make}>{busy ? "Translating…" : `Make the ${name} version`}</Button>
      </div>
    </Modal>
  );
}
