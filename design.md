# AIMVA design: the rule book for every screen

Rewritten 2026-12-22 to match the app as it is on `main` (e9a7f92). The first version (2026-11-06) described a 16-item sidebar, a Welcome wizard and agency clients, none of which exist any more. When a screen disagrees with this file, change the screen or change this file on purpose. Section 12 sets the ad path against each platform's real setup steps, section 13 holds the adoption rules (marked built today or after the 23 Dec pilot), and section 14 lists the places where the code and the owner's rules still disagree.

Older code comments cite "design.md 3.5", "design.md v3 7.3" and so on. Those numbers point at the 2026-11-06 file and at the 2026-11-14 "idea-first workspace (v3)" spec, not at this file. Section 15 maps them.

## 1. The one job

A business owner signs up because they want **customers**. Everything AIMVA makes (pages, pictures, videos, ads, WhatsApp replies, call-backs) is a way to get there. The product is judged by **minutes from sign-up to a live page and a first real lead**, and for the 23 Dec 2026 pilot, to a live Meta ad made from AIMVA's own pictures in the owner's own Ads Manager.

## 2. Rules that decide every screen

| Rule | What it looks like | What it rules out |
|---|---|---|
| **One main action per screen** | One Vivid Cyan button (`btn-accent`). Everything else is a Storm Green, ghost or subtle button, a link or a ⋯ menu. | Two "Generate" buttons, a row of equal buttons. |
| **Start from one prompt** | Every making module opens on a prompt box already written from the business profile. Enter as-is works. The backend does the work; the owner only tweaks. | Forms that ask for model, seed or provider before the first result. |
| **Quiet intelligence** | The app acts on what it understood. The screen it opens is the answer. | "I understood you want…", "Learning from your ads…", any explanation of how a sentence was read. |
| **Providers stay invisible** | Owners see "Pictures", "Calls", never a vendor or model name. Developer pickers show only for platform admins who switch them on in Settings (`devTools`). | Gemini, fal, Sarvam, Exotel or `.env` in owner-facing text. |
| **Everything is project-specific** | Every screen shows only the open project's data. Billing and usage limits are account-wide. | One project's leads or pictures on another's screens. |
| **Nothing is said twice** | Next steps and updates live only in the bell ("For you"). Charts live only on Results. Lead lists live only on Leads. | The same "Connect WhatsApp" prompt on Home, Campaigns and Settings. |
| **Lists, not boxes** | Hairline-divided rows, numbers as plain type. Cards only for things you pick up (a picture, a project, a to-do on Home). | Stat-tile grids, cards inside cards. |
| **Undo over confirm** | Delete acts at once with an Undo toast (the server delete waits 5 seconds). Confirm only for money or anything public that can't be pulled back. Deleting a project means typing its name. | "Are you sure?" on every delete. |
| **Check before showing** | Edits and pictures are checked and fixed by the backend before they appear, and come out ready to use. "Make it nicer" never means "add a design". | Showing a draft and asking the owner to spot problems. |
| **Ask only what matters** | Ask the owner only what the backend can't work out. Obvious defaults are decided for them. | Setup questions whose answer changes nothing. |

## 3. Colour, type and shape

Tokens live in `frontend/src/index.css` (`@theme`). Use the token classes, never hex values, in app screens.

| Token | Value | Use |
|---|---|---|
| `bg`, `surface` | #FFFFFF | Canvas and surfaces. |
| `surface-2` | #EEF3F4 | Sunk areas, hover rows, skeletons. |
| `strong` | #0F282F Storm Green | Headings, primary text, the rail, secondary buttons (15.4:1). |
| `ink` | #1E363D | Body text. |
| `muted` | #52656A | Secondary text (6.1:1). |
| `brand` | #00696B deep cyan | Links, focus rings, selected states on white (6.5:1). |
| `accent` / `accent-ink` | #02EFF0 Vivid Cyan with Storm Green text | The screen's one main action (10.7:1). Never as text on white (1.44:1). |
| `brand-on-dark` | #02EFF0 | Active icon and marker on the dark rail. |
| `warm` / `warm-soft` | #A15C00 / #FFF3DF | Attention: a person is needed (5.2:1). |
| `success` / `success-soft` | #067647 / #E7F6EC | Done, live, won, paid. |
| `danger` | #B42318 | Errors and delete, always text plus an icon. |
| `line`, `line-strong`, `field` | Storm Green at 10%, 20%, 50% | Hairlines, dividers, control outlines (`field` is 3.1:1 for WCAG 1.4.11). |

