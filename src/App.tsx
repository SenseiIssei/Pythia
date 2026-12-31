import { Activity as Hold, lazy, memo, Suspense, useEffect, useMemo, useRef, useState, type ComponentType, type ReactNode } from "react";
import { Menu, Minus, Moon, PanelLeft, Power, Sun, TriangleAlert, X } from "lucide-react";
import { activeTab, navFor, isVisible, resolvePage, tabsFor, type PageId } from "./nav";
import { onOpenPage } from "./navigate";
import { currentDeepLink, openPythiaHref, pageQuery, startScreen } from "./deepLink";
import { chooseAccount } from "./account";
import { AccountSwitch } from "./components/AccountSwitch";
import { AlarmSlot } from "./components/AlarmSlot";
import { EmbedFrame } from "./components/EmbedFrame";
import { Segmented, TabBar } from "./design";
import { setThemePref, useTheme } from "./design/theme";
import { setUiMode, useUiMode, type UiMode } from "./uiMode";
import { Home as HomePage } from "./pages/Home";
import { StoreHold, StoreProvider, useStorePick } from "./store";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { DataHealthBadge } from "./components/DataHealthBadge";
import { getEngine, isTauri } from "./engine";
import { minimizeWindow, hideWindow } from "./window";
import { pageReady } from "./keepOpen";
import { hasAcceptedLegal, hasSeenOnboarding } from "./firstRun";

/**
 * A page loaded the first time it is opened: each page is its own bundle, so
 * the start reads only Home and the frame, and a page never opened is never
 * read or parsed.
 */
function lazyPage<K extends string>(load: () => Promise<Record<K, ComponentType>>, name: K): ComponentType {
  return lazy<ComponentType>(() => load().then((m) => ({ default: m[name] })));
}

// Shown once in a lifetime, so not part of every start.
const LegalGate = lazy(() => import("./components/LegalGate").then((m) => ({ default: m.LegalGate })));
const Onboarding = lazy(() => import("./components/Onboarding").then((m) => ({ default: m.Onboarding })));

