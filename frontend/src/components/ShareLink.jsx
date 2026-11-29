// The live page's real address with Copy and Share on WhatsApp (layman walkthrough 2026-11-29: "Page published"
// showed a made-up your-business.aimva.in and no way to copy the link the owner is told to share).
import { useState } from "react";
import { Check, Copy, MessageCircle } from "lucide-react";
import { toast } from "sonner";
import { cx } from "./ui";

export function liveUrl(site) {
  if (!site) return "";
  if (site.custom_domain && site.domain_verified) return `https://${site.custom_domain}`;
  return site.deploy_url || site.url || "";
}

export function ShareLink({ url, className }) {
  const [copied, setCopied] = useState(false);
  if (!url) return null;
  const copy = async () => {
    try { await navigator.clipboard.writeText(url); setCopied(true); setTimeout(() => setCopied(false), 2500); }
    catch { toast("Press and hold the address to copy it."); }
  };
  return (
    <div className={cx("mx-auto max-w-md", className)}>
      <p className="break-all rounded-lg bg-surface-2 px-3 py-2 font-mono text-sm text-strong" data-testid="live-url">{url.replace(/^https?:\/\//, "")}</p>
      <div className="mt-2 flex flex-wrap justify-center gap-2">
        <button type="button" className="btn-primary btn-sm" onClick={copy}>{copied ? <Check className="size-4" /> : <Copy className="size-4" />} {copied ? "Copied" : "Copy link"}</button>
        <a className="btn-ghost btn-sm" href={`https://wa.me/?text=${encodeURIComponent(url)}`} target="_blank" rel="noreferrer"><MessageCircle className="size-4" /> Share on WhatsApp</a>
      </div>
    </div>
  );
}