- **Money colours** (Home, Results, `lib/tone.js`): green = making money, red = losing it, yellow = neither yet.
- **Type**: Geist for everything, with Noto Sans fallbacks for ten Indian scripts. Fraunces (`serif-moment`) only for setup questions and milestone moments, never working UI. Scale: `xs` 12px (the floor), `body-sm` 13, `sm` 14, `body-lg` 15, `title` 18, `h2` 22, `h1` 30, `display` 40.
- **Shape**: 6px controls (`rounded-md`), 10px media, sheets and cards (`rounded-2xl`/`3xl`), `full` for chips and avatars.
- **Scrollbars** are hidden; everything still scrolls.
- **Depth**: no floating shadows on working UI. `shadow-soft` is a hairline; `shadow-lift` only for menus, dialogs and the floating rail.
- **Gradients** (`gradient-text`, `aura`) are for marketing pages only.
- **Pictures' own words** use four bundled typefaces (AIMVA Elegant, Strong, Friendly, Hand), the same files the server draws with.

## 4. The frame (every app page)

- **Desktop**: a floating rail on Storm Green at the left edge, 68px with icons and a small word under each. It opens over the page to 240px with labels when the pointer rests on it or keyboard focus is inside, and the pin keeps it open beside the page (remembered). A 56px header with the title "Business / Page" on the left, and search, bell and account on the right. Only the content panel (`#app-scroll`) scrolls; the window never does.
- **Phones**: a slim top bar (logo or "← back", project switcher, page title, search, bell) and a bottom tab bar: Home, Leads, Results, Create (a short sheet of everything you make or send) and More (the full menu as a drawer). The active tab doesn't move.
- **No frame** on the Projects window and on a brand-new account's first screen: just the logo and header.
- **"← Home"**: opening a screen from a link (not the rail) remembers where you came from, scroll and open item included. A rail click is a fresh start and shows no back link. What is open on a screen lives in the address (`?view=`, `?id=`), so Back undoes the last step.
- **Project switcher** appears in the header once there are two or more projects. Opening another project reloads the app, so nothing from the previous one stays on screen.
- **Connection bar** shows only when live updates have been down for a while, never as a decorative dot.
- **Usage**: a dot on the account button when a limit is close or reached (section 9).

## 5. Navigation: five places

```
Home
Leads      tabs: Leads · WhatsApp · Calendar · Calls
Create     tabs: Pages · Pictures · Videos · Web address
Ads        tabs: Campaigns
Results    (charts are a section of Results, #charts)
— bottom — Search · Settings (Brand kit is a tab-mate of Settings)
Projects   (top of the rail, only with two or more projects)
```

- The rail shows one entry per place; a place's pages are tabs at the top of the page (`SectionTabs`). `frontend/src/lib/modules.js` `NAV` is the single source of truth.
- The name on screen is the name in the address (`/app/pictures`, `/app/web-address`). Old addresses (`/app/images`, `/app/ads`, `/app/command`, `/app/analytics`, `/app/hosting`…) redirect.
- Videos shows as a tab only once video making is switched on. Google and LinkedIn campaigns are hidden until tested live (`features.google_ads`, `features.linkedin_ads`); Campaigns is Facebook and Instagram.
- Campaigns opens on the platform you used last.

### Shortcuts
| Key | Does |
|---|---|
| `Ctrl/Cmd + K` | Palette: go anywhere, make anything, find a lead by name, jump to a project. A typed request opens the module it belongs to, with the request as its prompt. |
| `N` | Open the bell ("For you"), unless typing. |
| `J` / `K` | Walk the leads list with the lead panel open. |
| `/` | Look picker in the Pictures and Videos prompt box. |
| `Esc` | Close any panel. |

