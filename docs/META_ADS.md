# Meta ads: real publishing and lead outcomes back to Meta

**Launch** on a Meta campaign builds the whole ad: campaign, ad set (budget, place, ages, interests), the picture or
video, an instant lead form (or a WhatsApp button) and the ad. New leads then arrive by themselves through the lead
webhook, and AIMVA tells Meta which leads were real, won or junk, so Meta finds more people like the good ones.

Nothing shows in the app until the Meta app is set up: the Launch button needs a connected Meta account, and the
Connect button needs `META_APP_ID` / `META_APP_SECRET`. The token stays on the server; the browser never sees it.

Code: `backend/app/meta_ads.py` (publishing), `backend/app/meta_leads.py` (leads in), `backend/app/lead_quality.py`
(outcomes out). Tests: `backend/tests/test_meta_ads.py` (every Meta call mocked).

## One pop-up setup (Facebook Login for Business)

With `META_LOGIN_CONFIG_ID` set, **Connect Meta** opens Facebook Login for Business instead of the ordinary login.
In one Meta pop-up the owner picks or creates their business portfolio, Facebook Page and Instagram account. The code
exchange returns a business integration system-user token (no `expires_in`): it never expires, so no 60-day
reconnect and no reminder email. Right after, the `meta_setup` job (`backend/app/meta_setup.py`):

1. reads the business (`/me?fields=client_business_id`); a blocked portfolio (`META_BLOCKED_BUSINESSES`, always
   including Planorahub) is refused: the token is dropped and nothing is made or kept;
2. forgets an ad account or Page from an older login that the new token can't reach;
3. picks the one usable INR ad account, or makes one (`POST /{business}/adaccount`, INR, `META_TIMEZONE_ID`) and
   gives the system user MANAGE/ADVERTISE/ANALYZE on it; several accounts leave the choice to the owner;
4. picks the account's pixel or makes one (`/act_x/adspixels`) and saves it as `dataset_id` (Conversions API);
5. queues `page_setup` for the only Page.

The owner keeps two one-tap steps, shown inside Launch only while missing (`GET /api/campaigns/meta/ready`):
payment method (`billing_url`, nudge only) and the Page's lead ads terms (`lead_terms`, `lead_terms_url`).

Meta side, once: app owned by AIMVA's verified business portfolio; Facebook Login for Business → Configurations →
Create, token type **System-user access token**, assets Pages + Ad accounts + Instagram accounts + Pixels, the same
permissions as the ordinary login (ads_management, ads_read, business_management, leads_retrieval, pages_show_list,
pages_manage_ads, pages_read_engagement, pages_manage_metadata, pages_manage_posts, instagram_basic,
instagram_content_publish). App Review for them before non-testers can connect. Not live-tested yet.

## What Launch does on Meta

| Step | Meta object | Notes |
| --- | --- | --- |
| 1 | Facebook page | The page the owner chose (Campaigns → ⋯ → Choose the Facebook page), or their only page. Subscribed to the app for `leadgen`, so leads come in within seconds. |
| 2 | Picture / video | Picture uploaded to the ad account. A video is uploaded, then Meta prepares it. If that takes over 90 seconds, the owner is asked to press Launch again a minute later. |
| 3 | Instant lead form | The fields from the campaign (name and phone by default), the business's privacy notice, and a thank-you screen. Its id is saved as `lead_form.form_id`. |
| 4 | Campaign | `OUTCOME_LEADS` (form), `OUTCOME_ENGAGEMENT` (WhatsApp button) or `OUTCOME_TRAFFIC` (page visits). Created **PAUSED**. |
| 5 | Ad set | Daily budget (in paise), the place (city with a 17 to 80 km radius, area, region or PIN code), ages 18 to 65, and interests Meta knows. Advantage+ audience is off, so Meta doesn't widen what the owner picked. |
| 6 | Creative | Headline, text and a button that matches the owner's words ("Get a quote" → Get quote, "Book an appointment" → Sign up on a lead form, because Meta refuses Book now there...). |
| 7 | Ad | Active under the paused campaign. Meta reviews it before it shows. |

Then the app switches the campaign on, which is the "Spend ₹X a day" confirmation the owner already presses. AIMVA
never starts spending without that press.

- **Retry-safe:** each id is saved as soon as Meta returns it (`campaign.lead_form.meta`). If one step fails, pressing
  Launch again continues from there. A step is redone only when what it was built from changed.
- **Budget changes** after launch go to the ad set straight away. Other edits after launch (text, picture, place) stay
  in AIMVA only for now. Change those in Ads Manager, or make a new campaign.
