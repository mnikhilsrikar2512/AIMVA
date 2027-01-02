// "I have something new": a website, social page or brochure the owner got after sign-up (owner, 2026-12-26). The same
// list and scan as sign-up, then which details are right, then which pages use them. Backend: app/whats_new.py.
// Nothing live changes until they press "Use the new one", and they can go back. Ads, pictures, videos and the call
// assistant (owner, 2026-12-27): app/whats_new_uses.py.
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Check, Sparkles } from "lucide-react";
import { toast } from "sonner";
import { Button, Chip, PageHeader, cx } from "../../components/ui";
import { HaveList, ScanBox, factsOf, useScan } from "../../components/SignupScan";
import WebsiteForm from "../../components/WebsiteForm";
import { api, post } from "../../lib/api";
import { useAction } from "../../lib/hooks";
import { setupCopy } from "../../lib/setupCopy";
import { readUiLang } from "../../lib/uiLang";

const FIELDS = ["business", "services", "offer", "location_line", "phone", "price_from"];
const PHONE = /^\+?[0-9][0-9 -]{6,18}$/;
const say = (v) => (Array.isArray(v) ? v.join(", ") : v || "");
const same = (a, b) => {
  const norm = (v) => (Array.isArray(v) ? [...v].sort().join("|") : v || "").toLowerCase().replace(/\s+/g, " ").trim();
  return norm(a) === norm(b);
};
const samePhone = (a, b) => (a || "").replace(/\D/g, "").slice(-10) === (b || "").replace(/\D/g, "").slice(-10);

