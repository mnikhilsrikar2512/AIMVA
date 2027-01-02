// Profit, loss or neither (owner 2026-12-04: "red for loss, green for profit, yellow for NPNL" = no profit, no loss).
// One place decides the colour, so Home and Results never disagree. Yellow is the warm token (amber-brown, 4.9:1 on white).
export const TONE = {
  good: { text: "text-success", dot: "bg-success", chip: "border-transparent bg-success-soft text-success", stroke: "var(--color-success)" },
  bad: { text: "text-danger", dot: "bg-danger", chip: "border-transparent bg-danger/10 text-danger", stroke: "var(--color-danger)" },
  even: { text: "text-warm", dot: "bg-warm", chip: "border-transparent bg-warm-soft text-warm", stroke: "var(--color-warm)" },
};

/** A % change, judged by what is better for the business: "up" for leads and sales, "down" for costs and wait times.
 *  Within ±3%, or with nothing to compare against, it is neither. */
export function deltaTone(pct, betterWhen = "up") {
  if (pct == null || !Number.isFinite(pct) || Math.abs(pct) <= 3) return "even";
  return (pct > 0) === (betterWhen === "up") ? "good" : "bad";
}

/** A campaign: making money (cheap leads, spend more), losing it (fix, pause, needs a look), or neither yet. */
export function campaignTone(health, verdict) {
  if (verdict === "scale" || health === "great") return "good";
  if (verdict === "fix" || verdict === "pause" || health === "attention") return "bad";
  return "even";
}

/** Cost per lead against the target: at or under it, up to 10% over, or more. */
export function targetTone(cpl, target) {
  if (!cpl || !target) return null;
  return cpl <= target ? "good" : cpl <= target * 1.1 ? "even" : "bad";
}

/** Average of the products' own targets, or null when none is set. */
export const productTarget = (products = []) => {
  const t = products.map((p) => p.target_cpl).filter(Boolean);
  return t.length ? t.reduce((a, b) => a + b, 0) / t.length : null;
};

/** How ready a lead is (backend lead_quality.py decides; owner, 2026-12-26). The word and the reason always sit beside the dot. */
export const LEAD_TONE = {
  green: { word: "Ready", dot: "bg-success", edge: "border-l-success" },
  yellow: { word: "Interested", dot: "bg-lead-yellow", edge: "border-l-lead-yellow" },
  orange: { word: "Not sure yet", dot: "bg-lead-orange", edge: "border-l-lead-orange" },
  red: { word: "Fake", dot: "bg-danger", edge: "border-l-danger" },
};

/** Someone from the owner's own customer list: they didn't ask here, so there is no date to show. */
export const fromList = (l) => l.source === "import";

/** Why a lead was lost, in the order they are offered (backend/app/routers/leads.py LOST). */
export const LOST_WHY = { price: "Too expensive", elsewhere: "Bought elsewhere", later: "Not now", no_answer: "Never answered", other: "Another reason" };
