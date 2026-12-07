# AIMVA — Project notes

## Overview
AI marketing app for Indian SMBs: pages, images, video, ads, call/WhatsApp assistants → leads.
Stack: FastAPI + SQLAlchemy/Alembic (backend/app), React 18 + Vite + Tailwind v4 + Radix/shadcn (frontend/src).
Run: `./start.sh` · Frontend: `cd frontend && npm run dev` / `npm run build` · Layout tests: `npm run test:layout` (Playwright).

## Structure
- design.md — UX rule book (journey, nav, celebrations, loading, downloads); colour/type wording matches index.css.
- docs/DESIGN_SYSTEM_AUDIT.md — design system audit (2026-12-02), bug list, priority fixes, output-scaling plan.
- frontend/src/index.css — design tokens (`@theme`) and utilities (btn, input, card, chip).
- frontend/src/components/ui.jsx — shared primitives (Button, IconButton, Field, Modal, Tabs, Chip, Empty, Stat, Notice, TONES).
- frontend/scripts/check-design.mjs — `npm run check:design` (also in CI): blocks typo tone classes, removed alias tokens, and new hex / text-[Npx] literals over the baseline.
- frontend/src/components/shadcn/ — Radix wrappers (dialog, tabs, sheet, dropdown, tooltip, command).
- backend/app/routers/sites.py — page generation (`template_html`, FONTS, LOOKS, design match).
- backend/app/site_showcase.py — "Showcase" page layout with its own PALETTES/HEAD_FONTS.
- backend/app/design_intel/ — industry → colours/fonts matcher (vendored UI/UX Pro Max data).
- backend/app/mediator.py — one step before every generation: understand (vague ask -> one question), guard (refuses health/money promises, fake reviews/offers, celebrity endorsements, fake approvals; 422 before credits), enrich (`register_enricher` hook), check (`checked`: ad copy redone once quietly). Wired into content.py image/video/ad-copy and sites.py create_site.
- backend/app/quality.py, page_score.py, agents/fixer.py — generated-page checks and auto-fix loop.
- backend/app/routers/voice.py — call assistant: dialogue prompts (SPOKEN/SAME_TONE), Twilio TwiML, silence lines (QUIET/quiet_line).
- backend/app/ad_insights.py — winning ad patterns per industry (from AIMVA campaigns, anonymous, ≥3 owners), FESTIVALS calendar, nightly trend line, Google Ads Transparency link; UI components/AdInsights.jsx on Campaigns → new.
- backend/app/brand.py — brand kit, `render_ad` ad text layer; text_layers.py has Noto script fonts.

## Status
- App design system: tokens + primitives in place; heavy drift (hex literals, arbitrary sizes, legacy tone names).
- Output pipeline: two page renderers with separate token systems.
- Done 2026-12-03: broken tone classes fixed, `--color-success` token (TONES.green = success); `render_ad` picks Noto per script, CTA text via `on_color`, Storm Green fallback instead of old violet.
- Done 2026-12-03: `render_ad` keeps copy/logo out of Stories/Reels UI (top 14%, bottom 35%, sides 6%), sharpens upscaled sources, 1.4 line height for Indic; showcase `readable_palette()` nudges brand colours to 4.5:1/3:1, `--on-gd` button text, 12px floor, 16px form text, Jakarta fixed; quality `labels` check ignores aria-hidden honeypots.
- Done 2026-12-03: ad pictures drawn at export size (`AD_GEN_SIZES`, via `for_ad` or ad words in the prompt); other pictures keep `SIZES`.
- Done 2026-12-03: voice agent more natural: occasional fillers (hmm/oh nice/right) via SPOKEN prompt; silence -> "still there?" -> "no rush" -> kind goodbye (en/hi/te/ta); Gather waits 6s; browser test call end-of-answer pause 1.1s -> 1.6s.
- Done 2026-12-03 (P1a, branch design-system-p1a): design.md colours fixed; alias tokens faint/brand-2/peach/lavender/accent-on-dark merged away; TONES has semantic keys (brand/neutral/success/attention/danger) with old names as aliases; check:design drift guard.
- Done 2026-12-03 (P1b, branch design-system-p1b): type scale tokens body-sm/body-lg/title/h2/h1/display in index.css (registered in lib/utils.js twMerge); all arbitrary text-[Npx] in the app swapped (baseline 0); 2 tiny badges marked `design-check: allow`; AdPlacements.jsx (platform mock-ups) and components/marketing/ are exempt.
- Done 2026-12-03 (branch dashboard-decisions): Home v2 for a running owner, 2 columns. Main: specific status line, Decide now (top 3 waiting leads with Reply, ads to fix or pause, welcome not sent), This week (leads, cost per lead vs target, spent, sparklines), lead sources with cost per lead, speed to lead (/api/today speed), pipeline with % moving on and biggest leak. Side: What's running with verdict chips (overview campaigns now carry judge() verdict), Coming up.

