// Four roles weigh one market (docs/AI.md, "Four roles"): the bridge to the
// desktop app and the candles it needs. What the roles are told, what is kept
// and how it is scored is in crates/pythia-core/src/roles.rs.

import { getLanguage } from "./i18n/t";
import type { OwnScript } from "./script/store";
import { call, type TicketPrefill } from "./ticket";
import { validBar } from "./trading/bars";
import { TF_MS, fetchBars, marketKey, marketLabel, parseMarketKey, type MarketRef } from "./trading/feeds";
import { tradedAs } from "./trading/ownLines";
import { quoteOf } from "./trading/quote";
import { shareIdIn } from "./trading/shareMarket";
import type { Market } from "./types";

export type Role = "pro" | "con" | "risk";

export interface RoleStep {
  role: Role;
  points: string[];
}

export interface RolesReport {
  pro: string[];
  con: string[];
  risks: string[];
  summary: string;
  changeMind: string;
  stop?: number;
  target?: number;
  /** What the roles were told. */
  facts: string;
  inputTokens: number;
  outputTokens: number;
  costUsd?: number;
}

export interface RolesEntry {
  id: number;
  market: string;
  name: string;
  provider: string;
  model: string;
  days: number;
  at: number;
  due: number;
  price: number;
  /** How likely a higher price is: what the roles say, and the rule without AI. */
  p: number;
  base: number;
  /** Asked again before the time was over: that answer does not count. */
  counts: boolean;
  end?: number;
  /** Only the newest answers keep their text. */
  report?: RolesReport;
}

export interface RolesScore {
  model: string;
  scored: number;
  leaned: number;
  right: number;
  ruleLeaned: number;
  ruleRight: number;
  error: number;
  ruleError: number;
  verdict: "early" | "better" | "same" | "worse";
}

export interface RolesView {
  entries: RolesEntry[];
  scores: RolesScore[];
  enough: number;
}

/** What the user may set about the roles; the limits are checked again in roles.rs. */
export interface RolesSetup {
  /** The most points a role gives. */
  points: number;
  /** The longest answer of one role. */
  maxTokens: number;
  /** For the whole question; 0 is the usual time. */
  minutes: number;
  /** What a role should look at besides. */
  pro: string;
  con: string;
  risk: string;
  sum: string;
}

export const USUAL_SETUP: RolesSetup = { points: 4, maxTokens: 6000, minutes: 0, pro: "", con: "", risk: "", sum: "" };
export const MAX_WISH = 600;
const SETUP_KEY = "pythia.roles.setup";

export function cleanSetup(raw: unknown): RolesSetup {
  const r = (raw && typeof raw === "object" ? raw : {}) as Record<string, unknown>;
  const n = (v: unknown, lo: number, hi: number, usual: number) => (typeof v === "number" && Number.isFinite(v) ? Math.round(Math.max(lo, Math.min(hi, v))) : usual);
  const w = (v: unknown) => (typeof v === "string" ? v.slice(0, MAX_WISH) : "");
  return { points: n(r.points, 2, 8, 4), maxTokens: n(r.maxTokens, 1000, 32_000, 6000), minutes: n(r.minutes, 0, 120, 0), pro: w(r.pro), con: w(r.con), risk: w(r.risk), sum: w(r.sum) };
}

export function loadSetup(): RolesSetup {
  try {
    return cleanSetup(JSON.parse(localStorage.getItem(SETUP_KEY) ?? "null"));
  } catch {
    return USUAL_SETUP;
  }
}

export function saveSetup(s: RolesSetup): void {
  try {
    localStorage.setItem(SETUP_KEY, JSON.stringify(s));
  } catch {
    // It still counts for this question.
  }
}

export interface RolesPrice {
  usual: number;
  most: number;
}

export const ROLE_DAYS = ["1", "7", "30"] as const;
export type RoleDays = (typeof ROLE_DAYS)[number];

const DAY = 86_400_000;

