import { useState } from "react";
import { Check } from "lucide-react";
import { toast } from "sonner";
import { Button, Modal, cx } from "./ui";
import { post } from "../lib/api";
import { useApi } from "../lib/hooks";
import { useAuth } from "../lib/auth";

// Plan checkout (backend app/billing.py). Only shown once payments are switched on (FEATURE_PAYMENTS + Razorpay keys);
// the payment window is Razorpay's own, and the plan changes when Razorpay's webhook confirms the payment.
const CHECKOUT_JS = "https://checkout.razorpay.com/v1/checkout.js";
const rupees = (n) => `₹${Number(n).toLocaleString("en-IN")}`;
const LIMITS = [["images", "pictures", "picture"], ["videos", "videos", "video"], ["voice_minutes", "call minutes", "call minute"],
  ["projects", "businesses", "business"], ["seats", "people", "person"], ["sites", "live pages", "live page"]];

let checkoutScript;
const loadCheckout = () => (checkoutScript ||= new Promise((resolve, reject) => {
  if (window.Razorpay) return resolve(window.Razorpay);
  const s = document.createElement("script");
  s.src = CHECKOUT_JS;
  s.async = true;
  s.onload = () => resolve(window.Razorpay);
  s.onerror = () => { checkoutScript = null; reject(new Error("checkout failed to load")); };
  document.head.appendChild(s);
}));

function limitText(limits) {
  return LIMITS.map(([k, w, one]) => (limits[k] === null ? `Unlimited ${w}`
    : limits[k] != null ? `${Number(limits[k]).toLocaleString("en-IN")} ${limits[k] === 1 ? one : w}` : null))
    .filter(Boolean);
}

/** Pick a plan and pay. `billing` is /api/billing; `onPaid` reloads it. */
export function PlanPicker({ open, onClose, billing, onPaid }) {
  const { data: plans } = useApi(open ? "/api/billing/plans" : null, []);
  const { user } = useAuth();
  const [busy, setBusy] = useState("");

  const choose = async (plan) => {
    setBusy(plan.id);
    try {
      const d = await post("/api/billing/checkout", { plan: plan.id });
      let Razorpay = null;
      try { Razorpay = await loadCheckout(); } catch { /* blocked: fall back to Razorpay's own page */ }
      if (!Razorpay) {
        if (d.short_url) window.location.assign(d.short_url);
        return;
      }
      const rz = new Razorpay({
        key: d.key_id, subscription_id: d.subscription_id, name: "AIMVA", description: `${plan.name} plan, monthly`,
        prefill: { name: user?.name || "", email: user?.email || "" }, theme: { color: "#00696b" },
        handler: () => {
          toast.success(`Payment received. Your ${plan.name} plan starts in a minute.`);
          onClose();
          // The plan changes when Razorpay confirms (webhook): look again a few times.
          [3000, 10000, 30000].forEach((ms) => setTimeout(() => onPaid?.(), ms));
        },
        modal: { ondismiss: () => setBusy("") },
      });
      rz.on?.("payment.failed", (r) => toast.error(r?.error?.description || "The payment didn't go through. Nothing was charged."));
      rz.open();
    } catch (err) {
      toast.error(err.message);
    } finally {
      setBusy("");
    }
  };

  const current = billing?.status === "active" ? billing.plan : null;
  return (
    <Modal open={open} onClose={onClose} title="Choose your plan" wide>
      <p className="text-sm text-muted">One plan covers all your businesses. Prices are per month, plus 18% GST. Cancel any time.</p>
      <ul className="mt-4 grid gap-3 sm:grid-cols-3">
        {plans.map((p) => {
          const on = current === p.id;
          return (
            <li key={p.id} className={cx("flex flex-col rounded-2xl border p-4", on ? "border-brand bg-accent-soft/40" : "border-line")}>
              <p className="font-semibold text-strong">{p.name}</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums text-strong">{rupees(p.price_inr)}<span className="text-sm font-normal text-muted"> / month</span></p>
              <ul className="mt-3 flex-1 space-y-1.5 text-sm text-ink">
                {limitText(p.limits).map((t) => <li key={t} className="flex gap-2"><Check className="mt-0.5 size-3.5 shrink-0 text-brand" aria-hidden />{t}</li>)}
              </ul>
              <Button className="mt-4 w-full" variant={on ? "ghost" : "primary"} disabled={on || Boolean(busy)} busy={busy === p.id}
                onClick={() => choose(p)}>{on ? "Your plan" : `Choose ${p.name}`}</Button>
            </li>
          );
        })}
      </ul>
      <p className="mt-4 text-xs text-muted">Payments are handled by Razorpay (cards, UPI, net banking). AIMVA never sees your card details.</p>
    </Modal>
  );
}

