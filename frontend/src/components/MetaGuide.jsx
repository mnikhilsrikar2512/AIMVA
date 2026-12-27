import { useEffect, useRef, useState } from "react";
import { ArrowLeft, Check, ChevronDown, ChevronRight, CircleDot, CircleUserRound, Copy, Download, ExternalLink, Flag, List, Menu, ShieldCheck, Smartphone, Square, SquareCheck } from "lucide-react";
import { toast } from "sonner";
import { LOOKS } from "../lib/metaGuideSteps";
import { PastAdsNote } from "./PastAdsNote";
import { Button, cx } from "./ui";
import { MetaGuidePeek, MetaGuideScene } from "./MetaGuideScene";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "./shadcn/sheet";

const KEY = "aimva_meta_guide";  // which page of the guide they were on: they leave for Facebook and come back
const STEP = "aimva_meta_guide_step";
const PAGES = ["askPage", "checkPage", "makePage", "askInsta", "makeInsta", "switchInsta", "link", "ready"];
const read = () => { try { const v = sessionStorage.getItem(KEY); return PAGES.includes(v) ? v : PAGES[0]; } catch { return PAGES[0]; } };

function CopyButton({ label, text, t }) {
  const [done, setDone] = useState(false);
  const copy = () => navigator.clipboard.writeText(text).then(() => setDone(true), () => toast.error(t.copyFailed));
  return (
    <button type="button" className="btn-subtle btn-sm shrink-0" onClick={copy} aria-label={`${t.copy}: ${label}`}>
      {done ? <Check className="size-4" /> : <Copy className="size-4" />} {done ? t.copied : t.copy}
    </button>
  );
}

function Save({ href, name, label }) {
  return href ? <a className="btn-subtle btn-sm" href={href} download={name}><Download className="size-4" /> {label}</a> : null;
}

const ICONS = { menu: Menu, flag: Flag, profile: CircleUserRound, switch: ChevronDown, tick: SquareCheck, choice: CircleDot, app: Smartphone };

/** A small drawing of the thing to look for on Meta's screen, with the owner's own words ready to copy where it is a box to fill. */
function Look({ look: [kind, label, key], p, t }) {
  const mine = key && p[key], Icon = ICONS[kind];
  if (kind === "field") {
    return (
      <div className="flex items-start justify-between gap-2 rounded-lg px-3 py-2 ring-1 ring-field">
        <div className="min-w-0">
          <p className="text-xs text-muted">{label}</p>
          <p className="min-h-5 whitespace-pre-line break-words text-sm font-medium text-strong">{mine}</p>
        </div>
        {mine && <CopyButton label={label} text={mine} t={t} />}
      </div>
    );
  }
  if (!label && !mine) return null;
  return (
    <span aria-hidden className={cx("inline-flex max-w-full items-center gap-2 rounded-lg px-3 py-1.5 text-sm font-medium", kind === "button" ? "bg-brand text-white" : "bg-surface-2 text-strong ring-1 ring-line")}>
      {Icon && <Icon className="size-4 shrink-0" />} <span className="truncate">{label || mine}</span>
    </span>
  );
}

function Steps({ flow, p, t, plain }) {
  return (
    <ol className="space-y-5">
      {t[flow].map(([what, more], i) => (
        <li key={what} className="flex gap-3 text-sm">
          <span aria-hidden className="grid size-6 shrink-0 place-items-center rounded-full bg-accent-soft text-xs font-semibold text-brand">{i + 1}</span>
          <div className="min-w-0 flex-1 space-y-1.5 pt-0.5">
            <p className="font-medium text-strong">{what}</p>
            {more && <p className="text-muted">{more}</p>}
            {!plain && <Look look={LOOKS[flow][i]} p={p} t={t} />}
          </div>
        </li>
      ))}
    </ol>
  );
}

function Trouble({ title, items }) {
  return (
    <details className="rounded-xl bg-surface-2 px-4 py-3 text-sm">
      <summary className="cursor-pointer font-medium text-strong">{title}</summary>
      <ul className="mt-3 list-disc space-y-2 pl-4 text-ink">{items.map((x) => <li key={x}>{x}</li>)}</ul>
    </details>
  );
}

// Each page of steps: its drawings for phone and computer, the page after it, and the words on its last button.
const FLOWS = {
  makePage: { phone: "pagePhone", computer: "pageComputer", to: "askInsta", done: "pageDone", trouble: "pageTrouble", note: "makePageNote" },
  makeInsta: { phone: "insta", computer: "insta", to: "switchInsta", done: "next", trouble: "instaTrouble" },
  switchInsta: { phone: "switchPhone", computer: "switchComputer", to: "link", done: "switchDone", trouble: "instaTrouble", note: "switchNote" },
  link: { phone: "linkPhone", computer: "linkComputer", to: "ready", done: "linkDone", trouble: "instaTrouble", note: "linkNote" },
};
const BACK = { checkPage: "askPage", makePage: "askPage", askInsta: "askPage", makeInsta: "askInsta", switchInsta: "askInsta", link: "switchInsta", ready: "askInsta" };
const STAGE = { askPage: 0, checkPage: 0, makePage: 0, ready: 2 };  // the rest are Instagram