const Autopilots = lazyPage(() => import("./pages/Autopilots"), "Autopilots");
const RealMoney = lazyPage(() => import("./pages/RealMoney"), "RealMoney");
const Auto = lazyPage(() => import("./pages/Auto"), "Auto");
const Trade = lazyPage(() => import("./pages/Trade"), "Trade");
const Connect = lazyPage(() => import("./pages/Connect"), "Connect");
const Wallet = lazyPage(() => import("./pages/Wallet"), "Wallet");
const Activity = lazyPage(() => import("./pages/Activity"), "Activity");
const Notifications = lazyPage(() => import("./pages/Notifications"), "Notifications");
const Dashboard = lazyPage(() => import("./pages/Dashboard"), "Dashboard");
const Markets = lazyPage(() => import("./pages/Markets"), "Markets");
const Positions = lazyPage(() => import("./pages/Positions"), "Positions");
const Wallets = lazyPage(() => import("./pages/Wallets"), "Wallets");
const Portfolio = lazyPage(() => import("./pages/Portfolio"), "Portfolio");
const Strategies = lazyPage(() => import("./pages/Strategies"), "Strategies");
const Composer = lazyPage(() => import("./pages/Composer"), "Composer");
const Backtest = lazyPage(() => import("./pages/Backtest"), "Backtest");
const Optimizer = lazyPage(() => import("./pages/Optimizer"), "Optimizer");
const Analytics = lazyPage(() => import("./pages/Analytics"), "Analytics");
const Correlation = lazyPage(() => import("./pages/Correlation"), "Correlation");
const Signals = lazyPage(() => import("./pages/Signals"), "Signals");
const Predictions = lazyPage(() => import("./pages/Predictions"), "Predictions");
const Models = lazyPage(() => import("./pages/Models"), "Models");
const Lab = lazyPage(() => import("./pages/Lab"), "Lab");
const Cs2 = lazyPage(() => import("./pages/Cs2"), "Cs2");
const Cards = lazyPage(() => import("./pages/Cards"), "Cards");
const Research = lazyPage(() => import("./pages/Research"), "Research");
const Live = lazyPage(() => import("./pages/Live"), "Live");
const PumpfunWallet = lazyPage(() => import("./pages/PumpfunWallet"), "PumpfunWallet");
const Trends = lazyPage(() => import("./pages/Trends"), "Trends");
const News = lazyPage(() => import("./pages/News"), "News");
const LabLive = lazyPage(() => import("./pages/LabLive"), "LabLive");
const Progress = lazyPage(() => import("./pages/Progress"), "Progress");
const Risk = lazyPage(() => import("./pages/Risk"), "Risk");
const Journal = lazyPage(() => import("./pages/Journal"), "Journal");
const Chart = lazyPage(() => import("./pages/Chart"), "Chart");
const Scanner = lazyPage(() => import("./pages/Scanner"), "Scanner");
const Ideas = lazyPage(() => import("./pages/Ideas"), "Ideas");
const MarketMap = lazyPage(() => import("./pages/MarketMap"), "MarketMap");
const Alarms = lazyPage(() => import("./pages/Alarms"), "Alarms");
const Calendar = lazyPage(() => import("./pages/Calendar"), "Calendar");
const PracticeTrading = lazyPage(() => import("./pages/Practice"), "Practice");
const Bots = lazyPage(() => import("./pages/Bots"), "Bots");
const Scripts = lazyPage(() => import("./pages/Scripts"), "Scripts");
const TradeJournal = lazyPage(() => import("./pages/TradeJournal"), "TradeJournal");
const Tax = lazyPage(() => import("./pages/Tax"), "Tax");
const PositionSize = lazyPage(() => import("./pages/PositionSize"), "PositionSize");
const Settings = lazyPage(() => import("./pages/Settings"), "Settings");
const About = lazyPage(() => import("./pages/About"), "About");

// "practice" is not a page of its own any more: resolvePage sends it to the
// Autopilot page, which shows what Practice showed.
const PAGES: Record<Exclude<PageId, "practice">, ComponentType> = {
  home: HomePage,
  autopilot: Autopilots,
  auto: Auto,
  realmoney: RealMoney,
  trade: Trade,
  connect: Connect,
  wallet: Wallet,
  activity: Activity,
  notifications: Notifications,
  dashboard: Dashboard,
  markets: Markets,
  positions: Positions,
  wallets: Wallets,
  portfolio: Portfolio,
  strategies: Strategies,
  composer: Composer,
  backtest: Backtest,
  optimizer: Optimizer,
  analytics: Analytics,
  correlation: Correlation,
  cs2: Cs2,
  signals: Signals,
  predictions: Predictions,
  models: Models,
  lab: Lab,
  cards: Cards,
  research: Research,
  live: Live,
  pumpfun: PumpfunWallet,
  trends: Trends,
  news: News,
  lablive: LabLive,
  progress: Progress,
  risk: Risk,
  journal: Journal,
  chart: Chart,
  scanner: Scanner,
  ideas: Ideas,
  map: MarketMap,
  replay: PracticeTrading,
  bots: Bots,
  scripts: Scripts,
  alarms: Alarms,
  calendar: Calendar,
  tradelog: TradeJournal,
  tax: Tax,
  position: PositionSize,
  settings: Settings,
  about: About,
};

type PageKey = keyof typeof PAGES;

/**
 * One page in the page host. A page is built the first time it is opened and
 * then kept, so switching back is instant. While hidden it holds the store as
 * it was (no work on engine pushes) and its effects are paused by React's Activity (imported as Hold), so
 * its timers and reads stop; shown again, it reads the current store and its
 * effects start afresh.
 */
