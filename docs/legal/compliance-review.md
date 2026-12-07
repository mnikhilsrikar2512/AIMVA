# AIMVA legal compliance review (draft, 7 December 2026)

Prepared by an AI assistant from the AIMVA code and settings, to give your lawyer and CA a head start.
**This is not legal advice.** Laws and rules cited below change often (DPDP Rules, IT Rules and TRAI rules were all
amended in 2025-26). A qualified Indian advocate must confirm every point marked **Lawyer** before launch.

Severity: **P0** = fix before taking paying customers. **P1** = fix within the first months. **P2** = good practice.

---

## 1. Summary: the ten things that matter most

| # | Issue | Severity | Who |
|---|---|---|---|
| 1 | Automated sales/follow-up calls to Indian numbers through an overseas carrier may breach TRAI's telemarketing rules (registered 140/160 series, DLT, consent). | P0 | Lawyer + you |
| 2 | No registered legal entity, address, GSTIN or Grievance Officer in the legal pages yet (placeholders). Razorpay KYC, Meta review and the IT Rules all need them. | P0 | You + CA |
| 3 | Lead data: AIMVA is the processor for its customers. There is no signed processing agreement (DPA). Draft added (`data-processing-addendum.md`). | P0 | Lawyer |
| 4 | Privacy policy promises "AI providers don't train on your data". Only true on paid API tiers. The free AI fallback (`FREE_AI`) and any free Gemini key break it. | P0 | You |
| 5 | Sign-up uses "by creating an account you agree" text, with no record of which version was accepted. DPDP needs a clear affirmative act and proof of notice. | P1 | Dev + lawyer |
| 6 | Pages AIMVA builds for customers can load Meta Pixel and Google Analytics with no cookie/consent banner. | P1 | Dev |
| 7 | AI-generated ads and pages: no labelling of synthetic content, no claim-check warning. ASCI and the 2026 IT Rules amendment on synthetic content apply. | P1 | Dev + lawyer |
| 8 | Meta app review needs a public data-deletion instructions URL (or callback). Google needs a "Limited Use" statement for Sheets/Ads data. Both added to the privacy draft. | P0 for app review | You |
| 9 | CERT-In 2022 directions: report cyber incidents within 6 hours and keep logs for 180 days in India. No process yet. | P1 | You + dev |
| 10 | Optional AI providers include one based in China (DeepSeek) and several US providers. Cross-border transfer is allowed under DPDP unless the government restricts a country, but customers will ask. Keep them off in production unless needed. | P2 | You |

---

## 2. Digital Personal Data Protection Act 2023 and DPDP Rules 2025

The Rules were notified in November 2025 and come into force in phases; most duties of Data Fiduciaries apply about
18 months after notification (around May 2027). **Lawyer:** confirm the exact dates and whether AIMVA could be notified
as a Significant Data Fiduciary (unlikely at launch).

AIMVA has two roles:

- **Data Fiduciary** for its own users (business owners, their helpers) and marketing-site visitors.
- **Data Processor** for its customers' leads (people who fill forms, call or WhatsApp the business). The customer
  business is the Data Fiduciary for those leads.

