# AIMVA design: the rule book for every screen

Rewritten 2026-12-22 to match the app as it is on `main` (e9a7f92). The first version (2026-11-06) described a 16-item sidebar, a Welcome wizard and agency clients, none of which exist any more. When a screen disagrees with this file, change the screen or change this file on purpose. This file holds rules for screens only. The ad path per platform, what is built and what is still open live in `docs/ads-and-build-status.md` (sections 12 to 14, same numbers as before).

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
| **One main message first** | A screen opens on one clear sentence with real numbers and the one thing to do next. The rest is lower down or one tap away. | Tiles, charts and panels competing on the first screen; a sentence with no number in it. |
| **Always show results** | Simple never means empty. Show what AIMVA did with real numbers: replies sent, leads found, spend, sales, what is live. Before there are any, say what will appear and give the one action that starts it. | "Working on it", "AI is optimising", a screen that hides finished work, invented numbers. |
| **"On" means it works** | A switch or status says On, Live or Running only when the thing really works now. Otherwise it says what it waits for, with the link that fixes it. | "Replies within seconds" while WhatsApp isn't connected. |
| **Nothing is said twice** | The next step lives on Home, as To do cards. The bell ("For you") keeps the updates and the longer list. Results adds one next step, about its own numbers. Charts live only on Results. Lead lists live only on Leads. | The same "Connect WhatsApp" prompt on Home, Campaigns and Settings. |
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
| `lead-yellow` / `lead-orange` | #EAB308 / #EA580C | Lead colours, for dots and card edges only, never text; the word sits beside them. |
| `warm` / `warm-soft` | #A15C00 / #FFF3DF | Attention: a person is needed (5.2:1). |
| `success` / `success-soft` | #067647 / #E7F6EC | Done, live, won, paid. |
| `danger` | #B42318 | Errors and delete, always text plus an icon. |
| `line`, `line-strong`, `field` | Storm Green at 10%, 20%, 50% | Hairlines, dividers, control outlines (`field` is 3.1:1 for WCAG 1.4.11). |

- **Charts** (`components/LeadsChart.jsx`): leads over time are one line of leads adding up in `brand` over a 10% wash, with the period before as a dashed grey line; never bars per day (owner, 2026-12-24). Hairline gridlines, a whole-number scale, real dates ("11 Dec", never "12-11"), a tooltip with the day's own count, and one line of numbers under the title. Amounts by source or campaign are thin bars in one colour; colour never ranks them.
- **Money colours** (Home, Results, `lib/tone.js`): green = making money, red = losing it, yellow = neither yet.
- **Type**: Geist for everything, with Noto Sans fallbacks for ten Indian scripts. Fraunces (`serif-moment`) only for setup questions and milestone moments, never working UI. Scale: `xs` 12px (the floor), `body-sm` 13, `sm` 14, `body-lg` 15, `title` 18, `h2` 22, `h1` 30, `display` 40.
- **Shape**: 6px controls (`rounded-md`), 10px media, sheets and cards (`rounded-2xl`/`3xl`), `full` for chips and avatars.
- **Scrollbars** are hidden; everything still scrolls.
- **Depth**: no floating shadows on working UI. `shadow-soft` is a hairline; `shadow-lift` only for menus, dialogs and the floating rail.
- **Gradients** (`gradient-text`, `aura`) are for marketing pages only.
- **Pictures' own words** use four bundled typefaces (AIMVA Elegant, Strong, Friendly, Hand), the same files the server draws with.

## 4. The frame (every app page)

- **Desktop**: a floating rail on Storm Green at the left edge, 68px with icons and a small word under each. It opens over the page to 240px with labels when the pointer rests on it or keyboard focus is inside, and the pin keeps it open beside the page (remembered). A 56px header with the title "Business / Page" on the left, and search, bell and account on the right. Only the content panel (`#app-scroll`) scrolls; the window never does.
- **Phones**: a slim top bar (logo or "← back", project switcher, page title, search, bell, account) and a bottom tab bar with the same five places in the same order as the rail: Home, Leads, Create (a short sheet of what you make), Ads, Results. The account button opens the full menu: every page under its place, Settings, Plan and usage, Sign out. The active tab doesn't move.
- **What the owner came for is on the first phone screen**: the first waiting lead on Leads, the ad itself on Ads (its settings follow), the main message on Results. Filters and switches fold away or sit below.
- **No frame** on the Projects window and on a brand-new account's first screen: just the logo and header.
- **"← Home"**: opening a screen from a link (not the rail) remembers where you came from, scroll and open item included. A rail click is a fresh start and shows no back link. What is open on a screen lives in the address (`?view=`, `?id=`), so Back undoes the last step.
- **Project switcher** appears in the header once there are two or more projects. Opening another project reloads the app, so nothing from the previous one stays on screen.
- **Connection bar** shows only when live updates have been down for a while, never as a decorative dot.
- **Usage**: a dot on the account button when a limit is close or reached (section 9).

