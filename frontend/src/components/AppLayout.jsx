import { Component, Suspense, createContext, lazy, useContext, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Link, NavLink, Outlet, matchPath, useLocation, useNavigate, useNavigationType } from "react-router-dom";
import { toast } from "sonner";
import { ForYou } from "./ForYou";
import { ArrowLeft, Check, ChevronsUpDown, Compass, Gauge, LayoutDashboard, LogOut, Megaphone, PanelLeftClose, PanelLeftOpen, Plus, Search, Settings, SquareStack, Users } from "lucide-react";
import { Dialog, DialogContent, DialogTitle } from "./shadcn/dialog";
import { Sheet, SheetContent, SheetTitle } from "./shadcn/sheet";
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from "./shadcn/dropdown-menu";
import { Tooltip, TooltipProvider } from "./shadcn/tooltip";
import { MotionConfig } from "framer-motion";
import { useAuth, useIsClient } from "../lib/auth";
import { NAV, visibleNav } from "../lib/modules";
import { afterFirstPaint } from "./marketing/later";
import { MascotCorner } from "./Mascot";
import { UsageDot } from "./Usage";
import { openProject, useProjectGuards, useProjects } from "../lib/projects";
import { post } from "../lib/api";
import { PageTitleContext, cx } from "./ui";
import { APP_LANGS, tr, useT } from "../lib/i18n";
import { useApi, useVideoOn } from "../lib/hooks";
import { recordOrigin, useGoToOrigin } from "../lib/nav";
import { LiveProvider, useLeadEvents, useLive, usePageTitle } from "../lib/live";

const OnboardingContext = createContext(null);
export const useOnboarding = () => useContext(OnboardingContext);
const ProjectsContext = createContext({ list: [], active: null });
export const useProjectsContext = () => useContext(ProjectsContext);

import { Logo } from "./Logo";
import { StoryProvider } from "./Story";
export { Logo };  // moved to its own file so public pages can use it without the app shell

const ALL_ITEMS = NAV.flatMap((g) => g.items);

/**
 * The rail's items: every page, under its named group, the same for every account and project (owner, 2026-11-29:
 * pages that only appeared once revealed, or only in search, were hard to find).
 */
export function railGroups(user) {
  return visibleNav(user).map((g) => ({ group: g.group, icon: g.icon, items: g.items.filter((it) => it.rail !== false) }))
    .filter((g) => g.items.length);
}

/** The five places on the rail (owner, 2026-12-10): one entry per group, opening its first page. Account (Settings,
 * Brand kit) is drawn at the bottom of the rail instead. */
export function railPlaces(user) {
  return railGroups(user).filter((g) => g.group !== "Account").map((g) => ({ to: g.items[0].to, end: g.items[0].end,
    label: g.group || g.items[0].label, icon: g.icon || g.items[0].icon, matches: g.group ? g.items.map((it) => it.match || it.to) : null }));
}

/** A place's pages as tabs above the page (owner, 2026-12-10: five places on the rail, the rest one tap away here). */
function SectionTabs() {
  const { user } = useAuth();
  const { pathname } = useLocation();
  const { lang } = useT();
  const videoOn = useVideoOn();
  const g = railGroups(user).find((x) => x.group && x.items.some((it) => pathname.startsWith(it.match || it.to)));
  // A tab that only says "coming soon" is a dead end: Videos shows once video making is switched on.
  const items = (g?.items || []).filter((it) => it.to !== "/app/videos" || videoOn === true || pathname.startsWith("/app/videos"));
  if (!g || items.length < 2) return null;
  return (
    <nav aria-label={g.group} lang={screenLang(lang)} className="-mt-1 mb-5 flex gap-1 overflow-x-auto border-b border-line [scrollbar-width:none]">
      {items.map((it) => {
        const on = pathname.startsWith(it.match || it.to);
        return (
          <Link key={it.to} to={it.to} state={{ rail: true }} aria-current={on ? "page" : undefined}
            className={cx("-mb-px flex shrink-0 items-center gap-2 border-b-2 px-3 py-2 text-sm font-medium", on ? "border-brand text-strong" : "border-transparent text-muted hover:text-strong")}>
            <it.icon className="size-4" />{tr(it.label)}
          </Link>
        );
      })}
    </nav>
  );
}

const RAIL_KEY = "aimva_rail_pinned";
function usePinned() {
  const [pinned, setPinned] = useState(() => { try { return localStorage.getItem(RAIL_KEY) === "1"; } catch { return false; } });
  useEffect(() => { try { localStorage.setItem(RAIL_KEY, pinned ? "1" : "0"); } catch { /* storage blocked */ } }, [pinned]);
  return [pinned, setPinned];
}

