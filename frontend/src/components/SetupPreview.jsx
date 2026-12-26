// design-check: allow-file (mock-ups of a Facebook Page and an Instagram profile at their real sizes and colours)
import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Copy, Download, Globe, ImagePlus, Phone } from "lucide-react";
import { toast } from "sonner";
import AdPlacements from "./AdPlacements";
import { MetaGuide } from "./MetaGuide";
import { Button } from "./ui";
import { api, get, post } from "../lib/api";

const NONE = new Set();

function Part({ title, note, children, action }) {
  return (
    <section className="min-w-0">
      <div className="mb-3 flex min-h-8 items-center justify-between gap-3">
        <h2 className="text-body-lg font-medium text-strong">{title}</h2>
        {action}
      </div>
      {children}
      {note && <p className="mt-3 text-sm text-muted">{note}</p>}
    </section>
  );
}

/** Their page, live, drawn at desktop width and scaled to fit. */
function Website({ siteId, busy, version }) {
  const box = useRef(null);
  const [scale, setScale] = useState(0.4);
  useEffect(() => {
    const seen = new ResizeObserver(([e]) => setScale(e.contentRect.width / 1280));
    if (box.current) seen.observe(box.current);
    return () => seen.disconnect();
  }, []);
  return (
    <div ref={box} className="relative aspect-[16/10] overflow-hidden rounded-xl bg-surface-2 ring-1 ring-line">
      {siteId && !busy ? (
        <iframe key={version} title="Your website" src={`/api/sites/${siteId}/preview`} sandbox="allow-scripts" tabIndex={-1} inert="" aria-hidden="true"
          style={{ transform: `scale(${scale})` }} className="pointer-events-none h-[800px] w-[1280px] origin-top-left border-0 bg-white" />
      ) : <p className="grid size-full place-items-center text-sm text-muted" role="status">Making your website…</p>}
    </div>
  );
}

function Face({ p, className }) {
  const src = p.face || p.logo;
  return src
    ? <img src={src} alt="" className={`${className} rounded-full bg-white object-contain ring-1 ring-black/10`} />
    : <span className={`${className} grid place-items-center rounded-full text-2xl font-bold text-white`} style={{ background: p.colors[0] }}>{(p.name || "A")[0].toUpperCase()}</span>;
}