export default function SomethingNew() {
  const t = setupCopy(readUiLang());
  const [at, setAt] = useState("have");  // have | scan | pages
  const [have, setHave] = useState({});
  const [link, setLink] = useState("");
  const [socials, setSocials] = useState({});
  const [files, setFiles] = useState([]);
  const [reading, setReading] = useState(false);
  const [missing, setMissing] = useState("");
  const [old, setOld] = useState({});
  const [keep, setKeep] = useState({});  // {field: true} where the owner's old detail is the right one
  const [done, setDone] = useState(null);
  const [busy, run] = useAction();
  const gave = { link: have.website ? link.trim() : "", files: have.brochure ? files : [],
    socials: Object.fromEntries(have.social ? Object.entries(socials).map(([k, v]) => [k, v.trim()]).filter(([, v]) => v) : []) };
  const scan = useScan({ ...gave, clear: async () => setOld((await post("/api/new/start")).facts) });
  const found = factsOf(scan.results);
  const differ = FIELDS.filter((k) => found[k]?.length && !(k === "phone" ? samePhone(found[k], old[k]) || !PHONE.test(found[k]) : same(found[k], old[k])));

  useEffect(() => { window.scrollTo(0, 0); }, [at]);

  const addBrochures = async (picked) => {
    setReading(true);
    setMissing("");
    for (const file of picked.slice(0, 5 - files.length)) {
      const form = new FormData();
      form.append("file", file);
      try {
        const r = await api("/api/references", { method: "POST", form });
        setFiles((x) => [...x, { id: r.id, filename: r.filename }]);
      } catch (err) { toast.error(`${file.name}: ${err.message}`); }
    }
    setReading(false);
  };
  const read = () => {
    const empty = (have.website && !gave.link && "website") || (have.social && !Object.keys(gave.socials).length && "social") || (have.brochure && !files.length && "brochure");
    if (empty) { setMissing(empty); return; }
    run(async () => { setKeep({}); await scan.begin(); setAt("scan"); });
  };
  const finish = () => run(async () => {
    const facts = Object.fromEntries(FIELDS.map((k) => [k, differ.includes(k) && !keep[k] ? found[k] : old[k]]).filter(([k, v]) => v?.length && (k !== "phone" || PHONE.test(v))));
    setDone(await post("/api/new/finish", facts));
    setAt("pages");
  });
  const giveUp = () => run(async () => { await post("/api/new/cancel"); setAt("have"); });

  return (
    <div className="mx-auto max-w-3xl py-4">
      <PageHeader icon={Sparkles} title="Something new" />
      {at === "have" && (
        <>
          <h2 className="serif-moment mb-6 text-2xl text-strong sm:text-3xl">What do you have now?</h2>
          <HaveList have={have} setHave={(k, v) => { setMissing(""); setHave((h) => ({ ...h, [k]: v })); }} link={link} setLink={setLink}
            socials={socials} setSocials={(f) => { setMissing(""); setSocials(f); }} files={files} addFiles={addBrochures}
            removeFile={(id) => setFiles((x) => x.filter((f) => f.id !== id))} reading={reading} missing={missing} t={t} />
          <p className="mt-4 text-sm text-muted">New logo or photos? <Link to="/app/brand" className="font-medium text-brand hover:underline">Add them to your brand</Link>.</p>
          <div className="mt-6 flex justify-end"><Button busy={busy} disabled={reading || !Object.values(have).some(Boolean)} onClick={read}>Read it <ArrowRight className="size-4" /></Button></div>
        </>
      )}
      {at === "scan" && (
        <>
          <h2 className="serif-moment mb-6 text-2xl text-strong sm:text-3xl" aria-live="polite">{scan.running ? "Reading what's new" : differ.length ? "Which one is right?" : "Nothing different found"}</h2>
          <div className="space-y-6">
            {!scan.running && differ.length > 0 && (
              <div className="divide-y divide-line overflow-hidden rounded-2xl bg-surface ring-1 ring-line-strong" style={{ animation: "rise 300ms ease-out" }}>
                {differ.map((k) => (
                  <fieldset key={k} className="px-4 py-4">
                    <legend className="float-left mb-2 w-full text-sm text-muted">{t.found[k]}</legend>
                    <div className="grid w-full gap-2 sm:grid-cols-2">
                      <Choice name={k} on={!keep[k]} onPick={() => setKeep((x) => ({ ...x, [k]: false }))} tag="New" text={say(found[k])} />
                      <Choice name={k} on={!!keep[k]} onPick={() => setKeep((x) => ({ ...x, [k]: true }))} tag="Now" text={say(old[k]) || "Leave it empty"} />
                    </div>
                  </fieldset>
                ))}
              </div>
            )}
            {!scan.running && !differ.length && <p className="text-sm text-muted">Your details already match. AIMVA remembers the new page and uses it from now on.</p>}
            <ScanBox scan={scan} {...gave} t={t} />
          </div>
          <div className="mt-6 flex items-center justify-between gap-3">
            <Button variant="ghost" disabled={busy || scan.running} onClick={giveUp}>Back</Button>
            <Button busy={busy} disabled={scan.running} onClick={finish}>{differ.length ? "Save these" : "Continue"} <ArrowRight className="size-4" /></Button>
          </div>
        </>
      )}
      {at === "pages" && <Uses done={done} newSite={!!gave.link} />}
    </div>
  );
}

function Choice({ name, on, onPick, tag, text }) {
  return (
    <label className={cx("flex cursor-pointer items-start gap-3 rounded-xl p-3 transition-shadow has-focus-visible:ring-2 has-focus-visible:ring-brand", on ? "bg-brand/5 ring-2 ring-brand" : "ring-1 ring-line")}>
      <input type="radio" name={name} checked={on} onChange={onPick} className="mt-1 size-4 shrink-0 accent-brand" />
      <span className="min-w-0"><span className="block text-xs text-muted">{tag}</span><span className="block break-words font-medium text-strong">{text}</span></span>
    </label>
  );
}