function Stages({ now, names, skipped }) {
  return (
    <ol className="flex gap-2 pt-3">
      {names.map((n, i) => (
        <li key={n} aria-current={i === now ? "step" : undefined} className="min-w-0 flex-1">
          <span className={cx("block h-1 rounded-full", i <= now ? "bg-brand" : "bg-line-strong")} />
          <span className={cx("mt-1.5 flex items-center gap-1 text-xs", i === now ? "font-semibold text-strong" : "text-muted")}>{i < now && !(skipped && i === 1) && <Check className="size-3.5 shrink-0 text-brand" />}<span className="truncate">{n}</span></span>
        </li>
      ))}
    </ol>
  );
}

/** Walks a first-time owner to a connected Meta account: a Facebook Page, then Instagram (can be skipped), then Connect.
 *  One step on screen at a time, with a drawing of where to tap. An app can't do these steps for them.
 *  Where the menu names come from: lib/metaGuideSteps.js. */
export function MetaGuide({ open, onClose, p, t: all, onConnect, busy }) {
  const t = all.guide;
  const [at, setAtRaw] = useState(() => { const v = read(); return v === "askPage" && p?.has_facebook ? "askInsta" : v; });  // said at sign-up
  const [n, setNRaw] = useState(() => { try { return Number(sessionStorage.getItem(STEP)) || 0; } catch { return 0; } });
  const [every, setEvery] = useState(false);
  const [skipped, setSkipped] = useState(false);  // Instagram skipped: no tick for it
  const [onPhone, setOnPhoneRaw] = useState(() => /Android|iPhone|iPad|Mobile/i.test(navigator.userAgent));
  const heading = useRef(null), moved = useRef(false);
  const setN = (v) => { moved.current = true; setNRaw(v); try { sessionStorage.setItem(STEP, v); } catch { /* storage blocked */ } };
  const setAt = (v) => { setSkipped(v === "ready" && at !== "link"); setAtRaw(v); setN(0); try { sessionStorage.setItem(KEY, v); } catch { /* storage blocked */ } };
  const setOnPhone = (v) => { setOnPhoneRaw(v); setN(0); };
  useEffect(() => { if (moved.current) heading.current?.focus(); }, [at, n]);  // a screen reader hears the new step; the panel scrolls to it

  const flow = FLOWS[at], key = flow && flow[onPhone ? "phone" : "computer"], phoneArt = onPhone || at === "makeInsta";
  const steps = flow ? t[key] : [], i = Math.min(n, Math.max(steps.length - 1, 0)), last = i === steps.length - 1;
  const look = flow && LOOKS[key][i];
  const back = () => (flow && !every && i > 0 ? setN(i - 1) : setAt(BACK[at]));
  const title = "serif-moment text-h2 text-strong outline-none";
  const link = !onPhone && (every || i === 0) && { makePage: ["https://www.facebook.com/pages/create", t.openFacebook], makeInsta: ["https://www.instagram.com/accounts/emailsignup/", t.openInstagram] }[at];
  const ask = (q, why, options) => (
    <>
      <h3 ref={heading} tabIndex={-1} className={title}>{q}</h3>
      <p className="text-body-lg text-muted">{why}</p>
      <div className="grid gap-2 pt-1">
        {options.map(([label, to]) => (
          <button key={label} type="button" className="flex min-h-12 items-center justify-between gap-3 rounded-xl px-4 py-3 text-left text-body-lg font-medium text-strong ring-1 ring-field hover:bg-surface-2" onClick={() => setAt(to)}>
            {label} <ChevronRight className="size-4 shrink-0 text-muted" />
          </button>
        ))}
      </div>
    </>
  );
  return (
    <Sheet open={open} onOpenChange={(v) => { if (!v) onClose(); }}>
      <SheetContent className="max-w-[920px]">
        <div className="border-b border-line px-5 pb-3 pt-4 md:px-8">
          <SheetTitle className="pr-10">{t.title}</SheetTitle>
          <SheetDescription className="sr-only">{t.sub}</SheetDescription>
          <Stages now={STAGE[at] ?? 1} names={t.stages} skipped={skipped} />
        </div>
        <div className="flex min-h-0 flex-1 flex-col overflow-y-auto md:grid md:grid-cols-[minmax(0,1fr)_380px] md:overflow-hidden">
          <div className={cx("space-y-4 px-5 py-5 md:space-y-5 md:overflow-y-auto md:px-8 md:py-10", flow && !every && "max-md:order-2")}>
            {at === "askPage" && ask(t.askPage, t.whyPage, [[t.havePage, "askInsta"], [t.noPage, "makePage"], [t.unsurePage, "checkPage"]])}
            {at === "checkPage" && ask(t.checkPage, t.checkHow, [[t.seePage, "askInsta"], [t.noSuchPage, "makePage"]])}
            {at === "askInsta" && ask(t.askInsta, t.whyInsta, [[t.haveInsta, "switchInsta"], [t.noInsta, "makeInsta"], [t.skipInsta, "ready"]])}
            {flow && (
              <>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-sm text-muted"><span className="font-medium text-strong">{t[at]}</span>{!every && <span className="ml-2">{t.step.replace("{n}", i + 1).replace("{m}", steps.length)}</span>}</p>
                  {at !== "makeInsta" && (
                    <div role="group" aria-label={t[at]} className={cx("flex gap-1 rounded-lg bg-surface-2 p-1", i > 0 && !every && "max-md:hidden")}>
                      {[[true, t.phone], [false, t.computer]].map(([v, label]) => (
                        <button key={label} type="button" aria-pressed={onPhone === v} onClick={() => setOnPhone(v)}
                          className={cx("min-h-9 rounded-md px-3 text-sm font-medium", onPhone === v ? "bg-surface text-strong ring-1 ring-line" : "text-muted")}>{label}</button>
                      ))}
                    </div>
                  )}
                </div>
                {flow.note && (every || i === 0) && <p className="text-sm text-muted">{t[flow.note]}</p>}
                {every ? <Steps flow={key} p={p} t={t} /> : (
                  <div className="space-y-3">
                    <h3 ref={heading} tabIndex={-1} className={title}>{steps[i][0]}</h3>
                    {steps[i][1] && <p className="text-body-lg text-ink">{steps[i][1]}</p>}
                    {look[0] === "field" && p[look[2]] && <Look look={look} p={p} t={t} />}
                  </div>
                )}
                {link && <a className="btn-primary w-fit" href={link[0]} target="_blank" rel="noreferrer noopener">{link[1]} <ExternalLink className="size-4" /></a>}
                {at === "makeInsta" && (every || last) && <Save href={p.face} name="profile-picture.jpg" label={t.savePicture} />}
                <Trouble title={t.trouble} items={[...t[flow.trouble], t.english]} />
                <div className="flex flex-wrap gap-2">
                  <button type="button" className="btn-subtle btn-sm" onClick={() => setEvery(!every)}>{every ? <Square className="size-4" /> : <List className="size-4" />} {every ? t.oneStep : t.allSteps}</button>
                  {(at === "switchInsta" || at === "link") && <button type="button" className="btn-subtle btn-sm" onClick={() => { setAt("ready"); setSkipped(true); }}>{t.skipInsta}</button>}
                </div>
              </>
            )}
            {at === "ready" && (
              <>
                <h3 ref={heading} tabIndex={-1} className={title}>{t.ready}</h3>
                <Steps flow="connectSteps" p={p} t={t} plain />
                <p className="flex gap-2 text-sm text-muted"><ShieldCheck className="size-5 shrink-0 text-brand" /> {t.safe}</p>
                <PastAdsNote />
              </>
            )}
          </div>
          <div className={cx("grid content-center gap-3 bg-surface-2 px-5 py-4 md:px-8", (!flow || every) && "max-md:hidden", flow && !every && "max-md:order-1")}>
            {flow ? <MetaGuideScene look={look} p={p} phone={phoneArt} /> : at === "ready" ? <MetaGuideScene look={LOOKS.connectSteps[0]} p={p} phone={onPhone} /> : <MetaGuidePeek insta={at === "askInsta"} p={p} />}
            {(flow || at === "ready") && <p className="text-center text-xs text-muted">{t.differs}</p>}
          </div>
        </div>
        {at !== "askPage" && (
          <div className="flex items-center justify-between gap-3 border-t border-line px-5 py-3 md:px-8">
            <button type="button" className="btn-subtle" onClick={back}><ArrowLeft className="size-4" /> {all.back}</button>
            {flow && (every || last ? <Button variant="accent" onClick={() => setAt(flow.to)}>{t[flow.done]}</Button> : <Button variant="accent" onClick={() => setN(i + 1)}>{t.next}</Button>)}
            {at === "ready" && <Button variant="accent" onClick={onConnect} busy={busy}>{t.connect}</Button>}
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}
