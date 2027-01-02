import { lazy, Suspense, useEffect } from "react";
import { toast } from "sonner";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "./lib/auth";

// Everything is loaded per route, so the public pages don't download the app (and the app doesn't download them).
const loadLayout = () => import("./components/AppLayout");
// The app's pages, by the word after /app/ in their address.
const APP_PAGES = {
  "": () => import("./pages/app/Dashboard"),
  pictures: () => import("./pages/app/ImageGen"),
  videos: () => import("./pages/app/VideoGen"),
  pages: () => import("./pages/app/Websites"),
  posts: () => import("./pages/app/Posts"),
  "web-address": () => import("./pages/app/Hosting"),
  campaigns: () => import("./pages/app/Ads"),
  calls: () => import("./pages/app/VoiceAgent"),
  whatsapp: () => import("./pages/app/WhatsApp"),
  leads: () => import("./pages/app/Leads"),
  settings: () => import("./pages/app/Settings"),
  brand: () => import("./pages/app/Brand"),
  results: () => import("./pages/app/Command"),
  projects: () => import("./pages/app/Projects"),
  new: () => import("./pages/app/SomethingNew"),
  calendar: () => import("./pages/app/Calendar"),
};
// Opening an app address: fetch the frame and that page straight away, not one after the other once sign-in is checked,
// and show them together. (React holds a second reveal back half a second, so a frame that came first made the page later.)
const opened = window.location.pathname.match(/^\/app(?:\/([a-z-]+))?/);
const openedPage = opened && APP_PAGES[opened[1] || ""];
let openedModule = null;
const openedReady = openedPage?.().then((m) => { openedModule = m; }).catch(() => {});  // the real load reports a failure
if (opened) loadLayout().catch(() => {});
const appPage = (load) => lazy(() => (load === openedPage && openedModule ? { then: (done) => done(openedModule) } : load()));
const AppLayout = lazy(() => Promise.all([loadLayout(), openedReady]).then(([m]) => m));
const Landing = lazy(() => import("./pages/Landing"));
const Tour = lazy(() => import("./pages/marketing/Tour"));
const Pricing = lazy(() => import("./pages/marketing/Pricing"));
const UseCasesIndex = lazy(() => import("./pages/marketing/UseCases").then((m) => ({ default: m.UseCasesIndex })));
const UseCasePage = lazy(() => import("./pages/marketing/UseCases").then((m) => ({ default: m.UseCasePage })));
const legal = (name) => lazy(() => import("./pages/marketing/Legal").then((m) => ({ default: m[name] })));
const PrivacyPage = legal("PrivacyPage"), TermsPage = legal("TermsPage"), RefundPage = legal("RefundPage"), ContactPage = legal("ContactPage");
const AcceptableUsePage = legal("AcceptableUsePage"), CookiesPage = legal("CookiesPage"), DpaPage = legal("DpaPage"), GrievancePage = legal("GrievancePage");
const NotFound = lazy(() => import("./pages/marketing/NotFound"));
const auth = (name) => lazy(() => import("./pages/Auth").then((m) => ({ default: m[name] })));
const LoginPage = auth("LoginPage"), SignupPage = auth("SignupPage"), VerifyPage = auth("VerifyPage"), ForgotPage = auth("ForgotPage");
const Dashboard = appPage(APP_PAGES[""]);
const ImageGen = appPage(APP_PAGES.pictures);
const VideoGen = appPage(APP_PAGES.videos);
const Websites = appPage(APP_PAGES.pages);
const Posts = appPage(APP_PAGES.posts);
const Hosting = appPage(APP_PAGES["web-address"]);
const Ads = appPage(APP_PAGES.campaigns);
const VoiceAgent = appPage(APP_PAGES.calls);
const WhatsApp = appPage(APP_PAGES.whatsapp);
const Leads = appPage(APP_PAGES.leads);
const Settings = appPage(APP_PAGES.settings);
const Brand = appPage(APP_PAGES.brand);
const Command = appPage(APP_PAGES.results);
const Start = lazy(() => import("./pages/Start"));
const Projects = appPage(APP_PAGES.projects);
const SomethingNew = appPage(APP_PAGES.new);
const Calendar = appPage(APP_PAGES.calendar);
const BookPage = lazy(() => import("./pages/Book"));
const SiteAnalytics = lazy(() => import("./components/marketing/SiteAnalytics"));

function FullScreenSpinner() {
  return (
    <div className="grid min-h-[50vh] place-items-center" role="status" aria-label="Loading">
      <span className="size-6 animate-spin rounded-full border-2 border-line-strong border-t-strong" />
    </div>
  );
}
const page = (el) => <Suspense fallback={<FullScreenSpinner />}>{el}</Suspense>;

function RequireAuth({ children }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <FullScreenSpinner />;
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  return children;
}

