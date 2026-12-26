// Sign-up's "what do you already have?" and the scan that follows (owner, 2026-12-26). It is one box, scanned part by
// part: the line crosses a part only while it is really being read, and then shows what was in it. Nothing here is a made-up progress.
import { useEffect, useRef, useState } from "react";
import { AtSign, Check, FileText, Globe, MapPin, Pencil, Pin, RotateCcw, Send, Share2, Store, X } from "lucide-react";
import { Dropzone } from "./Dropzone";
import { Pill, Services, Swatches, YesNo } from "./SetupFields";
import { cx } from "./ui";
import { Facebook, Instagram, Linkedin, XLogo, Youtube } from "../lib/brandIcons";
import { del, post } from "../lib/api";

// The sites an owner can add, in the order they are asked. The first ones take a bare name; the rest need the page's link.
export const SOCIALS = [["instagram", "Instagram", "@yourpage"], ["facebook", "Facebook", "facebook.com/yourpage"], ["google", "Google Maps", "maps.app.goo.gl/..."],
  ["youtube", "YouTube", "@yourchannel"], ["linkedin", "LinkedIn", "linkedin.com/company/..."], ["x", "X", "@yourname"], ["threads", "Threads", "@yourname"],
  ["pinterest", "Pinterest", "pinterest.com/yourname"], ["telegram", "Telegram", "t.me/yourname"], ["justdial", "JustDial", "justdial.com/..."]];
const SOCIAL_ICON = { instagram: Instagram, facebook: Facebook, google: MapPin, youtube: Youtube, linkedin: Linkedin, x: XLogo, threads: AtSign, pinterest: Pin, telegram: Send, justdial: Store };
export const SOCIAL_NAME = Object.fromEntries(SOCIALS.map(([k, n]) => [k, n]));

/** What every read says, merged. The website wins a clash, then the brochure, then the first social page. */
export const factsOf = (r) => {
  const social = Object.keys(r).filter((k) => k !== "website" && k !== "brochure").reverse();
  const f = Object.assign({}, ...[...social, "brochure", "website"].map((k) => r[k]?.facts));
  return f.location_line || !f.address ? f : { ...f, location_line: f.address };
};

