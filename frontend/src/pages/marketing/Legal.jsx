// Legal pages (text generated from docs/legal/*.md into legalDocs.js) and Contact: the pages Meta app review and Razorpay KYC ask for.
// TODO(lawyer): all legal text on these pages needs review by a lawyer before launch.
// Written to match what the product does today (checked against the backend in Nov 2026). DRAFTS: a lawyer must
// review them before launch. Business details live in components/marketing/legal.js and show as [placeholders]
// until filled in. If the product changes what it collects or who it sends data to, update the matching section.
import { useMemo } from "react";
import { Link, useNavigate } from "react-router-dom";
import { MarketingLayout, useSeo } from "../../components/marketing/Site";
import { LEGAL, LEGAL_PAGES } from "../../components/marketing/legal";
import { LEGAL_DOCS } from "./legalDocs";

const LABELS = {
  effectiveDate: "date", legalName: "Company legal name", address: "Registered address", supportEmail: "support email",
  phone: "phone number", hours: "support hours", grievanceOfficer: "Grievance Officer name", grievanceEmail: "grievance email",
  courtsCity: "city", serverRegion: "server region", gstin: "GSTIN", cin: "CIN / LLPIN", legalEmail: "legal email",
  grievanceDesignation: "designation", hostingProvider: "hosting provider", emailProvider: "email provider",
};

/** A business detail from legal.js, or a highlighted placeholder while it's empty. */
function F({ k }) {
  const v = LEGAL[k];
  if (v) return k.endsWith("Email") ? <a href={`mailto:${v}`} className="text-strong underline underline-offset-2">{v}</a> : <>{v}</>;
  return <mark className="rounded bg-warm-soft px-1 text-warm">[{LABELS[k]}]</mark>;
}

const Us = () => (LEGAL.legalName ? <F k="legalName" /> : <>AIMVA (<F k="legalName" />)</>);

function LegalPage({ slug, title, description, children }) {
  useSeo(title, description);
  return (
    <MarketingLayout from={slug}>
      <article className="mx-auto max-w-3xl px-4 pb-20 pt-8 text-body-lg leading-relaxed text-ink sm:px-6 sm:pt-14 [&_p]:mt-3">
        {!LEGAL.reviewed && (
          <p role="note" className="!mt-0 mb-8 rounded-lg border border-warm/30 bg-warm-soft px-4 py-3 text-sm text-warm">
            Draft. This page has not been reviewed by a lawyer yet and may change before AIMVA launches.
          </p>
        )}
        <nav aria-label="Legal" className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-muted">
          {LEGAL_PAGES.map((p) => (
            <Link key={p.to} to={p.to} aria-current={p.to === `/${slug}` ? "page" : undefined}
              className={p.to === `/${slug}` ? "font-semibold text-strong" : "hover:text-strong"}>{p.label}</Link>
          ))}
        </nav>
        <h1 className="serif-moment mt-6 text-display leading-tight text-strong sm:text-5xl">{title}</h1>
        {slug !== "contact" && <p className="text-sm text-muted">Effective from <F k="effectiveDate" /></p>}
        {children}
      </article>
    </MarketingLayout>
  );
}

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

/** Fills {{key}} in the generated legal HTML from legal.js; empty values show as highlighted placeholders. */
function fill(html) {
  return html.replace(/\{\{(\w+)\}\}/g, (_, k) => {
    const v = LEGAL[k];
    if (!v) return `<mark>[${esc(LABELS[k] || k)}]</mark>`;
    return k.endsWith("Email") ? `<a href="mailto:${esc(v)}">${esc(v)}</a>` : esc(v);
  });
}

