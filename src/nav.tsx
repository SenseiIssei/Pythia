import {
  Home,
  LayoutDashboard,
  LayoutGrid,
  LineChart,
  Wallet,
  Coins,
  Cpu,
  ShieldAlert,
  ScrollText,
  Settings,
  Info,
  FlaskConical,
  BarChart3,
  Sparkles,
  Blocks,
  Grid3x3,
  BrainCircuit,
  Target,
  Radio,
  Gauge,
  Microscope,
  Plane,
  Repeat,
  Crosshair,
  History,
  Bell,
  BellRing,
  BookOpen,
  Layers,
  QrCode,
  Banknote,
  WalletCards,
  Flame,
  Newspaper,
  Network,
  Milestone,
  ArrowLeftRight,
  Plug,
  CandlestickChart,
  ChartPie,
  Calculator,
  CalendarClock,
  Rewind,
  NotebookPen,
  ReceiptText,
  ScanSearch,
  Lightbulb,
  Bot,
  FileCode2,
  type LucideIcon,
} from "lucide-react";
import type { UiMode } from "./uiMode";

export type PageId =
  | "home"
  | "practice"
  | "autopilot"
  | "auto"
  | "realmoney"
  | "trade"
  | "connect"
  | "wallet"
  | "activity"
  | "notifications"
  | "dashboard"
  | "markets"
  | "positions"
  | "wallets"
  | "portfolio"
  | "strategies"
  | "composer"
  | "backtest"
  | "optimizer"
  | "analytics"
  | "correlation"
  | "cs2"
  | "signals"
  | "models"
  | "lab"
  | "research"
  | "predictions"
  | "cards"
  | "live"
  | "pumpfun"
  | "trends"
  | "news"
  | "lablive"
  | "progress"
  | "risk"
  | "journal"
  | "chart"
  | "scanner"
  | "ideas"
  | "map"
  | "alarms"
  | "calendar"
  | "replay"
  | "bots"
  | "scripts"
  | "tradelog"
  | "tax"
  | "position"
  | "settings"
  | "about";

export interface NavItem {
  id: PageId;
  label: string;
  icon: LucideIcon;
  section: string;
  /**
   * Hidden in simple mode. Everything here needs trading vocabulary to read, or
   * exposes a knob a beginner has no basis for turning.
   */
  advanced?: boolean;
}

