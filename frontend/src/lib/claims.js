// Ad-claim check before launch: flags words that Indian ad rules (ASCI Code, Drugs and Magic Remedies Act, RERA,
// SEBI/RBI) treat as risky unless the business can prove them. A warning only: the owner decides.
// See docs/legal/compliance-review.md section 7.
const RULES = [
  [/\b(cures?|cured|heals?|treats?|treatment for|remedy for|permanent(ly)? (cure|remove|relief))\b/i,
    "Health claims like \"cure\" or \"treatment\" are banned for many conditions unless proven and allowed by law."],
  [/\b(guarantee[sd]?|100\s?%|assured|risk[- ]free|no risk)\b/i,
    "\"Guaranteed\", \"100%\" or \"risk-free\" must be something you can prove and honour."],
  [/\b(returns?|interest|profit|earn)\b[^.]{0,40}\d+\s?%|\d+\s?%[^.]{0,40}\b(returns?|interest|profit)\b/i,
    "Promised returns or interest rates need SEBI/RBI/IRDAI registration and the required disclaimers."],
  [/\b(no\.?\s?1|number one|#1|best in|best[- ]selling|cheapest|lowest price|india'?s (best|top|largest))\b/i,
    "\"No. 1\", \"best\" or \"cheapest\" needs independent proof (ASCI)."],
  [/\b(lose|loss of|reduce)\b[^.]{0,30}\b(\d+\s?(kg|kilos?)|weight|fat)\b/i,
    "Weight-loss claims need scientific proof and are closely watched by ASCI."],
  [/\b(fair(er)?|whiten(ing)?|lighten(ing)?)\s+(skin|complexion)\b/i,
    "Skin-lightening claims break the ASCI guidelines on discrimination by skin colour."],
];
const REAL_ESTATE = /\b(flats?|apartments?|villas?|plots?|bhk|gated community|township|real estate)\b/i;
const RERA = /\brera\b/i;

/** Warnings for the given ad text pieces (headline, text, button...). Empty array = nothing flagged. */
export function claimWarnings(...parts) {
  const text = parts.filter(Boolean).join(" ");
  if (!text) return [];
  const out = RULES.filter(([re]) => re.test(text)).map(([, msg]) => msg);
  if (REAL_ESTATE.test(text) && !RERA.test(text)) out.push("Real-estate ads must show the project's RERA registration number where it applies.");
  return out;
}
