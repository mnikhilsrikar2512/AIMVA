// The home page's example panels, drawn in the page's own style (owner 2026-12-27: pasted app screenshots "are not making
// this look good"). The words and colours are the ones the app itself uses; the people and numbers are examples.
import { useState } from "react";
import { CalendarCheck, Check } from "lucide-react";
import { MascotSpot } from "./MascotGuide";
import { cx } from "./Site";

const PANEL = "rounded-2xl bg-[#0a1220]/90 ring-1 ring-white/10 shadow-[0_30px_70px_-40px_rgb(0_0_0/.9)]";

const LEADS = [
  { name: "Lakshmi R.", why: "Booked a visit", word: "Ready", dot: "bg-emerald-400", edge: "from-emerald-400/20", ago: "9 min" },
  { name: "Karthik V.", why: "Asked about price or a visit", word: "Interested", dot: "bg-yellow-400", edge: "from-yellow-400/15", ago: "26 min" },
  { name: "Rahul S.", why: "Got your message, hasn't replied", word: "Not sure yet", dot: "bg-orange-400", edge: "from-orange-400/15", ago: "1 hr" },
];

/** Three leads and the colour each one earned. */
export function LeadColours() {
  return (
    <ul className={cx(PANEL, "grid h-full content-stretch divide-y divide-white/10 overflow-hidden")}>
      {LEADS.map((l) => (
        <li key={l.name} className={cx("flex flex-col justify-center bg-gradient-to-r to-transparent to-60% px-5 py-4", l.edge)}>
          <span className="flex items-center justify-between gap-3">
            <span className="flex items-center gap-2.5 text-title font-semibold text-strong"><span aria-hidden className={cx("size-3 rounded-full", l.dot)} />{l.word}</span>
            <span className="text-xs text-muted">{l.ago}</span>
          </span>
          <span className="mt-1 text-body-sm text-ink"><b className="font-semibold">{l.name}</b><span className="text-muted"> · {l.why}</span></span>
        </li>
      ))}
    </ul>
  );
}

const WEEK = [["Mon", 28], ["Tue", 29], ["Wed", 30], ["Thu", 31], ["Fri", 1], ["Sat", 2]];

/** The week, with the visit in it, and the mascot who made the booking. */
export function BookedVisit() {
  return (
    <div className={cx(PANEL, "flex h-full flex-col p-5")}>
      <ul className="grid grid-cols-6 gap-1 text-center">
        {WEEK.map(([day, n]) => (
          <li key={day} className={cx("rounded-xl py-2", n === 2 ? "bg-[#5fe3f0] text-[#03060b]" : "text-muted")}>
            <span className="block text-xs">{day}</span><span className="block text-title font-semibold">{n}</span>
          </li>
        ))}
      </ul>
      <div className="mt-4 flex items-center gap-3">
        <CalendarCheck aria-hidden className="size-6 shrink-0 text-brand" />
        <p><span className="block text-title font-semibold text-strong">Saturday, 11:00 am</span><span className="block text-body-sm text-muted">Lakshmi R. · Free check-up</span></p>
      </div>
      <div className="mt-auto flex justify-center pt-2"><MascotSpot mood="calling" size={140} label="AIMVA's assistant on a call" /></div>
    </div>
  );
}

/** The last step before an ad runs: what it costs, and a button only the owner presses. The numbers follow the app's own launch box. */
export function LaunchPanel() {
  const [live, setLive] = useState(false);
  return (
    <div className={cx(PANEL, "grid h-full overflow-hidden sm:grid-cols-[0.8fr_1fr]")}>
      <img src="/samples/app-ad.webp" alt="The ad's photo: a dentist with a smiling child" width="460" height="343" loading="lazy" decoding="async" className="h-44 w-full object-cover sm:h-full" />
      <div className="flex flex-col p-5">
        <p className="text-body-sm text-muted">Smile Studio Dental</p>
        <p className="text-title font-semibold text-strong">Children are welcome here</p>
        <p className="mt-4 text-[clamp(36px,3.6vw,48px)] font-semibold leading-none tracking-[-0.04em] text-white">₹354<span className="text-title font-medium tracking-normal text-muted"> a day</span></p>
        <p className="mt-2 text-body-sm text-muted">₹300 for the ad and ₹54 GST, billed by Meta</p>
        <div className="mt-auto pt-5">
          <button type="button" aria-pressed={live} onClick={() => setLive((v) => !v)}
            className={cx("inline-flex min-h-11 w-full items-center justify-center gap-2 rounded-full px-4 text-body-sm font-semibold transition-colors", live ? "bg-emerald-400/15 text-emerald-300 ring-1 ring-emerald-300/30" : "bg-[#5fe3f0] text-[#03060b] hover:bg-white")}>
            {live ? <><Check aria-hidden className="size-4" /> Running. Press to pause</> : "Spend ₹354 a day"}
          </button>
          <p className="mt-2 text-center text-xs text-muted" aria-live="polite">{live ? "You started it, and you can stop it." : "Nothing runs until you press this."}</p>
        </div>
      </div>
    </div>
  );
}

const FAKES = [["Ravi K.", "11111 11111", "This number can't be real"], ["Suresh", "from your ad", "You marked them as fake"]];

/** The total counts real people. Pressing "Not fake" brings a lead back, as it does in the app. */
export function FakePanel() {
  const [back, setBack] = useState([]);
  return (
    <div className={cx(PANEL, "flex h-full flex-col p-5")}>
      <p className="flex items-end gap-3" aria-live="polite">
        <span className="text-[clamp(56px,6vw,80px)] font-semibold leading-[0.85] tracking-[-0.05em] text-white tabular-nums">{14 + back.length}</span>
        <span className="text-title font-semibold leading-tight text-strong">real leads<span className="block text-body-sm font-normal text-muted">{FAKES.length - back.length} fake, not counted</span></span>
      </p>
      <ul className="mt-auto divide-y divide-white/10 border-t border-white/10 pt-1 max-sm:mt-5">
        {FAKES.map(([name, phone, why]) => {
          const real = back.includes(name);
          return (
            <li key={name} className="flex items-center justify-between gap-3 py-3">
              <span className="min-w-0">
                <span className="flex items-center gap-2.5 text-body-lg font-semibold text-strong"><span aria-hidden className={cx("size-2.5 shrink-0 rounded-full", real ? "bg-yellow-400" : "bg-red-400")} />{name} <span className="font-normal text-muted">{phone}</span></span>
                <span className="block text-body-sm text-muted">{real ? "Back in your leads" : why}</span>
              </span>
              <button type="button" aria-pressed={real} aria-label={`${name} is not fake`} onClick={() => setBack((b) => (real ? b.filter((x) => x !== name) : [...b, name]))}
                className={cx("min-h-10 shrink-0 rounded-full px-4 text-body-sm font-semibold ring-1 transition-colors", real ? "bg-white/10 text-muted ring-transparent" : "text-strong ring-white/25 hover:bg-white/10")}>
                {real ? "Undo" : "Not fake"}
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
