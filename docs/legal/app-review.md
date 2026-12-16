# Text for Meta and Google app reviews (internal)

> DRAFT. Replace **[[YOURDOMAIN]]** with the live domain. Not legal advice.

## URLs to give both reviews

| Field | URL |
|---|---|
| Privacy Policy | https://[[YOURDOMAIN]]/privacy |
| Terms of Service | https://[[YOURDOMAIN]]/terms |
| User data deletion (Meta: "Data deletion instructions URL") | https://[[YOURDOMAIN]]/privacy#delete |
| App home page | https://[[YOURDOMAIN]]/ |
| Support / contact | https://[[YOURDOMAIN]]/contact |

Meta's crawler may not run JavaScript. If it reports the privacy URL as empty, publish a static HTML copy of
`/privacy` (ask Claude: the page text is in `docs/legal/privacy-policy.md`).

## Meta: data deletion instructions (paste into the app dashboard if asked for text)

> To delete the data AIMVA received from Facebook, Instagram or WhatsApp: open AIMVA, go to **Settings →
> Connections** and choose **Disconnect** next to Meta. AIMVA deletes the stored access tokens immediately and stops
> syncing. To delete all your data, go to **Settings → Account → Delete account**; everything is erased within 30 days.
> You can also remove AIMVA from Facebook under **Settings & privacy → Settings → Apps and websites**. Questions:
> [[GRIEVANCE EMAIL]].

## Meta: permission use descriptions

| Permission | How AIMVA uses it |
|---|---|
| ads_management, ads_read | Create, change, pause and report on ads the business asks AIMVA to run in its own ad account. |
| pages_show_list, pages_read_engagement, pages_manage_ads | Let the business pick which of its Pages the ads run from. |
| leads_retrieval, pages_manage_metadata | Receive leads from the business's own Lead Ads forms, so AIMVA can reply within seconds and show them in the business's inbox. |
| whatsapp_business_messaging, whatsapp_business_management | Reply to people who messaged the business on WhatsApp, using approved templates outside the 24-hour window; stop all messages when a person replies STOP. |
| business_management | Read which ad accounts and WhatsApp numbers the business owns, so it can choose one. |

Data from Meta is used only to provide these features to the business that connected it. It is not sold, not used to
build profiles for other customers, and not used to advertise to the people involved.

## Google: OAuth consent screen

- **App purpose:** AIMVA is a marketing assistant for small businesses. Users sign in with Google, can copy their
  leads into a Google Sheet they choose, and can run Google Ads campaigns in their own Ads account.
- **Scopes and why:**
  - `openid email profile`: sign in.
  - `https://www.googleapis.com/auth/spreadsheets` (only when the user turns on Lead Sync): append new leads as rows
    to the one sheet the user names.
  - `https://www.googleapis.com/auth/adwords` (only when the user connects Google Ads): create and report on campaigns
    the user asks for.
- **Limited Use statement (must also be on the privacy page, it is in section 5):**

> AIMVA's use and transfer to any other app of information received from Google APIs will adhere to the
> [Google API Services User Data Policy](https://developers.google.com/terms/api-services-user-data-policy),
> including the Limited Use requirements.

- Sheets is a sensitive scope: Google will ask for a demo video showing the consent screen, the Lead Sync setting, and
  a lead landing in the sheet. Record it on the live domain.

## Keep these true before you submit

- [x] `FREE_AI` is off in production: the server's own safety check refuses to start with it on
  (`backend/app/config.py`, production warnings). Keep it off, and use paid AI keys so the privacy policy's "providers
  don't train on your data" stays true.
- [ ] Every provider in privacy section 4 has a paid/business account whose terms say inputs aren't used for training.
- [ ] Disconnect in **Settings → Connections** really deletes the stored tokens (test once with a sandbox account).
