// The business details the legal pages need. Fill these in once, here, before launch.
// Until a value is filled in, the pages show the sample for it from SAMPLE below, highlighted, so nobody takes it for real.
// Set `reviewed: true` only after a lawyer has read Privacy, Terms and Refund: it removes the "draft" banner.
export const LEGAL = {
  reviewed: false,
  effectiveDate: "",          // e.g. "1 December 2026"
  legalName: "",              // the registered entity, e.g. "Example Technologies Private Limited"
  address: "",                // registered office address
  supportEmail: "",           // e.g. support@yourdomain.in
  phone: "",                  // a number customers can call during business hours
  hours: "",                  // e.g. "Monday to Friday, 10 am to 6 pm IST"
  grievanceOfficer: "",       // name of the person who answers privacy complaints (DPDP Act)
  grievanceEmail: "",         // e.g. grievance@yourdomain.in
  courtsCity: "",             // the city whose courts handle disputes, e.g. "Hyderabad"
  serverRegion: "",           // where the servers run, e.g. "India (Mumbai)"
  gstin: "",                  // GST number, once registered
  cin: "",                    // company CIN or LLPIN
  legalEmail: "",             // where legal notices go, e.g. legal@yourdomain.in
  grievanceDesignation: "",   // Grievance Officer's job title
  hostingProvider: "",        // server/hosting company named in the privacy policy
  emailProvider: "",          // company that sends account emails
};

// Samples to follow (owner 2026-12-28): each has the real format, but none can belong to a real company, person or phone.
// Don't edit these: put the real value in LEGAL above, and the sample and its highlight disappear by themselves.
export const SAMPLE = {
  effectiveDate: "1 January 2027",                          // the day the pages go live
  legalName: "Example Technologies Private Limited",        // exactly as on the certificate of incorporation
  address: "Plot 00, Example Street, Madhapur, Hyderabad, Telangana 500081",  // registered office, with the PIN code
  supportEmail: "support@yourcompany.example",
  phone: "+91 00000 00000",                                 // +91 and 10 digits
  hours: "Monday to Friday, 10 am to 6 pm IST",
  grievanceOfficer: "Full Name",
  grievanceEmail: "grievance@yourcompany.example",
  courtsCity: "Hyderabad",
  serverRegion: "India (Mumbai)",
  gstin: "36AAACE0000A1Z0",        // 15 characters: state code (36 is Telangana), the company's PAN, 1, Z, check character
  cin: "U62011TS2026PTC000000",    // 21 characters: U, industry code, state, year, PTC, registration number
  legalEmail: "legal@yourcompany.example",
  grievanceDesignation: "Operations Manager",
  hostingProvider: "Example Cloud Hosting",
  emailProvider: "Example Mail Service",
};

export const LEGAL_PAGES = [
  { to: "/privacy", label: "Privacy" },
  { to: "/terms", label: "Terms" },
  { to: "/refund", label: "Refunds" },
  { to: "/acceptable-use", label: "Acceptable use" },
  { to: "/cookies", label: "Cookies" },
  { to: "/dpa", label: "Data processing" },
  { to: "/grievance", label: "Grievance" },
  { to: "/contact", label: "Contact" },
];
