# Data Processing Addendum (DPA)

> DRAFT for review by a qualified lawyer. Not legal advice. Placeholders look like **[[THIS]]**.

This Addendum forms part of the AIMVA [Terms of Service](/terms) between the customer business ("Business") and
**[[COMPANY LEGAL NAME]]** ("AIMVA"). It applies when AIMVA processes personal data of the Business's customers,
enquirers and contacts ("Lead Data") under the Digital Personal Data Protection Act 2023 ("DPDP Act").

## 1. Roles

The Business is the **Data Fiduciary** for Lead Data. AIMVA is the Business's **Data Processor** and processes Lead Data
only on the Business's documented instructions. Using the Service's features (forms, WhatsApp replies, call-backs,
reminders, lead sync, reports) counts as an instruction.

## 2. Details of processing

| Item | Details |
|---|---|
| Data Principals | People who fill the Business's forms, message or call it, book visits, or come through its ads |
| Data | Name, phone, email, city, enquiry text, messages, call transcripts, booking details, lead score, consent and opt-out records (with a one-way hash of the IP address) |
| Purposes | Capturing enquiries, replying, calling back, booking and reminding, scoring and reporting, syncing to the Business's tools |
| Duration | While the Business has an account, until the Business deletes the data, then deletion as in section 8 |

## 3. Business's duties

The Business: gives Data Principals a notice and obtains any consent the law requires before AIMVA contacts them;
uses the consent text AIMVA shows (or its own lawful text); does not instruct AIMVA to contact people who have opted
out or to break TRAI rules; answers Data Principals' rights requests (AIMVA will help); and does not upload data of
children or sensitive data unless it has a lawful basis.

## 4. AIMVA's duties

AIMVA will:
1. process Lead Data only for the purposes above, and not sell it or use it for its own marketing;
2. keep it confidential and limit staff access to those who need it;
3. apply reasonable security safeguards (encryption in transit, hashed credentials, encrypted tokens, access control,
   malware scanning, backups, logging);
4. record consent and opt-outs, and block contact after STOP;
5. help the Business answer Data Principals' requests to access, correct or erase data;
6. tell the Business **without undue delay, and within 24 hours** of becoming aware, of a personal data breach
   affecting Lead Data, with the details the Business needs to notify the Data Protection Board and Data Principals;
7. delete or return Lead Data at the end of the Service (section 8);
8. give reasonable information to show compliance with this Addendum.

## 5. Sub-processors

The Business authorises AIMVA to use the sub-processors listed in section 4 of the [Privacy Policy](/privacy). AIMVA
binds them to data-protection terms at least as protective as these, and remains responsible for them. AIMVA will
give at least 15 days' notice of a new sub-processor by email or on that page; the Business may object on reasonable
grounds and, if unresolved, cancel with a pro-rata refund.

## 6. Transfers outside India

Some sub-processors process data outside India. AIMVA will not transfer Lead Data to any country the Government of
India restricts under section 16 of the DPDP Act.

## 7. Audits

On written request, no more than once a year, AIMVA will answer a reasonable security questionnaire. On-site audits
need a separate agreement and are at the Business's cost.

## 8. Deletion

When the Business deletes Lead Data or its account, AIMVA deletes it from live systems within 30 days and from backups
within [[35]] days after that, except where the law requires AIMVA to keep it. The Business can export Lead Data before
deleting.

## 9. Liability

Each party's liability under this Addendum is subject to the limits in the Terms.

---

## Annex: suggested notice for the Business's lead forms

> By sending this form you agree that **[Business name]** may contact you by phone, WhatsApp or email about your
> enquiry. **[Tick box]** I'd like an automated call back now. Calls are made by an AI assistant and transcribed.
> Reply STOP at any time to stop all messages and calls. See our [privacy notice](./privacy).

(AIMVA already shows a version of this; see `backend/app/consent.py`.)