Focus mode (hide the rail) is switched on only from the palette and lasts until reload. A stray `\` used to hide the menu for good, so it no longer does.

## 6. From sign-up to live

### 6.1 Sign-up and the checklist (`/start`)
1. Sign up with email and password, or Google where it is configured. Terms checkbox. Verify by email.
2. `/start` is a checklist of three parts shown in the header with ticks: **You, Business, Brand**. One question per screen, every part skippable, Back keeps what was typed, a closed tab comes back to the same question.
   - **You**: name (pre-filled) and language. The language is also the one customers' messages are shown in.
   - **Business**: the idea (a sentence, a website link, or up to five files: a brochure PDF, Word file or phone photo of one; any one is enough), then at most three questions for what is missing (business name, what they do as a list to tick, area). Owners write roughly, so their message is never shown as typed: `app/plain_words.py` turns it into clean words, with a built-in word list when the AI can't answer. A message that doesn't say what the business is gets one tap question, "What kind of business is it?". Then "Can customers call or WhatsApp you on a number?" (skipped if the profile has one).
   - **Brand**: when the website or brochure had a logo, "Is this your logo?" comes first and nothing wears it before the yes. Otherwise "Do you have a logo?" Yes uploads it and its colours start the kit. No picks colours (suggested for the trade, six ready pairs, or your own). Then "Photos of your work?" Yes uploads them.
3. Every kind of business gets a page. With no photos of their own, sample photos for the trade are used and the screen says so, with "Use my photos". The first page is **held until Brand ends**, so it wears the logo colours, phone and a photo. Then "Here's how you'll look" shows the website, Facebook Page, Instagram profile and first ad in the owner's brand, with one main button: **Connect Meta**, which opens a step-by-step guide (make a Page, make an Instagram account, switch it to business, join the two; skippable for owners who have them). One step on screen at a time, for phone or computer, with a plain drawing of Meta's screen where the only colour is the place to tap (`MetaGuideScene.jsx`), the owner's words ready to copy, what to do if it looks different, and "Show all steps" for a list (`src/lib/metaGuideSteps.js`), and returns to that ad's Launch step. It promises only what Meta allows (checked 2026-12-23): AIMVA fills the empty parts of a connected Page; an app can't create a Page or an Instagram account, or edit an Instagram profile, so those are copied across. Nothing on screen says what was understood or how. The backend picks the page design, finish, motion and colours from the kind of business (`site_studio.py` PRESETS, STRUCTURE, ALSO and MOTION); it never adds a sign-up question for them. Every trade has its own design, and two businesses of one trade start with different ones.
4. Skipped parts show on Home as one quiet line each ("Add your logo and colours…") until finished. Accounts from before the checklist skip `/start` entirely.
5. The only motion on `/start` is the progress line while real work runs.

### 6.2 Home
- **Brand-new account (nothing started)**: one screen, no rail. "Let's get you customers, {name}", one box for a website or Instagram link or one sentence (it builds the page, ad drafts, call-back assistant and follow-ups and ends on "You're live, share this link"), and a small "Or make one thing" link row.
- **Getting started** (no lead yet, older accounts): the ask box and the inline path to the first lead, with "Skip the guide". Data decides the mode, not a setting.
- **Before the first ad**: while no Meta ad has gone out and a draft exists, the first To do card is "Your ad is ready to post" with one button, **Post my ad**, that opens the draft's Launch step (section 12.1a).
- **Running**: a date and greeting, then a status heading with a coloured dot ("2 things need you today" or "You're all caught up") and one sentence of real numbers since the last visit and this week. Then **To do**: at most three cards, each done in one tap (people waiting → Reply now; an ad spending without leads → Fix it / Pause it; a welcome that didn't go out; a festival coming up → Make the ad). Then the ask box ("What do you need today?", speech input, attachments). Then **What's running**: live ads (worst health first) and published pages. Lead lists stay on Leads, charts on Results.
- **Fix it** opens that ad in Results on the same 7 days Home counted, with the likeliest cause (few click / they click but don't get in touch / clicks cost too much) and one change, already written, to approve (`command.fix_for`). Nothing runs until the owner presses the button there.
- **A switch that can't work yet says so**: when WhatsApp isn't connected, or has no approved first message, a switched-on job shows what it waits for and the link that fixes it, never "within seconds" (`agents.waiting_for`).

### 6.3 A making module (Pages, Pictures, Videos, Calls, WhatsApp replies, Campaigns)
- **First visit**: only the prompt (`ModulePrompt`), already written, with one line saying what will come out. The box is chat-style, pinned to the bottom of the screen; on phones it clears the tab bar. It takes several files at once (the server sets the cap) by picking, dropping or pasting.
- **After the first prompt** (`ModuleChanges`): the result fills the canvas, the changes panel on the right lists each request in the owner's or a teammate's own words, the version it made, Restore on older ones and Compare (before/after with a drag handle; words side by side). The panel never narrates what AIMVA did.
- **While making**: the mascot, centred, works at a floating screen with one progress bar that only the real result finishes. New pages assemble block by block in a build view.
- **When it lands**: the mascot looks at it and offers two or three changes as tappable suggestions that fill the box. It asks and suggests; it never grades the result.
- **Edit**: one Edit button, plus an Edit chip on hover on each picture.

### 6.4 Leads, WhatsApp, Calls
- Leads: new on top (waiting, or in the last 24 hours), the rest paged. Each row says how long they've been waiting and whether the WhatsApp welcome reached them (Real / Cold / Junk). Junk numbers are left out of counts and say why. A lead opens in a side panel.
- The AI talks to each lead in the lead's language. Everything the owner reads (chats, call notes, summaries) is in the owner's reading language or English, set in Settings.
- A lead is called only with consent, and a call books only after the caller says yes.

### 6.5 Results
One screen, no scroll on desktop: spend, leads, cost per lead and per customer (from real ad leads only), sales; each campaign with a verdict and a reason; landing pages; charts under `#charts`. `?campaign=ID` opens one campaign.