- **Privacy notice:** Meta lead forms must link one. Every published AIMVA page now has one at `/s/<page>/privacy`,
  naming the business. A page of the site called "privacy" replaces it, and `lead_form.privacy_url` overrides both.
  Have a lawyer check the wording along with the rest of the legal text.
- **Interests Meta doesn't know** (for example "parents of school kids") are skipped. The owner sees a note saying so.
- **Place Meta can't find:** Launch stops before anything is spent and asks for a place Meta knows.

## Checks before and after launch

- **WhatsApp ads:** before anything is made, AIMVA asks Meta whether the page has a WhatsApp number linked. If it
  doesn't, Launch stops and shows the steps (Page settings → Linked accounts → WhatsApp). If Meta refuses that question,
  launch carries on, and a refusal at the ad set gives the same steps.
- **Special ad categories:** Meta requires ads about housing, jobs, or loans and insurance to say so, in India too, and then
  limits targeting. AIMVA picks the category from the business's industry (real estate → `HOUSING`, recruitment →
  `EMPLOYMENT`, loans/insurance/finance → `FINANCIAL_PRODUCTS_SERVICES`). The campaign's `targeting.special_category`
  (`housing` / `employment` / `financial` / `none`) overrides that. With a category, the ages become 18 to 65, the
  smallest area is 25 km, PIN codes and interests aren't used, and the owner sees a note for each change. If Meta still
  says a category is missing, the owner is told how to set it.
- **Is it really running?** Every 30 minutes, and on each Sync, AIMVA asks Meta for the campaign's and ads' status and
  the ad account's status. It shows on the campaign: in review, rejected (with Meta's reason), stopped for payment,
  ad account disabled, a problem Meta reports, or paused in Ads Manager (AIMVA then shows it as paused too). The owner
  gets one email when an ad needs them.
  [Guessing] A prepaid account that runs out of funds may show only as a Meta "issue" rather than a payment status.
  Confirm this in the sandbox.
- **Reconnect reminder:** 10 days before the 60-day Meta login runs out, the owner gets one email asking them to press
  Connect again.
- **Late leads:** the 5-minute lead poll keeps reading a campaign's form for 48 hours after it is paused. The webhook
  works whatever the campaign's state.

## Lead outcomes back to Meta (Conversions API)

| Event | Sent when | How fast |
| --- | --- | --- |
| `QualifiedLead` | The lead is real: they replied on WhatsApp, talked to the assistant, or the owner moved them on | Nightly |
| `Won` | The owner marks the lead **Won**. Carries the deal value in INR when one is set | Seconds after (a retried job), nightly backup |
| `Junk` | The number can't be real, or the owner marked the lead fake, and the lead is over a day old | Nightly |

Each event is sent once per lead, and only for leads from the last 28 days. Only leads from Meta lead forms are sent, identified by Meta's lead id, so no phone
number or email leaves AIMVA. A lead marked Lost is not sent, because a lost lead may still be a real person.

**This needs a Meta dataset (pixel) ID.** It comes from the Meta integration's `dataset_id`, or else the Meta Pixel ID on
the owner's published page (Websites → page settings → Meta Pixel ID). Without one, nothing is sent and everything else
works the same. In Events Manager, open that dataset → Settings → **CRM** (or "Conversion leads"), and map the stages:
`QualifiedLead` → qualified, `Won` → converted, `Junk` → disqualified. After about 1 to 2 weeks of events, switch the
ad set's optimisation to **conversion leads**.

## Setup, step by step

### 1. Meta Business and app (only the owner can do this)

1. **Verify the business** at business.facebook.com → Settings → Business info → Start verification (GST certificate or
   company documents). This usually takes 2 to 10 working days.
2. At developers.facebook.com, **create an app** (type *Business*). Add **Facebook Login for Business**, **Marketing
   API** and **Webhooks**.
3. Facebook Login → Settings → Valid OAuth redirect URIs: `PUBLIC_URL/api/integrations/meta/callback`.
4. In `backend/.env`: `META_APP_ID`, `META_APP_SECRET`. Restart. Settings → Integrations → Meta → **Connect** now works
   for anyone with a role on the app (admins, developers and testers), before App Review.
5. Webhooks → **Page** → callback `PUBLIC_URL/api/public/meta/webhook`, verify token = `WHATSAPP_VERIFY_TOKEN`, then
   subscribe to `leadgen`.
6. **App Review**, so other businesses can connect. Request *Advanced access* for `ads_management`, `ads_read`,
   `leads_retrieval`, `pages_show_list`, `pages_manage_ads`, `pages_read_engagement`, `pages_manage_metadata`,
   `business_management`. Meta asks for a screencast of each one in use. Record Connect → Launch → a lead arriving,
   using the sandbox below. Review usually takes a few days to a few weeks, and the business must be verified first.
   Also apply for **Ads Management Standard Access** (Marketing API → Access level), or the rate limits stay at
   development level.