function Uses({ done, newSite }) {
  const { changes, pages, ads_running: ads } = done;
  const made = MADE.filter(([kind]) => done[kind]?.length);
  return (
    <div className="space-y-8">
      <div>
        <h2 className="serif-moment text-2xl text-strong sm:text-3xl">{changes.length ? "Saved. What should use it?" : "Saved"}</h2>
        <p className="mt-2 text-sm text-muted">What you make from now on uses your new details.{ads > 0 ? ` Your ${ads === 1 ? "running ad stays" : `${ads} running ads stay`} as ${ads === 1 ? "it is" : "they are"}.` : ""}</p>
      </div>
      {changes.length > 0 && pages.length > 0 && (
        <section>
          <h3 className="mb-3 text-base font-semibold text-strong">Your pages</h3>
          <ul className="space-y-3">{pages.map((p) => <PageRow key={p.id} page={p} />)}</ul>
        </section>
      )}
      {made.map(([kind, title]) => (
        <section key={kind}>
          <h3 className="mb-3 text-base font-semibold text-strong">{title}</h3>
          <ul className="space-y-3">{done[kind].map((x) => <MadeRow key={x.id} kind={kind} item={x} />)}</ul>
        </section>
      ))}
      {changes.length > 0 && <p className="text-sm text-muted">Ads, pictures and videos that don't show an old detail aren't listed. They stay as they are.</p>}
      {newSite && (
        <section>
          <h3 className="mb-3 text-base font-semibold text-strong">Your new website</h3>
          <div className="rounded-2xl bg-surface-2/60 px-4"><WebsiteForm /></div>
        </section>
      )}
      <div className="flex flex-wrap gap-2">
        <Link to="/app/campaigns" className="btn-ghost">Make a new ad</Link>
        <Link to="/app" className="btn-ghost">Go to Home</Link>
      </div>
    </div>
  );
}

const MADE = [["calls", "Your call assistant"], ["ads", "Your ads"], ["pictures", "Your pictures"], ["videos", "Your videos"]];
const OPEN = { calls: () => "/app/calls", ads: () => "/app/campaigns", pictures: (id) => `/app/pictures?asset=${id}`, videos: (id) => `/app/videos?asset=${id}` };

/** An ad, picture, video or the call assistant: see old and new, then choose. A picture or video is a copy beside the
 *  old one and a launched ad gets a draft beside it, so those have nothing to go back from. */
