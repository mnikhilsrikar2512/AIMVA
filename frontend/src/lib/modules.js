import {
  AudioLines, BarChart3, CalendarClock, CalendarDays, Compass, Globe, Image, LayoutDashboard, MessageCircle, Megaphone,
  Palette, Search, Server, Settings, Sparkles, Users, Video,
} from "lucide-react";
import { Facebook, Linkedin } from "./brandIcons";

// Single source of truth for the app's modules. The rail keeps only the main jobs (2026-11-08 owner rule:
// "main options only, no more no less"): Home, Leads, WhatsApp, Pages, Pictures, Videos, Campaigns, Results, Settings.
// Calls came back on 2026-11-21 (plan S5): call-back is part of the product's edge and was only findable by search.
// WhatsApp came back to the rail the same day: it is where owners answer leads, so it can't be a search away. The rail follows the journey (make → reach → see);
// pages left out of the rail (`rail: false`) are still one keystroke away in the Ctrl/Cmd+K palette.
// `client: true` marks what a view-only client of an agency can see.
// Every page has a place on the rail, under a named group (owner, 2026-11-29: a new user couldn't find Brand kit,
// Domains or Analytics behind the search icon). The name on screen is the name in the address.
// Five places (owner, 2026-12-10, replaces the 13-item rail): the rail shows one entry per group (Home, Leads, Create,
// Ads, Results; `icon` is the group's), and each group's pages are tabs at the top of the page (SectionTabs).
export const NAV = [
  { group: "", items: [
    { to: "/app", label: "Home", icon: LayoutDashboard, end: true, client: true, keywords: "dashboard activity" },
  ]},
  { group: "Leads", icon: Users, items: [
    { to: "/app/leads", label: "Leads", icon: Users, client: true, desc: "Everyone who asked, from every channel", keywords: "crm sheets sync" },
    { to: "/app/whatsapp", label: "WhatsApp", icon: MessageCircle, desc: "Business inbox and scheduling", keywords: "chat message inbox reply" },
    // Calendar (2026-11-27): visits and call backs leads book themselves; part of the lead-to-booking edge, so on the rail.
    { to: "/app/calendar", label: "Calendar", icon: CalendarDays, client: true, desc: "Visits and call backs, your hours", keywords: "booking appointment schedule slots callback hours" },
    { to: "/app/calls", label: "Calls", icon: AudioLines, desc: "Your AI call assistant", keywords: "voice agent phone" },
  ]},
  { group: "Create", icon: Sparkles, items: [
    { to: "/app/pages", label: "Pages", icon: Globe, client: true, desc: "Landing pages with lead forms", keywords: "website builder landing" },
    { to: "/app/pictures", label: "Pictures", icon: Image, desc: "Ad pictures from a sentence", keywords: "image generation creative" },
    { to: "/app/videos", label: "Videos", icon: Video, desc: "Short promo videos", keywords: "video generation" },
    { to: "/app/posts", label: "Posts", icon: CalendarClock, desc: "Planned Instagram and Facebook posts", keywords: "instagram facebook schedule social planned" },
    { to: "/app/web-address", label: "Web address", icon: Server, desc: "Your page's own web address", keywords: "domain hosting deploy netlify vercel dns" },
  ]},
  { group: "Ads", icon: Megaphone, items: [
    { to: "/app/campaigns", match: "/app/campaigns", label: "Campaigns", icon: Megaphone, desc: "Facebook and Instagram ads", keywords: "ads facebook instagram meta" },
    { to: "/app/campaigns/google", label: "Google campaigns", icon: Search, rail: false, feature: "google_ads", keywords: "ads google search" },
    { to: "/app/campaigns/linkedin", label: "LinkedIn campaigns", icon: Linkedin, rail: false, feature: "linkedin_ads", keywords: "ads linkedin b2b" },
  ]},
  { group: "Results", icon: Compass, items: [
    { to: "/app/results", label: "Results", icon: Compass, client: true, desc: "Spend, leads and sales per campaign", keywords: "command center roi" },
    // Analytics is a section of Results now (2026-11-29); the palette still finds the charts by their old words.
    { to: "/app/results#charts", label: "Charts", icon: BarChart3, rail: false, client: true, desc: "Leads over time, sources and spend", keywords: "analytics charts kpi insights" },
  ]},
  { group: "Account", items: [
    { to: "/app/settings", label: "Settings", icon: Settings, desc: "Accounts, brand, team", keywords: "integrations connect" },
    // Brand kit sits beside Settings (owner, 2026-12-10): set once, then rarely opened.
    { to: "/app/brand", label: "Brand kit", short: "Brand", icon: Palette, desc: "Logos, colours and voice", keywords: "logo colours" },
  ]},
];