## 5. Navigation: five places

```
Home
Leads      tabs: Leads · WhatsApp · Calendar · Calls
Create     tabs: Pages · Pictures · Videos · Posts · Web address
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
2. `/start` is a checklist of three parts shown above the question as three bars that fill and tick: **You, Business, Brand**. Beside every question (under the short ones on a phone) sits **Your business so far** (`SetupCard`): their own card, with name, services, area, phone, pages, logo, colours and photos ticking off as they answer or as their pages are read. It shows only what they gave or what was found, and drops a line they said no to. Logo and photos share one upload panel (`Uploads`): where to add on top, what is uploaded in its own grid below with a count; a picture shows at once, and a refused one stays with its reason. One question per screen, yes and no are small pills everywhere (a No that needs nothing more moves on by itself), every part skippable, Back keeps what was typed, a closed tab comes back to the same question.
   - **You**: name (pre-filled) and language. The language is also the one customers' messages are shown in.
   - **Business**: opens with "What do you already have?", a yes or no each for a website, social media pages (tap each site they use, then its name or link) and a brochure (up to five files: PDF, Word or a phone photo). Then the scan: everything given sits in one box, read from top to bottom. A website shows its picture, colours, links and what customers might miss; a social page shows the name, picture and followers its public preview gives. Under them the facts found, for the owner to change or clear; their word beats every later reading (`brand_source.confirm`). A site that shows only a login screen says "Saved", never "Read". The idea in a sentence is asked only when there was nothing to read, then at most three questions for what is missing (business name, what they do as a list to tick, area). Owners write roughly, so their message is never shown as typed: `app/plain_words.py` turns it into clean words, with a built-in word list when the AI can't answer. A message that doesn't say what the business is gets one tap question, "What kind of business is it?". Then "Can customers call or WhatsApp you on a number?" (skipped if the profile has one).
   - **Brand**: when the website or brochure had a logo, "Is this your logo?" comes first and nothing wears it before the yes. Otherwise "Do you have a logo?" Yes uploads it and its colours start the kit. No picks colours (suggested for the trade, six ready pairs, or your own). Then "Photos of your work?" Yes uploads them.
3. Every kind of business gets a page. With no photos of their own, sample photos for the trade are used and the screen says so, with "Use my photos". The first page is **held until Brand ends**, so it wears the logo colours, phone and a photo. Then "Here's how you'll look" shows the website, Facebook Page, Instagram profile and first ad in the owner's brand, with one main button: **Connect Meta**, which opens a step-by-step guide (make a Page, make an Instagram account, switch it to business, join the two; skippable for owners who have them). One step on screen at a time, for phone or computer, with a plain drawing of Meta's screen where the only colour is the place to tap (`MetaGuideScene.jsx`), the owner's words ready to copy, what to do if it looks different, and "Show all steps" for a list (`src/lib/metaGuideSteps.js`), and returns to that ad's Launch step. It promises only what Meta allows (checked 2026-12-23): AIMVA fills the empty parts of a connected Page; an app can't create a Page or an Instagram account, or edit an Instagram profile, so those are copied across. Nothing on screen says what was understood or how. The backend picks the page design, finish, motion and colours from the kind of business (`site_studio.py` PRESETS, STRUCTURE, ALSO and MOTION); it never adds a sign-up question for them. Every trade has its own design, and two businesses of one trade start with different ones.
4. Skipped parts show on Home as one quiet line each ("Add your logo and colours…") until finished. Accounts from before the checklist skip `/start` entirely.
5. Motion on `/start` means real work: the scan line crosses a thing only while it is being read, and the progress line runs only while the page is being made. What was found is said out loud here, unlike elsewhere ("Quiet intelligence"), because the owner has to confirm it (owner, 2026-12-26).

### 6.2 Home
- **Brand-new account (nothing started)**: one screen, no rail. "Let's get you customers, {name}", one box for a website or Instagram link or one sentence (it builds the page, ad drafts, call-back assistant and follow-ups and ends on "You're live, share this link"), and a small "Or make one thing" link row.
- **Getting started** (no lead yet, older accounts): the ask box and the inline path to the first lead, with "Skip the guide". Data decides the mode, not a setting.
- **Before the first ad**: while no Meta ad has gone out and a draft exists, the first To do card is "Your ad is ready to post" with one button, **Post my ad**, that opens the draft's Launch step (`docs/ads-and-build-status.md` 12.1a).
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
- Leads: one sentence of real numbers (how many asked, how many became customers and their worth), then new on top (waiting, or in the last 24 hours), then the auto-reply switch, then the rest, paged. On phones the filters fold behind one button. Each row says how long they've been waiting and whether the WhatsApp welcome reached them. Every lead has a colour, always with its word and the reason beside it: green Ready (booked, asked for a person, moved forward), yellow Interested (replied, messaged, talked, asked about price or a visit), orange Not sure yet (just arrived, no answer, not on WhatsApp), red Fake (`LeadMark`, `LEAD_TONE`, rules in `backend/app/lead_quality.py`). The row of colours with counts filters the list. Fake leads are only the red number: out of the list and every count until it is pressed, each with "Not fake" to undo. Lost, opted-out and test leads have no colour. A lead opens in a side panel.
- The AI talks to each lead in the lead's language. Everything the owner reads (chats, call notes, summaries) is in the owner's reading language or English, set in Settings.
- A lead is called only with consent, and a call books only after the caller says yes.

### 6.5 Results
Opens on one message, the same on phone and desktop, and scrolls: "17 people asked, 4 booked or bought." with the change against the days before. Then the one thing to do next with its button (`funnel.next`), the money (spent, sales, cost per customer), what each ad did with its verdict, what happened to the leads, and on desktop leads adding up. Every number is one tap away: on desktop "See all the numbers" opens the full board (`?view=all`), on phones the same parts unfold under "All the numbers". Cost per lead and per customer count real ad leads only. Links to `#campaigns` or `#charts` open that part. `?campaign=ID` opens one campaign.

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

