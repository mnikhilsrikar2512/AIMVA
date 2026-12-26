# AIMVA ad plans and build status

Moved out of `design.md` on 2026-12-23, so that file holds only the rules for screens. The section numbers are kept (12 to 14), because code comments cite them. Section 12 sets the ad path against each platform's real setup steps, 13 tracks the adoption ideas and what is built, 14 lists where the code and the owner's rules still disagree. When this file and `design.md` differ on how a screen looks or behaves, `design.md` wins.

## 12. Ads: from setup to first lead, per platform

This section sets the ad path against the four setup guides (Meta, Google, LinkedIn, X "Setup To First Lead", 2026-12-22). Each guide marks every step **Owner only** (identity, OTP, payment, legal), **AIMVA does it**, or **AIMVA drafts, owner approves**. The product follows those tags: AIMVA never types a password, OTP, card or UPI detail, and never starts spending without the owner pressing Launch. Every campaign AIMVA builds is created **PAUSED** (`meta_ads.py`).

Status key: **Built** = on main today. **Pilot** = needed for the 23 Dec pilot, owner or ops does it by hand. **After** = target after the pilot (V1 feature freeze).

### 12.1 Meta (Facebook and Instagram): the pilot platform

| Phase in the guide | Who | What AIMVA does | Status |
|---|---|---|---|
| 0. Gather details, offer, area, budget | Owner gives, AIMVA writes | Sign-up checklist collects idea, phone, logo, photos; AIMVA writes description, offer, copy, form questions, privacy page. | Built |
| 1. Personal Facebook login, 2FA, OTPs | Owner only | Nothing. A checklist line in the connect step at most. | After (checklist line) |
| 2. Facebook Page, Instagram, WhatsApp link | Owner only (OTP) | Fills only empty Page About, phone, website, profile and cover pictures (720×720, 1640×624). Ads run from the linked Instagram when there is one. | Built (#202, #212), not live-tested |
| 3. Business portfolio, verification | Owner only | Nothing. Never touch a portfolio the owner didn't pick for AIMVA. | Pilot (owner) |
| 4. Ad account: INR, Asia/Kolkata (locked forever) | Owner only | Picks the one usable INR ad account without asking; refuses a non-INR account with a plain message (`check_currency`). Checks account status and minimum daily budget (`check_account`). | Built |
| 5. Payment, prepaid UPI vs postpaid, GSTIN | Owner only | Launch checks the ad account (`GET /api/campaigns/meta/ready`). If Meta shows no card or UPI it points to Meta's billing page, but never blocks: prepaid balances can look unfunded. A refusal for no payment method still gets the friendly message. | Built; spend, GST and fee lines before Launch, see 12.1a |
| 6. Privacy policy, lead destination, OAuth | Owner approves OAuth | Every published page has `/s/<slug>/privacy`. Leadgen webhook subscribe plus a poller for paused forms. | Built |
| 7A. Campaign: Leads objective, special ad category | AIMVA drafts, owner approves | Leads objective; housing, credit and similar categories set from the trade (owner can override). | Built |
| 7B. Ad set: Page, budget, area, placements | AIMVA drafts, owner approves | Ad set budget, city audience, owner picks Facebook, Instagram or both; "Reach more people" turns on Advantage+ audience. | Built |
| 7C. Creative: 1080×1080 / 1080×1350, copy, CTA | AIMVA does it | Pictures from AIMVA's own generator, primary text, headline; SIGN_UP not BOOK_NOW with a form. | Built |
| 7D. Instant form: higher intent, name + phone + 1 question, thank-you screen | AIMVA drafts | `higher_intent`, thank-you text, privacy link. Click-to-WhatsApp is an alternative destination. | Built |
| 8. Publish | **Owner only** | The owner's Launch switches the paused campaign on. Status synced every 30 minutes; rejection shown in plain words. | Built; auto-rewrite after rejection is After |
| 9. Test lead before spend | **AIMVA team only** during the pilot | Lead Ads Testing Tool fires a real webhook. Its lead is marked Test (`leads.is_test`) and never counted. | Built, see 12.1a |
| 10. First real lead, follow-up, CAPI | Owner calls; AIMVA alerts | WhatsApp welcome in the lead's language, owner alert, Won / Qualified / Junk sent back through Conversions API once a dataset id is set. A caller who asks the call assistant for a person is emailed and pushed to the owner like a WhatsApp handover. | Built; dataset id is Pilot (owner) |

### 12.1a Pilot rules for the two Meta gaps (owner, 2026-12-22)

**Gap 1: a test lead counted as a real lead.** Fixed 2026-12-22: `leads.is_test` (migration 0028).
- Pilot rule, no build: only the AIMVA team sends a test lead, never the owner. Right after confirming it reached the inbox and WhatsApp, the team deletes it in AIMVA and in Meta's testing tool (Meta allows one test lead per form), and writes the time and lead name in the pilot log.
- If the owner saw it: "That was our test to check leads reach you. We have removed it."
- No test after real leads have started unless the team is watching live.
- **Built:** a lead is marked Test when it comes from Meta's Lead Ads Testing Tool (its dummy "<test lead" answers), from a team number in `TEST_LEAD_PHONES`, or from the owner's signed "Send yourself a test lead" link on /start. Test leads stay in the lead list with a Test label and still alert the owner (titled "Test lead"), but are left out of Home, Results, charts, story, weekly report, nightly summary, ad insights, the first-lead step, milestones and Meta signals. The owner can flip it on the lead ("Mark as test" / "Not a test"). The team's delete-and-log pilot rule above still stands.

**Gap 2: the real cost wasn't shown before Launch.** Meta adds 18% GST: ₹500 a day is charged as ₹590.
- Pilot rule, copy only (the one exception to the freeze, because hiding the charged amount breaks the trust rule in 13.4): the Launch confirmation shows "₹{budget}/day + 18% GST = ₹{budget × 1.18}/day charged by Meta. Pause anytime." **Built** in `Ads.jsx` (Meta only).
- The same line reaches the owner after Launch: AIMVA sends an email and a phone notification with it (`alerts.on_launch`, job `meta_launched`). **Built.** AIMVA has no WhatsApp channel to the owner (it only writes to leads from the business's own number), so during the pilot the team sends the WhatsApp copy by hand.
- The Launch button shows the charged amount too ("Spend ₹590 a day"), so the button and the line never disagree.
- **Built 2026-12-22:** the Launch step lists Ad spend, GST (18%), AIMVA fee ("Included in your plan": AIMVA charges nothing per ad) and Charged by Meta on separate lines, then "Meta bills your own card or UPI, about ₹{30 × total} a month. Pause anytime."
- **Built 2026-12-22:** Launch finishes what Meta still needs inside the same step, showing only what's missing: Connect Meta (comes back to the same ad and reopens Launch), choose the ad account, choose the Facebook page, and a nudge to Meta's billing page when no card or UPI shows. Launch is off until the first three are done. GST invoices are still After.

Gates outside the product: a verified AIMVA business portfolio owning the Meta app, the app in Live mode (Meta refuses creatives from a development-mode app), App Review for `ads_management` and `leads_retrieval`. Until then pilots join as app testers.

### 12.2 Google Ads: hidden until live-tested
- Guide: business Google account with 2-Step, Business Profile, account made in **Expert Mode** (billing country India, IST, INR, all locked), billing with GST, conversion tracking before spend, then a **Search** campaign (not Performance Max), exact and phrase keywords, negatives, presence-only location, a responsive search ad with call and location assets.
- Built: Search campaign with a responsive search ad, India location with presence targeting, budget in paise, API v23. Hidden behind `features.google_ads`. Needs a developer token (Explorer then Basic tier).
- After: conversion action and lead-form webhook, negative keyword list, call asset from the profile phone, Ad Preview check.

### 12.3 LinkedIn: hidden, B2B only
- Guide: real profile plus 2-step, Company Page with a second admin, Campaign Manager account (currency and Company Page locked), card billing with GST, Insight Tag, Lead Gen Form with privacy text, careful seniority and industry targeting. Minimum about $10 a day per campaign and $100 lifetime, plus 18% GST; CPC often ₹150–650.
- Built: a draft campaign through API 202611; AIMVA makes no creative and the owner finishes in Campaign Manager. Hidden behind `features.linkedin_ads`.
- Rule: offer LinkedIn only to B2B or high-ticket businesses, with the true daily cost in rupees shown first. After the pilot.

### 12.4 X: not offered
The owner decided to skip X (2026-12-20). The guide agrees that X is usually weaker than Meta and Google for Indian local-service leads: country fixes the currency (often USD), native Lead Gen may not be available, and the Ads API needs a separate approval. AIMVA shows no X tab and makes no promise about X. Revisit only if a pilot asks.

### 12.5 Rules from the guides' appendices (all platforms)
- **Capability flags.** The UI promises only what a connection can do: API approved, native lead form, webhook verified, billing verified, currency. Built for Meta in part (currency, account status). After for the rest.
- **Pre-flight check.** Before building: locked settings, admin role, payment, privacy URL, special category, budget floor. A failure becomes "Needs you: …" or "We're on it", never a raw platform error. Built for Meta currency, status and minimum budget; After for the rest.
- **Error words.** Every platform error is mapped to retry, owner action, AIMVA action or final, with a plain message. Unknown errors go to the AIMVA team.
- **Test data.** Test leads and sample data are flagged, excluded from counts, cost per lead, celebrations and billing. Built for leads (`is_test`); sample data After.
- **Lead quality loop.** WhatsApp welcome confirms the number (Ready / Interested / Not sure yet / Fake), fake leads are left out of counts, Won and Junk go back to Meta. Built.
- **Budget guard.** Autopilot spend ceiling 1.5× daily budget with a safety pause; scale a winner at most 20–30% a day; don't edit targeting daily. Ceiling built (Phase 0); scaling rules After.
- **Testing without going live.** Recorded API fixtures in CI, the Marketing API sandbox for write paths, a paused real build for the preview, the Lead Ads Testing Tool for the lead pipe, then one small paid canary with the owner's OK. The sandbox never proves review, delivery or cost per lead, and the app must not claim it does.

## 13. Adoption rules for first-time owners

From the 2026-12-22 adoption review (`Design-Final.md`). That file was written on top of the 6 November rule book, so its sections 1–11 are replaced by design.md. Its adoption ideas are merged here, each marked **Built**, **Pilot** or **After**. Where it clashes with a standing owner rule, the rule wins and the clash is noted.

### 13.1 Value before setup
| Idea | Status | Note |
|---|---|---|
| Show a generated page and ad draft before any account connection | Built | The checklist ends on the reveal; the first page is made after Brand. |
| At most 3 questions before the preview | **Clash** | The owner chose the You / Business / Brand checklist on 2026-12-21. Every part is skippable, so a hurried owner reaches the preview in about three answers. Keep the checklist. |
| "Why we ask" line and a real Skip on every question | Built (Skip) / After (why line) | |
| Resume anywhere, saved on the server | Built for setup (`onboarding_answers`); half-made ads and pages After | |

### 13.2 "Post my ad" as the main path
| Idea | Status | Note |
|---|---|---|
| Ad flow: what you sell + area + budget → preview → Approve and post | Built in Campaigns (prompt → draft → Launch) | |
| Home's main action for a new owner is "Post my ad" | Built 2026-12-22 | Until a first Meta ad has gone out, Home's first To do card is "Your ad is ready to post" with **Post my ad**, which opens that draft's Launch step (connect, payment, charges). The festival card waits until then, so there is one main action. |
| Platform shown as a recommendation, other platforms under "More ways" | Built by default | Only Meta is switched on, so there is nothing to choose. X never appears (owner rule). |
| Connect and payment blockers bundled into the approve screen | Built for Meta (12.1a) | |
| Test lead marked "test", never counted or celebrated | Built (12.1a) | |

### 13.3 Phone, WhatsApp and language first
| Idea | Status | Note |
|---|---|---|
| Every core flow designed and tested at 360px | Built (layout suite at phone width) | |
| Phone bottom bar with words | Built: Home, Leads, Create, Ads, Results (Ads replaced More on 2026-12-23) | The full menu is behind the account button. |
| New lead alert on WhatsApp and push within 60 seconds, with Call / WhatsApp buttons | Built for the WhatsApp welcome and owner alert; push After | |
| App screens in Hindi and other Indian languages | Built for Hindi in part (2026-12-22) | `lib/i18n.js`: the menu, page titles, Home, Leads and the Meta Launch step follow the language picked in /start or Settings → Profile ("App screens in"). Text is keyed by its English words, so anything untranslated stays English. Other screens, Telugu and Tamil app screens are After. Hindi is a Claude translation and needs a native speaker check. The landing page still never names languages (owner rule). |
| Works on 3G, offline lead list, queued actions | After | Duplicate writes are already blocked. |

### 13.4 Trust, cost and fear
| Idea | Status | Note |
|---|---|---|
| Never spend or post without the owner's press | Built | Campaigns are created paused. |
| Before connect or pay: what AIMVA can see, what it never does, how to disconnect | After | |
| Ad spend, AIMVA fee and GST as three lines, daily cap and monthly worst case before Launch | Built for Meta (12.1a) | Meta adds 18% GST: ₹500 a day is charged as ₹590. |
| "Talk to us on WhatsApp" on setup, connect, payment and rejection screens | Built in part ("Ask us" talk page); in every blocked state After | |
| Blocked states say who owes the next step, by when, and offer human help | After | |
| Example leads ("sample mode"), clearly marked | After | |

### 13.5 Learnable without tours
- Main actions keep their words on every device; icon-only is for familiar extras (design.md section 9). Built. This matches the owner's "icon-only actions with tooltips" rule, which covers extras, not the main job.
- The one next step is visible on Home: the To do cards (design.md section 6.2). Built. The bell keeps updates.
- Shortcuts, focus mode and the palette are never the only way and never taught to new owners. Built.
- One verb per action everywhere: Post ad, Approve, Pause, Call, Mark won. After (some screens still say Launch).

### 13.6 What is not adopted
- **Agency user persona** (`Design-Final` 12.8 and test 13.2 #3): removed. No agencies is a standing owner rule; teams stay (design.md section 10).
- **X as a platform tab** (`Design-Final` 5): removed (12.4).
- **WhatsApp OTP sign-up, sample mode, GST lines, offline cache, push, 24-hour auto-escalation, top-10 industry templates, adoption funnel dashboards**: all new features, so all After under the V1 freeze.
- **Celebrations "only first lead and first sale are big"**: today 50, 100 and more leads are big moments too. Keep as is; revisit with pilot feedback.

### 13.7 Persona tests (run on a real Android phone on a slow network)
1. Clinic owner, phone, Hindi, no website: sign up → preview → approve an ad → test lead on WhatsApp → call button works. The menu, Home, Leads and Launch are in Hindi; the other screens are English, so a helper sits beside the owner during the pilot.
2. Real-estate agent with Instagram and no ad account: paste the Instagram link → details filled in → the missing ad account is explained in plain words → the ad waits in review with a clear message.
3. Returning owner with 20 leads: Home shows one status sentence and the To do cards; an ad can be paused in under 3 taps; a lead can be marked won in one tap.
4. Failure paths: payment refused, ad rejected, Meta token expiring, a missed webhook (the poller catches it), a generation timing out. Each shows a plain state, who acts next and a way to get help; none looks empty.
5. Slow phone: setup, approve and the lead list stay usable; actions retry without duplicates.

### 13.8 Decisions recorded (owner, 2026-12-22)
- Agency persona removed. Teams stay. No client switcher or agency approvals in the pilot.
- Sign-up: the You / Business / Brand checklist stands over "3 questions max". Every step can be skipped, so a hurried owner reaches Home in about three answers. Drop-off per checklist step is to be measured; each part's first finish or skip is now timed (`onboarding_answers.checklist_at`), and `backend/scripts/checklist_funnel.py` prints how many owners reached each part and the minutes it took. **Built.**
- After the pilot (freeze): WhatsApp OTP sign-up, GST breakdown screens, sample mode, push alerts, the rest of the app screens in Hindi.
- Platforms: Meta only for the pilot. Google and LinkedIn hidden. X out.

### 13.9 Measure adoption (After)
Track sign-up → preview shown → ad approved → live → first real lead → first call, Day 1 and Day 7 return, drop-off per setup question, and connect or payment abandonment. Targets: preview under 3 minutes, approve under 10 minutes (excluding platform review), first-call prompt under 60 seconds after a lead. A step losing more than 30% of owners gets cut, defaulted or moved later.

## 14. Where the code and the owner's rules still disagree

Fixed on 2026-12-22:
- **Mascot hands.** The 3D mascot the app shows had no hands already; the flat drawing used while it loads (and where WebGL is off) still drew two glass hands. It no longer does (`components/Mascot.jsx`).
- **Scrollbars** are hidden everywhere (`index.css`, rail menus). Wheel, trackpad, touch and keyboard still scroll.
- **Tone names.** Every caller uses `brand`, `success`, `attention`, `neutral`, `danger`. The old colour names stay as aliases in `ui.jsx` `TONES` for one release.

Still open (after the pilot):

| Owner rule | What the code does | Where |
|---|---|---|
| App screens follow the owner's language | Partly fixed 2026-12-22: Hindi for the menu, titles, Home, Leads and Launch (`lib/i18n.js`). Other screens are still English. | `lib/i18n.js`, `lib/setupCopy.js` |