// AIMVA team roles (backend app/staff.py) that see the quality and usage numbers (team app only).
export const QUALITY_ROLES = ["owner", "manager", "developer"];
export const canSeeQuality = (user) => QUALITY_ROLES.includes(user?.staff_role);

// Developer tools (engine/model/seed pickers, AI providers): platform admins only, and only after they switch them on
// in Settings (2026-12-07), so the founder's everyday app looks like a customer's.
export const DEV_KEY = "aimva_dev_tools";
export const devTools = (user) => { try { return !!user?.is_admin && localStorage.getItem(DEV_KEY) === "1"; } catch { return false; } };

// Ad platforms switched on for this install (backend settings.feature_*): Google Ads and LinkedIn stay off until tested live.
const AD_FEATURE = { google: "google_ads", linkedin: "linkedin_ads" };
export const adPlatformOn = (user, platform) => !AD_FEATURE[platform] || Boolean(user?.features?.[AD_FEATURE[platform]]);

/** The items a person may see: team-only and client-view filters applied. */
export function visibleNav(user) {
  const isClient = user?.workspace?.role === "client";
  // The AIMVA team's pages (console, quality and usage) live in the separate team app (src/team, TEAM_URL).
  return NAV.map((g) => ({ ...g, items: g.items.filter((it) => (!it.owner || user?.is_admin) && (!isClient || it.client)
    && (!it.feature || user?.features?.[it.feature])) }))
    .filter((g) => g.items.length);
}

export const FEATURES = [
  { title: "AI Voice Agent", icon: AudioLines, tone: "brand", to: "/app/calls",
    text: "Multi-lingual voice calls that qualify leads, read sentiment in real time and hand off to a human when it matters.",
    tags: ["Multi-lingual", "Sentiment AI", "Human handoff"] },
  { title: "Content Creation", icon: Image, tone: "brand", to: "/app/pictures",
    text: "Generate on-brand marketing images and videos in seconds with state-of-the-art open models.",
    tags: ["Image gen", "Video gen", "Brand kit"] },
  { title: "Campaign Management", icon: Megaphone, tone: "success", to: "/app/campaigns",
    text: "Build Meta, Google and LinkedIn campaigns with lead forms and AI ad copy from one place.",
    tags: ["Meta", "Google", "LinkedIn"] },
  { title: "Web Dev & Hosting", icon: Globe, tone: "brand", to: "/app/pages",
    text: "Generate a landing page from a brief and publish it instantly, or put it on your own hosting.",
    tags: ["AI builder", "1-click deploy", "Custom domains"] },
  { title: "Lead Syncing", icon: Users, tone: "attention", to: "/app/leads",
    text: "Every lead lands in one CRM, deduplicated and scored, then syncs to Google Sheets or OneDrive.",
    tags: ["Google Sheets", "OneDrive", "Dedupe"] },
  { title: "AI Analytics", icon: BarChart3, tone: "brand", to: "/app/results",
    text: "Live dashboards, predictive lead scores and AI insights that tell you where to put your budget.",
    tags: ["Lead score", "ROI", "Insights"] },
];