### 6.6 Projects (`/app/projects`)
Every business or idea as the app's **only card grid**: flat cards, the project's latest work on top (4:3), name, one line of the idea, who's waiting, last activity. No shadow, gradient, icon or hover lift. "New project" is the one main action. Sign-in lands here with two or more projects, otherwise on Home.

## 7. The mascot

One mascot: a tinted sea-glass companion with a dark folded-corner visor, cyan expressive eyes and a marigold light ring. Moods come from the same body (the eyes blink into a new shape); nothing is swapped for a different drawing. Props: a floating holo screen while working, a thought cloud, coins.
- **Where**: centred in empty, error, limit-reached and generating states; on Home beside the ask box (listening, thinking, pleased); in a corner on other screens only while a request or result has a cue, so it never sits idle.
- **Behaviour**: calm by default, motion only to say something, still for reduced motion, never cheeky about money, errors or customers waiting. A password field makes it cover its eyes.
- **Landing page**: one 3D mascot travels the whole page.
- Not used: the paper/onigiri look, a logo on its chest.

## 8. Motion

- **In the app**, framer-motion runs with `reducedMotion="always"` (`AppLayout`), so screens don't animate. Sheets and menus fade (opacity only, about 120ms). The motion that remains is meaningful: the mascot, progress lines, the page build view and milestone moments.
- **Milestones** (`Celebrate.jsx`, `MomentScenes.jsx`): real outcomes only (first page live, first lead, first call, first sale, 10/50/100… leads), each once per project, at most one every 4 hours, never over open work. Big ones are a short scene made for that goal (about two seconds, never loops, tap to skip), then the words. Small ones are a toast. No confetti, points, levels or badges. Existing accounts aren't flooded: what was already reached is marked seen quietly.
- **Marketing pages** run with `reducedMotion="user"`: sections rise and fade in on scroll using only transform and opacity. Content never depends on an animation to become visible.
- `prefers-reduced-motion` stops everything; the words stay.

## 9. Loading, guardrails, limits, empty states, downloads

