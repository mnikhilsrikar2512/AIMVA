import { useState } from "react";
import { ArrowLeft, Check, ChevronDown, CircleDot, CircleUserRound, Copy, Download, ExternalLink, Flag, Menu, Smartphone, SquareCheck } from "lucide-react";
import { toast } from "sonner";
import { LOOKS } from "../lib/metaGuideSteps";
import { Button, cx } from "./ui";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "./shadcn/sheet";

const KEY = "aimva_meta_guide";  // which page of the guide they were on: they leave for Facebook and come back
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

function Steps({ flow, p, t }) {
  return (
    <ol className="space-y-5">
      {t[flow].map(([what, more], i) => (
        <li key={what} className="flex gap-3 text-sm">
          <span aria-hidden className="grid size-6 shrink-0 place-items-center rounded-full bg-accent-soft text-xs font-semibold text-brand">{i + 1}</span>
          <div className="min-w-0 flex-1 space-y-1.5 pt-0.5">
            <p className="font-medium text-strong">{what}</p>
            {more && <p className="text-muted">{more}</p>}
            <Look look={LOOKS[flow][i]} p={p} t={t} />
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

/** Walks a first-time owner to a connected Meta account: a Facebook Page, then Instagram (can be skipped), then Connect.
 *  An app can't do these steps for them. Where the menu names come from: lib/metaGuideSteps.js. */
export function MetaGuide({ open, onClose, p, t: all, onConnect, busy }) {
  const t = all.guide;
  const [at, setAtRaw] = useState(read);
  const setAt = (v) => { setAtRaw(v); try { sessionStorage.setItem(KEY, v); } catch { /* storage blocked */ } };
  const back = { makePage: "askPage", askInsta: "askPage", makeInsta: "askInsta", switchInsta: "askInsta", link: "switchInsta", ready: "askInsta", checkPage: "askPage" }[at];
  const [onPhone, setOnPhone] = useState(() => /Android|iPhone|iPad|Mobile/i.test(navigator.userAgent));
  const device = (
    <div role="group" className="grid grid-cols-2 gap-1 rounded-xl bg-surface-2 p-1">
      {[[true, t.phone], [false, t.computer]].map(([v, label]) => (
        <button key={label} type="button" aria-pressed={onPhone === v} onClick={() => setOnPhone(v)}
          className={cx("rounded-lg px-3 py-2 text-sm font-medium", onPhone === v ? "bg-surface text-strong ring-1 ring-line" : "text-muted")}>{label}</button>
      ))}
    </div>
  );
  const skip = <button type="button" className="btn-subtle btn-sm" onClick={() => setAt("ready")}>{t.skipInsta}</button>;
  const ask = (title, why, options) => (
    <>
      <p className="text-body-lg font-medium text-strong">{title}</p>
      <p className="text-sm text-muted">{why}</p>
      <div className="grid gap-2">
        {options.map(([label, to]) => <button key={label} type="button" className="rounded-xl px-4 py-3 text-left text-sm font-medium text-strong ring-1 ring-field hover:bg-surface-2" onClick={() => setAt(to)}>{label}</button>)}
      </div>
    </>
  );
  const go = (href, label) => <a className="btn-primary w-fit" href={href} target="_blank" rel="noreferrer noopener">{label} <ExternalLink className="size-4" /></a>;
  return (
    <Sheet open={open} onOpenChange={(v) => { if (!v) onClose(); }}>
      <SheetContent className="max-w-[440px]">
        <div className="border-b border-line px-5 py-4 pr-12">
          <SheetTitle>{t.title}</SheetTitle>
          <SheetDescription className="mt-1 text-sm text-muted">{t.sub}</SheetDescription>
        </div>
        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-5">
          {at === "askPage" && ask(t.askPage, t.whyPage, [[t.havePage, "askInsta"], [t.noPage, "makePage"], [t.unsurePage, "checkPage"]])}
          {at === "checkPage" && ask(t.checkPage, t.checkHow, [[t.seePage, "askInsta"], [t.noSuchPage, "makePage"]])}
          {at === "makePage" && (
            <>
              <p className="text-body-lg font-medium text-strong">{t.makePage}</p>
              <p className="text-sm text-muted">{t.makePageNote}</p>
              {device}
              {!onPhone && go("https://www.facebook.com/pages/create", t.openFacebook)}
              <Steps flow={onPhone ? "pagePhone" : "pageComputer"} p={p} t={t} />
              <p className="text-xs text-muted">{t.english}</p>
              <Trouble title={t.trouble} items={t.pageTrouble} />
              <Button variant="accent" onClick={() => setAt("askInsta")}>{t.pageDone}</Button>
            </>
          )}
          {at === "askInsta" && ask(t.askInsta, t.whyInsta, [[t.haveInsta, "switchInsta"], [t.noInsta, "makeInsta"], [t.skipInsta, "ready"]])}
          {at === "makeInsta" && (
            <>
              <p className="text-body-lg font-medium text-strong">{t.makeInsta}</p>
              {!onPhone && go("https://www.instagram.com/accounts/emailsignup/", t.openInstagram)}
              <Steps flow="insta" p={p} t={t} />
              <div className="flex flex-wrap gap-2"><Save href={p.face} name="profile-picture.jpg" label={t.savePicture} /></div>
              <Trouble title={t.trouble} items={t.instaTrouble} />
              <Button variant="accent" onClick={() => setAt("switchInsta")}>{t.next}</Button>
            </>
          )}
          {at === "switchInsta" && (
            <>
              <p className="text-body-lg font-medium text-strong">{t.switchInsta}</p>
              <p className="text-sm text-muted">{t.switchNote}</p>
              {device}
              <Steps flow={onPhone ? "switchPhone" : "switchComputer"} p={p} t={t} />
              <p className="text-xs text-muted">{t.english}</p>
              <Trouble title={t.trouble} items={t.instaTrouble} />
              <div className="flex flex-wrap gap-2"><Button variant="accent" onClick={() => setAt("link")}>{t.switchDone}</Button>{skip}</div>
            </>
          )}
          {at === "link" && (
            <>
              <p className="text-body-lg font-medium text-strong">{t.link}</p>
              <p className="text-sm text-muted">{t.linkNote}</p>
              {device}
              <Steps flow={onPhone ? "linkPhone" : "linkComputer"} p={p} t={t} />
              <Trouble title={t.trouble} items={t.instaTrouble} />
              <div className="flex flex-wrap gap-2"><Button variant="accent" onClick={() => setAt("ready")}>{t.linkDone}</Button>{skip}</div>
            </>
          )}
          {at === "ready" && (
            <>
              <p className="text-body-lg font-medium text-strong">{t.ready}</p>
              <Steps flow="connectSteps" p={p} t={t} />
              <p className="text-sm text-muted">{t.safe}</p>
              <Button variant="accent" onClick={onConnect} busy={busy}>{t.connect}</Button>
            </>
          )}
        </div>
        {back && <div className="border-t border-line px-5 py-3"><button type="button" className="btn-subtle btn-sm" onClick={() => setAt(back)}><ArrowLeft className="size-4" /> {all.back}</button></div>}
      </SheetContent>
    </Sheet>
  );
}