const PageSlot = memo(function PageSlot({ id, active }: { id: PageKey; active: boolean }) {
  const Page = PAGES[id];
  // The same element on every render, so a hidden page is skipped entirely.
  const page = useMemo(
    () => (
      <ErrorBoundary>
        <Suspense fallback={null}>
          <Page />
        </Suspense>
      </ErrorBoundary>
    ),
    [Page],
  );
  return (
    // The trading page fills the window by itself.
    <div style={{ display: active ? "block" : "none" }} className={id === "chart" ? "min-h-full px-3 pb-8 pt-2 lg:h-full lg:p-0" : "px-4 pb-12 pt-5 sm:px-8 sm:pt-6"}>
      <Hold mode={active ? "visible" : "hidden"}>
        <StoreHold live={active}>{page}</StoreHold>
      </Hold>
    </div>
  );
});

/** Below this width the sidebar becomes a drawer and the phone tab bar shows. */
const NARROW = "(max-width: 767px)";

function useNarrow(): boolean {
  const [narrow, setNarrow] = useState(() => window.matchMedia?.(NARROW).matches ?? false);
  useEffect(() => {
    const mq = window.matchMedia?.(NARROW);
    if (!mq) return;
    const on = () => setNarrow(mq.matches);
    // Sync once: the width may have changed between the first render and now.
    on();
    mq.addEventListener("change", on);
    window.addEventListener("resize", on);
    return () => {
      mq.removeEventListener("change", on);
      window.removeEventListener("resize", on);
    };
  }, []);
  return narrow;
}

/**
 * A strip under the top bar, only when it matters: real money, or the kill
 * switch. Which account is in use is said in the top bar, on every page.
 * Simple mode changes the words, never the warning.
 */
function ModeBanner() {
  const live = useStorePick((s) => s.portfolio.mode === "live");
  const stopped = useStorePick((s) => s.limits.killSwitch);
  const simple = useUiMode() === "simple";

  if (stopped) {
    return (
      <div role="status" className="flex items-center justify-center gap-2 bg-down/10 px-3 py-2 text-center text-[13px] font-semibold text-down">
        <Power size={14} aria-hidden className="shrink-0" />
        {simple ? "Stopped: it will not open anything new" : "Kill switch engaged: live buys halted"}
      </div>
    );
  }
  if (!live) return null;
  return (
    <div role="status" className="flex items-center justify-center gap-2 bg-down px-3 py-2 text-center text-[13px] font-semibold text-on-down">
      <TriangleAlert size={14} aria-hidden className="shrink-0" />
      {simple ? "Real money: this can place real orders" : "Live: real orders may be placed"}
    </div>
  );
}

/** How many order drafts of an AI program wait on the Orders page. */
function DraftCount({ small }: { small?: boolean }) {
  const n = useStorePick((s) => s.hand?.drafts?.length ?? 0);
  if (!n) return null;
  return (
    <span className={`rounded bg-primary font-bold text-on-primary ${small ? "absolute end-0 top-0 px-1 text-[10px] leading-4" : "ms-auto px-1.5 text-[12px] leading-5"}`} title="Order drafts from an AI program">
      {n}
      <span className="sr-only"> drafts</span>
    </span>
  );
}

function StopButton() {
  const on = useStorePick((s) => s.limits.killSwitch);
  return (
    <button
      type="button"
      onClick={() => getEngine().setKill(!on)}
      aria-pressed={on}
      title={on ? "Stopped. Press to let it open new trades again." : "Stop it opening anything new, right away. It can still close what it holds."}
      className={`inline-flex h-8 items-center gap-1.5 whitespace-nowrap rounded-control px-2.5 text-[13px] font-semibold transition-colors sm:h-7 ${
        on ? "bg-down text-on-down" : "bg-surface-2 text-ink hover:bg-down/10 hover:text-down"
      }`}
    >
      <Power size={14} aria-hidden />
      {on ? "Stopped" : "Stop"}
    </button>
  );
}