| Requirement | What AIMVA does today | Gap / action |
|---|---|---|
| Notice before consent: itemised data, purposes, how to withdraw, how to complain to the Data Protection Board (s.5, Rule 3) | Privacy page exists; lead forms show a consent line and link `/s/<slug>/privacy` | Privacy draft now itemises data and purposes. Notice must be available in English and, on request, any of the 22 Eighth Schedule languages. **Lawyer** |
| Consent: free, specific, informed, unambiguous, clear affirmative act (s.6) | Leads: stored in `lead_consent` ledger with text, source, hashed IP. Users: implied by sign-up text | Add an unticked checkbox (or clearly worded button) at sign-up and store terms/privacy version + timestamp. P1 |
| Withdrawal as easy as giving (s.6(4)) | STOP on WhatsApp works (`opt_out.py`), account delete works | Add a "withdraw consent / delete my data" link in every email and on the lead privacy notice. |
| Legitimate uses without consent (s.7) | n/a | Billing, legal obligations, fraud prevention may rely on s.7. **Lawyer** to confirm. |
| Rights: access, correction, erasure, grievance, nominee (s.11-14) | Export (`GET /api/account/export`) and delete (`POST /api/account/delete`) exist | Add a nominee option (can be manual by email). Answer requests within the period the Rules set (up to 90 days); policy says 30 days. |
| Security safeguards and breach notice (s.8(5)-(6), Rule 7) | Argon2 passwords, encrypted tokens, malware scanning, Sentry without PII | Write a breach plan: tell affected people without delay, and the Board within 72 hours with details. P1 |
| Retention and erasure (s.8(7), Rule 8) | Delete feature erases within 30 days | Set and publish retention periods (see privacy draft). Keep logs/traffic data at least 1 year as the Rules require. Inactive-account erasure applies only to listed large platforms, but a 2-year inactivity purge is good practice. |
| Children (s.9) | Business tool | Terms require users to be 18+. Lead forms could capture minors; DPA makes this the customer's job. |
| Processor contract (s.8(2)) | Short clause in Terms | Use the DPA draft. |
| Contact person (s.8(9)) | Placeholder | Publish a named contact / Grievance Officer with email. P0 |
| Cross-border transfer (s.16) | Google, fal, Twilio, Sentry, Meta process outside India | Allowed unless a country is blacklisted. Disclose countries in privacy policy (done). |
| Penalties | | Up to ₹250 crore per breach of security safeguards; up to ₹200 crore for breach-notice and children failures. |

## 3. Information Technology Act 2000 and Intermediary Rules 2021 (as amended)

AIMVA hosts pages its customers publish (`/s/<slug>`) and relays WhatsApp messages, so it is likely an
**intermediary** for that content. **Lawyer** to confirm.

| Requirement | Gap / action |
|---|---|
| Publish rules and privacy policy, and tell users not to host unlawful content (Rule 3(1)(a)-(b)) | Acceptable Use Policy drafted. Link it at sign-up and in the footer. |
| Grievance Officer: name, contact; acknowledge in 24 hours, resolve in 15 days (Rule 3(2)) | Grievance page drafted. Appoint a person. P0 |
| Remove content on court or government order within the deadline (36 hours in the 2021 Rules; the February 2026 amendment shortened some timelines to as little as 3 hours) and non-consensual intimate images within 24 hours or less | Need an admin "unpublish site" switch and an on-call email. **Lawyer** to confirm current timelines. |
| Synthetic (AI-generated) content: the 2026 amendment requires labelling and user declarations for AI-generated audio, images and video | Add a visible "Made with AI" label or metadata on generated videos and images, and a user declaration on publish. **Lawyer** to confirm scope for a tool (not a social platform). P1 |
| Keep user registration data 180 days after account deletion for law-enforcement requests (Rule 3(1)(h)) | Conflicts with "delete within 30 days". Keep a minimal record (name, email, phone, IPs, dates) for 180 days, and say so. Privacy draft does. |
| Reasonable security practices (s.43A, SPDI Rules 2011) | Largely replaced by DPDP once in force. Keep a written security policy (ISO 27001-style) for now. |
| E-contracts valid (s.10A) | Click-wrap is fine; keep version records. |
| CERT-In Directions (28 April 2022): report incidents within 6 hours, keep ICT logs 180 days within India, sync clocks to NTP | Set log retention to 180 days minimum, keep logs on an Indian server, add incident contact. P1 |

## 4. Consumer protection

- **Consumer Protection Act 2019** protects people who buy for personal use. Most AIMVA customers buy for business
  ("commercial purpose"), which is usually excluded, but sole proprietors and freelancers may still claim consumer
  status. Treat the rules as applying.
- **Consumer Protection (E-Commerce) Rules 2020**: show legal name, address, contact, grievance officer; clear price
  with taxes; refund and cancellation terms; no fake reviews. Refund page drafted.
- **Guidelines for Prevention and Regulation of Dark Patterns 2023 (CCPA)**: avoid drip pricing (show "+ 18% GST"
  next to every price), subscription traps (cancel must be as easy as subscribing), forced action, false urgency
  ("offer ends tonight" on the pricing page only if true). Check Pricing.jsx and PlanPicker. P1
