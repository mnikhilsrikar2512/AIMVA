# Connecting integrations

There are two kinds of connection:

- **App-level** credentials (OAuth client IDs and secrets) go in `backend/.env`. You set these up once, for the whole platform.
- **User-level** connections happen in the app under **Settings → Integrations**: OAuth sign-in or a pasted API key. Each user connects their own accounts.

OAuth redirect URIs follow the pattern `{PUBLIC_URL}/api/integrations/<provider>/callback`. For local testing that means `http://localhost:8000/api/integrations/meta/callback`, and so on.

Webhooks (WhatsApp, Twilio) need a public URL. Locally, use `cloudflared tunnel --url http://localhost:8000` or ngrok, and set `PUBLIC_URL` to the tunnel address.

## Meta (Facebook & Instagram Ads, Lead Ads)

1. Go to https://developers.facebook.com, create an app (type **Business**), and add **Facebook Login for Business** and **Marketing API**.
2. Add the redirect URI shown above, then put `META_APP_ID` and `META_APP_SECRET` in `.env`.
3. In AIMVA: **Settings → Integrations → Meta → Connect**, then in Campaigns → ⋯ choose the ad account (and the Facebook page, when the login has more than one).
4. **Launch** builds the whole ad on Meta (campaign, ad set, picture or video, instant lead form, ad) and leads arrive by themselves. Full setup, App Review and the sandbox: [META_ADS.md](META_ADS.md).
5. Scopes requested: `ads_management, ads_read, leads_retrieval, pages_show_list, pages_manage_ads, pages_read_engagement, pages_manage_metadata, business_management`. Using them with accounts you don't own requires Meta App Review.

## Google (Ads + Sheets)

1. At https://console.cloud.google.com, create OAuth credentials (type **Web application**) with the redirect URI.
2. Enable the **Google Sheets API** and **Google Ads API**.
3. Set `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`.
4. Sheets sync works right away: connect your account, then paste the sheet ID under Leads & Sync.
5. Publishing Google Ads campaigns also needs a developer token (`GOOGLE_ADS_DEVELOPER_TOKEN`), with Basic access approved by Google (apply in the Google Ads API Center of a manager account; a test-only token works only with test accounts).
6. Each user saves their Google Ads customer ID (10 digits) as `ads_customer_id`, plus `ads_login_customer_id` when they reach the account through a manager account, via `PATCH /api/integrations/google/meta`.
7. Publish creates a budget and a **paused** Search campaign. The owner adds ad groups, keywords and ads in Google Ads and switches it on there or in AIMVA. Sync pulls lifetime spend, impressions and clicks. Override the API version with `GOOGLE_ADS_API_VERSION` (default `v21`) when Google retires it.

### Google Ads test account (try publishing without spending)

Google Ads test accounts take budgets and campaigns like a real account, but never show ads or charge. A developer
token that only has Test access (still waiting for Google's review) already works on them.

1. **Developer token.** Sign in to a real (production) Google Ads manager account, open **Admin → API Center**, fill in
   the form and copy the developer token. "Test access" or "pending" is fine for test accounts.
2. **Test manager account.** Open the "Create a test manager account" link on Google's page
   (developers.google.com/google-ads/api/docs/best-practices/test-accounts), signed in with a Google account that is
   *not* linked to your real manager account. Click **New Google Ads Account** and check the red **Test account** label
   before you submit. Copy its 10-digit id (top right).
3. **Test client account.** Inside the test manager: **Accounts → + → Create new account**. Every account made there is
   a test account. Copy its 10-digit id.
4. **OAuth client.** In Google Cloud (same project as `GOOGLE_CLIENT_ID`, or a new one) enable the **Google Ads API**.
   Use the existing OAuth client or make a **Desktop app** client.
5. **Refresh token.** In the OAuth 2.0 Playground (developers.google.com/oauthplayground): gear icon → "Use your own
   OAuth credentials" → paste the client id and secret. Pick the scope `https://www.googleapis.com/auth/adwords`, sign in
   as the test manager's Google account, then **Exchange authorization code for tokens** and copy the refresh token.
   (With a Web client, add `https://developers.google.com/oauthplayground` as a redirect URI first.)
6. Put them in `backend/.env`:
   ```
   GOOGLE_ADS_SANDBOX_DEVELOPER_TOKEN=...
   GOOGLE_ADS_SANDBOX_REFRESH_TOKEN=1//...
   GOOGLE_ADS_SANDBOX_LOGIN_CUSTOMER_ID=1234567890   # test manager
   GOOGLE_ADS_SANDBOX_CUSTOMER_ID=9876543210         # test client
   # only if the client from step 4 isn't GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET:
   GOOGLE_ADS_SANDBOX_CLIENT_ID=...
   GOOGLE_ADS_SANDBOX_CLIENT_SECRET=...
   ```
7. From `backend/`: `.venv/bin/python scripts/google_ads_sandbox.py`. It runs the app's own publish (budget + paused
   Search campaign) and sync, prints the resource names, and tells you the `--delete` command to clean up. Nothing goes
   into AIMVA's database, and it refuses to run with `ENVIRONMENT=production`.