function ThemeButton() {
  const theme = useTheme();
  const next = theme === "dark" ? "light" : "dark";
  return (
    <button
      type="button"
      onClick={() => setThemePref(next)}
      aria-label={`Switch to ${next} mode`}
      title={`Switch to ${next} mode`}
      className="inline-flex h-8 w-8 items-center justify-center rounded-control text-muted transition-colors hover:bg-surface-2 hover:text-ink"
    >
      {theme === "dark" ? <Sun size={17} aria-hidden /> : <Moon size={17} aria-hidden />}
    </button>
  );
}

/**
 * The view switch, at the foot of the sidebar where someone who feels lost (or
 * wants more) will find it without knowing what to look for. Settings has the
 * same switch with a longer explanation.
 */
function ViewSwitch({ mode }: { mode: UiMode }) {
  return (
    <div className="border-t border-line p-3">
      <Segmented<UiMode>
        label="View"
        value={mode}
        onChange={setUiMode}
        options={[
          { id: "simple", label: "Simple" },
          { id: "advanced", label: "Advanced" },
        ]}
      />
      <p className="mt-2 px-1 text-[12px] leading-snug text-faint">
        {mode === "simple" ? "Only the essentials. Advanced adds charts, strategies and risk controls." : "Every page and control. Simple keeps only the essentials."}
      </p>
    </div>
  );
}

function Brand() {
  return (
    <span className="flex min-w-0 items-center gap-2">
      <span className="truncate text-[15px] font-bold tracking-tight text-ink">Chartaurus</span>
    </span>
  );
}

