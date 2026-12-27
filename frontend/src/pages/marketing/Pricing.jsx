// Pricing: the three public plans, what every plan includes, early access, and the money questions.
// Plan names, prices and limits come from the backend (GET /api/billing/plans, defined once in backend/app/billing.py).
// FALLBACK mirrors it so the page paints at once and still works if the API is down; the fetched list wins.
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, Check, ChevronDown } from "lucide-react";
import { FinalCta, MarketingLayout, cx, signupHref, useSeo } from "../../components/marketing/Site";
import { useAuth } from "../../lib/auth";
import { get } from "../../lib/api";

const FALLBACK = [
  { id: "starter", name: "Starter", price_inr: 1999, limits: { projects: 1, seats: 1, sites: 3, images: 150, videos: 5, voice_minutes: 60, ai_actions: null } },
  { id: "growth", name: "Growth", price_inr: 4999, limits: { projects: 3, seats: 1, sites: 10, images: 600, videos: 25, voice_minutes: 300, ai_actions: null } },
  { id: "agency", name: "Pro", price_inr: 12999, limits: { projects: 10, seats: 1, sites: 50, images: 2000, videos: 100, voice_minutes: 1000, ai_actions: null } },
  { id: "payg", name: "Pay as you go", price_inr: 0, limits: { projects: 1, seats: 1, sites: 1, images: 0, videos: 0, voice_minutes: 0, ai_actions: null } },
  { id: "enterprise", name: "Enterprise", price_inr: null, limits: { projects: null, seats: null, sites: null, images: 5000, videos: 250, voice_minutes: 3000, ai_actions: null } },
];
const ADDONS_FALLBACK = [
  { id: "pictures_100", name: "100 more pictures", price_inr: 599, kind: "pack" },
  { id: "videos_10", name: "10 more videos", price_inr: 999, kind: "pack" },
  { id: "minutes_100", name: "100 more call minutes", price_inr: 899, kind: "pack" },
  { id: "business_1", name: "One more business", price_inr: 999, kind: "monthly" },
  { id: "seat_1", name: "One helper (editor)", price_inr: 299, kind: "monthly" },
  { id: "pages_5", name: "5 more live pages", price_inr: 499, kind: "monthly" },
];
const ADDON_GROUPS = [["pack", "Packs", "One-time. Use within 60 days, after your plan's own allowance."], ["monthly", "Monthly", "Renews with your plan. Cancel any time."]];

const FOR = {
  starter: "One business getting its first steady leads.",
  growth: "Running ads every week, more than one page or branch.",
  agency: "Several businesses, or a lot of video and calls.",
  payg: "No monthly fee. Buy packs of pictures, videos and call minutes when you need them. Just you, the owner.",
  enterprise: "A team with admin, editor and client logins, client approvals and limits set for you.",
};
const RECOMMENDED = "growth";

// [meter, label, monthly?]
const ROWS = [
  ["projects", ["business", "businesses"], false],
  ["seats", ["person on the team", "people on the team"], false],
  ["sites", ["live page", "live pages"], false],
  ["images", "AI pictures and edits", true],
  ["videos", "AI videos", true],
  ["voice_minutes", "call assistant minutes", true],
  ["ai_actions", "pages, ads and messages written for you", false],
];

const EVERY_PLAN = [
  "No cap on WhatsApp replies: every new lead is welcomed in seconds, in 10 Indian languages",
  "Every lead from every ad, page and call in one list",
  "Ad drafts for Facebook and Instagram",
  "WhatsApp voice notes from customers heard and answered",
  "Send brochures, files, coupons and links to customers",
  "One results page: what came in, what it cost and what to do next",
  "Connect Google Sheets, Google Calendar and the form on your own website",
  "One bill for all your businesses, with what each one used",
  "Download your leads as Excel, CSV or PDF any time",
];

const FAQ = [
  ["Can someone else work with me?", "Yes. Starter, Growth and Pro are for you, the owner, and you can add one helper for ₹299 a month. Pay as you go is just you. For a full team with admin, editor and client logins, choose Enterprise."],
  ["Is AIMVA free right now?", "Yes. While AIMVA is in early access everything is free and nothing asks for a card. The prices on this page apply once paid plans start, and we'll tell you at least 30 days before that happens."],
  ["Does one plan cover more than one business?", "Yes. Starter covers one business, Growth three and Pro ten. They share one allowance and one bill, and you see what each one used."],
  ["What happens when I run out?", "The thing you ran out of, say pictures or call minutes, pauses until your month resets, you add a pack, or you move up a plan. Your pages stay live and new leads keep coming in."],
  ["What isn't included?", "Your ad spend goes straight to Meta (Facebook and Instagram). Messages from your own WhatsApp Business number and calls from your own phone number are billed by those providers."],
  ["Can I change or cancel?", "Any time. Cancelling stops the next renewal and you keep your plan to the end of the month you paid for. Part-months aren't refunded; the refund policy has the details."],
];

