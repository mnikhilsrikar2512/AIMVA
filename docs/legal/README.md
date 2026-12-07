# AIMVA legal drafts (7 December 2026)

AI-written drafts for review with your CA and a technology/data-protection advocate. Not legal advice.

| File | Public URL (when wired in) |
|---|---|
| compliance-review.md | internal: issues found, laws, and what needs a lawyer's sign-off |
| privacy-policy.md | /privacy (names service providers, as the owner asked) |
| terms-of-service.md | /terms |
| refund-cancellation.md | /refund (also covers "shipping" for the payment provider) |
| acceptable-use.md | /acceptable-use (new) |
| cookie-policy.md | /cookies (new) |
| data-processing-addendum.md | /dpa (new) |
| grievance-redressal.md | /grievance (new) |

## Placeholders to fill (same names in every file)

COMPANY LEGAL NAME · CIN/LLPIN · GSTIN · REGISTERED ADDRESS · SUPPORT EMAIL · LEGAL EMAIL · GRIEVANCE EMAIL · PHONE ·
SUPPORT HOURS · Grievance Officer NAME and DESIGNATION · CITY (arbitration and courts) · EFFECTIVE DATE ·
HOSTING PROVIDER and SERVER REGION · EMAIL PROVIDER · error-monitoring choice (Sentry or GlitchTip) · DND provider ·
other AI providers turned on in production · retention periods (backups, consent records) · refund window.

Most of these already have slots in `frontend/src/components/marketing/legal.js`.

## Next step (not done yet)

The live pages are in `frontend/src/pages/marketing/Legal.jsx`. Wiring these drafts in means rewriting its Privacy,
Terms and Refund sections and adding four new pages and routes: about 3 files, roughly 600 lines of JSX.
Best done after the lawyer's first pass, so the text is only moved once.