function Chrome({ initial }: { initial: PageId | null }) {
  const [page, setPage] = useState<PageId>(initial ?? "home");
  const narrow = useNarrow();
  const [drawer, setDrawer] = useState(false);
  // The trading page starts with the icons only, the others with the names; each remembers its own.
  const [names, setNames] = useState({ desk: false, other: true });
  const mode = useUiMode();
  const mainRef = useRef<HTMLElement>(null);
  const native = isTauri();

  // A window made wide and narrow again starts with the drawer closed.
  useEffect(() => setDrawer(false), [narrow]);
  useEffect(pageReady, []);

  // Escape closes the drawer on a phone.
  useEffect(() => {
    if (!drawer) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setDrawer(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawer]);

  const which = page === "chart" ? "desk" : "other";
  const sidebar = narrow ? drawer : names[which];
  const setSidebar = (open: boolean) => (narrow ? setDrawer(open) : setNames((n) => ({ ...n, [which]: open })));
  const wordy = narrow || sidebar;

  const nav = navFor(mode);
  const sections = [...new Set(nav.map((n) => n.section))];
  // Leaving advanced mode while on an advanced page would strand the user on a
  // screen with no way back to it in the sidebar. A page the URL named stays open in either mode.
  const current = isVisible(page, mode) || page === initial ? (resolvePage(page) as PageKey) : "home";
  // The pages opened so far, in first-opened order; only these are built.
  const [opened, setOpened] = useState<PageKey[]>(() => [current]);
  if (!opened.includes(current)) setOpened([...opened, current]);

  function go(id: PageId) {
    setPage(id);
    // A window opened by a deep link keeps its URL on the page shown, so a reload stays there. The desktop app
    // opens a page it closed in the tray by it.
    if (native || new URLSearchParams(window.location.search).has("page")) window.history.replaceState(null, "", `${window.location.pathname}${pageQuery(id)}`);
    if (narrow) setSidebar(false);
    mainRef.current?.scrollTo({ top: 0 });
  }

  // A page asking for another (Home's insights open Research).
  const goRef = useRef(go);
  goRef.current = go;
  useEffect(() => onOpenPage((id) => goRef.current(id)), []);

  const navBody = (
    <div className={`flex h-full flex-col ${narrow ? "w-[264px]" : wordy ? "w-[220px]" : "w-[52px]"}`}>
      {narrow && (
        <div className="flex items-center justify-between px-4 pb-1 pt-4">
          <Brand />
          <button
            type="button"
            onClick={() => setSidebar(false)}
            aria-label="Close the menu"
            className="inline-flex h-9 w-9 items-center justify-center rounded-control bg-surface-2 text-ink hover:bg-line"
          >
            <X size={17} aria-hidden />
          </button>
        </div>
      )}
      <div className={`min-h-0 flex-1 overflow-y-auto py-2 ${wordy ? "px-2" : "pt-noscrollbar px-2"}`}>
        {sections.map((section, si) => (
          <div key={section} className={si === 0 ? "" : wordy ? "mt-4" : "mt-2 border-t border-line pt-2"}>
            {wordy && <div className="mb-1 px-2.5 text-[12px] text-faint">{section}</div>}
            {nav
              .filter((n) => n.section === section)
              .map((item) => {
                const active = current === item.id;
                const Icon = item.icon;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => go(item.id)}
                    aria-current={active ? "page" : undefined}
                    title={wordy ? undefined : item.label}
                    className={`relative flex w-full items-center rounded-control transition-colors ${narrow ? "h-11 gap-3 px-2.5 text-[15px]" : wordy ? "h-8 gap-2.5 px-2.5 text-[13px]" : "h-9 justify-center"} ${
                      active ? "bg-surface-2 font-semibold text-ink" : "text-muted hover:bg-surface-2 hover:text-ink"
                    }`}
                  >
                    <Icon size={narrow ? 18 : 17} strokeWidth={active ? 2.1 : 1.7} aria-hidden className="shrink-0" />
                    <span className={wordy ? "truncate" : "sr-only"}>{item.label}</span>
                    {item.id === "trade" && <DraftCount small={!wordy} />}
                  </button>
                );
              })}
          </div>
        ))}
      </div>
      {wordy && <ViewSwitch mode={mode} />}
    </div>
  );

  return (
    <div className="app-window">
      {/* For the keyboard: straight past the top bar and the menu to the page. Hidden until focused, then shown just below the top bar so it covers nothing in it. */}
      <a
        href="#page"
        onClick={(e) => {
          e.preventDefault();
          mainRef.current?.focus();
        }}
        className="sr-only z-50 rounded-control bg-primary text-sm font-semibold text-on-primary shadow-pop focus:not-sr-only focus:fixed focus:start-4 focus:top-[56px] focus:px-4 focus:py-2"
      >
        Skip to content
      </a>
      {/* top bar */}
      <div className="titlebar flex h-12 shrink-0 items-center justify-between gap-2 border-b border-line bg-canvas px-2 lg:h-11">
        <div className="flex shrink-0 items-center gap-1.5 max-md:ps-1.5">
          {!narrow && (
            <button
              type="button"
              onClick={() => setSidebar(!sidebar)}
              aria-label={sidebar ? "Show the menu as icons" : "Show the names in the menu"}
              title={sidebar ? "Icons only" : "Show names"}
              aria-expanded={sidebar}
              aria-controls="main-nav"
              className="inline-flex h-8 w-9 items-center justify-center rounded-control text-muted transition-colors hover:bg-surface-2 hover:text-ink"
            >
              <PanelLeft size={17} aria-hidden />
            </button>
          )}
          <Brand />
        </div>
        {/* The trading page puts its market here on a wide screen (pages/Chart.tsx). */}
        <div id="topbar-slot" className={`min-w-0 flex-1 max-lg:hidden ${page === "chart" ? "" : "invisible"}`} />
        <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
          <DataHealthBadge />
          <AccountSwitch />
          <StopButton />
          {!narrow && <ThemeButton />}
          {/* Window controls only mean something in the desktop app. */}
          {native && (
            <>
              <button
                type="button"
                onClick={() => void minimizeWindow()}
                aria-label="Minimize"
                title="Minimize"
                className="inline-flex h-8 w-8 items-center justify-center rounded-control text-muted hover:bg-surface-2 hover:text-ink"
              >
                <Minus size={16} aria-hidden />
              </button>
              <button
                type="button"
                onClick={() => void hideWindow()}
                aria-label="Close to tray"
                title="Close to tray (keeps running)"
                className="inline-flex h-8 w-8 items-center justify-center rounded-control text-muted hover:bg-surface-2 hover:text-ink"
              >
                <X size={16} aria-hidden />
              </button>
            </>
          )}
        </div>
      </div>

      <ModeBanner />

      <div className="relative flex min-h-0 flex-1">
        {/* sidebar: a column on a desktop, a drawer over the page on a phone */}
        {narrow ? (
          <>
            <div onClick={() => setSidebar(false)} className="nav-scrim absolute inset-0 z-30 bg-black/40" data-open={sidebar} aria-hidden />
            <nav
              id="main-nav"
              aria-label="Pages"
              inert={!sidebar}
              data-open={sidebar}
              className="nav-drawer absolute inset-y-0 start-0 z-40 max-w-[85vw] bg-surface shadow-pop"
            >
              {navBody}
            </nav>
          </>
        ) : (
          <nav
            id="main-nav"
            aria-label="Pages"
            data-open={sidebar}
            className="nav-column shrink-0 overflow-hidden border-e border-line bg-canvas"
          >
            {navBody}
          </nav>
        )}

        {/* page host: each page built when first opened and kept; hidden ones are held still */}
        <main ref={mainRef} id="page" tabIndex={-1} className="pt-scroll min-h-0 min-w-0 flex-1 overflow-y-auto overflow-x-hidden bg-canvas" data-scroll-container="">
          {opened.map((id) => (
            <PageSlot key={id} id={id} active={current === id} />
          ))}
        </main>
      </div>

      <AlarmSlot />

      {/* a phone gets bottom tabs for the everyday pages; the rest sit behind More */}
      {narrow && (
        <TabBar<PageId | "more">
          label="Main pages"
          items={[...tabsFor(mode), { id: "more", label: "More", icon: Menu }]}
          active={sidebar ? "more" : activeTab(current)}
          onSelect={(id) => (id === "more" ? setSidebar(!sidebar) : go(id))}
        />
      )}
    </div>
  );
}