export const NAV: NavItem[] = [
  // ── always visible, in the order a trading day needs them ──
  // Trade: the account, the order, the chart, and what came of it.
  { id: "home", label: "Home", icon: Home, section: "Trade" },
  // Chart, order window and positions in one, for the account chosen in the top bar.
  { id: "chart", label: "Trade", icon: CandlestickChart, section: "Trade" },
  // Orders by hand without a chart, shares too, with the limits and the switch for real money.
  { id: "trade", label: "Orders", icon: ArrowLeftRight, section: "Trade" },
  // All accounts together: per coin, day by day, and what it brought after costs.
  { id: "portfolio", label: "Portfolio", icon: ChartPie, section: "Trade" },
  { id: "activity", label: "Activity", icon: History, section: "Trade" },
  { id: "notifications", label: "Notifications", icon: Bell, section: "Trade" },
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard, section: "Trade", advanced: true },
  // Tools: they show and calculate; nothing here orders (docs/DAYTRADING.md).
  { id: "scanner", label: "Scanner", icon: ScanSearch, section: "Tools" },
  { id: "ideas", label: "Ideas", icon: Lightbulb, section: "Tools" },
  { id: "map", label: "Market map", icon: LayoutGrid, section: "Tools" },
  { id: "alarms", label: "Price alerts", icon: BellRing, section: "Tools" },
  { id: "calendar", label: "Economic calendar", icon: CalendarClock, section: "Tools" },
  { id: "position", label: "Position size", icon: Calculator, section: "Tools" },
  { id: "tradelog", label: "Trading journal", icon: NotebookPen, section: "Tools" },
  { id: "tax", label: "Tax files", icon: ReceiptText, section: "Tools" },
  // Accounts: where the money is and what may touch it.
  // The guided way to connect an account (docs/CONNECT.md).
  { id: "connect", label: "Connect", icon: Plug, section: "Accounts" },
  // The person's own broker and exchange accounts and watched addresses, read only.
  { id: "wallets", label: "Your accounts", icon: Coins, section: "Accounts" },
  // Whether real money trades, the most it can lose, and how to stop it.
  { id: "realmoney", label: "Real money", icon: Banknote, section: "Accounts" },
  // Chartaurus's own Solana wallet: value, coins, deposit address, swaps, every movement from the chain, the Alpha mode.
  { id: "wallet", label: "Chartaurus wallet", icon: WalletCards, section: "Accounts" },
  // The owner's real-money pump.fun bot: balance, P&L, every trade, limits, kill switch (docs/PUMPFUN-LIVE.md).
  { id: "pumpfun", label: "pump.fun live", icon: QrCode, section: "Accounts" },
  // Automatic: what trades by itself.
  { id: "autopilot", label: "Autopilot", icon: Plane, section: "Automatic" },
  // Plans the user sets that predict nothing: buy on a schedule, keep a mix, trail a stop.
  { id: "auto", label: "Auto plans", icon: Repeat, section: "Automatic" },
  // Practice: past days and simple bots, never with real money.
  { id: "replay", label: "Practice trading", icon: Rewind, section: "Practice" },
  { id: "bots", label: "Practice bots", icon: Bot, section: "Practice" },
  // Own indicators and strategies in a script language, also pasted from elsewhere.
  { id: "scripts", label: "Scripts", icon: FileCode2, section: "Practice" },
  // Explore: what the lab found and what it watches (views; nothing here trades).
  // What the lab has tested and what came of it, in plain words (Home links here).
  { id: "research", label: "Research", icon: BookOpen, section: "Explore" },
  { id: "predictions", label: "Predictions", icon: Target, section: "Explore" },
  // What is hot on pump.fun right now, from our own chain data and models (a view; nothing trades).
  { id: "trends", label: "Trends", icon: Flame, section: "Explore" },
  // Pokemon cards: prices and forecasts, paper only. Plain enough for simple mode.
  { id: "cards", label: "Cards", icon: Layers, section: "Explore" },

  // ── advanced only ──
  { id: "markets", label: "Markets", icon: LineChart, section: "Automatic", advanced: true },
  { id: "positions", label: "Positions", icon: Wallet, section: "Automatic", advanced: true },
  { id: "strategies", label: "Strategies", icon: Cpu, section: "Automatic", advanced: true },
  { id: "composer", label: "Composer", icon: Blocks, section: "Research", advanced: true },
  { id: "backtest", label: "Backtest", icon: FlaskConical, section: "Research", advanced: true },
  { id: "optimizer", label: "Optimizer", icon: Sparkles, section: "Research", advanced: true },
  { id: "analytics", label: "Analytics", icon: BarChart3, section: "Research", advanced: true },
  { id: "correlation", label: "Correlation", icon: Grid3x3, section: "Research", advanced: true },
  { id: "cs2", label: "CS2 Skins", icon: Crosshair, section: "Research", advanced: true },
  { id: "signals", label: "AI Signals", icon: BrainCircuit, section: "AI", advanced: true },
  { id: "models", label: "Models", icon: Gauge, section: "AI", advanced: true },
  { id: "lab", label: "Lab", icon: Microscope, section: "AI", advanced: true },
  // The lab's events as articles, and a live map of everything it runs (read only; the DevPanel embeds both).
  { id: "news", label: "Chartaurus News", icon: Newspaper, section: "AI", advanced: true },
  { id: "lablive", label: "Lab Live", icon: Network, section: "AI", advanced: true },
  // How far from real money: the ladder, P3, paper minus live, gate 7, the weekly page (one column for the phone).
  { id: "progress", label: "Progress", icon: Milestone, section: "AI", advanced: true },
  { id: "live", label: "Live", icon: Radio, section: "Control", advanced: true },
  { id: "risk", label: "Risk", icon: ShieldAlert, section: "Control", advanced: true },
  { id: "journal", label: "Journal", icon: ScrollText, section: "Control", advanced: true },

  // ── always visible ──
  { id: "settings", label: "Settings", icon: Settings, section: "Config" },
  { id: "about", label: "About", icon: Info, section: "Config" },
];

/**
 * Pages that moved. Practice now lives on the Autopilot page; the old id
 * still leads there, so a saved link or an old button keeps working.
 */
export const REDIRECTS: Partial<Record<PageId, PageId>> = {
  practice: "autopilot",
};

/** Every page id a link may name: the nav's and the old ones that redirect. */
export const PAGE_IDS: readonly PageId[] = [...NAV.map((n) => n.id), ...(Object.keys(REDIRECTS) as PageId[])];

export function isPageId(x: string): x is PageId {
  return (PAGE_IDS as readonly string[]).includes(x);
}

/** Where a page id leads now. */
export function resolvePage(id: PageId): PageId {
  return REDIRECTS[id] ?? id;
}

/** The nav for one mode. Simple keeps the beginner entries; advanced keeps everything. */
export function navFor(mode: UiMode): NavItem[] {
  return mode === "advanced" ? NAV : NAV.filter((n) => !n.advanced);
}

export function isVisible(id: PageId, mode: UiMode): boolean {
  const to = resolvePage(id);
  return navFor(mode).some((n) => n.id === to);
}

/** The phone's bottom tabs, in order. Everything else sits behind "More". */
export const TAB_IDS: PageId[] = ["home", "chart", "trade", "portfolio"];

export function tabsFor(mode: UiMode): NavItem[] {
  const nav = navFor(mode);
  return TAB_IDS.flatMap((id) => nav.find((x) => x.id === id) ?? []);
}

/**
 * Which bottom tab is lit for a page: its own tab, or "more" for a page that
 * only the menu reaches.
 */
export function activeTab(page: PageId): PageId | "more" {
  const to = resolvePage(page);
  return TAB_IDS.includes(to) ? to : "more";
}