- **Testimonials on the AIMVA site** must be real and from real customers (Fake reviews standard IS 19000:2022).

## 5. Payments, RBI and GST

- **Razorpay** needs: Privacy, Terms, Refund/Cancellation, Contact pages on the live domain, with legal name.
  Shipping policy: state "digital service, no physical shipping". Added to the refund draft.
- **RBI e-mandate rules** for recurring card/UPI payments: pre-debit notice at least 24 hours before each charge, extra
  authentication above ₹15,000. Razorpay sends these; Terms say so.
- **GST**: SaaS is taxable at 18% (SAC 9983). Register once turnover crosses ₹20 lakh, or earlier if you want input
  credit or sell to other states as a registered business. Issue tax invoices with your GSTIN, and capture the
  customer's GSTIN and state at checkout so businesses can claim input tax credit. Plan prices in code are "plus GST".
  Keep invoices at least 72 months from the due date of the annual return (CGST s.36), and 8 years under the
  Companies Act if a company. **CA**
- **Income tax / TDS**: business customers may deduct TDS (s.194J / 194C). Terms should say invoices are gross of TDS.
  **CA**

## 6. Calls, SMS, WhatsApp (highest operational risk)

**TRAI Telecom Commercial Communications Customer Preference Regulations 2018 (TCCCPR), amended 2024-25:**

- Promotional calls and messages to Indian numbers must come from registered telemarketers, on 140-series numbers
  (promotional) or 160/1600-series (service and transactional), with headers and templates registered on DLT.
- Calls from unregistered 10-digit numbers for commercial purposes can lead to the sender's telecom resources being
  disconnected and blacklisted. Penalties were raised in the 2025 amendment.
- Calling a person on DND is allowed only with their explicit, recorded consent for that sender, and only for the
  purpose consented to.

AIMVA today places calls through **Twilio** (`TWILIO_FROM_NUMBER`), often an overseas number, to call back leads who
ticked "Call me now", and reminder calls before booked visits. The consent ledger and a DND check (`dnd.py`,
`DND_PROVIDER` default `none`) exist.

Actions (P0):
1. **Lawyer** to decide whether a call back that the lead asked for, about that enquiry, counts as a "service"
   call or needs registration. Reminder calls for a booked visit are closer to transactional.
2. Use an Indian voice provider or an Indian number that is registered for commercial calls; avoid presenting a
   foreign number to Indian subscribers.
3. Turn on a DND lookup provider in production, or block calls without stored "call" consent.
4. Start every call with who is calling, on whose behalf, that it is an automated assistant, and how to stop.
   Keep transcript notice in the first sentence ("this call is transcribed").
5. Calling hours: respect 9 am to 9 pm (`call_hours.py` exists; check it).

**WhatsApp Business (Meta) policies:**
- Message only people who opted in to hear from that business on WhatsApp; honour opt-out (done via STOP).
- Outside the 24-hour window use approved templates only.
- WhatsApp Commerce Policy bans some goods/services (weapons, drugs, adult, gambling, some health and financial
  products). AUP mirrors this.
- Each customer business should own its WhatsApp Business account and accept Meta's terms itself (embedded signup),
  so it is the sender, not AIMVA.

**Meta Platform Terms (Facebook/Instagram ads, Lead Ads):** public privacy policy URL, data-deletion instructions, use
data only for the user's own purposes, delete when the user disconnects. Privacy draft has a data-deletion section.

**Google API Services User Data Policy:** privacy policy must say data from Google APIs (Sign-in, Sheets, Ads) is used
only to provide the feature, not sold, not used for ads, and humans read it only with consent or for security.
Added. Sheets scopes need Google's OAuth verification.

## 7. Advertising content (ASCI and sector laws)

- AIMVA writes ad copy and pictures; the **customer publishes** them. ASCI Code Chapter I (truthful, substantiated
  claims), Chapter III (no harmful content), and the Consumer Protection Act s.2(28) (misleading ads, endorser
  liability) apply to the advertiser.