function MadeRow({ kind, item }) {
  const [seen, setSeen] = useState(null);
  const [used, setUsed] = useState(null);  // {back} or {draft}
  const [busy, run] = useAction();
  const copy = kind === "pictures" || kind === "videos";
  const look = () => run(async () => setSeen(await post(`/api/new/${kind}/${item.id}`)));
  const use = () => run(async () => setUsed(await post(`/api/new/${kind}/${item.id}/use`)));
  const back = () => run(async () => { await post(`/api/versions/${used.back}/restore`); setUsed(null); });
  const open = <Link className="font-medium text-brand hover:underline" to={OPEN[kind](seen?.id || item.id)}>Open it</Link>;
  const byHand = item.by_hand || seen?.same;
  return (
    <li className="rounded-2xl bg-surface p-4 ring-1 ring-line">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="flex min-w-0 items-center gap-3 font-medium text-strong">
          {item.by_hand && (kind === "videos" ? <video src={item.url} muted playsInline preload="metadata" className="size-12 rounded-lg object-cover" /> : <img src={item.url} alt="" className="size-12 rounded-lg object-cover" />)}
          <span className="truncate">{item.name}</span>{item.live && <Chip tone="success">{kind === "ads" ? "Running" : "On"}</Chip>}
        </p>
        {byHand ? <span className="text-sm">{open}</span>
          : !seen ? <Button size="sm" busy={busy} onClick={look}>Show me the new version</Button>
            : copy ? <span className="flex items-center gap-3 text-sm text-success"><Check className="size-4" aria-hidden /> Saved beside the old one {open}</span>
              : !used ? <Button size="sm" busy={busy} onClick={use}>{item.launched ? "Make it a new draft" : "Use the new one"}</Button>
                : used.draft ? <span className="flex items-center gap-3 text-sm text-success"><Check className="size-4" aria-hidden /> Draft ready {open}</span>
                  : <span className="flex items-center gap-3 text-sm text-success"><Check className="size-4" aria-hidden /> Using the new one <Button size="sm" variant="ghost" busy={busy} onClick={back}>Go back to the old one</Button></span>}
      </div>
      {item.by_hand && <p className="mt-2 text-sm text-warm">This may still show an old detail. Its words are part of the {kind === "videos" ? "video" : "picture"}, so check it yourself.</p>}
      {item.launched && !byHand && <p className="mt-2 text-sm text-muted">{used?.draft ? "Launch the draft when you're ready, then pause the old ad." : "This ad was already launched, so it stays as it is. The new one is a draft, and nothing is spent until you launch it."}</p>}
      {seen?.left?.length > 0 && <p className="mt-2 text-sm text-warm">It still says {seen.left.map((x) => `“${x}”`).join(", ")}, which isn't in your services now. {!byHand && !copy && open}</p>}
      {seen?.painted && <p className="mt-2 text-sm text-warm">Its picture may still show an old detail, so check it yourself.</p>}
      {seen?.media && (
        <div className="mt-4 grid grid-cols-2 gap-4">
          {[["old", "Old"], ["new", "New"]].map(([k, n]) => (
            <figure key={k}>
              <figcaption className="mb-1.5 text-xs text-muted">{n}</figcaption>
              {seen.media.kind === "video" ? <video src={seen.media[k]} controls playsInline preload="metadata" className="w-full rounded-xl ring-1 ring-line" />
                : <img src={seen.media[k]} alt={`${n} version of ${item.name}`} className="w-full rounded-xl ring-1 ring-line" />}
            </figure>
          ))}
        </div>
      )}
      {seen?.lines?.length > 0 && (
        <dl className="mt-4 divide-y divide-line text-sm">
          {seen.lines.map((x) => (
            <div key={x.what} className="py-3">
              <dt className="mb-1 text-xs text-muted">{x.what}</dt>
              <dd className="grid gap-1 sm:grid-cols-2 sm:gap-4">
                <span className="break-words text-muted"><span className="sr-only">Old: </span><s>{x.old || "Nothing"}</s></span>
                <span className="break-words font-medium text-strong"><span className="sr-only">New: </span>{x.new}</span>
              </dd>
            </div>
          ))}
        </dl>
      )}
    </li>
  );
}

/** One page: make the new version, look at both, then choose. */
function PageRow({ page }) {
  const [made, setMade] = useState(null);
  const [using, setUsing] = useState("now");
  const [show, setShow] = useState("fresh");  // on a phone, one at a time
  const [busy, run] = useAction();
  const use = (which) => run(async () => { await post(`/api/sites/${page.id}/versions/${made[which]}/restore`); setUsing(which); setShow(which); });
  return (
    <li className="rounded-2xl bg-surface p-4 ring-1 ring-line">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="flex min-w-0 items-center gap-2 font-medium text-strong"><span className="truncate">{page.name}</span>{page.live && <Chip tone="success">Live</Chip>}</p>
        {!made ? <Button size="sm" busy={busy} onClick={() => run(async () => { setMade(await post(`/api/new/pages/${page.id}`)); })}>Show me the new version</Button>
          : using === "now" ? <Button size="sm" busy={busy} onClick={() => use("fresh")}>Use the new one</Button>
            : <span className="flex items-center gap-3 text-sm text-success"><Check className="size-4" aria-hidden /> Using the new one <Button size="sm" variant="ghost" busy={busy} onClick={() => use("now")}>Go back to the old one</Button></span>}
      </div>
      {busy && !made && <p role="status" className="mt-2 text-sm text-muted">Making it. Your page stays as it is.</p>}
      {made?.left?.length > 0 && <p className="mt-2 text-sm text-warm">Still to change by hand: {made.left.map((k) => `“${setupCopy(readUiLang()).found[k]}”`).join(", ")}. <Link className="underline" to="/app/pages">Open the page</Link></p>}
      {made && (
        <>
          <div role="group" aria-label="Show" className="mt-4 flex gap-2 sm:hidden">
            {[["now", "Old"], ["fresh", "New"]].map(([k, n]) => <button key={k} type="button" aria-pressed={show === k} onClick={() => setShow(k)} className={cx("h-10 flex-1 rounded-lg text-sm font-medium", show === k ? "bg-brand/15 text-brand" : "text-muted ring-1 ring-line")}>{n}</button>)}
          </div>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            {[["now", "Old"], ["fresh", "New"]].map(([k, n]) => (
              <figure key={k} className={cx(show !== k && "max-sm:hidden")}>
                <figcaption className="mb-1.5 text-xs text-muted max-sm:sr-only">{n}</figcaption>
                <iframe title={`${n} version of ${page.name}`} src={`/api/sites/${page.id}/preview?version=${made[k]}`} sandbox="allow-scripts" className={cx("h-[32rem] w-full rounded-xl bg-surface", using === k ? "ring-2 ring-brand" : "ring-1 ring-line")} />
              </figure>
            ))}
          </div>
        </>
      )}
    </li>
  );
}
