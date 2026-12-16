# Security incident and log-keeping policy (internal)

> DRAFT for review by a qualified lawyer. Not legal advice. Placeholders look like **[[THIS]]**.
> Internal document: not published on the website. Keep a printed copy with the person on call.

**Owner of this policy:** **[[NAME]]** (also the Grievance Officer unless someone else is named)
**Backup contact:** **[[NAME, PHONE]]**

## 1. What counts as an incident

Anything that does, or may, expose, change, lose or block access to AIMVA data or systems. For example: a leaked
password or API key, an unknown admin login, the server or database copied, a lost laptop with access, malware on
the server, a provider (AI, calling, payments, hosting) telling us about a breach, ransomware, or a long outage caused
by an attack.

A **personal data breach** is an incident that involves personal data of users or of our customers' leads.

## 2. Deadlines (from the moment we become aware)

| Who to tell | Deadline | How | Law |
|---|---|---|---|
| CERT-In (for the incident types in its list, e.g. data breach, unauthorised access, malware, attacks on servers) | **6 hours** | incident@cert-in.org.in, using the form on cert-in.org.in | CERT-In Directions, 28 April 2022 |
| Affected users and, for lead data, the customer businesses | **Without delay** (target: within 24 hours) | Email + in-app notice: what happened, likely impact, what we did, what they should do, contact | DPDP Act s.8(6), Rule 7; our DPA promises 24 hours to businesses |
| Data Protection Board of India: first notice | **Without delay** | As the Board's portal requires | DPDP Rules, Rule 7 |
| Data Protection Board: detailed report | **Within 72 hours** (or longer if the Board allows) | Facts, cause, impact, steps taken, people notified | DPDP Rules, Rule 7 |
| Payment partner, if payment data or payment flows are involved | As their merchant agreement requires | Their support / risk team | Merchant agreement |
| Police / cyber crime cell, if a crime is suspected | As soon as practical | cybercrime.gov.in or 1930 | IT Act |

**[[LAWYER: confirm that the Rule 7 timelines are in force on the launch date; the DPDP Rules phase in.]]**

## 3. What to do, in order

1. **Contain**: rotate the leaked key or password (all keys in `deploy/.env`, `TOKEN_ENCRYPTION_KEYS`, `SECRET_KEY`
   ends every session), block the account or IP, take the affected service offline if needed.
2. **Keep evidence**: do not delete logs; copy the relevant logs and a database snapshot to a safe place; write down
   times.
3. **Assess**: what data, how many people, whose (users or leads, and which businesses), still ongoing?
4. **Notify** within the deadlines above. When unsure whether CERT-In's list applies, report anyway.
5. **Fix** the cause, restore from backup if needed, check that the fix holds.
6. **Write up** within 7 days: timeline, cause, impact, notices sent, what changes. Keep it for at least 3 years.

## 4. Logs we keep

| Log | Content | Keep for | Where |
|---|---|---|---|
| Web/app server access logs | Time, IP, path, status, user id | **At least 1 year** (DPDP Rules), and at least 180 days within India (CERT-In) | Server in India + an off-server copy in India |
| Security events | Sign-ins, failed sign-ins, lockouts, password resets, admin actions, key changes, account deletions | At least 1 year | Same |
| Error reports | Technical errors, no emails, cookies or IPs | 90 days (provider default) | Error-monitoring provider |
| Minimal record of deleted accounts | Name, email, phone, sign-up and deletion dates, IPs | 180 days after deletion (IT Rules 2021, Rule 3(1)(h)) | Database, then purged |
| Consent ledger for leads | What was agreed, when, source, hashed IP | As long as the lead data, plus **[[3 years]]** | Database |
| Payment and invoice records | Invoices, payments, refunds | At least 8 years | Database + accounting system |

Rules: keep server clocks synced to NTP (CERT-In asks for NIC or NPL time servers, or servers traceable to them);
logs must not contain passwords, OTPs, full card numbers or API keys; only the owner and the on-call person can read
them.

## 5. Set-up tasks (not done yet)

- [ ] Configure log rotation to keep 400 days of access and security logs (e.g. `logrotate` with `rotate 400`, daily).
- [ ] Ship a copy of logs off the server, to storage in India.
- [ ] Turn on NTP sync on the server (`timedatectl set-ntp true`; point to `time.nplindia.org` or `samay1.nic.in`).
- [ ] Add a list of all secrets and how to rotate each one to `docs/DEPLOY.md`.
- [ ] Save CERT-In's incident form and this page somewhere you can reach without the server.
- [ ] Do one practice run: pretend an API key leaked, and time the steps.