## Next steps
- List structure 2026-12-07 (uncommitted, parse-checked): `usePaged`/`Pager` in ui.jsx; Leads shows "New" (needs reply or <24h) then paged "Earlier" (25/page). Owner wants the same on all list pages after checking Leads: WhatsApp, Calls, Calendar, Pages, Pictures, Videos, Results, Projects.
- Legal drafts 2026-12-07 (docs/legal/, uncommitted): compliance review + Privacy (names service providers), Terms, Refund, Acceptable Use, Cookies, DPA, Grievance. Top risks: TRAI rules for AI calls via overseas number, no entity/GSTIN/Grievance Officer, no accepted-version record at sign-up, AI-content labelling. Wired into the site 2026-12-07: pages/marketing/legalDocs.js is generated from the .md files (converter script not in repo; edit the .md and ask Claude to regenerate), rendered by DocPage in Legal.jsx; new routes /acceptable-use /cookies /dpa /grievance; new legal.js fields (gstin, cin, legalEmail, grievanceDesignation, hostingProvider, emailProvider). esbuild parse-checked only; needs `npm run build` on the Mac and a visual look.
- Mediator 2026-12-07 (uncommitted, tests pass in container): pictures/videos aren't result-checked (a vision check costs a second paid run); frontend should show the 422 detail as a friendly prompt. Guard messages must never name vendors/models (owner rule).
- Site analytics 2026-12-07 (uncommitted, parse-checked only): `components/marketing/SiteAnalytics.jsx` mounted in App.jsx; public marketing pages only, after cookie consent (localStorage `aimva_analytics`), path-only page views. Off until `VITE_GA_ID` set (Dockerfile build arg). Privacy page updated. Customer analytics = PRODUCTION_PLAN Future #3 / checklist #48.
- Competitor-ad insights 2026-12-07 (uncommitted): ad_insights.hint feeds /content/ad-copy (+ pasted `example`), launch._ad_copy, site copy (sites._generate ref_text), festival touch in ad image prompts; trend_line in nightly summary; GET /api/content/ad-insights. Backend tests pass in cloud; JSX parse-checked only. Update FESTIVALS dates yearly; look at the card in the running app.
- Usability diagnosis 2026-12-07 (project files audits/usability-diagnosis-2026-12-07.md): top 8 confusion causes. Done (uncommitted, esbuild parse-checked only): #1 developer tools off by default (`devTools()` in lib/modules.js, admin switch in Settings → Profile), #3 `\` shortcut removed and focus mode no longer remembered. Next: always land on Home with the rail (#4), cut nav to 5 places (#2).
- Plans 2026-12-07 (uncommitted, backend only): `payg` and `enterprise` in billing.PLANS; monthly plans seats=1 (+1 helper via seat_1, capped by SOLO_SEAT_CAP); team roles/agency gated by `billing.agency_on`/`check_invite`/`member_role` (role_in). PlanPicker.jsx and Pricing.jsx show both (Enterprise = "Custom", Contact us -> /contact; payg switches with no payment); `npm run build` passes (2026-12-07); still needs a visual look. Placeholder limits: payg 100 AI runs, Enterprise 5000/250/3000.
- Mascot reacts 2026-12-05 (branch mascot-reacts): `cueMascot` in lib/cue.js (window event `aimva:mascot`). lib/api.js cues every request (busy on writes, cheer on success, sorry on failure); AskBox cues listening/thinking/answer; `MascotCorner` (Mascot.jsx) floats bottom-right in AppLayout off Home, only while a cue is active; Home status mascot shows cues over homeLine. Build-checked; try it in the running app.
- Primitives added 2026-12-05 (uncommitted): `Switch`, `Checkbox`, `Select` in ui.jsx (Badge = Chip, Toast = sonner). Only BrandControls uses Switch so far; migrate 42 <select> and 17 checkboxes next.
- A11y fixes 2026-12-04 (uncommitted, branch claude/aimva-next-steps, 24 frontend files): `--color-field` token 3.1:1 replaces ring-line-strong on controls; keyboard for image text layers (arrows) + video comments (Enter); focus rings on editor comment boxes; aria-labels on ~25 placeholder-only fields; LeadPanel focus trap/return; skip link; 44px touch hit areas for icon buttons + menu items. JSX parse-checked only; needs `npm run build` + keyboard/VoiceOver pass. Audit: project-files audits/accessibility-audit-2026-12-04.md.
0. P0 design fixes are in the Mac's AIMVA folder (2026-12-03), uncommitted on main alongside other uncommitted Gemini/provider work. Commit them on their own branch when asked (12 code files + docs/DESIGN_SYSTEM_AUDIT.md).
1. P1 from docs/DESIGN_SYSTEM_AUDIT.md §6: update design.md colours, collapse token aliases, tone rename, type scale, missing primitives, CI drift check.
3. P2: shared output token schema (audit §7).