**Loading.** Lists load as skeleton rows in the list's shape. Jobs that take seconds to minutes show the mascot and one bar that only the real result finishes; past the usual time it says "Taking a little longer than usual"; videos say "You can leave this page". A button still working after 8 seconds says "Still working…". Failed loads say so with "Try again" (`LoadErrorBar`) and never look empty.

**Guardrails.** A busy button disables itself until its promise settles. The same write sent again while the first is in flight reuses the first request. Double and triple clicks count once (opt out with `data-repeat` for Undo, Redo, A+/A−). An action with nothing to act on is shown disabled with a tooltip saying why; main create actions stay enabled.

**Usage limits** (`Usage.jsx`), **percent only, never counts**:
- Settings → Plan and usage: every meter as a thin bar on hairline rows, nearest limit first.
- Above a prompt box once a limit is close: a small round ring that fills with the share used; the details are in its tooltip, a tap opens Plan and usage.
- At the limit: the mascot rests in place of the prompt box and says when more opens up, with the way out (a plan, or a note to us).
- Limits are account-wide, every business together.

**Empty states.** No box. A faint sketch of what will appear, one line on what goes here and where it comes from, one action. A filtered list with no results says so and offers "Clear filters".

**Icons.** Familiar extras are icon-only with a tooltip and a screen-reader label: download, delete, edit, copy, refresh, open, more (⋯). Main actions keep their words ("Publish", "Reply now", "Make the ad").

**Downloads.** One download icon (`DownloadMenu`); a small menu when there are several formats. Leads: Excel, PDF, CSV. Results: Excel, PDF. Every format is a real file named like "AIMVA Leads 2026-12-22.pdf". PDFs are reports written for the reader, drawn with jsPDF by builders in `frontend/src/lib/reports/` on a shared kit, with an embedded Noto subset so ₹ prints. Nothing opens the print window.

## 10. Settings and teams

- Settings tabs: Profile, Team, Plan and usage, Accounts (Meta, WhatsApp one-tap, and Google where the server has it set up), and AI providers (platform admins only). Brand kit sits beside Settings.
- **No agencies**: no client workspaces, client role, client approvals or client switcher. Older view-only memberships may still exist in data; the code sends them only to Home, Leads, Pages, Results, Calendar and Settings.
- **Teams stay**: several people per project as Admin or Editor, invited per project. Collaboration is invisible until used; the changes panel names who asked when it wasn't you.

## 11. Every-page checklist (for review)

- One main action; failed loads say so; empty states give one action.
- Everything reachable by hover is reachable by keyboard and touch. Touch targets about 40px (44px for icon buttons and menu rows). Fields are 16px on iOS so Safari doesn't zoom.
- Delete has Undo; money and public actions confirm.
- Sentence case, no jargon ("Pictures", not "Image generation"; "Calls", not "AI voice agent"). The landing page never names specific languages. Leads are "they" or their name.
- Money is ₹ in Indian number format. Never show file names, code paths, vendors or model names to owners.
- WCAG 2.2 AA: axe reports zero issues (last checked 2026-12-20); `frontend/e2e/layout.spec.js` guards phone and desktop layouts. Browser floor Safari 16.4+, Chrome 111+, Firefox 128+.

### Marketing site
Pages: `/`, `/tour`, `/pricing`, `/use-cases` and `/use-cases/:slug`, legal pages, 404, all on `components/marketing/Site.jsx`. Home is dark: a hero with the travelling mascot, how one lead's story runs, the WhatsApp reply scene, six tools, sample pages, who it's for, questions, one closing call to action. Each section says something new. Honest: no invented logos, testimonials or counts. Every route is lazy-loaded, so `/` doesn't download the app. Sticky bars need `overflow-x: clip`, never `hidden`.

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
- **Lead quality loop.** WhatsApp welcome confirms the number (Real / Cold / Junk), junk is left out of counts, Won and Junk go back to Meta. Built.
- **Budget guard.** Autopilot spend ceiling 1.5× daily budget with a safety pause; scale a winner at most 20–30% a day; don't edit targeting daily. Ceiling built (Phase 0); scaling rules After.
- **Testing without going live.** Recorded API fixtures in CI, the Marketing API sandbox for write paths, a paused real build for the preview, the Lead Ads Testing Tool for the lead pipe, then one small paid canary with the owner's OK. The sandbox never proves review, delivery or cost per lead, and the app must not claim it does.

