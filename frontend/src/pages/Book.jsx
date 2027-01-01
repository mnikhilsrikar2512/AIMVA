// The business's public booking page (/book/<key>): a lead picks a free time and leaves a name and phone number.
// Shown to the business's customers, so it carries the business's name, not AIMVA's marketing.
import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { CalendarCheck2 } from "lucide-react";
import { Button, Field, Spinner, cx } from "../components/ui";
import { get, post } from "../lib/api";
import { Captcha } from "../components/Captcha";

const withArticle = (w) => `${/^[aeiou]/i.test(w) ? "an" : "a"} ${w}`;

export default function BookPage() {
  const { key } = useParams();
  const [page, setPage] = useState(null);
  const [error, setError] = useState("");
  const [day, setDay] = useState(null);
  const [at, setAt] = useState(null);
  const [form, setForm] = useState({ name: "", phone: "", note: "", website: "" });
  const [busy, setBusy] = useState(false);
  const [captcha, setCaptcha] = useState("");
  const [tries, setTries] = useState(0);
  const [done, setDone] = useState(null);
  const [service, setService] = useState(null);  // null = not picked yet, "" = something else
  const load = (name = service) => get(`/api/public/book/${encodeURIComponent(key)}${name ? `?service=${encodeURIComponent(name)}` : ""}`)
    .then(setPage).catch((e) => setError(e.message));
  useEffect(() => { load(); }, [key]);  // eslint-disable-line react-hooks/exhaustive-deps
  // Each service has its own length, so the free times are read again for the one they pick.
  const pick = (name) => { setService(name); setAt(null); setError(""); load(name); };
  useEffect(() => { if (page) document.title = `Book ${withArticle(page.what)} · ${page.business}`; }, [page]);

  const book = async (e) => {
    e.preventDefault();
    setBusy(true);
    try {
      setDone(await post(`/api/public/book/${encodeURIComponent(key)}`, { ...form, service: service || "", at, captcha }));
    } catch (err) {
      setError(err.message);
      setCaptcha("");
      setTries((n) => n + 1);
      setAt(null);
      load();
    } finally {
      setBusy(false);
    }
  };
  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));
  const current = page?.days.find((d) => d.date === day) || page?.days[0];
  const chosen = current?.times.find((t) => t.at === at);

  return (
    <main className="min-h-screen bg-surface-2 px-4 py-10 sm:py-16">
      <div className="card mx-auto max-w-lg p-5 sm:p-7">
        {!page && !error && <div className="grid h-40 place-items-center"><Spinner /></div>}
        {!page && error && <p className="py-10 text-center text-muted">{error}</p>}
        {page && done && (
          <div className="py-6 text-center">
            <CalendarCheck2 className="mx-auto size-10 text-brand" />
            <h1 className="serif-moment mt-3 text-2xl text-strong">You're booked</h1>
            <p className="mt-2 text-muted">Your {done.what}{done.service && ` (${done.service})`} at {done.business} is on <b className="text-strong">{done.label}</b>.</p>
            {done.told && <p className="mt-1 text-sm text-muted">We've sent the details to you on WhatsApp.</p>}
          </div>
        )}
        {page && !done && <>
          <p className="text-sm text-muted">{page.business}</p>
          <h1 className="serif-moment mt-1 text-2xl text-strong sm:text-3xl">Book {withArticle(page.what)}</h1>
          {page.services.length > 0 && (
            <fieldset className="mt-5">
              <legend className="label">What would you like?</legend>
              <div className="flex flex-wrap gap-1.5">
                {[...page.services, { name: "" }].map((x) => (
                  <button key={x.name} type="button" aria-pressed={service === x.name} onClick={() => pick(x.name)}
                    className={cx("min-h-10 rounded-lg px-3 py-1.5 text-left text-sm ring-1 transition",
                      service === x.name ? "bg-brand text-white ring-brand" : "text-ink ring-line hover:ring-field")}>{x.name || "Something else"}</button>
                ))}
              </div>
            </fieldset>
          )}
          {page.services.length > 0 && service === null ? null : page.days.length === 0 ? <p className="mt-6 text-muted">There are no free times right now. Please message us and we'll find one.</p> : <>
            <div className="-mx-1 mt-5 flex gap-1.5 overflow-x-auto px-1 pb-2 pt-1" role="tablist" aria-label="Day">
              {page.days.map((d) => (
                <button key={d.date} role="tab" aria-selected={current?.date === d.date} onClick={() => { setDay(d.date); setAt(null); }}
                  className={cx("shrink-0 rounded-lg px-3 py-1.5 text-sm ring-1 transition",
                    current?.date === d.date ? "bg-strong text-surface ring-strong" : "text-ink ring-field hover:bg-surface-2")}>{d.label}</button>
              ))}
            </div>
            <div className="mt-2 grid grid-cols-3 gap-1.5 sm:grid-cols-4">
              {current?.times.map((t) => (
                <button key={t.at} onClick={() => setAt(t.at)} aria-pressed={at === t.at}
                  className={cx("h-10 rounded-lg text-sm tabular-nums ring-1 transition",
                    at === t.at ? "bg-brand text-white ring-brand" : "text-ink ring-line hover:ring-field")}>{t.time}</button>
              ))}
            </div>
            {at && (
              <form onSubmit={book} className="mt-6 space-y-3">
                <p className="text-sm text-ink">{current.label}, {chosen?.time} · {page.minutes === 60 ? "1 hour" : page.minutes > 60 ? `${page.minutes / 60} hours` : `${page.minutes} minutes`}</p>
                <Field label="Your name"><input className="input" required maxLength={160} autoComplete="name" value={form.name} onChange={set("name")} /></Field>
                <Field label="Phone (WhatsApp)"><input className="input" required inputMode="tel" autoComplete="tel" maxLength={80} value={form.phone} onChange={set("phone")} /></Field>
                <Field label="Anything we should know? (optional)"><input className="input" maxLength={500} value={form.note} onChange={set("note")} /></Field>
                <input type="text" tabIndex={-1} autoComplete="off" aria-hidden className="hidden" value={form.website} onChange={set("website")} />
                {error && <p className="text-sm text-danger">{error}</p>}
                <Captcha onToken={setCaptcha} resetKey={tries} />
                <Button type="submit" busy={busy} className="h-11 w-full">Book {chosen?.time}</Button>
                {/* The same words are saved as what they agreed to (backend app/consent.py BOOKING_NOTICE). */}
                <p className="text-center text-xs text-muted">By booking, you agree that {page.business} may contact you about this booking on this number, including a WhatsApp confirmation, a reminder, and one message after your visit asking how it went. Reply STOP on WhatsApp any time.</p>
              </form>
            )}
          </>}
        </>}
      </div>
    </main>
  );
}
