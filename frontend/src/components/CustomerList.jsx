import { useState } from "react";
import { toast } from "sonner";
import { Button, cx } from "./ui";
import { Dropzone } from "./Dropzone";
import { api, del } from "../lib/api";
import { tr } from "../lib/i18n";

/** The owner's own customer list, from Excel or CSV (backend/app/customer_list.py): pick the file, see what is in it, add. */
export function CustomerList({ onDone }) {
  const [file, setFile] = useState(null);
  const [found, setFound] = useState(null);
  const [bought, setBought] = useState(true);
  const [busy, setBusy] = useState(false);
  const send = async (f, save) => {
    const form = new FormData();
    form.append("file", f);
    form.append("bought", bought);
    form.append("save", save);
    setBusy(true);
    try { return await api("/api/leads/import", { method: "POST", form }); } catch (e) { toast.error(e.message); return null; } finally { setBusy(false); }
  };
  const pick = async ([f]) => { if (!f) return; const r = await send(f, false); if (r) { setFile(f); setFound(r); } };
  const add = async () => {
    const r = await send(file, true);
    if (!r) return;
    onDone();
    toast.success(tr("{n} added to your leads", { n: people(r.new) }), { duration: 15000, action: { label: tr("Undo"), onClick: () =>
      del(`/api/leads/import/${r.batch}`).then((x) => { toast.success(tr("{n} removed", { n: people(x.removed) })); onDone(); }).catch((e) => toast.error(e.message)) } });
  };
  if (!found) return (
    <div className="space-y-3">
      <Dropzone onFiles={pick} busy={busy} multiple={false} accept=".xlsx,.csv" label={tr("Choose your Excel or CSV file")} hint={tr("It needs a phone number or email for each person")} />
      <p className="text-sm text-muted">{tr("Nobody gets a message or a call when you add them.")}</p>
    </div>
  );
  const left = [[found.already, "already in your leads"], [found.repeated, "listed twice"], [found.unreachable, "with no phone or email"]].filter(([n]) => n);
  return (
    <div className="space-y-4">
      <div>
        <p className="font-semibold text-strong">{found.new ? tr("{n} to add", { n: people(found.new) }) : tr("Nobody new in this list")}</p>
        {left.length > 0 && <p className="mt-0.5 text-sm text-muted">{tr("Left out:")} {left.map(([n, why]) => `${n} ${tr(why)}`).join(", ")}</p>}
      </div>
      {found.new > 0 && <>
        <ul className="divide-y divide-line rounded-xl border border-line text-sm">
          {found.sample.map((p, i) => <li key={i} className="flex flex-wrap justify-between gap-x-3 px-3 py-2"><span className="text-strong">{p.name || tr("No name")}</span><span className="text-muted">{p.phone || p.email}</span></li>)}
          {found.new > found.sample.length && <li className="px-3 py-2 text-muted">{tr("and {n} more", { n: found.new - found.sample.length })}</li>}
        </ul>
        <div role="radiogroup" aria-label={tr("Who are they?")} className="flex flex-wrap gap-2">
          {[[true, "They bought from me"], [false, "They only asked"]].map(([v, label]) => (
            <button key={label} type="button" role="radio" aria-checked={bought === v} onClick={() => setBought(v)}
              className={cx("min-h-10 rounded-lg border px-3 text-sm", bought === v ? "border-strong bg-surface-2 font-medium text-strong" : "border-line text-ink hover:border-line-strong")}>{tr(label)}</button>
          ))}
        </div>
        <p className="text-sm text-muted">{tr("Nobody gets a message or a call when you add them.")} {tr("Add only people who agreed to hear from you.")}</p>
      </>}
      <div className="flex gap-2">
        {found.new > 0 && <Button onClick={add} busy={busy}>{tr("Add {n}", { n: people(found.new) })}</Button>}
        <Button variant="ghost" onClick={() => { setFound(null); setFile(null); }}>{tr("Choose another file")}</Button>
      </div>
    </div>
  );
}

const people = (n) => `${n.toLocaleString("en-IN")} ${n === 1 ? tr("person") : tr("people")}`;