function FacebookPage({ p }) {
  return (
    <div className="overflow-hidden rounded-xl bg-white text-[#050505] ring-1 ring-black/10">
      {p.cover ? <img src={p.cover} alt="" className="aspect-[1640/624] w-full object-cover" /> : <div className="aspect-[1640/624]" style={{ background: p.colors[0] }} />}
      <div className="px-4 pb-4">
        <Face p={p} className="relative -mt-8 size-20 border-4 border-white" />
        <p className="mt-2 text-xl font-bold leading-tight">{p.name}</p>
        {p.about && <p className="mt-2 text-sm leading-snug">{p.about}</p>}
        <ul className="mt-3 space-y-1.5 text-sm text-[#65676b]">
          {p.phone && <li className="flex items-center gap-2"><Phone className="size-4 shrink-0" /> {p.phone}</li>}
          {p.website && <li className="flex min-w-0 items-center gap-2"><Globe className="size-4 shrink-0" /> <span className="truncate">{p.website.replace(/^https?:\/\//, "")}</span></li>}
        </ul>
      </div>
    </div>
  );
}

function InstagramProfile({ p }) {
  return (
    <div className="overflow-hidden rounded-xl bg-white text-[#0f1419] ring-1 ring-black/10">
      <p className="border-b border-black/10 px-4 py-2.5 text-sm font-semibold">{p.handle}</p>
      <div className="flex gap-4 p-4">
        <Face p={p} className="size-16 shrink-0" />
        <div className="min-w-0 text-sm leading-snug">
          <p className="font-semibold">{p.name}</p>
          <p className="whitespace-pre-line break-words">{p.bio}</p>
        </div>
      </div>
      {p.posts.length > 0 && (
        <div className="grid grid-cols-3 gap-0.5">
          {p.posts.map((x) => <img key={x.id} src={x.url} alt={x.caption} className="aspect-square w-full object-cover" />)}
        </div>
      )}
    </div>
  );
}

/** The end of sign-up: everything AIMVA made in the owner's own brand, then one button to connect and post it.
 *  Says only what Meta lets us do (backend/app/page_kit.py): empty parts of a Facebook Page are filled for them, an
 *  Instagram profile they copy across. */
export function SetupPreview({ busy, details, t }) {
  const navigate = useNavigate();
  const [p, setP] = useState(null);
  const [going, setGoing] = useState(false);
  const [guide, setGuide] = useState(false);
  const [adding, setAdding] = useState(false);
  const picker = useRef(null);
  const first = useRef(details);
  useEffect(() => {
    const changed = !busy && first.current !== details;  // new name or area: the pictures carry it, so draw them again
    first.current = details;
    (changed ? post("/api/start/preview") : get("/api/start/preview")).then(setP).catch((e) => toast.error(e.message));
  }, [busy, details]);
  if (!p) return <div className="mt-8 h-64 animate-pulse rounded-xl bg-surface-2" role="status" aria-label="Loading" />;

  const next = p.ad ? `/app/campaigns/meta?id=${p.ad.id}&launch=1` : "/app";
  const connect = async () => {
    if (p.connected) { navigate(next, { replace: true }); return; }
    setGoing(true);
    try { window.location.href = (await get(`/api/integrations/meta/connect?back=${encodeURIComponent(next)}`)).url; }
    catch (e) { toast.error(e.message); setGoing(false); }
  };
  const addPhotos = async (files) => {
    setAdding(true);
    try {
      for (const file of files.slice(0, 3)) {
        const form = new FormData();
        form.append("file", file);
        form.append("kind", "image");
        await api("/api/brand/assets", { method: "POST", form });
      }
      setP({ ...(await post("/api/start/preview")), version: Date.now() });  // the website shows the photos too
    } catch (e) { toast.error(e.message); }
    setAdding(false);
  };
  const copyBio = () => navigator.clipboard.writeText(p.bio).then(() => toast.success("Bio copied"), () => toast.error("Couldn't copy. Select the words and copy them."));
  return (
    <>
      {(p.sample_photos || p.no_photos) && !busy && (
        <div className="mt-6 flex flex-wrap items-center gap-3 rounded-xl bg-surface-2 px-4 py-3">
          <p className="min-w-0 flex-1 text-sm text-ink">{p.sample_photos ? "The photos are samples. Your own photos bring more customers." : "Add up to 3 photos of your work. We'll put them on your website, posts and ad."}</p>
          <Button size="sm" busy={adding} onClick={() => picker.current?.click()}><ImagePlus className="size-4" /> {p.sample_photos ? "Use my photos" : "Add photos"}</Button>
          <input ref={picker} type="file" hidden multiple accept="image/png,image/jpeg,image/webp" aria-label="Use my photos"
            onChange={(e) => { const picked = [...e.target.files]; e.target.value = ""; if (picked.length) addPhotos(picked); }} />
        </div>
      )}
      <div className="mt-8 grid items-start gap-x-8 gap-y-10 lg:grid-cols-2">
        <div className="grid min-w-0 gap-y-10">
        <Part title="Your website"><Website siteId={p.site_id} busy={busy} version={p.version} /></Part>
        <Part title="Your Instagram profile"
          note={`Instagram doesn't let apps change a profile, so copy these across yourself.${p.has_instagram ? "" : ` “${p.handle}” is only a suggestion and may be taken.`}`}
          action={p.bio && <button type="button" className="btn-subtle btn-sm" onClick={copyBio}><Copy className="size-4" /> Copy bio</button>}>
          <InstagramProfile p={p} />
          {p.posts.length > 0 && (
            <div className="mt-3 flex flex-wrap gap-2">
              <button type="button" className="btn-subtle btn-sm" disabled={busy} onClick={() => navigate("/app/posts", { replace: true })}>Plan these posts</button>
              {p.face && <a className="btn-subtle btn-sm" href={p.face} download="profile-picture.jpg"><Download className="size-4" /> Profile picture</a>}
              {p.posts.map((x, i) => <a key={x.id} className="btn-subtle btn-sm" href={x.url} download={`post-${i + 1}.jpg`}><Download className="size-4" /> Post {i + 1}</a>)}
            </div>
          )}
        </Part>
        </div>
        <div className="grid min-w-0 gap-y-10">
        <Part title="Your Facebook Page"
          note="No Page yet? We'll guide you. When you connect, AIMVA fills in what's empty and leaves the rest as it is.">
          <FacebookPage p={p} />
        </Part>
        {p.ad && <Part title="Your first ad"><AdPlacements creative={p.ad.creative} brand={p.name} logo={p.face || p.logo} domain={(p.website || "").replace(/^https?:\/\//, "").split("/")[0]} platform="meta" connected={NONE} still quiet /></Part>}
        </div>
      </div>
      <div className="mt-10 flex flex-wrap items-center justify-end gap-4 border-t border-line pt-6">
        <p className="mr-auto text-sm text-muted">Nothing is posted and no money is spent until you approve it.</p>
        <button type="button" className="btn-subtle" disabled={busy} onClick={() => navigate(p.site_id ? `/app/pages?site=${p.site_id}` : "/app/pages", { replace: true })}>Open my page</button>
        <Button variant="accent" onClick={p.connected ? connect : () => setGuide(true)} disabled={busy}>{p.connected ? "Post my ad" : "Connect Meta"}</Button>
      </div>
      <MetaGuide open={guide} onClose={() => setGuide(false)} p={p} t={t} onConnect={connect} busy={going} />
    </>
  );
}
