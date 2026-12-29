# AIMVA production plan

Written 28 Nov 2026 from `PRODUCTION_CHECKLIST.md` (7 Nov), `docs/DEPLOY.md` and `README.md`, plus the 28 Nov security review. Item numbers like **(#21)** point back to the checklist.

**Owner:** **You** = only you can do it (accounts, money, legal, real phones). **Claude** = can be done in a thread. **Both** = you give access or test, Claude does the work.

**Time and cost:** taken from the docs where they say. Anything marked *(est.)* is my rough estimate, not from the docs, so check current prices.

## Where things stand today

- Done since the checklist was written: the GitHub repo exists (`mnikhilsrikar2512/AIMVA`) with CI (frontend build, tests on Postgres and SQLite, gitleaks, pip-audit, npm audit). `legacy/` is gone. `FREE_AI` is off in production. The call-hours guard (9 am to 9 pm) is built. Production refuses to start with the public demo password. Served files are sandboxed.
- Probably done, but needs a confirm: the code now has `opt_out.py` (STOP handling, #15), `teardown.py` (account deletion, #19) and legal pages in the frontend (#25). The checklist still lists them as open. Claude should confirm each in one short pass (Phase 4, step 4.1).
- Still uncommitted on the Mac: the 28 Nov security changes and the ClamAV upload scanning. Commit and push them before you deploy.
- **The slowest items are not code.** Meta verification, WhatsApp templates, Indian calling (TRAI/DLT) and Razorpay KYC take days to weeks and only you can apply. Start Phase 1 today.

---

## Phase 1. Accounts and approvals (start today, they run in parallel)

| # | Step | Owner | What to do | Time / cost |
|---|---|---|---|---|
| 1.1 | **Rotate the fal.ai key** (#4) | **You (you're on it)** | Revoke the old key in the fal dashboard, create a new one, keep it for step 2.3. | 5 min |
| 1.2 | Start Meta Business verification and app review (#21) | You | Verify the business in Meta Business Manager. Request `ads_management`, `pages_*`, `leads_retrieval`, `whatsapp_business_messaging` and `whatsapp_business_management`. Register a production WhatsApp number and get the display name approved. App review needs a live privacy policy URL and a screencast of the live app, so submit the review after Phase 4 staging is up. | 1 to 4 weeks. Free (Meta charges per WhatsApp conversation later) |
| 1.3 | Sort out calling in India (#23) | You | Twilio calls to Indian numbers with a foreign caller ID often get blocked. Get an Indian number, or move to an Indian provider (Exotel, Plivo India). Ask the provider about TRAI/DLT registration and DND/NCPR handling for commercial calls (#29). | Weeks. Per-minute charges *(est. ₹0.5 to ₹2/min)* |
| 1.4 | Decide the pilot scope (#17) | You decide, Claude hides | Recommended: Meta + WhatsApp + sites + images. Hide Google Ads, LinkedIn and Razorpay behind "coming soon", since they have only run against mocks. | 10 min to decide |
| 1.5 | Razorpay KYC, only if you charge at launch (#24) | You | Needs live Terms, Privacy, Refund and Contact pages first. Register for GST if you will cross the threshold or sell B2B. A free pilot can skip this. | 3 to 10 days |
| 1.6 | Google Ads developer token and LinkedIn Marketing API | You | Only once those modules come back after the pilot. | Weeks. Later |
| 1.7 | Find native speakers for the ready-made replies (#44) | You | Start with Hindi, Tamil and Telugu. They read `READY` in `lead_reply.py` (Claude can export it as a simple sheet). | A few days to arrange |

## Phase 2. Secrets and keys

Do this once you have the server (Phase 3), but gather the values now. Put every value in a password manager.

| # | Step | Owner | What to do | Time / cost |
|---|---|---|---|---|
| 2.1 | Generate `SECRET_KEY` and `TOKEN_ENCRYPTION_KEYS` (#6) | You | `docker compose exec app python scripts/db.py tokens new-key` for the token key. Keep an offline copy of both. **Losing `TOKEN_ENCRYPTION_KEYS` means every connected account has to reconnect.** | 10 min |
| 2.2 | Fill `deploy/.env` (#7) | You (Claude can walk you through it) | `cp .env.example .env`, then set `SECRET_KEY`, `TOKEN_ENCRYPTION_KEYS`, `POSTGRES_PASSWORD`, `META_APP_SECRET`, your own `WHATSAPP_VERIFY_TOKEN`, SMTP, `ADMIN_EMAILS` (your real email), `SENTRY_DSN`, `DOMAIN`, `TEAM_DOMAIN`, `PUBLIC_URL` (https), `COOKIE_SECURE=true`, `CLAMAV_HOST`. Production refuses to start and lists each problem if one is unsafe or missing. | 30 to 60 min |
| 2.3 | Paid AI keys (#8, #42) | You | `GEMINI_API_KEY` (paid), `FAL_KEY` (the new one from 1.1), `SARVAM_API_KEY`. Keep `FREE_AI=false`. | Pay as you go |
| 2.4 | **Spend caps** on fal.ai, Gemini and Twilio (#33) | You | Set a hard monthly limit in each dashboard. Billing enforcement is off today, so this is your only budget guard. | 5 min. Saves you from a runaway bill |
| 2.5 | Email sending (SMTP) | You | Pick a provider for sign-up codes (e.g. Brevo, Postmark, Amazon SES). Add its SPF/DKIM records to your domain. | 30 min. Free tiers exist *(est.)* |

## Phase 3. Infrastructure

| # | Step | Owner | What to do | Time / cost |
|---|---|---|---|---|
| 3.1 | Buy the domain (#9) | You | Any registrar. | *(est. ₹800 to ₹1,500/yr for .com or .in)* |
| 3.2 | Rent one server (#9) | You | Ubuntu 24.04 with Docker, ideally in an India region (Mumbai/Bangalore) so lead data stays in India. **Take 4 GB RAM, not 2 GB:** ClamAV alone needs about 1.5 GB (DEPLOY.md). Hetzner, DigitalOcean, AWS Lightsail all work. | *(est. ₹1,500 to ₹2,500/month for 4 GB)* |
| 3.3 | DNS | You | A records for `app.yourbrand.com` (DOMAIN), the team app (TEAM_DOMAIN) and `staging.yourbrand.com`, all pointing at the server IP. Open ports 80 and 443. | 15 min, plus up to a few hours for DNS |
| 3.4 | Off-server backups (#12) | Both | Create a Backblaze B2, S3 or Cloudflare R2 bucket (you). Claude sets up a daily rclone copy of `deploy/backups/`. | 30 min. *(est. under ₹100/month)* |
| 3.5 | Monitoring (#13) | You | UptimeRobot or Better Stack check on `https://<DOMAIN>/api/health`. A Sentry project (free tier) with an email alert, and its DSN in `.env`. | 20 min. Free tiers |

## Phase 4. Deploy (staging first, then production)

| # | Step | Owner | What to do | Time / cost |
|---|---|---|---|---|
| 4.1 | Final code pass | Claude | Confirm STOP opt-out, account deletion/export and legal pages are complete (see "Where things stand"). Finish anything open: consent record on leads with timestamp and "WhatsApp and calls" wording (#28), "talk to a human" option (#29), full Meta ad creation or rename the button to "Create draft campaign" (#16), hide untested modules (#17). Commit and push the uncommitted security and ClamAV changes. CI must be green. | 1 to 3 threads |
| 4.2 | Deploy to **staging** (#10) | Both | On the server: `git clone`, `cd deploy`, fill `.env`, `docker compose up -d --build`, `docker compose logs -f app`. ClamAV's first start downloads signatures and takes a few minutes. | 1 to 2 hours |
| 4.3 | Check staging is healthy | Both | `https://staging.../api/ready` answers `{"ok": true, "database": true}`. Caddy issued a real HTTPS certificate (this has never been tested). `scripts/db.py check` says the schema is current (#47). | 15 min |
| 4.4 | Never seed production (#14) | Claude | Don't run the seed on production. If staging is seeded, run `scripts/db.py unseed` before anyone outside sees it. | 5 min |
| 4.5 | Run the full test suite against the real Postgres (#11) | Claude | Use `TEST_DATABASE_URL` with `127.0.0.1`, not `localhost`. | 30 min |
| 4.6 | Do one real restore (#12) | Both | Take a backup (`docker compose exec backup sh /backup.sh once`), restore it on a spare server with `./restore.sh`. A backup you never restored is not proven. | 1 hour. *(est. a few rupees for a throwaway server)* |
| 4.7 | Production deploy | Both | Same as 4.2 on the production domain (or promote staging). Then set up the uptime check from 3.5 on it. Upgrades later are `git pull && docker compose up -d --build app`. | 1 hour |

## Phase 5. Testing with real accounts

Mocked tests can't catch wrong API fields. None of these has run for real yet.

| # | Step | Owner | What to do | Time / cost |
|---|---|---|---|---|
| 5.1 | Admin view on staging (#41) | You test, Claude fixes | Sign in with your `ADMIN_EMAILS` address: you see the AI providers tab and platform engines. Sign in as a normal user and a client: no tab, no vendor names, `/api/providers` gives 404, errors read neutral. | 30 min |
| 5.2 | WhatsApp templates (#22, #45) | You submit, Claude drafts | In WhatsApp Manager create `lead_welcome` (first name as `{{1}}`) and optional day-2 / day-7 follow-ups, in English and each language you serve. Once approved, enter the names under WhatsApp → Approved templates. Without them the 60-second welcome can't be sent. Needs 1.2 done. | Hours to days per template |
| 5.3 | End-to-end lead test (#18, #46) | You test, Claude fixes | Sign-up email arrives. Fill your page form from your own phone: the template arrives within 60 s. Reply in Hindi: the lead's draft is in Hindi, you send it. Check the "Waiting first" list. Reply STOP and confirm nothing more is sent. | 1 to 2 hours |
| 5.4 | Calls (#43) | You call, Claude fixes | One real Hindi and one real Telugu call through Sarvam: voice, transcript, reply speed. Check a call asked for at night waits until 9 am. | 1 hour |
| 5.5 | Images, sites, domains (#18) | You test, Claude fixes | One fal image edit, one upload (ClamAV scan passes), one customer site on a custom domain (CNAME, Verify, HTTPS on first visit). | 1 hour |
| 5.6 | Meta ad publish (#16) | You test, Claude fixes | With a real ad account and a small budget, publish one ad and check campaign, ad set, creative and ad all appear in Ads Manager. Pause it straight after. | 30 min. *(est. ₹100 to ₹500 test spend)* |
| 5.7 | Real devices (#20) | You test, Claude fixes | iPhone Safari, Android Chrome, desktop Firefox. Bottom sheets and safe areas often break only on a real iPhone. | 1 to 2 hours |
| 5.8 | Native-speaker review (#44) | You collect, Claude fixes | Feed back the corrections from 1.7. | Claude: 1 thread |

## Phase 6. Legal for India (have a lawyer read this)

Claude's notes on India law here are partly guesses. A lawyer should confirm before you charge anyone.

| # | Step | Owner | What to do | Time / cost |
|---|---|---|---|---|
| 6.1 | Privacy, Terms, Refund and Contact/Grievance pages (#25) | You approve, Claude drafts | Linked from the site footer, sign-up and every customer site's lead form. Meta review and Razorpay both reject apps without them. | Claude: 1 thread. Lawyer review *(est. ₹10k to ₹40k one-off)* |
| 6.2 | DPDP Act 2023 and Rules 2025 (#26) | You (lawyer), Claude builds the product parts | You are a Data Fiduciary for your users and a Data Processor for their leads. Needs a clear consent notice, a named grievance contact, breach notification to the Data Protection Board and to the people affected, erasure on request, and deletion when the purpose ends. Most duties phase in around mid-2027 (check the dates), but agencies will ask now. | Part of the lawyer review |
| 6.3 | Data Processing Agreement and sub-processor list (#27) | You (lawyer), Claude drafts the list | Customers own their leads. List Google Gemini, fal.ai, Sarvam, Meta, Twilio or your calling provider, Sentry, the server host and the email provider. Say in the privacy policy that lead data goes to US AI providers. | Part of the lawyer review |
| 6.4 | Calling rules (#29) | You (DND registration), Claude | Time guard is done. Still open: DND/NCPR checks for promotional calls through your provider, and a "talk to a human" option. | With 1.3 |
| 6.5 | AI content (#30) | Claude, you confirm | Only commercially licensed models (no FLUX dev, Qwen-Image-2.1, XTTS-v2, F5-TTS or Wav2Lip). Check India's current synthetic-media labelling rules and label AI images and videos if required. | Ask the lawyer |
| 6.6 | GST and invoicing | You (CA) | Only when you start charging. | *(est. CA fees vary)* |

## Phase 7. Pilot and post-launch (first 2 to 6 weeks)

| # | Step | Owner | What to do | Time / cost |
|---|---|---|---|---|
| 7.1 | Pilot with 3 to 5 businesses | You | Free pilot, Meta + WhatsApp + sites + images. | 2 weeks minimum |
| 7.2 | Set real prices and move billing to per-agency (#31) | You (prices), Claude (code) | Starter ₹1,999 / Growth ₹4,999 / Agency ₹12,999 in `billing.py` are placeholders. | Before anyone pays |
| 7.3 | Turn on `BILLING_ENFORCE` and charge for images, video and calls (#32) | Claude, with your OK | Until it's on, one user can run up your AI bill. | 1 thread |
| 7.4 | Product analytics (#38) | Claude | Track sign-up → first lead → first reply, so the pilot gives you numbers. | 1 thread |
| 7.5 | Per-ad results and Meta Conversions API (#35) | Claude | Results are per-campaign today. | 1 to 2 threads |
| 7.6 | Incident runbook and monthly restore drill (#37) | Both | Who to call, how to roll back, how to tell customers. Restore a backup once a month. | 1 hour/month |
| 7.7 | Uploads to object storage (#36) | Claude | Needed before a second server. Uploads live on one volume today. | Before scaling |
| 7.8 | Google Ads, LinkedIn, Razorpay back on | Both | After 1.5 and 1.6 come through and each is tested live. | Later |
| 7.9 | Vite 5 upgrade and stale pycache cleanup (#40) | Claude | After launch, not before. | 1 thread |

---

## Your short list for this week

1. Finish the fal.ai key rotation (1.1).
2. Start Meta Business verification (1.2) and ask a calling provider about Indian numbers and DLT (1.3).
3. Decide the pilot scope (1.4).
4. Buy the domain and a 4 GB server, set the DNS (3.1 to 3.3).
5. Set spend caps on fal, Gemini and Twilio (2.4).
6. Find a lawyer for Phase 6 and native speakers for 1.7.

## Rough monthly running cost for the pilot *(est.)*

Server ₹1,500 to ₹2,500, domain about ₹100, backups under ₹100, monitoring and Sentry free, email free tier. AI, WhatsApp and call usage are pay-as-you-go and capped by 2.4. One-off: lawyer review and any test ad spend.

**Done means** (from the checklist): one real business uses it for two weeks, leads reach them on WhatsApp within 60 s, nobody who replied STOP gets another message, and you never had to fix data by hand.

## Future (not this version)

Planned for later versions, not part of this launch. Build in this order:

1. **Mobile app.** A full AIMVA app for phones, with the same features as the web app.
2. **WhatsApp bot.** Users talk to AIMVA directly and get their work done just by chatting. They see the generated images, videos and websites right inside WhatsApp, and push their work forward (approve, publish, next step) as they want. Quick actions and approvals happen in the chat, with links back to the app for heavy editing.
3. **Site analytics for customers, inside AIMVA.** Never show the vendor's name to users ("Connect analytics", "Visits").
   - **One-click connect:** a "Connect" button (Google OAuth) that creates the owner's analytics property and adds it to their published pages, instead of pasting an ID (today: paste a G- ID, `routers/sites.py:183`).
   - **Results screen:** pull visits, top pages and traffic sources through the Analytics Data API into Results, next to leads and ad spend, e.g. "Instagram visitors turn into leads 3x more".
   - **Smarter ads:** feed the best-converting pages and sources into Autopilot and ad suggestions.
   - **Lead time:** Google OAuth app verification for these scopes takes a few weeks. Start it as soon as this is scheduled.
4. **AIMVA's own shared tips.** What works for one business helps the next in the same trade, learned only from what happens inside AIMVA. Meta's numbers and Meta lead forms stay out: Meta allows an advertiser's data to help that advertiser only (Developer Policies 10.7; see `ad_insights.py`).
   - **Learn from:** visits and enquiries on pages AIMVA made, how fast and in what words leads were answered, and which leads turned real or became sales (`Site.visits`, `Lead.stage`).
   - **Example tip:** "Salon pages that show a price get more enquiries." It feeds the page, ad and reply writers.
   - **Keep it anonymous:** only patterns, never names, words, prices or numbers, and only when enough different businesses stand behind them (today's rule is 3, `MIN_OWNERS`).
   - **After an owner disconnects Meta:** these tips stay, because none of them comes from Meta.
   - **Before building:** the privacy policy says AIMVA learns this way, the lawyer agrees, and Google's and LinkedIn's rules are checked too. It needs several active businesses in one trade before it can say anything.
