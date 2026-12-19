# One-tap WhatsApp connect (Meta Embedded Signup)

What the business owner sees: **Settings → Connections → WhatsApp → Connect**. Meta's own popup opens, they sign in to
Facebook, pick (or create) their business and phone number, and AIMVA is connected. No tokens, no ids to copy.

Until the server has the three values below, nothing changes: the button keeps the manual way (paste an access key)
and `GET /api/integrations/whatsapp/one-tap` answers `{"available": false}`.

```
META_APP_ID=...          # same Meta app as ads publishing
META_APP_SECRET=...      # also signs the WhatsApp webhook
META_WA_CONFIG_ID=...    # the Facebook Login for Business configuration made in step 4
# Optional, see "Numbers already on the owner's phone" below:
# META_WA_FEATURE_TYPE=whatsapp_business_app_onboarding
```

Add these lines to `backend/.env` by editing the file. **Do not** run `cp .env.example .env` over an existing file:
it wipes the keys already there.

## What you (the AIMVA platform owner) do once on Meta's side

1. **Verify your business.** In Meta Business Suite open Settings → Security Center → Start verification for the
   business portfolio that owns the AIMVA Meta app. You need a registration document (GST, Udyam or incorporation
   certificate) and a website on your own domain that names the business. It takes from a few days to about two weeks.
2. **Add the products to the Meta app** (developers.facebook.com → your app → Add product): *WhatsApp* and
   *Facebook Login for Business*.
3. **Become a Tech Provider.** In the app's WhatsApp section, follow "Become a Tech Provider" and submit App Review
   for advanced access to `whatsapp_business_management` and `whatsapp_business_messaging`. Meta asks for a short
   screen recording: show a test owner tapping Connect in AIMVA, the popup finishing, and a message being sent and
   received in AIMVA's WhatsApp page.
   Until this is approved, only people who have a role on the app (admins, developers, testers) can finish the popup.
   That is enough for hand-picked pilots: add each pilot as a tester in App roles.
4. **Make the signup configuration.** Facebook Login for Business → Configurations → Create. Pick the
   *WhatsApp Embedded Signup* template, give it the `whatsapp_business_management` and
   `whatsapp_business_messaging` permissions and the WhatsApp accounts asset. Copy its **Configuration ID** into
   `META_WA_CONFIG_ID`.
5. **Allow your domain.** Facebook Login for Business → Settings: turn on "Login with the JavaScript SDK" and add your
   app's domain (for example `app.yourdomain.in`) to "Allowed domains for the JavaScript SDK". The popup only works
   over HTTPS (plain `http://localhost` is fine for testing on your own computer).
6. **Point the webhook at AIMVA.** WhatsApp → Configuration → Webhook: callback URL
   `PUBLIC_URL/api/public/whatsapp/webhook`, verify token = your `WHATSAPP_VERIFY_TOKEN`, then subscribe to the
   `messages` field. One webhook serves every owner: AIMVA files each message under the owner whose number it was.
7. Put the three values in `backend/.env` and restart the backend.

## What AIMVA does when the popup finishes

`app/wa_connect.py`: swaps the one-time code for a business token (server side, with the app secret), checks that the
token really reaches the phone number the popup reported, subscribes the AIMVA app to that WhatsApp account's messages,
registers the number for the Cloud API with a random 6-digit PIN (kept encrypted, reused when the same number is
connected again), and saves it as the owner's WhatsApp connection. Disconnect unsubscribes the app from that account.

Safety rules in code: a number already connected to another AIMVA account is refused (manual way too), and the number
can't be changed afterwards through the settings API; it changes only by disconnecting and connecting again.

## Things the owner may still hit

- **Their usual number.** The standard popup needs a number that is not active on WhatsApp yet; a number in use in the
  WhatsApp Business app on their phone must be removed from the app first. Meta's "coexistence" option keeps the
  number working in the phone app as well: set `META_WA_FEATURE_TYPE=whatsapp_business_app_onboarding` once Meta
  shows that option for your app. Check in the App Dashboard that it is offered for Indian numbers before turning it
  on; AIMVA handles the finish event either way and skips number registration for such numbers.
- **Paying Meta.** As a Tech Provider, each business pays Meta itself. Replies inside 24 hours of the customer's
  message are free; marketing templates (and other paid messages) need a payment method in the owner's WhatsApp
  Manager. Without one, those sends are refused by Meta and AIMVA shows the plain reason.
- **New-number limits.** Meta starts every number with a daily cap on conversations the business starts, and reviews
  the display name. Both are Meta's process; nothing to do in AIMVA.

Phone calls (Twilio) are a separate connection and are not part of this flow.