// Agency client access is off (owner decision 2026-11-15), but a view-only membership made before that can still
// exist. It sees Home, Leads, Pages, Results (with its charts) and Settings; any other address goes Home instead of loading
// a page whose every call is refused.
const CLIENT_PAGES = new Set(["leads", "pages", "results", "settings", "projects", "calendar"]);
// Addresses before the rename (2026-11-29): the name on screen is now the name in the address. Old links still work.
const OLD_PATHS = { websites: "pages", images: "pictures", voice: "calls", ads: "campaigns", command: "results", analytics: "results", hosting: "web-address", domains: "web-address" };

/** Campaigns opens on the ad platform you used last (Meta the first time). */
function LastCampaigns() {
  const { search } = useLocation();  // keep ?prompt= (Home's "Make the ad", the ask box): it was dropped here
  let last = "meta";
  try { last = localStorage.getItem("aimva_campaigns_platform") || "meta"; } catch { /* storage blocked */ }
  return <Navigate to={`/app/campaigns/${["meta", "google", "linkedin"].includes(last) ? last : "meta"}${search}`} replace />;
}

/** An old address: the same screen at its new name, keeping the rest of the path, the query and the hash. */
function Renamed() {
  const { pathname, search, hash } = useLocation();
  const to = pathname.replace(/^\/app\/([a-z]+)/, (m, k) => `/app/${OLD_PATHS[k] || k}`);
  return <Navigate to={to + search + hash} replace />;
}

function Away({ text }) {
  useEffect(() => { toast(text, { id: "route-guard" }); }, [text]);
  return <Navigate to="/app" replace />;
}

function Allowed({ path, children }) {
  const { user } = useAuth();
  if (user?.workspace?.role === "client" && !CLIENT_PAGES.has(path.split("/")[0])) return <Away text="You can view this project but not change it." />;
  return children;
}

// Signed in: go where sign-in lands (design.md 3.5): an invite or the app page you were sent away from, else the
// Projects window with two or more projects, else Home. Sign-in sets `landing` on the user it stores.
function GuestOnly({ children }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <FullScreenSpinner />;
  if (!user) return children;
  const from = location.state?.from || "";
  const to = from.startsWith("/invite") || (from.startsWith("/app/") && from !== "/app/") ? from : user.landing === "projects" ? "/app/projects" : "/app";
  return <Navigate to={to} replace />;
}

export default function App() {
  return (
    <>
    {import.meta.env.VITE_GA_ID && <Suspense fallback={null}><SiteAnalytics /></Suspense>}
    <Routes>
      <Route path="/" element={page(<Landing />)} />
      <Route path="/tour" element={page(<Tour />)} />
      <Route path="/pricing" element={page(<Pricing />)} />
      <Route path="/use-cases" element={page(<UseCasesIndex />)} />
      <Route path="/use-cases/:slug" element={page(<UseCasePage />)} />
      <Route path="/privacy" element={page(<PrivacyPage />)} />
      <Route path="/terms" element={page(<TermsPage />)} />
      <Route path="/refund" element={page(<RefundPage />)} />
      <Route path="/contact" element={page(<ContactPage />)} />
      <Route path="/acceptable-use" element={page(<AcceptableUsePage />)} />
      <Route path="/cookies" element={page(<CookiesPage />)} />
      <Route path="/dpa" element={page(<DpaPage />)} />
      <Route path="/grievance" element={page(<GrievancePage />)} />
      <Route path="/book/:key" element={page(<BookPage />)} />
      <Route path="/login" element={<GuestOnly>{page(<LoginPage />)}</GuestOnly>} />
      <Route path="/signup" element={<GuestOnly>{page(<SignupPage />)}</GuestOnly>} />
      <Route path="/verify" element={page(<VerifyPage />)} />
      <Route path="/forgot" element={page(<ForgotPage />)} />
      <Route path="/start" element={<RequireAuth>{page(<Start />)}</RequireAuth>} />
      <Route path="/welcome" element={<Navigate to="/start" replace />} />
      <Route path="/app" element={<RequireAuth>{page(<AppLayout />)}</RequireAuth>}>
        <Route index element={page(<Dashboard />)} />
        {[
          ["brand", Brand], ["pictures", ImageGen], ["videos", VideoGen], ["posts", Posts], ["pages", Websites], ["web-address", Hosting],
          ["campaigns/:platform", Ads], ["calls", VoiceAgent], ["whatsapp", WhatsApp], ["leads", Leads],
          ["settings", Settings], ["results", Command], ["projects", Projects], ["calendar", Calendar], ["new", SomethingNew],
        ].map(([path, C]) => <Route key={path} path={path} element={<Allowed path={path}>{page(<C />)}</Allowed>} />)}
        <Route path="campaigns" element={<LastCampaigns />} />
        {Object.keys(OLD_PATHS).map((k) => <Route key={k} path={`${k}/*`} element={<Renamed />} />)}
        <Route path="*" element={<Navigate to="/app" replace />} />
      </Route>
      <Route path="*" element={page(<NotFound />)} />
    </Routes>
    </>
  );
}
