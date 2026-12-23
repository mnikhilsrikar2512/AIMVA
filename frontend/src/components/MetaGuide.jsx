import { useState } from "react";
import { ArrowLeft, Check, Copy, Download, ExternalLink } from "lucide-react";
import { toast } from "sonner";
import { Button } from "./ui";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "./shadcn/sheet";

const KEY = "aimva_meta_guide";  // which page of the guide they were on: they leave for Facebook and come back
const PAGES = ["askPage", "makePage", "askInsta", "makeInsta", "switchInsta", "ready"];
const read = () => { try { const v = sessionStorage.getItem(KEY); return PAGES.includes(v) ? v : PAGES[0]; } catch { return PAGES[0]; } };

function CopyRow({ label, text, t }) {
  const [done, setDone] = useState(false);
  if (!text) return null;
  const copy = () => navigator.clipboard.writeText(text).then(() => setDone(true), () => toast.error(t.copyFailed));
  return (
    <div className="flex items-start justify-between gap-3 rounded-xl bg-surface-2 px-3 py-2.5">
      <div className="min-w-0">
        <p className="text-xs text-muted">{label}</p>
        <p className="whitespace-pre-line break-words text-sm text-strong">{text}</p>
      </div>
      <button type="button" className="btn-subtle btn-sm shrink-0" onClick={copy} aria-label={`${t.copy}: ${label}`}>
        {done ? <Check className="size-4" /> : <Copy className="size-4" />} {done ? t.copied : t.copy}
      </button>
    </div>
  );
}

function Save({ href, name, label }) {
  return href ? <a className="btn-subtle btn-sm" href={href} download={name}><Download className="size-4" /> {label}</a> : null;
}

function Steps({ items }) {
  return (
    <ol className="space-y-3">
      {items.map((s, i) => (
        <li key={s} className="flex gap-3 text-sm text-ink">
          <span aria-hidden className="grid size-6 shrink-0 place-items-center rounded-full bg-accent-soft text-xs font-semibold text-brand">{i + 1}</span>
          <span className="pt-0.5">{s}</span>
        </li>
      ))}
    </ol>
  );
}

/** Walks a first-time owner to a connected Meta account: a Facebook Page, then Instagram (can be skipped), then Connect.
 *  Menu names are from Meta's help pages, checked 2026-12-23: facebook.com/help/104002523024878 (create a Page) and
 *  facebook.com/help/instagram/502981923235522 (professional account). An app can't do these steps for them. */
export function MetaGuide({ open, onClose, p, t: all, onConnect, busy }) {
  const t = all.guide;
  const [at, setAtRaw] = useState(read);
  const setAt = (v) => { setAtRaw(v); try { sessionStorage.setItem(KEY, v); } catch { /* storage blocked */ } };
  const back = { makePage: "askPage", askInsta: "askPage", makeInsta: "askInsta", switchInsta: "askInsta", ready: "askInsta" }[at];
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
          {at === "askPage" && ask(t.askPage, t.whyPage, [[t.havePage, "askInsta"], [t.noPage, "makePage"], [t.unsurePage, "makePage"]])}
          {at === "makePage" && (
            <>
              <p className="text-body-lg font-medium text-strong">{t.makePage}</p>
              <p className="text-sm text-muted">{t.makePageNote}</p>
              {go("https://www.facebook.com/pages/create", t.openFacebook)}
              <Steps items={t.pageSteps} />
              <CopyRow label={t.name} text={p.name} t={t} />
              <CopyRow label={t.about} text={p.about} t={t} />
              <p className="text-sm text-muted">{t.fillsRest}</p>
              <Button variant="accent" onClick={() => setAt("askInsta")}>{t.pageDone}</Button>
            </>
          )}
          {at === "askInsta" && ask(t.askInsta, t.whyInsta, [[t.haveInsta, "switchInsta"], [t.noInsta, "makeInsta"], [t.skipInsta, "ready"]])}
          {at === "makeInsta" && (
            <>
              <p className="text-body-lg font-medium text-strong">{t.makeInsta}</p>
              {go("https://www.instagram.com/accounts/emailsignup/", t.openInstagram)}
              <Steps items={t.instaSteps} />
              <CopyRow label={t.username} text={p.handle} t={t} />
              <CopyRow label={t.name} text={p.name} t={t} />
              <CopyRow label={t.bio} text={p.bio} t={t} />
              <div className="flex flex-wrap gap-2"><Save href={p.face} name="profile-picture.jpg" label={t.savePicture} /></div>
              <Button variant="accent" onClick={() => setAt("switchInsta")}>{t.next}</Button>
            </>
          )}
          {at === "switchInsta" && (
            <>
              <p className="text-body-lg font-medium text-strong">{t.switchInsta}</p>
              <p className="text-sm text-muted">{t.switchNote}</p>
              <Steps items={t.switchSteps} />
              <Button variant="accent" onClick={() => setAt("ready")}>{t.switchDone}</Button>
            </>
          )}
          {at === "ready" && (
            <>
              <p className="text-body-lg font-medium text-strong">{t.ready}</p>
              <Steps items={t.readySteps} />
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