const num = (n) => n.toLocaleString("en-IN");
const inr = (n) => `₹${num(n)}`;
const yearlyOf = (p) => p.price_yearly_inr ?? (p.price_inr ? p.price_inr * 10 : null);  // 2 months free (billing.YEARLY_MONTHS)

/** Monthly / Yearly switch for the plan prices. */
export function BillingSwitch({ yearly, onChange }) {
  return (
    <div role="group" aria-label="Billing period" className="inline-flex rounded-full border border-line p-1 text-sm">
      {[[false, "Monthly"], [true, "Yearly · 2 months free"]].map(([y, label]) => (
        <button key={label} type="button" aria-pressed={yearly === y} onClick={() => onChange(y)}
          className={cx("min-h-9 rounded-full px-4", yearly === y ? "bg-white/10 font-semibold text-strong" : "text-muted hover:text-strong")}>
          {label}
        </button>
      ))}
    </div>
  );
}

/** A public list from the backend, shown from `fallback` until it arrives (or if it never does). */
function useLive(path, fallback) {
  const [list, setList] = useState(fallback);
  useEffect(() => {
    let live = true;
    get(path).then((p) => { if (live && Array.isArray(p) && p.length) setList(p); }).catch(() => {});
    return () => { live = false; };
  }, [path]);
  return list;
}