/**
 * A rail entry. Open rail: icon and label in a row. Narrow rail: icon with a small word under it (owner decision
 * 2026-11-21: phones and first-time owners can't rely on hover tooltips). `state.rail` marks a fresh start, so the
 * header shows no "back to" link after a rail click.
 */
function RailLink({ it, expanded, onNavigate, badge }) {
  const { pathname } = useLocation();
  // Active state is worked out here, not through NavLink's className function: the tooltip wrapper merges classes
  // as strings, which turned that function into text and left the marker unpositioned (a cyan line down the rail).
  const isActive = it.matches ? it.matches.some((m) => pathname.startsWith(m)) : it.match ? pathname.startsWith(it.match) : !!matchPath({ path: it.to, end: !!it.end }, pathname);
  const link = (
    <Link to={it.to} state={{ rail: true }} onClick={onNavigate} aria-current={isActive ? "page" : undefined}
      className={cx("relative flex rounded-md font-medium",
        expanded ? "h-9 items-center gap-3 whitespace-nowrap px-3.5 text-sm [@media(max-height:780px)]:h-8" : "h-12 flex-col items-center justify-center gap-0.5 [@media(max-height:780px)]:h-11",
        isActive ? "bg-white/[0.06] text-bg" : "text-bg/70 hover:bg-white/[0.06] hover:text-bg")}>
      {/* Active: a still 3px cyan bar on the left edge (bright cyan is allowed on the dark rail only). */}
      {isActive && <span aria-hidden className={cx("absolute left-0 w-[3px] rounded-r bg-brand-on-dark", expanded ? "top-2 bottom-2" : "top-3 bottom-3")} />}
      <span className="relative shrink-0">
        <it.icon className={cx("size-[18px]", isActive && "text-brand-on-dark")} />
        {badge > 0 && !expanded && <span className="absolute -right-1 -top-1 size-2 rounded-full bg-brand-on-dark ring-2 ring-strong" aria-hidden />}
      </span>
      {/* The word is always shown (2026-12-18): first-time owners can't guess what an icon means. */}
      {expanded ? <span className="flex-1 truncate">{tr(it.label)}</span> : <span className="max-w-full truncate text-xs leading-none">{tr(it.short || it.label)}</span>}
      {badge > 0 && expanded && <span className="min-w-5 rounded-full bg-brand-on-dark px-1.5 text-center text-xs font-bold leading-5 text-strong" aria-label={`${badge} new`}>{badge > 99 ? "99+" : badge}</span>}
      {badge > 0 && !expanded && <span className="sr-only">, {badge} new</span>}
    </Link>
  );
  return link;
}

function RailButton({ icon: Icon, label: en, expanded, onClick, pressed }) {
  const label = tr(en);
  const btn = (
    <button type="button" onClick={onClick} aria-label={expanded ? undefined : label} aria-pressed={pressed}
      className={cx("flex w-full items-center whitespace-nowrap rounded-md text-sm font-medium text-bg/70 hover:bg-white/[0.06] hover:text-bg", expanded ? "h-9 gap-3 px-3.5" : "h-12 flex-col justify-center gap-0.5 [@media(max-height:780px)]:h-11")}>
      <Icon className="size-[18px] shrink-0" />{expanded ? <span className="flex-1 truncate text-left">{label}</span> : <span className="max-w-full truncate text-xs leading-none">{label.split(" (")[0]}</span>}
    </button>
  );
  return expanded ? btn : <Tooltip content={label} side="right">{btn}</Tooltip>;
}

/**
 * Navigation on pine. Desktop: a 64px icon rail that a pin button opens to 240px with labels (remembered); it never
 * opens on hover. Phones have their own full menu behind the account button (PhoneMenu).
 */