### 2. Sandbox: try it without spending

1. App dashboard → **Marketing API → Tools → Sandbox ad account → Create**. Copy the account id (`act_…`) and
   generate a token with `ads_management`, `ads_read`, `pages_manage_ads`, `pages_read_engagement`, `leads_retrieval`.
2. Make (or use) a Facebook page you admin. A sandbox account still needs a real page for the lead form and the ad.
   Its id for the API is **not** the number in the page's address bar (`profile.php?id=…` is the profile id). Get the
   real one with `curl "https://graph.facebook.com/v24.0/me/accounts?fields=id,name&access_token=TOKEN"`, or run the
   script: when the page id is wrong it lists the pages the token can reach.
3. In `backend/.env`:

   ```
   META_SANDBOX_ACCESS_TOKEN=EAA...
   META_SANDBOX_AD_ACCOUNT_ID=act_...
   META_SANDBOX_PAGE_ID=...
   ```

4. From `backend/`: `.venv/bin/python scripts/meta_sandbox.py --image ~/Desktop/ad.png --place Hyderabad --radius 20`.
   It runs the same publish code as Launch and prints every id. Then `--whatsapp` tries a click-to-WhatsApp ad, and
   `--delete <campaign id>` removes a test campaign. It never writes to AIMVA's database and refuses to run in production.
5. For leads coming in, use Meta's **Lead Ads Testing Tool** (developers.facebook.com/tools/lead-ads-testing). Pick the
   page and the form the script made, and submit a test lead. With the webhook set up, it appears in AIMVA within seconds.

[Guessing] Meta documents sandbox accounts for campaigns, ad sets, creatives and ads. Creating a lead form on a page
and the `leadgen` subscription are page actions, so they really run on your page (they cost nothing). If the sandbox
refuses a step, the script prints Meta's exact words. Tell me and I'll adjust the code.

### 3. Turn on lead outcomes

Create a dataset in Events Manager (Connect data → Web, or CRM), and put its id into the page's **Meta Pixel ID**. Then
map the CRM stages as above. Only digits are accepted.

## Settings

| Setting | Default | What it does |
| --- | --- | --- |
| `META_GRAPH_VERSION` | `v24.0` | The Graph API version for every Meta call (ads, leads, WhatsApp, Conversions API). Meta retires each version about 2 years after release, so check developers.facebook.com/docs/graph-api/changelog and bump it then. |
| `META_SANDBOX_*` | empty | Only for `scripts/meta_sandbox.py`. |

## Known limits

- Meta's login token lasts about 60 days. AIMVA swaps the 1-hour login token for the 60-day one and emails the owner 10
  days before it runs out. The page token made from it does not expire.
- Click-to-WhatsApp ads need the Facebook page linked to the business's WhatsApp Business number (Page settings →
  Linked accounts). WhatsApp chats from these ads arrive like any other WhatsApp lead. Sending "won" back for them
  (it uses `ctwa_clid`) is not built yet.
- The minimum daily budget is set by Meta, not AIMVA. Meta's own error is shown when a budget is too low.
- Only checked against mocked Meta answers so far. Run the sandbox script before the first real launch.

## Ad Library reference (app/ad_library.py)

Before AIMVA has enough of its own results for a trade, the ad writer and ad pictures use patterns from ads that have
kept running for 30+ days in the EU/UK (Meta's Ad Library API returns business ads only for ads shown there). Only
patterns are kept (price up front, a concrete offer, the area named...), never anyone's words. The writer adapts tone,
offers and imagery to the business's country: India and the US get their own feel, UK/EU businesses get it unchanged.
The country comes from the campaign's target country, else the phone code, else the time zone.

Turn it on with `META_AD_LIBRARY_TOKEN`:
1. With the Meta account that owns the AIMVA app, confirm your identity and location at https://www.facebook.com/ID
   (Meta asks for an ID document; it can take a day or two).
2. Accept the Ad Library API terms at https://www.facebook.com/ads/library/api.
3. In Graph API Explorer (developers.facebook.com/tools/explorer) pick the AIMVA app, generate a user token, then
   swap it for a long-lived (about 60 days) token in the Access Token Debugger. No extra permission or App Review.
4. Put it in backend/.env as META_AD_LIBRARY_TOKEN and restart. The scheduler searches each customer trade once a week.
   Renew the token before it runs out (the feature quietly switches off when Meta refuses it).