/** One page alone in an iframe (`?page=<id>&embed=1`); a page asking for another opens it in the whole app. */
function Embedded({ id }: { id: PageId }) {
  useEffect(() => onOpenPage((to) => void window.open(`${window.location.pathname}${pageQuery(to)}`, "_blank", "noopener")), []);
  const Page = PAGES[resolvePage(id) as keyof typeof PAGES];
  return (
    <EmbedFrame href={openPythiaHref(window.location)}>
      <ErrorBoundary>
        <Suspense fallback={null}>
          <Page />
        </Suspense>
      </ErrorBoundary>
    </EmbedFrame>
  );
}

export function App() {
  const [accepted, setAccepted] = useState(hasAcceptedLegal());
  const [onboarded, setOnboarded] = useState(hasSeenOnboarding());
  const [link] = useState(currentDeepLink);
  // The page the app opens on: the deep link, or where the tour ended.
  const [first, setFirst] = useState<PageId | null>(link.page);
  const screen = startScreen({ accepted, onboarded, embed: link.embed });
  let body: ReactNode;
  if (screen === "legal") {
    body = <LegalGate onAccept={() => setAccepted(true)} />;
  } else if (screen === "onboarding") {
    body = (
      <Onboarding
        onDone={(start) => {
          if (start) {
            chooseAccount("live");
            setFirst(start);
          }
          setOnboarded(true);
        }}
      />
    );
  } else if (screen === "embed" && link.page) {
    body = (
      <StoreProvider>
        <Embedded id={link.page} />
      </StoreProvider>
    );
  } else {
    body = (
      <StoreProvider>
        <Chrome initial={first} />
      </StoreProvider>
    );
  }
  return <Suspense fallback={null}>{body}</Suspense>;
}