- A first-time owner can answer within five seconds: what is this, how is it going, what do I do next.
- Real numbers or finished work are visible on the first screen, unless the account is new.
- Nothing says On, Live or Running that doesn't work yet. Nothing is spent or posted without the owner's press.
- One main action; failed loads say so; empty states give one action.
- Everything reachable by hover is reachable by keyboard and touch. Touch targets about 40px (44px for icon buttons and menu rows). Fields are 16px on iOS so Safari doesn't zoom.
- Delete has Undo; money and public actions confirm.
- Sentence case, no jargon ("Pictures", not "Image generation"; "Calls", not "AI voice agent"). The landing page never names specific languages. Leads are "they" or their name.
- App language: the menu, page titles, Home, Leads and the Launch step are in Hindi when the owner picks it; every other screen is still English. A new screen's words go through `tr()` (`lib/i18n.js`), and a screen joins `TRANSLATED` in `AppLayout.jsx` once it is translated. The Hindi still needs a native speaker's check.
- Money is ₹ in Indian number format. Never show file names, code paths, vendors or model names to owners.
- WCAG 2.2 AA: axe reports zero issues (last checked 2026-12-20); `frontend/e2e/layout.spec.js` guards phone and desktop layouts. Browser floor Safari 16.4+, Chrome 111+, Firefox 128+.

### Marketing site
Pages: `/`, `/tour`, `/pricing`, `/use-cases` and `/use-cases/:slug`, legal pages, 404, all on `components/marketing/Site.jsx`. Home is dark: a hero with the travelling mascot, how one lead's story runs, the WhatsApp reply scene, six tools, sample pages, who it's for, questions, one closing call to action. Each section says something new. Honest: no invented logos, testimonials or counts. Every route is lazy-loaded, so `/` doesn't download the app. Sticky bars need `overflow-x: clip`, never `hidden`.

## 12 to 14. Moved

Ads per platform (12), adoption and build status (13) and open disagreements (14) are in `docs/ads-and-build-status.md`, under the same numbers.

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