/** Desktop app only: the key is there, and so is the record. */
export const rolesView = () => call<RolesView>("roles_view", {}, "/api/roles");
export const rolesStop = () => call<null>("roles_stop", {}, "/api/roles/stop", {});
export const rolesClear = () => call<RolesView>("roles_clear", {}, "/api/roles/clear", {});
export const rolesPrice = (provider: string, model: string, setup: RolesSetup) => call<RolesPrice | null>("roles_price", { provider, model, setup }, "/api/roles/price", {});

export interface RolesQuestion {
  market: MarketRef;
  days: RoleDays;
  notes: string;
  setup: RolesSetup;
  /** One of the user's own; its values go along as numbers. */
  script?: OwnScript;
}

export async function rolesAsk(provider: string, model: string, { market, days, notes, setup, script }: RolesQuestion, onStep: (s: RoleStep) => void, signal: AbortSignal): Promise<RolesEntry> {
  const bars = (await fetchBars(market, "1d", null, signal)).filter(validBar);
  const says = script ? await (await import("./script/says")).scriptSays(script, market, "1d", bars, signal) : "";
  const { Channel } = await import("@tauri-apps/api/core");
  // From here on the app itself knows what to stop.
  signal.throwIfAborted();
  const step = new Channel<RoleStep>();
  step.onmessage = onStep;
  const ask = {
    market: marketKey(market),
    name: marketLabel(market),
    money: quoteOf(market) ?? "",
    days: Number(days),
    notes,
    script: says,
    setup,
    // The model reads it.
    language: new Intl.DisplayNames(["en"], { type: "language" }).of(getLanguage()) ?? "English",
    bars: bars.map((b) => [b.t, b.o, b.h, b.l, b.c, Number.isFinite(b.v) ? b.v : 0]),
  };
  return call<RolesEntry>("roles_ask", { provider, model, ask, step }, "/api/roles/ask", {});
}

/** The last price known at that moment; null when there is none from the days before it. */
export async function priceAt(m: MarketRef, at: number, read = fetchBars): Promise<number | null> {
  // This service has whole days only.
  const tf = m.source === "alphavantage" ? "1d" : "1h";
  const b = (await read(m, tf, at, undefined, 100)).filter((x) => validBar(x) && x.t + TF_MS[tf] <= at).at(-1);
  return b && at - b.t < 6 * DAY ? b.c : null;
}

/** Scores every answer whose time is over. What cannot be read now is tried again the next time. */
export async function settleDue(view: RolesView, now = Date.now(), at: typeof priceAt = priceAt, settle = (id: number, end: number) => call<RolesView>("roles_settle", { id, end }, "/api/roles/settle", {})): Promise<RolesView> {
  let latest = view;
  for (const e of view.entries.filter((x) => x.counts && x.end == null && x.due <= now)) {
    const market = parseMarketKey(e.market);
    try {
      const end = market && (await at(market, e.due));
      if (end != null) latest = await settle(e.id, end);
    } catch {
      // The next one may be at another exchange.
    }
  }
  return latest;
}

/** The order window for an answer, or why there is none. It starts with practice money, and the amount is the person's. */
export function orderFor(e: RolesEntry, markets: readonly Market[], now = Date.now()): { prefill: TicketPrefill } | { why: string } {
  const { stop, target } = e.report ?? {};
  if (e.p <= 0.5) return { why: "No order here: the roles do not expect a higher price." };
  if (stop == null || target == null) return { why: "No order here: the roles named no usable stop and target." };
  if (now - e.at > DAY) return { why: "This answer is older than a day. Ask again before you act on it." };
  const m = parseMarketKey(e.market);
  const marketId = m && (tradedAs(m, markets) ?? shareIdIn(markets, m));
  if (!marketId) return { why: "Chartaurus does not trade this market." };
  const short = (n: number) => Number(n.toPrecision(6));
  return { prefill: { marketId, side: "buy", kind: "market", route: "paper", draft: true, stopLoss: short(stop), takeProfit: short(target) } };
}
