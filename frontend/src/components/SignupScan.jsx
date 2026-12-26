// Sign-up's "what do you already have?" and the scan that follows (owner, 2026-12-26). Each box is scanned only while its
// own thing is really being read, one after the other, and then shows what was in it. Nothing here is a made-up progress.
import { useEffect, useRef, useState } from "react";
import { Check, FileText, Globe, RotateCcw, Share2, X } from "lucide-react";
import { Dropzone } from "./Dropzone";
import { Pill, Services, Swatches, YesNo } from "./SetupFields";
import { cx } from "./ui";
import { del, post } from "../lib/api";

// The sites an owner can add, in the order they are asked. The first ones take a bare name; the rest need the page's link.
export const SOCIALS = [["instagram", "Instagram", "@yourpage"], ["facebook", "Facebook", "facebook.com/yourpage"], ["google", "Google Maps", "maps.app.goo.gl/..."],
  ["youtube", "YouTube", "@yourchannel"], ["linkedin", "LinkedIn", "linkedin.com/company/..."], ["x", "X", "@yourname"], ["threads", "Threads", "@yourname"],
  ["pinterest", "Pinterest", "pinterest.com/yourname"], ["telegram", "Telegram", "t.me/yourname"], ["justdial", "JustDial", "justdial.com/..."]];
const SOCIAL_NAME = Object.fromEntries(SOCIALS.map(([k, n]) => [k, n]));

/** What every read says, merged. The website wins a clash, then the brochure, then the first social page. */
export const factsOf = (r) => {
  const social = Object.keys(r).filter((k) => k !== "website" && k !== "brochure").reverse();
  const f = Object.assign({}, ...[...social, "brochure", "website"].map((k) => r[k]?.facts));
  return f.location_line || !f.address ? f : { ...f, location_line: f.address };
};

/** Reads the website, each social page, then the brochures. `results[kind]` holds what was found, or {error}; `now` is the one being read. */
/** `socials` is {kind: link or name}. */
export function useScan({ link, socials, files, saved }) {
  const key = JSON.stringify([link, socials, files.map((f) => f.id)]);
  const [state, setState] = useState(saved || { key: "", results: {} });
  const [now, setNow] = useState("");
  const alive = useRef(true);
  useEffect(() => { alive.current = true; return () => { alive.current = false; }; }, []);
  const read = async (kind) => {
    setNow(kind);
    let got;
    try { got = await post("/api/start/scan", kind === "website" ? { url: link } : kind === "brochure" ? { reference_ids: files.map((f) => f.id) } : { social: kind, url: socials[kind] }); }
    catch (err) { got = { error: err.message }; }
    if (!alive.current) return;
    setState((s) => ({ ...s, results: { ...s.results, [kind]: got } }));
    setNow("");
  };
  const wanted = [link && "website", ...Object.keys(socials), files.length > 0 && "brochure"].filter(Boolean);
  // One at a time: all are saved on the same project, and each must see what the one before it found.
  const run = async (kinds) => { for (const k of kinds) if (alive.current) await read(k); };
  /** Starts over when what they gave has changed; true when it did. Waits only for the clean start, not for the reading. */
  const begin = async () => {
    if (state.key === key) return false;
    await del("/api/start/scan");
    setState({ key, results: {} });
    run(wanted);
    return true;
  };
  // A tab closed half-way comes back to a box that was never read: carry on from there.
  const resume = useRef(!!saved?.key);
  useEffect(() => {
    if (!resume.current) return;
    resume.current = false;
    if (saved.key === key) run(wanted.filter((k) => !saved.results[k]));
  });  // eslint-disable-line react-hooks/exhaustive-deps
  const results = state.key === key ? state.results : {};
  return { results, now, begin, running: state.key === key && wanted.some((k) => !results[k] || now === k), again: read, save: state };
}

const HAVES = [["website", Globe], ["social", Share2], ["brochure", FileText]];