const PROSE = "[&_h2]:mt-12 [&_h2]:text-xl [&_h2]:font-semibold [&_h2]:text-strong [&_h3]:mt-8 [&_h3]:font-semibold [&_h3]:text-strong "
  + "[&_ul]:mt-3 [&_ul]:list-disc [&_ul]:space-y-2 [&_ul]:pl-5 [&_ol]:mt-3 [&_ol]:list-decimal [&_ol]:space-y-2 [&_ol]:pl-5 "
  + "[&_a]:text-strong [&_a]:underline [&_a]:underline-offset-2 [&_mark]:rounded [&_mark]:bg-warm-soft [&_mark]:px-1 [&_mark]:text-warm "
  + "[&_blockquote]:mt-4 [&_blockquote]:border-l-4 [&_blockquote]:border-line [&_blockquote]:pl-4 [&_code]:text-sm "
  + "[&_.legal-table]:mt-4 [&_.legal-table]:overflow-x-auto [&_table]:w-full [&_table]:text-sm [&_th]:border-b [&_th]:border-line "
  + "[&_th]:p-2 [&_th]:text-left [&_th]:align-top [&_td]:border-b [&_td]:border-line [&_td]:p-2 [&_td]:align-top";

/** Wide tables scroll sideways on phones: make each scroll box reachable by keyboard and name it after the heading
 * above it (WCAG 2.1.1, axe scrollable-region-focusable). */
function scrollableTables(html) {
  let heading = "Table";
  return html.replace(/<h2[^>]*>(.*?)<\/h2>|<div class="legal-table">/g, (m, h) => {
    if (h !== undefined) { heading = h.replace(/<[^>]+>/g, "").replace(/"/g, "&quot;"); return m; }
    return `<div class="legal-table" tabindex="0" role="region" aria-label="${heading} (table)">`;
  });
}

/** A legal page whose text comes from docs/legal/*.md (generated into legalDocs.js). */
function DocPage({ slug, children }) {
  const d = LEGAL_DOCS[slug];
  const navigate = useNavigate();
  const html = useMemo(() => scrollableTables(fill(d.html)), [d]);
  // Internal links in the generated HTML navigate in the app instead of reloading the page.
  const onClick = (e) => {
    const href = e.target.closest("a")?.getAttribute("href");
    if (href?.startsWith("/") && !e.metaKey && !e.ctrlKey && !e.shiftKey) { e.preventDefault(); navigate(href); }
  };
  return (
    <LegalPage slug={slug} title={d.title} description={d.description}>
      <div className={PROSE} onClick={onClick} dangerouslySetInnerHTML={{ __html: html }} />
      {children}
    </LegalPage>
  );
}

export const PrivacyPage = () => <DocPage slug="privacy" />;
export const TermsPage = () => <DocPage slug="terms" />;
export const RefundPage = () => <DocPage slug="refund" />;
export const AcceptableUsePage = () => <DocPage slug="acceptable-use" />;
export const DpaPage = () => <DocPage slug="dpa" />;
export const GrievancePage = () => <DocPage slug="grievance" />;

export function CookiesPage() {
  const change = () => { localStorage.removeItem("aimva_analytics"); window.location.reload(); };
  return (
    <DocPage slug="cookies">
      <button type="button" className="btn mt-8" onClick={change}>Change my cookie choice</button>
    </DocPage>
  );
}

export function ContactPage() {
  return (
    <LegalPage slug="contact" title="Contact us" description="How to reach the AIMVA team for support, billing or privacy questions.">
      <p>We read every message.</p>
      <dl className="mt-8 divide-y divide-line border-y border-line">
        {[
          ["Support and billing", <><F k="supportEmail" /><br /><F k="phone" />, <F k="hours" /></>],
          ["Privacy and grievances", <><F k="grievanceOfficer" />, Grievance Officer<br /><F k="grievanceEmail" /></>],
          ["Company", <><Us /><br /><F k="address" /></>],
        ].map(([t, d]) => (
          <div key={t} className="grid gap-1 py-5 sm:grid-cols-[12rem_1fr] sm:gap-6">
            <dt className="font-semibold text-strong">{t}</dt>
            <dd>{d}</dd>
          </div>
        ))}
      </dl>
    </LegalPage>
  );
}
