import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { CalendarClock } from "lucide-react";
import { toast } from "sonner";
import { LoadError } from "../../components/LoadError";
import { PastAdsNote } from "../../components/PastAdsNote";
import { Button, Checkbox, Chip, Empty, Field, ListSkeleton, PageHeader } from "../../components/ui";
import { del, get, post } from "../../lib/api";
import { useAction, useApi } from "../../lib/hooks";

const NAMES = { instagram: "Instagram", facebook: "Facebook page" };
const STATUS = {
  scheduled: ["Planned", "brand"], posting: ["Posting now", "brand"], posted: ["Posted", "neutral"],
  partly: ["Partly posted", "attention"], failed: ["Didn't go out", "danger"],
};
const when = (iso) => new Date(iso).toLocaleString("en-IN", { weekday: "short", day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });

/** 11 in the morning, `days` from today, the way a datetime-local input wants it. */
function morning(days) {
  const d = new Date();
  d.setDate(d.getDate() + days);
  const two = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}T11:00`;
}

/** The posts made at sign-up: the owner reads them, changes what they like, and approves them all at once. */
function Approve({ drafts, connected, onPlanned }) {
  const [rows, setRows] = useState([]);
  const [targets, setTargets] = useState(["instagram", "facebook"]);
  const [error, setError] = useState("");
  const [busy, run] = useAction();
  useEffect(() => { setRows(drafts.map((d, i) => ({ ...d, on: true, at: morning(1 + i * 2) }))); }, [drafts]);
  const change = (id, part) => setRows((all) => all.map((r) => (r.id === id ? { ...r, ...part } : r)));
  const chosen = rows.filter((r) => r.on);

  const connect = () => run(async () => {
    window.location.href = (await get(`/api/integrations/meta/connect?back=${encodeURIComponent("/app/posts")}`)).url;
  });
  const approve = () => run(async () => {
    setError("");
    try {
      await post("/api/social/plan", { posts: chosen.map((r) => ({ media_url: r.url, caption: r.caption, targets, post_at: new Date(r.at).toISOString() })) });
    } catch (e) { setError(e.message); return; }
    toast.success(chosen.length === 1 ? "Post planned" : `${chosen.length} posts planned`);
    await onPlanned();
  });

  return (
    <section className="card mb-6 p-4 sm:p-5">
      <h2 className="text-body-lg font-medium text-strong">Your first posts are ready</h2>
      <p className="mt-1 text-sm text-muted">Check the words and days. Nothing goes out until you approve.</p>
      <ul className="mt-5 grid gap-6">
        {rows.map((r, i) => (
          <li key={r.id} className="grid gap-4 sm:grid-cols-[10rem_minmax(0,1fr)]">
            <img src={r.url} alt={`Post ${i + 1}`} className="aspect-square w-40 rounded-xl object-cover" />
            <div className="grid min-w-0 content-start gap-3">
              <Checkbox checked={r.on} onChange={(on) => change(r.id, { on })} label={`Include post ${i + 1}`} />
              <Field label={`Caption for post ${i + 1}`}>
                <textarea className="input min-h-20" maxLength={2200} value={r.caption} disabled={!r.on} onChange={(e) => change(r.id, { caption: e.target.value })} />
              </Field>
              <Field label={`Day and time for post ${i + 1}`}>
                <input className="input" type="datetime-local" value={r.at} disabled={!r.on} onChange={(e) => change(r.id, { at: e.target.value })} />
              </Field>
            </div>
          </li>
        ))}
      </ul>
      <div className="mt-5 flex flex-wrap items-center gap-4 border-t border-line pt-5">
        {Object.entries(NAMES).map(([t, label]) => (
          <Checkbox key={t} label={label} checked={targets.includes(t)}
            onChange={(on) => setTargets((all) => (on ? [...all, t] : all.filter((x) => x !== t)))} />
        ))}
        {connected
          ? <Button className="sm:ml-auto" variant="accent" busy={busy} onClick={approve} disabled={!chosen.length || !targets.length || chosen.some((r) => !r.at)}>
              Approve {chosen.length === 1 ? "1 post" : `${chosen.length} posts`}
            </Button>
          : <Button className="sm:ml-auto" variant="accent" busy={busy} onClick={connect}>Connect Meta to post</Button>}
      </div>
      {!connected && <PastAdsNote />}
      {error && (
        <p role="alert" className="mt-3 text-sm text-danger">
          {error}{error.includes("Settings →") && <> <Link className="font-medium text-brand hover:underline" to="/app/settings?tab=integrations">Open Settings</Link></>}
        </p>
      )}
    </section>
  );
}

function Row({ p, onChange }) {
  const [busy, run] = useAction();
  const [label, tone] = STATUS[p.status];
  return (
    <li className="flex flex-wrap items-start gap-4 border-b border-line py-4 last:border-0">
      {p.kind === "video"
        ? <video src={p.media_url} className="size-16 shrink-0 rounded-lg object-cover" muted playsInline />
        : <img src={p.media_url} alt="" className="size-16 shrink-0 rounded-lg object-cover" />}
      <div className="min-w-0 flex-1 basis-48">
        <p className="line-clamp-2 break-words text-sm text-strong">{p.caption || "No caption"}</p>
        <p className="mt-1 text-sm text-muted">{when(p.posted_at || p.post_at)} · {p.targets.map((t) => NAMES[t]).join(" and ")}</p>
        {p.error && ["failed", "partly"].includes(p.status) && <p className="mt-1 text-sm text-danger">{p.error}</p>}
      </div>
      <Chip tone={tone}>{label}</Chip>
      {p.status === "scheduled" && (
        <Button variant="subtle" size="sm" busy={busy} aria-label={`Cancel the post planned for ${when(p.post_at)}`}
          onClick={() => run(async () => { try { await del(`/api/social/posts/${p.id}`); } finally { await onChange(); } }, "Post cancelled")}>Cancel</Button>
      )}
    </li>
  );
}

/** What is planned, what went out, and the sign-up posts waiting for a yes (backend: app/routers/social.py). */
export default function Posts() {
  const drafts = useApi("/api/social/drafts");
  const posts = useApi("/api/social/posts");
  const [params] = useSearchParams();
  const refresh = () => Promise.all([drafts.reload(), posts.reload()]);
  useEffect(() => { if (params.get("connected")) toast.success("Meta connected"); }, []); // eslint-disable-line react-hooks/exhaustive-deps
  const failed = drafts.error || posts.error;
  const shown = (posts.data || []).filter((p) => p.status !== "cancelled");
  const open = shown.filter((p) => ["scheduled", "posting"].includes(p.status)).reverse(); // the next one first
  const done = shown.filter((p) => !["scheduled", "posting"].includes(p.status));
  return (
    <div>
      <PageHeader icon={CalendarClock} title="Posts" subtitle="What goes out on Instagram and Facebook, and when" />
      {failed ? <LoadError error={failed} what="your posts" onRetry={refresh} />
        : drafts.loading || posts.loading ? <ListSkeleton /> : (
          <>
            {drafts.data.posts.length > 0 && <Approve drafts={drafts.data.posts} connected={drafts.data.connected} onPlanned={refresh} />}
            {[["Planned", open], ["Earlier", done]].map(([title, list]) => list.length > 0 && (
              <section key={title} className="card mb-6 p-4 sm:p-5">
                <h2 className="text-body-lg font-medium text-strong">{title}</h2>
                <ul>{list.map((p) => <Row key={p.id} p={p} onChange={refresh} />)}</ul>
              </section>
            ))}
            {!shown.length && !drafts.data.posts.length && (
              <Empty icon={CalendarClock} title="No posts yet" text="Make a picture, then press its share button to post it now or plan it for later."
                action={<Link className="btn-primary" to="/app/pictures">Make a picture</Link>} />
            )}
          </>
        )}
    </div>
  );
}