function AddOns({ addons }) {
  return (
    <section id="add-ons" className="border-t border-line">
      <div className="mx-auto grid max-w-6xl gap-10 px-4 py-14 sm:px-6 sm:py-20 lg:grid-cols-[0.8fr_1.2fr]">
        <div>
          <p className="text-sm font-semibold text-warm">Add-ons</p>
          <h2 className="serif-moment mt-2 text-h1 leading-[1.1] text-strong sm:text-display">Need more of one thing? Add just that.</h2>
          <p className="mt-4 max-w-sm text-body-lg leading-relaxed text-muted">On top of any paid plan. If you need several every month, the next plan up usually costs less.</p>
        </div>
        <div className="space-y-10">
          {ADDON_GROUPS.map(([kind, title, sub]) => (
            <div key={kind}>
              <p className="text-sm font-semibold text-strong">{title}</p>
              <p className="mt-1 text-sm text-muted">{sub}</p>
              <ul className="mt-3 divide-y divide-line border-y border-line">
                {addons.filter((a) => a.kind === kind).map((a) => (
                  <li key={a.id} className="flex items-baseline justify-between gap-4 py-3.5 text-base">
                    <span className="text-ink">{a.name}</span>
                    <span className="whitespace-nowrap font-semibold tabular-nums text-strong">{inr(a.price_inr)}{kind === "monthly" && <span className="font-normal text-muted"> / month</span>}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
          <p className="text-xs text-muted">Plus GST. Available after early access.</p>
        </div>
      </div>
    </section>
  );
}

function Plan({ plan, user, yearly }) {
  const perYear = yearly && plan.price_inr ? yearlyOf(plan) : null;
  const hot = plan.id === RECOMMENDED;
  return (
    <div className={cx("relative flex flex-col px-0 py-8 sm:px-8 lg:py-10", hot && "lg:bg-white/[0.03]")}>
      {/* A single bright hairline marks the recommended plan; no boxes. */}
      {hot && <span aria-hidden className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-[#5fe3f0] to-transparent" />}
      <div className="flex items-baseline justify-between gap-3">
        <h2 className="text-xl font-semibold text-strong">{plan.name}</h2>
        {hot && <span className="text-xs font-semibold uppercase tracking-wider text-brand">Recommended</span>}
      </div>
      <p className="mt-2 min-h-[2.75rem] text-body-lg leading-snug text-muted">{FOR[plan.id] || ""}</p>
      <p className="mt-6 flex items-baseline gap-1.5">
        <span className="font-display text-display font-semibold leading-none tracking-tight text-strong tabular-nums">{plan.price_inr == null ? "Custom" : inr(perYear ?? plan.price_inr)}</span>
        <span className="text-sm text-muted">{plan.price_inr == null ? "priced for your team" : perYear ? "a year + GST" : plan.price_inr ? "a month + GST" : "a month, pay per pack"}</span>
      </p>
      <p className="mt-2 text-xs text-muted">After early access. Free until then.</p>
      <ul className="mt-7 space-y-3 text-body-lg">
        {ROWS.filter(([k]) => k in plan.limits && plan.limits[k] !== 0).map(([k, label, monthly]) => (
          <li key={k} className="flex items-baseline gap-2.5">
            <span className="min-w-[4.5rem] text-right font-semibold tabular-nums text-strong">{plan.limits[k] == null ? "Unlimited" : num(plan.limits[k])}</span>
            <span className="text-ink">{Array.isArray(label) ? label[plan.limits[k] === 1 ? 0 : 1] : label}{monthly && <span className="text-muted"> / month</span>}</span>
          </li>
        ))}
      </ul>
      <div className="mt-9 flex flex-1 items-end">
        <Link to={plan.price_inr == null ? "/contact" : user ? "/app" : signupHref("pricing", `&plan=${plan.id}`)}
          className={cx("h-12 w-full justify-center text-body-lg", hot ? "mk-go btn-primary" : "btn-ghost")}>
          {plan.price_inr == null ? "Contact us" : user ? "Open app" : "Start free"} <ArrowRight className="size-4" />
        </Link>
      </div>
    </div>
  );
}

export default function Pricing() {
  const { user } = useAuth();
  const plans = useLive("/api/billing/plans", FALLBACK);
  const [yearly, setYearly] = useState(false);
  const addons = useLive("/api/billing/addons", ADDONS_FALLBACK);
  useSeo("Pricing", "AIMVA is free during early access. After that: Starter ₹1,999, Growth ₹4,999 and Pro ₹12,999 a month plus GST, one bill for all your businesses.");
  return (
    <MarketingLayout from="pricing">
      {/* A still glow instead of the landing's live light-field: nothing to animate here, so scrolling stays light. */}
      <div aria-hidden className="pointer-events-none fixed inset-0 -z-10 bg-[#03060b] bg-[radial-gradient(70%_45%_at_50%_0%,rgba(15,181,174,.28),transparent_70%),radial-gradient(45%_35%_at_85%_25%,rgba(244,162,28,.10),transparent_70%)]" />

      <section className="mx-auto max-w-6xl px-4 pb-10 pt-10 text-center sm:px-6 sm:pt-16 lg:pt-24">
        <p className="text-sm font-semibold text-warm">Pricing</p>
        <h1 className="serif-moment mx-auto mt-3 max-w-3xl text-display leading-[1.05] text-strong sm:text-6xl">
          Every lead answered, <span className="fx-grad">on every plan.</span>
        </h1>
        <p className="mx-auto mt-5 max-w-xl text-lg leading-relaxed text-muted">
          Free while AIMVA is in early access, with no card. These are the plans that start after, and you'll hear from us at least 30 days before.
        </p>
      </section>

      <section className="mx-auto max-w-6xl px-4 pb-6 sm:px-6">
        <div className="mb-6 flex justify-center"><BillingSwitch yearly={yearly} onChange={setYearly} /></div>
        <div className="grid divide-y divide-line border-y border-line lg:grid-cols-3 lg:divide-x lg:divide-y-0">
          {plans.filter((p) => p.price_inr).map((p) => <Plan key={p.id} plan={p} user={user} yearly={yearly} />)}
        </div>
        <div className="grid divide-y divide-line border-b border-line lg:grid-cols-2 lg:divide-x lg:divide-y-0">
          {plans.filter((p) => !p.price_inr).map((p) => <Plan key={p.id} plan={p} user={user} />)}
        </div>
        <p className="mt-5 text-center text-sm text-muted">
          Everything is free during early access, with no card. When the plans start, they're billed monthly in rupees, plus GST.
        </p>
      </section>

      <section className="border-t border-line">
        <div className="mx-auto grid max-w-6xl gap-10 px-4 py-14 sm:px-6 sm:py-20 lg:grid-cols-[0.8fr_1.2fr]">
          <div>
            <p className="text-sm font-semibold text-warm">In every plan</p>
            <h2 className="serif-moment mt-2 text-h1 leading-[1.1] text-strong sm:text-display">The part that wins the lead isn't extra.</h2>
          </div>
          <ul className="divide-y divide-line border-y border-line">
            {EVERY_PLAN.map((t) => (
              <li key={t} className="flex items-start gap-3 py-4 text-base leading-relaxed text-ink">
                <Check className="mt-1 size-4 shrink-0 text-brand" /> {t}
              </li>
            ))}
          </ul>
        </div>
      </section>

      <AddOns addons={addons} />

      <section id="faq" className="border-t border-line">
        <div className="mx-auto max-w-3xl px-4 py-14 sm:px-6 sm:py-20">
          <h2 className="serif-moment text-h1 leading-[1.1] text-strong sm:text-display">Money questions</h2>
          <div className="mt-8 divide-y divide-line border-y border-line">
            {FAQ.map(([q, a]) => (
              <details key={q} className="mk-faq group py-1">
                <summary className="flex cursor-pointer list-none items-center justify-between gap-4 py-4 text-title font-medium text-strong [&::-webkit-details-marker]:hidden">
                  {q}<ChevronDown className="size-5 shrink-0 text-muted transition group-open:rotate-180" />
                </summary>
                <p className="max-w-2xl pb-5 text-body-lg leading-relaxed text-muted">{a}</p>
              </details>
            ))}
          </div>
          <p className="mt-6 text-sm text-muted">More in the <Link to="/terms" className="text-strong underline underline-offset-4">terms</Link> and the <Link to="/refund" className="text-strong underline underline-offset-4">refund policy</Link>, or <Link to="/contact" className="text-strong underline underline-offset-4">ask us</Link>.</p>
        </div>
      </section>

      <FinalCta from="pricing" title="Start free. Decide later." />
    </MarketingLayout>
  );
}