## 13. Adoption rules for first-time owners

From the 2026-12-22 adoption review (`Design-Final.md`). That file was written on top of the 6 November rule book, so its sections 1–11 are replaced by this file. Its adoption ideas are merged here, each marked **Built**, **Pilot** or **After**. Where it clashes with a standing owner rule, the rule wins and the clash is noted.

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
| Phone bottom bar with words | Built: Home, Leads, Results, Create, More | A centre "Post ad" tab is After. |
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
- Main actions keep their words on every device; icon-only is for familiar extras (section 9). Built. This matches the owner's "icon-only actions with tooltips" rule, which covers extras, not the main job.
- The one next step is visible on Home: the To do cards (section 6.2). Built. The bell keeps updates. This supersedes "next steps only in the bell".
- Shortcuts, focus mode and the palette are never the only way and never taught to new owners. Built.
- One verb per action everywhere: Post ad, Approve, Pause, Call, Mark won. After (some screens still say Launch).

### 13.6 What is not adopted
- **Agency user persona** (`Design-Final` 12.8 and test 13.2 #3): removed. No agencies is a standing owner rule; teams stay (section 10).
- **X as a platform tab** (`Design-Final` 5): removed (12.4).
- **WhatsApp OTP sign-up, sample mode, GST lines, offline cache, push, 24-hour auto-escalation, top-10 industry templates, adoption funnel dashboards**: all new features, so all After under the V1 freeze.
- **Celebrations "only first lead and first sale are big"**: today 50, 100 and more leads are big moments too. Keep as is; revisit with pilot feedback.

### 13.7 Persona tests (run on a real Android phone on a slow network)
1. Clinic owner, phone, Hindi, no website: sign up → preview → approve an ad → test lead on WhatsApp → call button works. Today the app screens are English, so this test passes only from the pilot onward with a helper beside the owner.
2. Real-estate agent with Instagram and no ad account: paste the Instagram link → details filled in → the missing ad account is explained in plain words → the ad waits in review with a clear message.
3. Returning owner with 20 leads: Home shows one status sentence and the To do cards; an ad can be paused in under 3 taps; a lead can be marked won in one tap.
4. Failure paths: payment refused, ad rejected, Meta token expiring, a missed webhook (the poller catches it), a generation timing out. Each shows a plain state, who acts next and a way to get help; none looks empty.
5. Slow phone: setup, approve and the lead list stay usable; actions retry without duplicates.

### 13.8 Decisions recorded (owner, 2026-12-22)
- Agency persona removed. Teams stay. No client switcher or agency approvals in the pilot.
- Sign-up: the You / Business / Brand checklist stands over "3 questions max". Every step can be skipped, so a hurried owner reaches Home in about three answers. Drop-off per checklist step is to be measured; each part's first finish or skip is now timed (`onboarding_answers.checklist_at`), and `backend/scripts/checklist_funnel.py` prints how many owners reached each part and the minutes it took. **Built.**
- After the pilot (freeze): WhatsApp OTP sign-up, GST breakdown screens, sample mode, push alerts, Hindi app screens.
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

## 15. Old section numbers in code comments

| Comment says | Means here |
|---|---|
| design.md 3 / 3.1–3.3 / 5.1 / 5.2 (sign-up, reveal, first prompt) | 6.1, 6.3 |
| design.md 3.5 (Projects window, sign-in landing) | 6.6 |
| design.md 3.6, 8 (working together) | 10 |
| design.md 4, v3 section 4 (the frame) | 4 |
| design.md 4.2 (path to first lead) | 6.2 |
| design.md 7.1, v3 7.1 (Home, palette as prompt) | 6.2, 5 |
| design.md 7.3, v3 7.3 (module workspace, changes panel) | 6.3 |
| design.md section 6, section 8, 9.1 (shape, gradients, sheet motion) | 3, 8 |