## Decisions
- No vendor names in anything users see (owner, 2026-12-07): say "analytics cookies", "AI", etc. Legal pages (privacy, DPA) name service providers (owner asked 2026-12-07).
- Competitor ads (owner, 2026-12-07): legal-only. No scraping of Google Ads Transparency (no API, ToS) and Meta Ad Library API is political-only in India; use AIMVA's own campaign results + a link for the owner to look.
- Yearly billing (owner, 2026-12-07): 2 months free (billing.YEARLY_MONTHS=10); allowances still reset every 30 days (usage_since). Needs Razorpay plans RAZORPAY_PLAN_<PLAN>_YEARLY. Monthly/Yearly switch = BillingSwitch in Pricing.jsx, reused by PlanPicker.
- Plans (owner, 2026-12-07): monthly plans are owner + at most one helper (editor, paid add-on); Pay as you go is owner only, per-use packs; Enterprise unlocks admin/editor/client + client approvals. Downgrade: extra members keep membership/history, lose access (only when BILLING_ENFORCE).
- Full export-size generation for ad pictures only, not all pictures: cost ~1.5-2x per picture (owner, 2026-12-03).
- Brand: Storm Green #0F282F + Vivid Cyan #02EFF0 (fill only on light) + Deep Cyan #00696B for links/focus (2026-11-15).

## Known issues
- Voice tests: stage backend to the cloud container, run `pytest tests/test_engage.py` (device venv is macOS-only).
- Non-ad pictures used in an ad set are still upscaled (sharpened).
- Fixed 2026-12-05 (uncommitted): showcase accent text on .light/.white/.card uses `--gdt` = `accent_ink()` (darkened to 4.5:1); dark sections and buttons keep `--gd`.
- Backend tests: `cd backend && pytest -q` (needs requirements-dev.txt).