If Google answers that the API version is unsupported, set `GOOGLE_ADS_API_VERSION` to the current one (Google keeps
each version for about a year).

## LinkedIn (Campaign Manager)

1. At https://www.linkedin.com/developers, create an app and request the **Advertising API** product.
2. Add the redirect URI, then set `LINKEDIN_CLIENT_ID` and `LINKEDIN_CLIENT_SECRET`.
3. Publishing campaigns requires approved Advertising API access.
4. Each user saves `ad_account_id`, `currency` (for example `INR`) and `default_geo_urns` (for example `["urn:li:geo:102713980"]` for India) via `PATCH /api/integrations/linkedin/meta`. A campaign can override locations with `targeting.linkedin_geo_urns`.
5. Publish creates a campaign group and a **draft** campaign; the owner adds creatives in Campaign Manager. Sync pulls lifetime spend, impressions and clicks. Set `LINKEDIN_API_VERSION` (default `202510`, format YYYYMM) when LinkedIn retires a version, roughly yearly.

## Microsoft (OneDrive lead sync)

1. In Azure Portal, go to **App registrations → New**, choose **Accounts in any org + personal**, and use **Web** as the redirect type.
2. Create a client secret, then set `MICROSOFT_CLIENT_ID` and `MICROSOFT_CLIENT_SECRET`.

## WhatsApp Cloud API

1. In your Meta app, add the **WhatsApp** product. Copy the **Phone number ID** and create a **permanent access token**: a System User token in Business Settings.
2. In AIMVA, go to **Settings → Integrations → WhatsApp** and paste both values.
3. Set up the webhook in the Meta dashboard:
   - Callback URL: `{PUBLIC_URL}/api/public/whatsapp/webhook`
   - Verify token: the value of `WHATSAPP_VERIFY_TOKEN` in `.env`
   - Set `META_APP_SECRET` in `.env` to your Meta app's **App secret** (App settings → Basic). Every incoming webhook is checked against it (`X-Hub-Signature-256`). Without it, a public server rejects all WhatsApp webhooks. Only a localhost `PUBLIC_URL` accepts unsigned ones, for trying things out.
   - Subscribe to `messages`
4. Inbound messages create leads automatically, and AIMVA answers each one in the lead's language about `WA_REPLY_WAIT_S` seconds later (default 5, so a few messages typed in a row get one reply). It stays quiet for 12 hours after someone from the business writes in the chat, and for 24 hours after the lead asks for a person (the owner gets an email and push alert). It sends at most 8 auto-replies a day to one person. Without an AI writer, only the first message of a chat gets a ready-made reply, and later ones are drafted on the lead. Owners can turn it off with the Lead Concierge setting `config.auto_reply = false`. See `backend/app/auto_reply.py`.

## A form on the owner's own website