/** Reads the website, each social page, then the brochures. `results[kind]` holds what was found, or {error}; `now` is the one being read. */
/** `socials` is {kind: link or name}. */
/** `clear` replaces sign-up's clean start, for a project that already knows things (pages/app/SomethingNew.jsx). */
export function useScan({ link, socials, files, saved, clear }) {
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
    await (clear ? clear() : del("/api/start/scan"));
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

const FADE = { animation: "fade 400ms ease-out" };
const HAVES = [["website", Globe], ["social", Share2], ["brochure", FileText]];

export function HaveList({ have, setHave, link, setLink, socials, setSocials, files, addFiles, removeFile, reading, missing, t }) {
  const bad = (k) => missing === k && <p id={`need-${k}`} role="alert" className="text-sm text-danger">{t.need[k]}</p>;
  const flag = (k) => ({ "aria-invalid": missing === k || undefined, "aria-describedby": missing === k ? `need-${k}` : undefined });
  return (
    <div>
      <p className="-mt-3 mb-4 text-sm text-muted">{t.haveHint}</p>
      <ul className="space-y-2">
        {HAVES.map(([k, Icon]) => (
          <li key={k} className={cx("rounded-xl bg-surface p-3 transition-shadow", have[k] ? "ring-2 ring-brand" : "ring-1 ring-line-strong")}>
            <div className="flex flex-wrap items-center justify-end gap-x-3 gap-y-2">
              <span className="flex grow basis-40 items-center gap-3 text-body-lg font-medium text-strong"><span aria-hidden className={cx("grid size-9 shrink-0 place-items-center rounded-lg transition-colors", have[k] ? "bg-accent-soft text-brand" : "bg-surface-2 text-muted")}><Icon className="size-5" /></span>{t.haves[k]}</span>
              <YesNo value={have[k]} onChange={(v) => setHave(k, v)} t={t} label={t.haves[k]} />
            </div>
            {have[k] && (
              <div className="mt-3 space-y-2" style={FADE}>
                {k === "website" && <input className="input" value={link} onChange={(e) => setLink(e.target.value)} maxLength={500} autoFocus={!link} placeholder="yourwebsite.com" aria-label={t.haves.website} inputMode="url" autoCapitalize="none" {...flag(k)} />}
                {k === "social" && (
                  <>
                    <div className="flex flex-wrap gap-2" role="group" aria-label={t.haves.social}>
                      {SOCIALS.map(([s, name]) => { const Icon = SOCIAL_ICON[s]; return <Pill key={s} on={s in socials} onClick={() => setSocials(({ [s]: had, ...rest }) => (had === undefined ? { ...rest, [s]: "" } : rest))}>{!(s in socials) && <Icon className="size-4 text-muted" aria-hidden />}{name}</Pill>; })}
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
const TINT = { done: "text-success", failed: "text-danger", reading: "text-brand", wait: "text-muted", saved: "text-muted" };

/** One thing they gave, as a part of the one box. The scan line crosses only the part being read, so it travels down the box. */
function Part({ kind, name, state, got, onAgain, brief, t }) {
  const site = kind === "website";
  const Icon = site ? Globe : kind === "brochure" ? FileText : SOCIAL_ICON[kind] || Share2;
  // Its facts are listed once, in the form below, where they can be put right.
  const links = (got?.links || []).map((l) => [l.label, l.url.replace(/^https?:\/\/(www\.)?/, "")]);
  const counts = [got?.followers && `${t.scan.followers}: ${got.followers}`, got?.posts && `${t.scan.posts}: ${got.posts}`, got?.pictures > 0 && `${t.scan.photos}: ${got.pictures}`].filter(Boolean).join(" · ");
  const words = { failed: got?.error, saved: t.scan.shut, done: [!site && kind !== "brochure" && got?.facts?.business, counts].filter(Boolean).join(" · ") }[state];
  const picture = got?.cover || got?.logo;
  return (
    <li className={cx("relative overflow-hidden", state === "wait" && "opacity-60")} aria-busy={state === "reading"}>
      <div className="flex items-center gap-3 px-4 py-2.5">
        {!site && picture ? <img src={picture} alt="" className={cx("size-10 shrink-0 object-cover ring-1 ring-line", kind === "brochure" ? "rounded-lg" : "rounded-full")} style={FADE} />
          : <span className={cx("grid shrink-0 place-items-center text-muted", site ? "size-5" : "size-10 rounded-full bg-surface-2")}><Icon className="size-5" aria-hidden /></span>}
        <span className="min-w-0 flex-1 text-sm">
          <span className="block truncate font-medium text-strong">{name}</span>
          {words ? <span className="block text-ink" style={FADE}>{words}</span> : !site && state !== "done" && <span aria-hidden className="mt-1.5 block"><Line w="55%" /></span>}
          {state === "failed" && <button type="button" className="btn-subtle btn-sm -ml-3 mt-1" onClick={onAgain}><RotateCcw className="size-4" /> {t.scan.again}</button>}
        </span>
        <span role="status" className={cx("flex shrink-0 items-center gap-1 text-xs font-medium", TINT[state])}>
          {state === "done" && <Check className="size-3.5" strokeWidth={3} aria-hidden />}{t.scan[state]}
        </span>
      </div>
      {site && (picture || state === "wait" || state === "reading") && (
        <div className={cx("overflow-hidden border-t border-line transition-[height] duration-500", brief ? "h-24" : "h-44")}>
          {got?.cover ? <img src={got.cover} alt="" className="h-full w-full object-cover object-[50%_25%]" style={FADE} />
            : got?.logo ? <span className="grid h-full place-items-center p-6" style={FADE}><img src={got.logo} alt="" className="max-h-24 max-w-[70%] object-contain" /></span>
            : <span aria-hidden className="block space-y-3 p-5"><Line w="45%" /><span className="block h-14 rounded-lg bg-surface-2" /><Line w="90%" /><Line w="75%" /><Line w="60%" /></span>}
        </div>
      )}
      {site && state === "done" && (links.length > 0 || got.colors.length > 0 || got.gaps.length > 0) && (
        <div className="space-y-2 border-t border-line px-4 py-3 text-sm">
          {links.length > 0 && (
            <dl className="space-y-1.5">
              {links.map(([k, v]) => <div key={k} className="flex gap-3"><dt className="w-24 shrink-0 text-muted">{k}</dt><dd className="min-w-0 break-words text-ink">{v}</dd></div>)}
            </dl>
          )}
          {got.colors.length > 0 && <Swatches colors={got.colors} />}
          {got.gaps.length > 0 && (
            <div className="rounded-xl bg-warm-soft p-3">
              <p className="font-medium text-warm">{t.scan.miss}</p>
              <ul className="mt-1 list-disc space-y-1 pl-4 text-ink">{got.gaps.slice(0, 3).map((g) => <li key={g.key}>{g.text}</li>)}</ul>
            </div>
          )}
        </div>
      )}
      {state === "reading" && (
        <span aria-hidden className="pointer-events-none absolute inset-x-0 -mt-10 h-10 border-b-2 border-brand bg-gradient-to-b from-transparent to-accent-soft mix-blend-multiply" style={{ animation: "scan 1.8s ease-in-out infinite" }} />
      )}
    </li>
  );
}

/** Everything they gave, in one box (owner, 2026-12-26). */
export function ScanBox({ scan, link, socials, files, t }) {
  const parts = [link && ["website", link.replace(/^https?:\/\//, "")], ...Object.keys(socials).map((k) => [k, SOCIAL_NAME[k]]),
    files.length > 0 && ["brochure", files.map((f) => f.filename).join(", ")]].filter(Boolean);
  // "Saved" is not "Read": some sites show nothing to a visitor who isn't signed in, and the box says so.
  const stateOf = (k, r = scan.results[k]) => (scan.now === k ? "reading" : !r ? "wait" : r.error ? "failed" : r.read === false ? "saved" : "done");
  return (
    <ul className="divide-y divide-line overflow-hidden rounded-2xl bg-surface ring-1 ring-line">
      {parts.map(([k, name]) => <Part key={k} brief={!scan.running} kind={k} name={name} state={stateOf(k)} got={scan.now === k ? null : scan.results[k]} onAgain={() => scan.again(k)} t={t} />)}
    </ul>
  );
}

/** What will be used, for the owner to put right. Only what was found is listed: a missing name or area is asked next. */
export function Found({ facts, found, onChange, draft, t }) {
  const max = { business: 120, offer: 200, location_line: 200, phone: 20, price_from: 40 };
  return (
    <section aria-label={t.scanDone}>
      <p className="mb-2 text-sm text-muted">{t.found.hint}</p>
      <div className="divide-y divide-line overflow-hidden rounded-2xl bg-surface ring-1 ring-line-strong" style={{ animation: "rise 300ms ease-out" }}>
        {["business", "services", "offer", "location_line", "phone", "price_from"].filter((k) => found[k]?.length).map((k) => (
          <div key={k} className={cx("grid gap-x-3 px-4 sm:grid-cols-[7rem_1fr] sm:items-center", k === "services" ? "gap-y-1.5 py-3" : "py-1")}>
            <span className="text-sm text-muted">{t.found[k]}</span>
            {k === "services" ? <Services value={facts.services || []} choices={found.services} onChange={(v) => onChange(k, v)} draft={draft} t={t} />
              : (
                <span className="relative block">
                  <input className="input peer !px-0 !pr-8 font-medium not-focus:!shadow-none not-focus:!ring-0 focus:!px-3" value={facts[k] || ""} maxLength={max[k]} aria-label={t.found[k]} onChange={(e) => onChange(k, e.target.value)} />
                  <Pencil className="pointer-events-none absolute right-1 top-1/2 size-4 -translate-y-1/2 text-muted peer-focus:hidden" aria-hidden />
                </span>
              )}
          </div>
        ))}
      </div>
    </section>
  );
}
