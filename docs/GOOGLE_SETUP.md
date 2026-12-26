# Google setup: sign-in, leads in Sheets, bookings in Calendar

One Google Cloud project and one OAuth client cover all three. Each owner connects their own Google account, so
leads and bookings land in **their** Drive and Calendar, never in an AIMVA account. Keys stay in `backend/.env`.

| Feature | Access asked | Google review |
|---|---|---|
| Continue with Google (sign-in) | `openid`, `email`, `profile` | None |
| Leads in Google Sheets | `drive.file` (only files AIMVA creates) | None (non-sensitive). Brand check only |
| Bookings in Google Calendar | `calendar.app.created` (only the calendar AIMVA creates) | Verification. Hidden until then |

## Steps (about 20 minutes, plus Google's wait times)

1. **Project.** Go to https://console.cloud.google.com, then create or pick a project named `AIMVA`.
2. **APIs.** Go to *APIs & Services → Library* and enable **Google Sheets API**. You don't need the Drive API.
   Enable **Google Calendar API** only when you start the Calendar step (step 8).
3. **Branding.** Go to *Google Auth Platform → Branding*. Fill in the app name `AIMVA`, a support email and the logo. App home page: `https://YOUR-DOMAIN`.
   Privacy policy: `https://YOUR-DOMAIN/privacy`. Terms: `https://YOUR-DOMAIN/terms`. Under authorized domains, add `YOUR-DOMAIN`.
   Verify that domain in Google Search Console with the same Google account.
4. **Audience.** Choose **External**. While the app is in *Testing*, only the test users you add can connect, and their
   Sheets connection stops working after 7 days. So before pilots start, press **Publish app**. With only the
   scopes below, Google checks the brand (name, logo and domain), which usually takes a few working days. There's no security review.
5. **Data access.** Under *Add or remove scopes*, add `openid`, `.../auth/userinfo.email`, `.../auth/userinfo.profile`
   and `.../auth/drive.file`. Don't add `.../auth/spreadsheets` or `.../auth/drive`, because those trigger a full review.
6. **Client.** Go to *Clients → Create client → Web application*. Under **Authorized redirect URIs**, add both of these
   (each is `PUBLIC_URL` plus a path):
   - `https://YOUR-DOMAIN/api/auth/google/callback` (sign-in)
   - `https://YOUR-DOMAIN/api/integrations/google/callback` (Sheets and Calendar)
   - For the Mac, add `http://localhost:8001/api/auth/google/callback` and `http://localhost:8001/api/integrations/google/callback`.
7. **Keys.** Add these two lines to `backend/.env`. Edit the file by hand and never copy `.env.example` over it:

   ```
   GOOGLE_CLIENT_ID=1234-abc.apps.googleusercontent.com
   GOOGLE_CLIENT_SECRET=GOCSPX-...
   ```

   On the server, also check that `TOKEN_ENCRYPTION_KEYS` is set (`python scripts/db.py tokens new-key`). Then restart the backend.
   "Continue with Google" appears on the login page, and *Settings → Accounts → Your Google* shows **Connect Google Sheets**.
8. **"Use a sheet I already have" (optional).** This lets an owner send leads into a sheet they already keep, such as the one
   an Apps Script fills from their own website form. Enable the **Google Picker API**. Then go to *APIs & Services → Credentials →
   Create credentials → API key*. Restrict the key to **Websites** `https://YOUR-DOMAIN/*` (and `http://localhost:5174/*`) and to the
   **Google Picker API**. Copy the **Project number** from the Cloud console home page. Add both to `backend/.env`:

   ```
   GOOGLE_PICKER_API_KEY=AIza...
   GOOGLE_PROJECT_NUMBER=123456789012
   ```

   AIMVA adds its own tabs (named "AIMVA · All leads" and so on) to the picked sheet and never touches the owner's other tabs.
9. **Calendar (later).** Enable the Google Calendar API. Under *Data access*, add `.../auth/calendar.app.created`, then
   submit for verification. Google asks for a short screen video of the flow and one line on why the access is needed: "AIMVA
   creates a Bookings calendar in the business owner's account and adds the visits it books, so the owner sees
   them next to their own events." Once Google approves, set `FEATURE_GOOGLE_CALENDAR=true` and restart.

## What owners see

- **Sheets.** Owners find *Leads in Google Sheets* in Settings → Accounts, and AIMVA offers it once on the Leads page after the first lead.
  AIMVA then makes one spreadsheet per project, called "<business> · Leads", with these tabs: All leads, Ads, Website, WhatsApp, Missed calls and Bookings.
  The sheet updates within about a minute of any change, and status changes update the same row. The Status column also
  carries the lead's colour from the Leads page ("New · Ready"), with the cell tinted to match. Fakes keep their row, marked "Fake". Anything the owner
  types in column K or further right is left alone. If the owner deletes the sheet, a new one is made on the next update.
- **Calendar.** AIMVA makes a "<business> · Bookings" calendar in the owner's Google Calendar. Bookings appear there,
  move when they're moved and disappear when they're cancelled. Each one says what the person asked for and links to the lead.
  The Calendar page offers the connection too. AIMVA can't see the owner's other calendars.
- **Projects.** Each project connects its own Google account, so two businesses can use two different Google accounts.
