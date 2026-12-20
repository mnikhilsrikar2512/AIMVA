# Continue with Google (sign-in and sign-up)

> One list for all Google setup (sign-in, Sheets, Calendar) is in [GOOGLE_SETUP.md](GOOGLE_SETUP.md).

The button on `/login` and `/signup` appears only once the backend has a Google OAuth client. The client ID and
secret live in `backend/.env` only; the browser never receives them.

## Create the client (about 5 minutes)

1. Open https://console.cloud.google.com and pick (or create) a project.
2. **APIs & Services → OAuth consent screen** (now called "Google Auth Platform"): app name `AIMVA`, your support
   email, audience **External**. Scopes: only `openid`, `email`, `profile` (no Google review needed for these).
   While the app is in **Testing**, only the test users you add can sign in; press **Publish app** before launch.
3. **APIs & Services → Credentials → Create credentials → OAuth client ID**, type **Web application**.
4. **Authorized redirect URIs** (the address is `PUBLIC_URL` + `/api/auth/google/callback`):
   - Local: `http://localhost:8000/api/auth/google/callback`
   - Live: `https://YOUR-DOMAIN/api/auth/google/callback`
   **Authorized JavaScript origins** are not needed (the sign-in runs on the server).
5. Copy the Client ID and Client secret into `backend/.env`:

   ```
   GOOGLE_SIGNIN_CLIENT_ID=1234-abc.apps.googleusercontent.com
   GOOGLE_SIGNIN_CLIENT_SECRET=GOCSPX-...
   ```

   Leaving these empty reuses `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` (the Google Sheets/Ads client): then add the
   redirect URI above to that client instead.
6. Restart the backend. The button shows up.

## How accounts are matched

- New email: an account is made, already verified, and the person goes to `/start` like any new sign-up.
- Existing account with a `@gmail.com` address or a Google Workspace address: signs straight in. Their password keeps working.
- Existing account with any other address (for example a Yahoo address someone once made a Google account with):
  refused with "sign in with your password", because Google checked that address only once, years ago.
- An unverified sign-up on the same address: the Google user takes it over and the password that sign-up chose stops working.
- People who only use Google can set a password later with "Forgot password".
