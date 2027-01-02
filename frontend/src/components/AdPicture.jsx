import { useRef, useState } from "react";
import { toast } from "sonner";
import { ImageIcon, Sparkles, Upload } from "lucide-react";
import { Button, Modal, cx } from "./ui";
import { tr } from "../lib/i18n";
import { api, get, post } from "../lib/api";
import { useAction } from "../lib/hooks";

/** Under the ad: make a picture about its offer, or swap in one of the owner's. AIMVA leaves the picture out when none of
 *  theirs shows the offer (`missing`, from creative.picture_for in backend/app/made.py). */
export function AdPicture({ url, about, missing, brand, onPick }) {
  const [rows, setRows] = useState(null);  // null = closed
  const [busy, run] = useAction();
  const file = useRef(null);
  const open = () => run(async () => {
    const [made, kit] = await Promise.all([get("/api/content/assets?kind=image"), get("/api/brand")]);
    setRows([
      ...made.filter((a) => a.status === "done" && a.url && !a.params?.parent).map((a) => ({ url: a.url, name: a.prompt })),
      ...(kit.images || []).map((b) => ({ url: b.url, name: b.filename })),
    ]);
  });
  const pick = (u) => { setRows(null); onPick(u); };
  const make = () => run(async () => {
    const options = await get("/api/providers/options?kind=image");
    const best = options.find((o) => o.available && !o.free) || options.find((o) => o.available) || options[0];
    const [made] = await post("/api/content/image", {
      prompt: `Photo for an ad about ${about}${brand ? ` at ${brand}` : ""}`,
      provider: best?.ref || "", model: best?.model || "", size: "1:1", count: 1, for_ad: true, use_brand: true,
    });
    pick(made.url);
    if (made.params?.doubt) toast.warning(tr("Check this picture: it may not show “{offer}” well. You can make another or pick one of yours.", { offer: about }), { duration: 12000 });
  });
  const upload = (e) => {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (!f) return;
    run(async () => {
      const form = new FormData();
      form.append("file", f);
      form.append("kind", "image");
      try { pick((await api("/api/brand/assets", { method: "POST", form })).asset.url); } catch (err) { toast.error(err.message); }
    });
  };
  return (
    <div className="mt-3 text-sm">
      {!url && <p className="mb-2 rounded-lg bg-warm-soft p-3 text-ink">{missing
        ? tr("None of your pictures show “{offer}”, so this ad has no picture yet.", { offer: about }) : tr("This ad has no picture yet.")}</p>}
      <div className="flex flex-wrap items-center gap-2">
        {/* Their own pictures come first (owner, 2027-01-02: "the user can work with what they have"); making one costs a picture. */}
        <Button variant={url ? "ghost" : undefined} size="sm" busy={busy && !rows} onClick={open}><ImageIcon className="size-3.5" /> {url ? tr("Change picture") : tr("Pick one of mine")}</Button>
        {!url && about && <Button variant="ghost" size="sm" disabled={busy} onClick={make}><Sparkles className="size-3.5" /> {tr("Make a picture for it")}</Button>}
      </div>
      {!url && about && <p className="mt-2 text-xs text-muted">{tr("Making one uses a picture from your plan.")}</p>}
      <Modal open={!!rows} onClose={() => setRows(null)} title={tr("Pick a picture for this ad")} wide>
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <input ref={file} type="file" accept="image/png,image/jpeg,image/webp" className="hidden" onChange={upload} />
          <Button variant="ghost" size="sm" busy={busy} onClick={() => file.current?.click()}><Upload className="size-3.5" /> {tr("Add a photo")}</Button>
          {about && <Button variant="ghost" size="sm" disabled={busy} onClick={make}><Sparkles className="size-3.5" /> {tr("Make a new picture")}</Button>}
        </div>
        {rows?.length ? (
          <ul className="grid max-h-[60vh] grid-cols-2 gap-3 overflow-y-auto p-1 sm:grid-cols-4">
            {rows.map((r) => (
              <li key={r.url}>
                <button type="button" aria-pressed={r.url === url} onClick={() => pick(r.url)}
                  className={cx("relative block aspect-square w-full overflow-hidden rounded-lg bg-surface-2 ring-1", r.url === url ? "ring-2 ring-brand" : "ring-line hover:ring-line-strong")}>
                  <img src={r.url} alt={r.name || tr("Your photo")} loading="lazy" className="size-full object-cover" />
                  {r.url === url && <span className="absolute bottom-1 left-1 rounded bg-surface px-1.5 py-0.5 text-xs font-medium text-strong">{tr("In use")}</span>}
                </button>
              </li>
            ))}
          </ul>
        ) : <p className="text-muted">{tr("You have no pictures yet. Add a photo or make one.")}</p>}
      </Modal>
    </div>
  );
}
