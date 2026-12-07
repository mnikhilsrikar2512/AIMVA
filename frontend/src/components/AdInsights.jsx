// What wins leads in the owner's trade (from AIMVA's own campaigns), festivals coming up, a link to a competitor's
// ads in Google's free library, and "write ads like this one" from an ad the owner pastes. See backend app/ad_insights.py.
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Button, Field } from "./ui";
import { get, post } from "../lib/api";

export default function AdInsights() {
  const [info, setInfo] = useState(null);
  const [rival, setRival] = useState("");
  const [product, setProduct] = useState("");
  const [example, setExample] = useState("");
  const [ads, setAds] = useState([]);
  const [busy, setBusy] = useState(false);

  useEffect(() => { get("/api/content/ad-insights").then(setInfo).catch(() => {}); }, []);

  const look = () => {
    get(`/api/content/ad-insights?competitor=${encodeURIComponent(rival)}`)
      .then((r) => window.open(r.link, "_blank", "noopener"))
      .catch(() => toast.error("Couldn't open their ads. Try again."));
  };
  const write = async () => {
    setBusy(true);
    try { setAds((await post("/api/content/ad-copy", { product, example })).variants || []); }
    catch { toast.error("Couldn't write the ads. Try again."); }
    finally { setBusy(false); }
  };

  return (
    <section className="mt-8 max-w-3xl space-y-4 rounded-lg border border-line p-4">
      <h2 className="text-title font-semibold">Learn from other ads</h2>
      {info?.trend && <p className="text-sm">{info.trend}</p>}
      {info?.tips?.length > 0 && (
        <ul className="list-disc pl-5 text-sm">
          {info.tips.map((t) => <li key={t.tip}>Ads like yours that {t.tip} got leads {Math.round(t.cheaper * 100)}% cheaper.</li>)}
        </ul>
      )}
      {info?.festivals?.length > 0 && (
        <p className="text-sm text-muted">Coming up: {info.festivals.map((f) => `${f.name} in ${f.days} days`).join(", ")}.</p>
      )}
      <div className="flex items-end gap-2">
        <Field label="See a competitor's ads" hint="Opens a free public ad library. You look, nothing is copied." className="flex-1">
          <input className="input" value={rival} onChange={(e) => setRival(e.target.value)} placeholder="Their website, e.g. example.in" />
        </Field>
        <Button variant="ghost" onClick={look} disabled={!rival.trim()}>Show their ads</Button>
      </div>
      <Field label="An ad you like" hint="Paste its words. We borrow the style, never the words, names or prices.">
        <textarea className="input min-h-20" value={example} onChange={(e) => setExample(e.target.value)} />
      </Field>
      <div className="flex items-end gap-2">
        <Field label="What you're selling" className="flex-1">
          <input className="input" value={product} onChange={(e) => setProduct(e.target.value)} placeholder="e.g. Bridal makeup package" />
        </Field>
        <Button onClick={write} disabled={busy || product.trim().length < 2 || !example.trim()}>{busy ? "Writing…" : "Write ads like it"}</Button>
      </div>
      {ads.map((a, i) => (
        <div key={i} className="rounded-md bg-surface-2 p-3 text-sm"><p className="font-medium">{a.headline}</p><p className="text-muted">{a.text}</p></div>
      ))}
    </section>
  );
}