function Sidebar({ onNavigate, expanded = true, pinned, onPin }) {
  const { user } = useAuth();
  const { unseen } = useLive();
  const { list } = useProjectsContext();
  const places = railPlaces(user);
  const navigate = useNavigate();
  return (
    <div className={cx("flex h-full flex-col bg-strong text-bg [&_:focus-visible]:outline-brand-on-dark", expanded ? "px-2" : "px-1")}>
      <div className={cx("flex h-14 shrink-0 items-center", expanded ? "px-2.5" : "justify-center")}>
        <Link to="/app" className="flex items-center gap-2.5" aria-label="AIMVA home" onClick={onNavigate}>
          <img src="/logo-on-dark.svg" alt="" className="size-7 shrink-0" />
          {expanded && <img src="/wordmark-dark.svg" alt="" className="h-[18px] w-auto" />}
        </Link>
        {onPin && expanded && (
          <Tooltip content={pinned ? "Let the menu close" : "Keep the menu open"} side="right">
            <button type="button" onClick={onPin} aria-pressed={pinned} aria-label={tr(pinned ? "Let the menu close" : "Keep the menu open")}
              className="ml-auto grid size-8 place-items-center rounded-md text-bg/60 hover:bg-white/[0.06] hover:text-bg">
              {pinned ? <PanelLeftClose className="size-[18px]" /> : <PanelLeftOpen className="size-[18px]" />}
            </button>
          </Tooltip>
        )}
      </div>
      <nav className="flex-1 overflow-y-auto overflow-x-hidden pb-2 [scrollbar-width:none]" aria-label="Main navigation">
        {list.length >= 2 && (
          <div className="mb-1 border-b border-white/10 pb-1 [@media(max-height:780px)]:mb-0 [@media(max-height:780px)]:pb-0">
            <RailLink it={{ to: "/app/projects", label: "Projects", icon: SquareStack }} expanded={expanded} onNavigate={onNavigate} />
          </div>
        )}
        {/* Five places (owner, 2026-12-10); each place's pages are tabs at the top of the page. */}
        {places.map((it) => <RailLink key={it.to} it={it} expanded={expanded} onNavigate={onNavigate} badge={it.label === "Leads" ? unseen : 0} />)}
      </nav>
      <div className="shrink-0 space-y-0.5 border-t border-white/10 py-2">
        <RailButton icon={Search} label="Search (Ctrl/Cmd+K)" expanded={expanded} onClick={() => { onNavigate?.(); window.dispatchEvent(new CustomEvent("aimva:palette")); }} />
        {expanded ? <RailLink it={{ to: "/app/settings", label: "Settings", icon: Settings, matches: ["/app/settings", "/app/brand"] }} expanded onNavigate={onNavigate} />
          : <RailButton icon={Settings} label="Settings" onClick={() => { onNavigate?.(); navigate("/app/settings", { state: { rail: true } }); }} />}
      </div>
    </div>
  );
}

/** A floating rail (owner, 2026-11-29): icons only while closed, it opens over the page with labels and group names
 *  when the pointer rests on it (or keyboard focus is inside), and the pin keeps it open beside the page. */
function Rail({ pinned, setPinned }) {
  const [hover, setHover] = useState(false);
  const timer = useRef(null);
  const enter = () => { clearTimeout(timer.current); timer.current = setTimeout(() => setHover(true), 120); };
  const leave = () => { clearTimeout(timer.current); timer.current = setTimeout(() => setHover(false), 180); };
  useEffect(() => () => clearTimeout(timer.current), []);
  // Opening moves the links, so it never happens during a press: the click would miss the link it started on.
  const open = pinned || hover;
  return (
    <aside onMouseEnter={enter} onMouseLeave={leave} onMouseDown={() => clearTimeout(timer.current)} onFocus={(e) => e.target.matches(":focus-visible") && setHover(true)} onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setHover(false); }}
      className={cx("fixed bottom-3 left-3 top-3 z-40 hidden overflow-hidden rounded-2xl shadow-[0_12px_40px_rgba(15,40,47,0.28)] ring-1 ring-black/5 transition-[width] duration-150 ease-out md:block",
        open ? "w-60" : "w-[68px]")} aria-label="Main navigation">
      <Sidebar expanded={open} pinned={pinned} onPin={() => setPinned(!pinned)} />
    </aside>
  );
}