- Sector rules the AI may break if asked: Drugs and Magic Remedies Act 1954 (cure claims), RERA (real-estate ads need
  the RERA number), SEBI/RBI/IRDAI (financial promises), Legal Metrology (price disclosure), Food Safety, education
  "guaranteed results", alcohol/tobacco surrogate ads.
- Actions: Terms put responsibility on the customer; AUP lists banned categories; add a pre-publish warning when the
  ad mentions cure, guaranteed, % returns, best/No.1, or real estate without a RERA number. P1 (dev)
- Celebrity names, faces or voices: courts in India (Delhi and Bombay High Courts, 2023-25) protect personality
  rights. Block prompts that ask for a named person's likeness or voice. P1 (dev)

## 8. AI-generated content and intellectual property

- **Copyright Act 1957**: whether AI output is copyrightable, and who the author is, is unsettled in India. The Terms
  assign to the customer whatever rights AIMVA has in outputs and make no promise of exclusivity or non-infringement.
- Users must own or have rights to logos, photos and text they upload. Takedown process for third-party IP claims is
  in the AUP / Grievance page.
- Model provider terms: each provider (Google, fal and the models it hosts) has its own use restrictions; some open
  models carry licences that forbid certain uses. AUP covers the common ones.
- Fonts: Inter and Noto are under the SIL Open Font License, fine for embedding. Vendored design data
  (`design_intel/LICENSE`) is MIT; keep the notice.
- Trademark: search and file "AIMVA" (class 9, 35, 42) before marketing spend. **Lawyer**

## 9. Contract and corporate

- Contract with a business under the Indian Contract Act 1872; arbitration under the Arbitration and Conciliation Act
  1996 (seat: your city). Courts clause in Terms.
- Limitation of liability (fees paid in last 12 months) and disclaimers are generally enforceable between businesses
  if reasonable; less so against consumers. **Lawyer**
- Stamp duty on click-wrap agreements is usually nil in practice; **Lawyer** to confirm for your state.
- Operate through a registered entity (Pvt Ltd or LLP) before charging; sole proprietorship carries unlimited personal
  liability.

## 10. Things in the code that the legal text depends on (keep true)

| Promise | Status (checked 7 Dec 2026) |
|---|---|
| Account export and delete | Exist (`backend/app/account.py`). |
| STOP stops all contact | Exists (`opt_out.py`) for WhatsApp; check calls and email too. |
| Lead consent recorded | Exists (`consent.py`, ledger, hashed IP). |
| No call audio recording, transcript only | True: no Twilio recording found. |
| Error reports without emails, cookies, IPs | True (`send_default_pii=False`). |
| Marketing-site analytics only after opt-in, page path only | True per the analytics thread (`SiteAnalytics.jsx`). |
| Uploads scanned for malware on our own server | True when `CLAMAV_HOST` is set (production refuses uploads if scanner down). |
| AI providers don't train on data | Only on paid tiers. Set `FREE_AI=false` (default) and use paid Gemini/fal keys in production. |
| Logs kept 1 year / 180 days in India | Not set up. |
| Accepted-version record for Terms | Not built. |

## 11. Remaining risks that need a qualified lawyer's sign-off

1. TRAI classification of AI call-backs and reminder calls; carrier and number choice (section 6).
2. Whether AIMVA is an intermediary and which 2026 IT Rules duties (synthetic content labelling, takedown timelines)
   apply.
3. DPDP: role split (fiduciary vs processor), the DPA, consent wording at sign-up, notice languages, response
   timelines, and phase-in dates.
4. Enforceability of the liability cap, disclaimers and auto-renewal against small proprietors who may be consumers.
5. Refund and cancellation terms against the CCPA dark-pattern guidelines.
6. Ownership and licensing of AI outputs, and indemnities in both directions.
7. Data retention periods (180-day IT Rules record vs 30-day deletion promise vs GST record keeping).
8. Cross-border transfer disclosures and any customer contracts that demand India-only processing.
9. Arbitration seat, governing law and stamp duty.
10. Trademark clearance for "AIMVA".

Your CA covers: GST registration and invoicing, TDS, entity choice, record keeping. Most of the list above is for an
advocate who practises technology / data-protection law, not a CA.