For a website AIMVA didn't make. No keys to set up; `PUBLIC_URL` must be reachable from the internet. Code: `backend/app/web_form.py`.

1. The owner presses **Connect** on *Form on your own website* (Leads or Settings) and pastes one line on their site.
2. Each form entry with a phone number or email is copied to AIMVA and becomes a lead. The site's form works as before.
3. Forms with a password or card field are skipped, and private fields (OTP, Aadhaar, PAN, bank) are left out, in the visitor's browser.
4. Automatic messages go out only when the visitor ticked a box agreeing to be contacted. Otherwise the message waits as a draft.
5. It can't read forms embedded from another service (Google Forms, Typeform), or sites that block outside scripts.

## Meta lead forms (leads from Meta ads)

1. In the same Meta app, go to **Webhooks → Page**, set the callback URL to `{PUBLIC_URL}/api/public/meta/webhook` with the same verify token, and subscribe to `leadgen`. The app needs the `leads_retrieval` and `pages_manage_metadata` permissions, and each Facebook page has to be subscribed to the app.
2. Each new lead is fetched with the owner's Meta token and created within seconds. It gets the Concierge welcome and the owner alert like any other lead. A lead is matched to the campaign whose `lead_form.form_id` it came from, or else to the account whose Meta connection has that `page_id`.
3. As a backup for missed webhooks, the scheduler also reads the lead forms of active Meta campaigns every 5 minutes. The **Sync** button uses the same import, so no lead is created twice.
4. Launching a lead campaign makes its Meta lead form, saves its `form_id` and subscribes the page to `leadgen`, so this switches on by itself (see [META_ADS.md](META_ADS.md)).

## Twilio (voice agent phone calls)

1. At https://www.twilio.com, buy a voice-capable number.
2. In AIMVA, go to **Settings → Integrations → Twilio** and paste the Account SID, Auth token and from-number.
3. `PUBLIC_URL` must be reachable from the internet, because Twilio calls `/api/public/voice/twilio/...`. It must also be exactly the address Twilio uses, because every call webhook is checked against Twilio's signature (`X-Twilio-Signature`), which covers the full URL. Requests with a missing or wrong signature get a 403.
4. Calls use Twilio speech recognition and text-to-speech in the agent's language. They transfer to the agent's handoff number when the caller asks for a person or sounds upset.

**For a fully open-source voice stack later:** the dialogue engine in `backend/app/routers/voice.py` (`_process_turn`) is transport-agnostic. You can put [Pipecat](https://github.com/pipecat-ai/pipecat) or [LiveKit Agents](https://github.com/livekit/agents) in front of it, with Whisper for speech-to-text and Piper for text-to-speech, instead of Twilio speech.

## fal.ai (image & video models)

Create a key at https://fal.ai/dashboard/keys and paste it in **Settings → Integrations → fal.ai**. You can also set `FAL_KEY` in `.env` to give every user a shared default key.

## Netlify / Vercel (hosting)

Create a personal access token, paste it in **Integrations**, then use **Hosting → Deploy**.

Cloudflare Pages and GitHub Pages tokens can be stored too. Their deploy buttons are not wired yet.


## Razorpay (plans and payments) — built, switched off

1. Create a Razorpay account, then under **Subscriptions → Plans** create one monthly plan per paid AIMVA plan (Starter, Growth, Agency).
2. Set `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_PLAN_STARTER` / `RAZORPAY_PLAN_GROWTH` / `RAZORPAY_PLAN_AGENCY` (the plan ids).
3. Add a webhook at `{PUBLIC_URL}/api/public/billing/razorpay/webhook` for the `subscription.*` events and set its secret as `RAZORPAY_WEBHOOK_SECRET`.
4. Limits are only enforced with `BILLING_ENFORCE=true`. Until then usage is counted and shown, nothing is blocked.
5. Plan names, prices and limits live in `backend/app/billing.py` (`PLANS`). Platform owners can put an invoiced customer on a plan or grant extra credits with `POST /api/admin/billing/{user_id}/plan` and `/credits`.