/** Header right side: search, bell, account. The person's name and email live here, not in the rail. */
function AccountMenu() {
  const { user, logout } = useAuth();
  const isClient = useIsClient();
  const navigate = useNavigate();
  return (
    <DropdownMenu>
      <Tooltip content="Account">
        <DropdownMenuTrigger asChild>
          <button type="button" aria-label="Account" className="relative grid size-9 place-items-center rounded-md hover:bg-surface-2">
            <span className="grid size-7 place-items-center rounded-full bg-surface-2 text-xs font-semibold text-strong ring-1 ring-line">{user?.name?.[0]?.toUpperCase() || "?"}</span>
            {!isClient && <UsageDot />}
          </button>
        </DropdownMenuTrigger>
      </Tooltip>
      <DropdownMenuContent className="w-60">
        <DropdownMenuLabel>
          <span className="block truncate text-sm font-medium text-strong">{user?.name}</span>
          <span className="block truncate">{user?.email}</span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => navigate("/app/settings")}><Settings /> Settings</DropdownMenuItem>
        {!isClient && <DropdownMenuItem onSelect={() => navigate("/app/settings?tab=usage")}><Gauge /> Plan and usage</DropdownMenuItem>}
        <DropdownMenuItem onSelect={async () => { await logout(); navigate("/"); }}><LogOut /> Sign out</DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** Shown only when live updates have been down for a while, never as a decorative dot. */
function ConnectionBar() {
  const { connected } = useLive();
  const [down, setDown] = useState(false);
  useEffect(() => {
    if (connected) { setDown(false); return undefined; }
    const t = setTimeout(() => setDown(true), 10000);
    return () => clearTimeout(t);
  }, [connected]);
  if (!down) return null;
  return <p role="status" className="shrink-0 bg-warm-soft px-4 py-1.5 text-center text-xs text-warm">Live updates are reconnecting. New leads may take a moment to appear.</p>;
}

class ModuleBoundary extends Component {
  state = { error: null };
  static getDerivedStateFromError(error) {
    return { error };
  }
  componentDidUpdate(prev) {
    if (prev.path !== this.props.path && this.state.error) this.setState({ error: null });
  }
  render() {
    if (!this.state.error) return this.props.children;
    return (
      <div className="card card-pad text-center">
        <p className="font-semibold text-strong">This module hit an error.</p>
        <p className="mt-1 text-sm text-muted">{String(this.state.error.message || this.state.error)}</p>
        <button className="btn-ghost mt-4" onClick={() => this.setState({ error: null })}>Try again</button>
      </div>
    );
  }
}

/**
 * Phones: the full menu, from the account button at the top right (owner, 2026-12-23: Ads took "More"'s place in the
 * bottom bar). Every page under its place, then the account.
 */
function PhoneMenu({ onNavigate }) {
  const { user, logout } = useAuth();
  const isClient = useIsClient();
  const { list } = useProjectsContext();
  const navigate = useNavigate();
  const videoOn = useVideoOn();
  const groups = railGroups(user).map((g) => ({ ...g, items: g.items.filter((it) => it.to !== "/app/videos" || videoOn === true) }));
  const row = "flex min-h-11 w-full items-center gap-3 rounded-md px-3 text-left text-sm font-medium text-strong active:bg-surface-2";
  const Row = ({ to, icon: Icon, label }) => (
    <li><NavLink to={to} end={to === "/app"} state={{ rail: true }} onClick={onNavigate} className={({ isActive }) => cx(row, isActive && "bg-accent-soft")}>
      <Icon className="size-[18px] shrink-0 text-muted" strokeWidth={1.8} />{tr(label)}</NavLink></li>
  );
  return (
    <div className="flex h-full flex-col">
      <div className="shrink-0 border-b border-line px-5 pb-3 pr-12 pt-4">
        <p className="truncate text-sm font-semibold text-strong">{user?.name}</p>
        <p className="truncate text-xs text-muted">{user?.email}</p>
      </div>
      <nav aria-label={tr("All pages")} className="min-h-0 flex-1 overflow-y-auto px-2 py-2">
        {list.length >= 2 && <ul><Row to="/app/projects" icon={SquareStack} label="Projects" /></ul>}
        {groups.map((g) => (
          <div key={g.group || "home"}>
            {g.items.length > 1 && <p className="px-3 pb-1 pt-3 text-xs font-semibold text-muted">{tr(g.group)}</p>}
            <ul>{g.items.map((it) => <Row key={it.to} to={it.to} icon={it.icon} label={it.label} />)}</ul>
          </div>
        ))}
        <ul className="mt-2 border-t border-line pt-2">
          {!isClient && <li><button type="button" className={row} onClick={() => { onNavigate(); navigate("/app/settings?tab=usage"); }}><Gauge className="size-[18px] shrink-0 text-muted" strokeWidth={1.8} />{tr("Plan and usage")}</button></li>}
          <li><button type="button" className={row} onClick={async () => { await logout(); navigate("/"); }}><LogOut className="size-[18px] shrink-0 text-muted" strokeWidth={1.8} />{tr("Sign out")}</button></li>
        </ul>
      </nav>
    </div>
  );
}

/**
 * Phones: a bottom tab bar within thumb reach, the same five places in the same order as the desktop rail. "Create"
 * opens a short sheet with everything you make; the rest is one tap. The active tab is still: no gliding pill.
 */
function MobileTabBar() {
  const { user } = useAuth();
  const { unseen } = useLive();
  const { pathname } = useLocation();
  const videoOn = useVideoOn();
  const [creating, setCreating] = useState(false);
  useEffect(() => { setCreating(false); }, [pathname]);
  const nav = visibleNav(user);
  const has = (to) => nav.some((g) => g.items.some((it) => it.to === to));
  const groups = railGroups(user);
  // Same rule as the tabs: Videos shows once video making is switched on.
  const create = groups.filter((g) => g.group === "Create").flatMap((g) => g.items).filter((it) => it.to !== "/app/videos" || videoOn === true);
  const createActive = create.some((it) => pathname.startsWith(it.match || it.to));
  const tab = "relative flex min-w-0 flex-1 flex-col items-center justify-center gap-0.5 pt-1.5 pb-1 text-xs font-medium leading-none";
  const Item = ({ to, end, icon: Icon, label, badge }) => (
    <NavLink to={to} end={end} state={{ rail: true }} className={({ isActive }) => cx(tab, isActive ? "text-strong" : "text-muted")}>
      {({ isActive }) => (<>
        <span className={cx("relative grid h-7 w-12 place-items-center rounded-full", isActive && "bg-accent-soft")}>
          <Icon className={cx("relative size-[19px]", isActive && "text-brand")} strokeWidth={isActive ? 2.2 : 1.8} />
          {badge > 0 && <span className="absolute right-1.5 top-0 min-w-[18px] rounded-full bg-accent px-1 text-center text-xs font-bold leading-[18px] text-accent-ink" aria-label={`${badge} new`}>{badge > 9 ? "9+" : badge}</span>}
        </span>
        <span className="truncate">{tr(label)}</span>
      </>)}
    </NavLink>
  );
  return (
    <>
      <nav aria-label="Main navigation" className="z-30 flex shrink-0 border-t border-line bg-bg px-1 md:hidden"
        style={{ paddingBottom: "max(env(safe-area-inset-bottom), 4px)" }}>
        <Item to="/app" end icon={LayoutDashboard} label="Home" />
        {has("/app/leads") && <Item to="/app/leads" icon={Users} label="Leads" badge={unseen} />}
        {create.length > 0 && (
          <button type="button" onClick={() => setCreating(true)} className={cx(tab, createActive ? "text-strong" : "text-muted")} aria-haspopup="dialog">
            <span className="grid h-7 w-12 place-items-center"><span className="grid size-7 place-items-center rounded-full bg-strong text-white"><Plus className="size-4" strokeWidth={2.4} /></span></span>
            <span>{tr("Create")}</span>
          </button>
        )}
        {has("/app/campaigns") && <Item to="/app/campaigns" icon={Megaphone} label="Ads" />}
        {has("/app/results") && <Item to="/app/results" icon={Compass} label="Results" />}
      </nav>
      <Dialog open={creating} onOpenChange={setCreating}>
        <DialogContent aria-describedby={undefined} className="md:hidden">
          <div className="mx-auto mt-2 h-1 w-9 rounded-full bg-line-strong" aria-hidden="true" />
          <DialogTitle className="px-5 pt-3 pb-1 text-sm text-muted">{tr("Create")}</DialogTitle>
          <ul className="px-2 pb-3">
            {create.map((it) => (
              <li key={it.to}>
                <Link to={it.to} state={{ rail: true }} onClick={() => setCreating(false)} className="flex items-center gap-3.5 rounded-md px-3 py-2.5 active:bg-ink/[0.05]">
                  <it.icon className="size-5 shrink-0 text-muted" strokeWidth={1.8} />
                  <span className="min-w-0 flex-1">
                    <span className="block text-body-lg font-medium text-strong">{tr(it.label)}</span>
                    {it.desc && <span className="block truncate text-xs text-muted">{it.desc}</span>}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </DialogContent>
      </Dialog>
    </>
  );
}

// Re-check onboarding progress when a lead arrives (the "first lead" step can complete live).
function OnboardingLiveRefresh({ reload }) {
  useLeadEvents(() => reload());
  return null;
}

// Focus mode is only switched on from the search palette and lasts until the page reloads (2026-12-07: a stray
// "\\" key hid the menu and the choice was remembered, leaving owners with no navigation).
function useFocusMode() {
  const [on, setOn] = useState(false);
  useEffect(() => {
    document.documentElement.classList.toggle("focus-mode", on);
    try { localStorage.removeItem("aimva_focus_mode"); } catch { /* storage blocked */ }
    return () => document.documentElement.classList.remove("focus-mode");
  }, [on]);
  return [on, () => setOn((v) => !v)];
}

function ProjectGuards() { useProjectGuards(); return null; }

/** The section a path belongs to, for the header when a page doesn't name itself. */
function sectionTitle(pathname) {
  if (pathname === "/app/projects") return "Projects";
  const hit = ALL_ITEMS.filter((it) => it.to !== "/app" && pathname.startsWith(it.match || it.to)).sort((a, b) => b.to.length - a.to.length)[0];
  return hit ? hit.label : pathname === "/app" || pathname === "/app/" ? "Home" : "";
}

/**
 * Where you came from and where the scroll was (plan S7, 2026-11-21). Opening another screen from a link (not the
 * rail) remembers the screen you were on, so the header can offer "← Home". Back restores the list's scroll position;
 * a new screen starts at the top; a step inside the same screen (a tab, a filter, an open item) keeps the scroll.
 */
const SCROLL_KEY = "aimva_scroll";
function useNavMemory() {
  const location = useLocation();
  const navType = useNavigationType();
  const prev = useRef(null);
  const prevIdx = useRef(null);
  const [origin, setOrigin] = useState(null);
  useLayoutEffect(() => {
    const el = document.getElementById("app-scroll");
    const p = prev.current;
    let saved = {};
    try { saved = JSON.parse(sessionStorage.getItem(SCROLL_KEY) || "{}"); } catch { /* storage blocked */ }
    if (p && el) { saved[p.key] = el.scrollTop; try { sessionStorage.setItem(SCROLL_KEY, JSON.stringify(saved)); } catch { /* storage blocked */ } }
    setOrigin(recordOrigin({ prev: p, prevIdx: prevIdx.current, location, navType, sectionOf: sectionTitle, labelOf: (path) => sectionTitle(path) || "Back" }));
    if (el && p && p.pathname !== location.pathname) {
      const to = navType === "POP" ? saved[location.key] || 0 : 0;
      el.scrollTo({ top: to });
      if (to) {  // lists load after the screen: keep trying for a moment until they are tall enough
        let n = 0;
        const again = () => { if (el.scrollTop < to - 2 && n++ < 20) { el.scrollTo({ top: to }); setTimeout(again, 50); } };
        setTimeout(again, 50);
      }
    }
    prev.current = location;
    prevIdx.current = window.history.state?.idx ?? null;
  }, [location, navType]);
  return origin;
}

/** "← Home": back to exactly where you came from, scroll and open item included. Hidden after a rail click. */
function BackTo({ origin, className }) {
  const go = useGoToOrigin();
  if (!origin) return null;
  return (
    <button type="button" onClick={() => go(origin)} className={cx("inline-flex shrink-0 items-center gap-1 rounded-md px-1.5 py-1 text-sm font-medium text-muted hover:bg-surface-2 hover:text-strong", className)}>
      <ArrowLeft className="size-4" /> {origin.label}
    </button>
  );
}

/**
 * Which project everything on screen belongs to, and the way to another one. Every page shows only the open
 * project's data (owner, 2026-11-29: "everything that we show should be project specific"), so its name is always in
 * the header once there are two or more projects, and one tap opens any other project without the Projects window.
 * Opening one reloads the app, so nothing from the previous project stays on screen.
 */
export function ProjectSwitcher({ compact = false }) {
  const { list, active } = useProjectsContext();
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);
  if (!active || list.length < 2) return null;
  const others = list.filter((p) => !p.active);
  const create = async () => {
    setBusy(true);
    try { await post("/api/projects", {}); window.location.assign("/start?new=1"); } catch (err) { toast.error(err.message); setBusy(false); }
  };
  return (
    <DropdownMenu>
      <DropdownMenuTrigger asChild>
        <button type="button" disabled={busy} aria-label={`Project: ${active.name}. Switch project`}
          className={cx("inline-flex min-w-0 max-w-[14rem] items-center gap-1.5 rounded-md text-muted hover:bg-surface-2 hover:text-strong",
            compact ? "max-w-[45%] shrink px-1.5 py-1 text-sm font-medium" : "-ml-1.5 px-1.5 py-1 text-h2 font-semibold leading-none")}>
          <span className="grid size-5 shrink-0 place-items-center rounded bg-strong text-xs font-bold leading-none text-bg" aria-hidden>
            {(active.name || "?").trim()[0]?.toUpperCase() || "?"}
          </span>
          <span className="truncate">{active.name}</span>
          <ChevronsUpDown className="size-3.5 shrink-0 opacity-60" aria-hidden />
        </button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="start" className="w-64">
        <DropdownMenuLabel>You're in</DropdownMenuLabel>
        <div className="flex items-center gap-2 px-2.5 py-1.5 text-sm"><Check className="size-4 text-brand" aria-hidden /> <span className="truncate font-medium text-strong">{active.name}</span></div>
        {others.length > 0 && <DropdownMenuSeparator />}
        {others.length > 0 && <DropdownMenuLabel>Open another project</DropdownMenuLabel>}
        {others.slice(0, 8).map((p) => (
          <DropdownMenuItem key={p.id} onSelect={() => openProject(p, window.location.pathname + window.location.search)}>
            <span /* design-check: allow (badge) */ className="grid size-4 shrink-0 place-items-center rounded-sm bg-surface-2 text-[10px] font-bold text-strong ring-1 ring-line" aria-hidden>{(p.name || "?").trim()[0]?.toUpperCase()}</span>
            <span className="flex-1 truncate">{p.name}</span>
            {p.waiting > 0 && <span className="text-xs text-muted" aria-label={`${p.waiting} waiting for a reply`}>{p.waiting}</span>}
          </DropdownMenuItem>
        ))}
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={() => navigate("/app/projects")}><SquareStack /> All projects</DropdownMenuItem>
        <DropdownMenuItem onSelect={create}><Plus /> New project</DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

/** "Dr. Rao's Dental / Leads": which business, then which page. The only title on the page (design.md v3 section 4). */
function HeaderTitle({ title }) {
  const { list, active } = useProjectsContext();
  const { pathname } = useLocation();
  const page = tr(title || sectionTitle(pathname));
  const showProject = active && list.length >= 2 && pathname !== "/app/projects";
  return (
    <div className="flex min-w-0 items-center gap-2">
      {showProject && <><ProjectSwitcher /><span className="text-h2 leading-none text-line-strong" aria-hidden>/</span></>}
      <h1 className="min-w-0 truncate text-h2 font-semibold leading-none text-strong">{page}</h1>
    </div>
  );
}

// Screens that follow the app language so far (lib/i18n.js). The rest are still English, and say so to screen readers.
// A sign-up language the app has no words for yet (Telugu, Tamil) shows English here.
const screenLang = (code) => (APP_LANGS.some(([c]) => c === code) ? code : "en");
const TRANSLATED = /^\/app\/?$|^\/app\/(leads|campaigns)(\/|$)/;

const CommandPalette = lazy(() => import("./CommandPalette").then((m) => ({ default: m.CommandPalette })));
const Celebrations = lazy(() => import("./Celebrate").then((m) => ({ default: m.Celebrations })));

/** Search and the milestone moments: nothing of them shows when a page opens, so they load after it. Search pressed before
 * then opens as soon as it has arrived. */
function LateParts({ toggleFocus, onboarding }) {
  const [ready, setReady] = useState(false);
  const asked = useRef(false);
  useEffect(() => {
    let on = true;
    const ask = () => { asked.current = true; setReady(true); };
    const key = (e) => { if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); ask(); } };
    window.addEventListener("aimva:palette", ask);
    window.addEventListener("keydown", key);
    afterFirstPaint(() => on && setReady(true));
    return () => { on = false; window.removeEventListener("aimva:palette", ask); window.removeEventListener("keydown", key); };
  }, []);
  if (!ready) return null;
  return (
    <>
      <Suspense fallback={null}><CommandPalette onToggleFocus={toggleFocus} startOpen={asked} /></Suspense>
      <Suspense fallback={null}><Celebrations onboarding={onboarding} /></Suspense>
    </>
  );
}

export default function AppLayout() {
  const lang = screenLang(useT().lang);  // menus and titles redraw when the app language changes
  const [open, setOpen] = useState(false);
  const { user } = useAuth();
  const [focus, toggleFocus] = useFocusMode();
  const [pinned, setPinned] = usePinned();
  const location = useLocation();
  const onboarding = useApi("/api/onboarding");
  const projects = useProjects();
  const { reload: reloadOnboarding } = onboarding;
  useEffect(() => { setOpen(false); }, [location.pathname]);
  const origin = useNavMemory();
  // While inside the app the browser window itself never scrolls (no rubber-band, no sideways drift).
  useEffect(() => {
    document.documentElement.classList.add("app-locked");
    return () => document.documentElement.classList.remove("app-locked");
  }, []);
  // Tells screen readers which language to read in (WCAG 3.1.1). Back to English on the way out: the public site is English.
  useEffect(() => {
    document.documentElement.lang = lang;
    return () => { document.documentElement.lang = "en"; };
  }, [lang]);
  // Re-check progress whenever the user moves between modules.
  useEffect(() => { reloadOnboarding(); }, [location.pathname, reloadOnboarding]);
  // A brand-new account opens on the start screen with no side bar; it appears once they start something
  // or open any page (owner, 2026-11-29: "before that it should be like a create new campaign button").
  // Projects is a window onto every project: no side bar there either (owner, 2026-11-29).
  const fresh = location.pathname === "/app/projects"
    || (onboarding.data?.started === false && location.pathname === "/app" && user?.workspace?.role !== "client");
  const railW = focus || fresh ? "" : pinned ? "md:pl-[264px]" : "md:pl-[92px]";
  const [pageTitle, setPageTitle] = useState(null);
  usePageTitle(tr(pageTitle || sectionTitle(location.pathname)));

  return (
    <MotionConfig reducedMotion="always">
    <TooltipProvider>
    <LiveProvider>
    <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-[100] focus:rounded-md focus:bg-surface focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-strong focus:shadow-lg">Skip to content</a>
    <ProjectsContext.Provider value={{ list: projects.list, active: projects.active, reload: projects.reload, loading: projects.loading }}>
    <OnboardingContext.Provider value={onboarding}>
    <OnboardingLiveRefresh reload={reloadOnboarding} />
    <ProjectGuards />
    <LateParts toggleFocus={toggleFocus} onboarding={onboarding.data} />
    {/* The frame is locked to the screen: rail and header never move; only the content panel scrolls. */}
    <div className="relative flex h-dvh overflow-hidden bg-bg">
      {!focus && !fresh && <Rail pinned={pinned} setPinned={setPinned} />}
      {focus && (
        <button type="button" onClick={toggleFocus} className="fixed bottom-4 left-4 z-40 hidden h-8 items-center gap-2 rounded-full bg-surface px-3 text-xs font-medium text-muted shadow-[var(--shadow-lift)] hover:text-strong md:inline-flex">
          Show menu
        </button>
      )}

      <Sheet open={open} onOpenChange={setOpen}>
        <SheetContent side="right" className="w-[min(20rem,88vw)] border-0 bg-bg md:hidden" style={{ paddingBottom: "env(safe-area-inset-bottom)" }}>
          <SheetTitle className="sr-only">{tr("Menu and account")}</SheetTitle>
          <PhoneMenu onNavigate={() => setOpen(false)} />
        </SheetContent>
      </Sheet>

      <div className={cx("relative flex min-w-0 flex-1 flex-col", railW)}>
        {/* Phones: slim top bar (logo, search, bell, account with the full menu); navigation lives in the bottom tab bar. */}
        <header className="z-20 flex h-12 shrink-0 items-center gap-2 border-b border-line bg-bg px-4 md:hidden">
          {origin ? <BackTo origin={origin} className="-ml-1.5" /> : <img src="/logo.svg" alt="" className="size-7 shrink-0" />}
          {location.pathname !== "/app/projects" && <ProjectSwitcher compact />}
          <h1 className="min-w-0 truncate text-base font-semibold text-strong">{tr(pageTitle || sectionTitle(location.pathname))}</h1>
          <button type="button" className="btn-subtle ml-auto size-10 shrink-0 p-0" aria-label="Search" title="Search"
            onClick={() => window.dispatchEvent(new CustomEvent("aimva:palette"))}>
            <Search className="size-[18px]" />
          </button>
          <ForYou />
          {!fresh && (
            <button type="button" onClick={() => setOpen(true)} aria-label={tr("Menu and account")} aria-haspopup="dialog" className="relative -mr-1.5 grid size-10 shrink-0 place-items-center rounded-md">
              <span className="grid size-7 place-items-center rounded-full bg-surface-2 text-xs font-semibold text-strong ring-1 ring-line">{user?.name?.[0]?.toUpperCase() || "?"}</span>
              <UsageDot />
            </button>
          )}
        </header>
        {/* Desktop: 56px header, no border. Project name left; search, bell and account right. */}
        {!focus && (
          <header className="z-20 hidden h-14 shrink-0 items-center gap-2 border-b border-line px-8 md:flex">
            {fresh ? <Link to="/app" aria-label="AIMVA home" className="mr-2 flex items-center gap-2"><img src="/logo.svg" alt="" className="size-7" /><img src="/wordmark.svg" alt="" className="h-[18px] w-auto" /></Link>
              : <BackTo origin={origin} className="-ml-2 mr-1" />}
            <HeaderTitle title={pageTitle} />
            <div className="ml-auto flex items-center gap-1">
              <Tooltip content="Ask or search (Ctrl/Cmd+K)">
                <button type="button" className="grid size-9 place-items-center rounded-md text-muted hover:bg-surface-2 hover:text-strong" aria-label="Ask or search"
                  onClick={() => window.dispatchEvent(new CustomEvent("aimva:palette"))}><Search className="size-[18px]" /></button>
              </Tooltip>
              <ForYou />
              <AccountMenu />
            </div>
          </header>
        )}
        <ConnectionBar />
        <div id="app-scroll" className="min-h-0 flex-1 overflow-y-auto overflow-x-hidden overscroll-contain [scrollbar-gutter:stable]">
          <main id="main" tabIndex={-1} lang={TRANSLATED.test(location.pathname) ? undefined : "en"} className={cx("relative outline-none px-4 pt-5 pb-8 sm:px-6 sm:py-6 lg:px-8 lg:pb-12 lg:pt-8", focus && "mx-auto max-w-[96rem]")}>
            <PageTitleContext.Provider value={setPageTitle}>
            <StoryProvider>
              <ModuleBoundary path={location.pathname}>
                <SectionTabs />
                <Outlet />
                {location.pathname !== "/app" && <MascotCorner />}
              </ModuleBoundary>
            </StoryProvider>
            </PageTitleContext.Provider>
          </main>
        </div>
        {!fresh && <MobileTabBar />}
      </div>
    </div>
      </OnboardingContext.Provider>
    </ProjectsContext.Provider>
    </LiveProvider>
    </TooltipProvider>
    </MotionConfig>
  );
}