export function HaveList({ have, setHave, link, setLink, socials, setSocials, files, addFiles, removeFile, reading, missing, t }) {
  const bad = (k) => missing === k && <p id={`need-${k}`} role="alert" className="text-sm text-danger">{t.need[k]}</p>;
  const flag = (k) => ({ "aria-invalid": missing === k || undefined, "aria-describedby": missing === k ? `need-${k}` : undefined });
  return (
    <div>
      <p className="-mt-4 mb-6 text-body-lg text-muted">{t.haveHint}</p>
      <ul className="divide-y divide-line border-y border-line">
        {HAVES.map(([k, Icon]) => (
          <li key={k} className="py-4">
            <div className="flex items-center justify-between gap-3">
              <span className="flex min-w-0 items-center gap-3 text-body-lg font-medium text-strong"><Icon className="size-5 shrink-0 text-muted" aria-hidden />{t.haves[k]}</span>
              <YesNo value={have[k]} onChange={(v) => setHave(k, v)} t={t} label={t.haves[k]} />
            </div>
            {have[k] && (
              <div className={cx("mt-3 space-y-3 sm:ml-8", k !== "social" && "max-w-md")}>
                {k === "website" && <input className="input" value={link} onChange={(e) => setLink(e.target.value)} maxLength={500} autoFocus={!link} placeholder="yourwebsite.com" aria-label={t.haves.website} inputMode="url" autoCapitalize="none" {...flag(k)} />}
                {k === "social" && (
                  <>
                    <div className="flex flex-wrap gap-2" role="group" aria-label={t.haves.social}>
                      {SOCIALS.map(([s, name]) => <Pill key={s} on={s in socials} onClick={() => setSocials(({ [s]: had, ...rest }) => (had === undefined ? { ...rest, [s]: "" } : rest))}>{name}</Pill>)}
                    </div>
                    {SOCIALS.filter(([s]) => s in socials).map(([s, name, hint]) => (
                      <label key={s} className="grid grid-cols-[6rem_1fr] items-center gap-3 text-sm text-muted">{name}
                        <input className="input" value={socials[s]} onChange={(e) => setSocials((x) => ({ ...x, [s]: e.target.value }))} maxLength={500} autoFocus={!socials[s]} placeholder={hint} autoCapitalize="none" autoComplete="off" {...flag(k)} />
                      </label>
                    ))}
                  </>
                )}
                {k === "brochure" && (
                  <>
                    {files.map((f) => (
                      <p key={f.id} className="flex items-center gap-2 text-sm text-ink">
                        <FileText className="size-4 shrink-0" aria-hidden /><span className="min-w-0 truncate">{f.filename}</span>
                        <button type="button" aria-label={`Remove ${f.filename}`} onClick={() => removeFile(f.id)} className="grid size-6 place-items-center rounded-full text-muted hover:text-danger"><X className="size-3.5" /></button>
                      </p>
                    ))}
                    {files.length < 5 && <Dropzone compact busy={reading} label={reading ? t.addingFile : t.addFile} hint="PDF, Word, JPG or PNG" accept=".pdf,.docx,image/png,image/jpeg,image/webp" onFiles={addFiles} />}
                  </>
                )}
                {bad(k)}
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

const Line = ({ w }) => <span className="block h-2 rounded-full bg-line-strong" style={{ width: w }} />;

function Box({ kind, wide, name, state, got, onAgain, t }) {
  // Its facts are listed once, in the form below, where they can be put right.
  const rows = (got?.links || []).map((l) => [l.label, l.url.replace(/^https?:\/\/(www\.)?/, "")]);
  const Icon = kind === "website" ? Globe : kind === "brochure" ? FileText : Share2;
  const social = kind in SOCIAL_NAME;
  return (
    <li className={cx("overflow-hidden rounded-2xl bg-surface ring-1 ring-line", wide && "sm:col-span-2")} aria-busy={state === "reading"}>
      <div className="flex items-center gap-2 border-b border-line bg-surface-2 px-3 py-2 text-sm">
        <Icon className="size-4 shrink-0 text-muted" aria-hidden />
        <span className="min-w-0 flex-1 truncate text-ink">{name}</span>
        <span role="status" className={cx("flex shrink-0 items-center gap-1 text-xs font-medium", { done: "text-success", failed: "text-danger", reading: "text-brand", wait: "text-muted", saved: "text-muted" }[state])}>
          {state === "done" && <Check className="size-3.5" strokeWidth={3} aria-hidden />}{t.scan[state]}
        </span>
      </div>
      {(state === "wait" || state === "reading" || got?.cover || got?.logo) && <div className={cx("relative overflow-hidden", social ? "h-32" : "h-44", state === "wait" && "opacity-50")}>
        {got?.cover && social ? (
          <span className="flex h-full items-center gap-4 px-5" style={{ animation: "fade 400ms ease-out" }}>
            <img src={got.cover} alt="" className="size-20 shrink-0 rounded-full object-cover ring-1 ring-line" />
            <span className="min-w-0"><span className="block truncate text-body-lg font-semibold text-strong">{got.facts.business}</span>
              {got.followers && <span className="block text-sm text-ink">{t.scan.followers}: {got.followers}</span>}{got.posts && <span className="block text-sm text-ink">{t.scan.posts}: {got.posts}</span>}</span>
          </span>
        ) : got?.cover ? <img src={got.cover} alt="" className="h-full w-full object-cover object-[50%_25%]" style={{ animation: "fade 400ms ease-out" }} />
          : got?.logo ? <span className="grid h-full place-items-center p-6" style={{ animation: "fade 400ms ease-out" }}><img src={got.logo} alt="" className="max-h-24 max-w-[70%] object-contain" /></span>
          : <span aria-hidden className="block space-y-3 p-5"><Line w="45%" /><span className="block h-14 rounded-lg bg-surface-2" /><Line w="90%" /><Line w="75%" /><Line w="60%" /></span>}
        {state === "reading" && (
          <span aria-hidden className="absolute inset-x-0 -mt-10 h-10 border-b-2 border-brand bg-gradient-to-b from-transparent to-accent-soft" style={{ animation: "scan 1.8s ease-in-out infinite" }} />
        )}
      </div>}
      {state === "saved" && <p className="px-4 py-3 text-sm text-ink">{t.scan.shut}</p>}
      {state === "done" && social && !got.cover && <p className="px-4 py-3 text-sm text-ink"><span className="font-semibold text-strong">{got.facts.business}</span>{got.followers && ` · ${t.scan.followers}: ${got.followers}`}</p>}
      {state === "failed" && (
        <div className="space-y-2 border-t border-line px-4 py-3 text-sm">
          <p className="text-ink">{got.error}</p>
          <button type="button" className="btn-subtle btn-sm" onClick={onAgain}><RotateCcw className="size-4" /> {t.scan.again}</button>
        </div>
      )}
      {state === "done" && (rows.length > 0 || got.colors.length > 0 || got.pictures > 0 || got.gaps.length > 0) && (
        <div className="border-t border-line px-4 py-3 text-sm">
          <dl className="space-y-1.5">
            {rows.map(([k, v], i) => (
              <div key={k} className="flex gap-3" style={{ animation: `rise 300ms ease-out ${i * 90}ms both` }}>
                <dt className="w-24 shrink-0 text-muted">{k}</dt><dd className="min-w-0 break-words text-ink">{v}</dd>
              </div>
            ))}
          </dl>
          {(got.colors.length > 0 || got.pictures > 0) && (
            <p className="mt-2.5 flex items-center gap-3 text-muted">{got.colors.length > 0 && <Swatches colors={got.colors} />}{got.pictures > 0 && <span>{t.scan.photos}: {got.pictures}</span>}</p>
          )}
          {got.gaps.length > 0 && (
            <div className="mt-3 border-t border-line pt-3">
              <p className="font-medium text-warm">{t.scan.miss}</p>
              <ul className="mt-1 list-disc space-y-1 pl-4 text-ink">{got.gaps.slice(0, 3).map((g) => <li key={g.key}>{g.text}</li>)}</ul>
            </div>
          )}
        </div>
      )}
    </li>
  );
}

export function ScanBoxes({ scan, link, socials, files, t }) {
  const boxes = [link && ["website", link.replace(/^https?:\/\//, "")], ...Object.keys(socials).map((k) => [k, SOCIAL_NAME[k]]),
    files.length > 0 && ["brochure", files.map((f) => f.filename).join(", ")]].filter(Boolean);
  // "Saved" is not "Read": some sites show nothing to a visitor who isn't signed in, and the box says so.
  const stateOf = (k, r = scan.results[k]) => (scan.now === k ? "reading" : !r ? "wait" : r.error ? "failed" : r.read === false ? "saved" : "done");
  return (
    <ul className={cx("grid items-start gap-4", boxes.length > 1 && "sm:grid-cols-2")}>
      {boxes.map(([k, name]) => <Box key={k} kind={k} wide={k === "website" && boxes.length > 1} name={name} state={stateOf(k)} got={scan.now === k ? null : scan.results[k]} onAgain={() => scan.again(k)} t={t} />)}
    </ul>
  );
}

/** What will be used, for the owner to put right. Only what was found is listed: a missing name or area is asked next. */
export function Found({ facts, found, onChange, draft, t }) {
  const max = { business: 120, offer: 200, location_line: 200, phone: 20, price_from: 40 };
  return (
    <section aria-label={t.scanDone}>
      <p className="mb-3 text-sm text-muted">{t.found.hint}</p>
      <div className="divide-y divide-line border-y border-line" style={{ animation: "rise 300ms ease-out" }}>
        {["business", "services", "offer", "location_line", "phone", "price_from"].filter((k) => found[k]?.length).map((k) => (
          <div key={k} className="grid gap-2 py-3 sm:grid-cols-[8rem_1fr] sm:items-center">
            <span className="text-sm text-muted">{t.found[k]}</span>
            {k === "services" ? <Services value={facts.services || []} choices={found.services} onChange={(v) => onChange(k, v)} draft={draft} t={t} />
              : <input className="input" value={facts[k] || ""} maxLength={max[k]} aria-label={t.found[k]} onChange={(e) => onChange(k, e.target.value)} />}
          </div>
        ))}
      </div>
    </section>
  );
}
