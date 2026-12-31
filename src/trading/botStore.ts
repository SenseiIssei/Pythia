// The practice bots a person started, on this device only, and how they catch
// up with the market. Practice money: nothing here can place an order.

import { BarSeries } from "./bars";
import { DAY, newState, planProblem, runBot, type BotPlan, type BotState } from "./bots";
import { PAGE_BARS, TF_MS, fetchBars, parseMarketKey, type MarketRef, type Timeframe } from "./feeds";
import { loadHistory } from "./realtest";
import { isWorld } from "./world";

export interface PracticeBot {
  id: string;
  /** "binance:BTCUSDT". */
  market: string;
  plan: BotPlan;
  state: BotState;
}

export const MAX_BOTS = 8;
const KEY = "pythia.bots";

/** Candles used to catch up: as short as possible, but never more than this many. Hyperliquid gives no more. */
const MOST = 5000;
const CATCH: readonly Timeframe[] = ["5m", "15m", "1h", "4h", "1d"];
export const LIVE_TF = TF_MS["5m"];

const num = (x: unknown): x is number => typeof x === "number" && Number.isFinite(x);
const STATE_NUMS = ["t", "startT", "first", "price", "cash", "coin", "costs", "buys", "sells", "made", "holdCoin", "peak", "fall", "holdPeak", "holdFall", "curveGap", "curveNext"] as const;

function valid(raw: unknown): raw is PracticeBot {
  const b = raw as Partial<PracticeBot> | null;
  if (!b || typeof b.id !== "string" || typeof b.market !== "string" || !parseMarketKey(b.market)) return false;
  const p = b.plan;
  const s = b.state as unknown as Record<string, unknown> | undefined;
  if (!p || (p.kind !== "grid" && p.kind !== "steps") || planProblem(p) !== null) return false;
  if (!s || !STATE_NUMS.every((k) => num(s[k])) || !Array.isArray(s.curve) || !s.curve.every(num) || !Array.isArray(s.held)) return false;
  return p.kind === "steps" || s.first === 0 || s.held.length === p.cells;
}

export const cleanBots = (raw: unknown): PracticeBot[] => (Array.isArray(raw) ? raw.filter(valid).slice(0, MAX_BOTS) : []);

export function loadBots(): PracticeBot[] {
  try {
    return cleanBots(JSON.parse(localStorage.getItem(KEY) ?? "null"));
  } catch {
    return [];
  }
}

function save(bots: readonly PracticeBot[]): boolean {
  try {
    localStorage.setItem(KEY, JSON.stringify(bots));
    return true;
  } catch {
    return false;
  }
}

/** Starts with the next 5 minute candle. Null when there are too many already or nothing can be stored. */
export function addBot(market: string, plan: BotPlan, now = Date.now()): PracticeBot[] | null {
  const bots = loadBots();
  if (bots.length >= MAX_BOTS || planProblem(plan)) return null;
  const start = Math.ceil(now / LIVE_TF) * LIVE_TF;
  const next = [{ id: `${now.toString(36)}${Math.random().toString(36).slice(2, 6)}`, market, plan, state: newState(plan, start) }, ...bots];
  return save(next) ? next : null;
}

export function removeBot(id: string): PracticeBot[] {
  const next = loadBots().filter((b) => b.id !== id);
  save(next);
  return next;
}

/** Stores a bot's new state, unless it was removed meanwhile or another window is already further. */
export function keepState(id: string, state: BotState): PracticeBot[] {
  const next = loadBots().map((b) => (b.id === id && b.state.t < state.t ? { ...b, state } : b));
  save(next);
  return next;
}

/** The shortest candles that reach back to `since`, and how many. */
export function catchUpWith(since: number, now: number): { tf: Timeframe; count: number } {
  let pick = { tf: CATCH[0], count: 0 };
  for (const tf of CATCH) {
    pick = { tf, count: Math.floor(now / TF_MS[tf]) - Math.floor(since / TF_MS[tf]) };
    if (pick.count <= MOST) break;
  }
  return { ...pick, count: Math.max(0, Math.min(MOST, pick.count)) };
}

/** The bot after all candles finished until now; the same state when there are none. */
export async function catchUp(b: PracticeBot, signal: AbortSignal, now = Date.now()): Promise<BotState> {
  const market = parseMarketKey(b.market);
  const { tf, count } = catchUpWith(b.state.t, now);
  if (!market || count === 0) return b.state;
  const step = TF_MS[tf];
  let bars: BarSeries;
  if (count <= PAGE_BARS) {
    bars = new BarSeries(count);
    bars.merge(await fetchBars(market, tf, Math.floor(now / step) * step, signal, count));
  } else bars = await loadHistory(market, tf, count, signal, () => undefined, now);
  signal.throwIfAborted();
  const state = structuredClone(b.state);
  runBot(b.plan, state, bars, step);
  return state;
}

/** What the test on past prices reads: hours for a grid, where the exchange has enough of them, days for purchases. */
export function pastCandles(m: MarketRef, p: BotPlan): { tf: Timeframe; count: number } {
  if (p.kind === "steps") return { tf: "1d", count: MOST };
  return m.source === "hyperliquid" || isWorld(m.source) ? { tf: "4h", count: MOST } : { tf: "1h", count: 20_000 };
}

/** When the next purchase is due; null when all are done or none has happened yet. */
export function nextBuy(p: BotPlan, s: BotState): number | null {
  return p.kind === "steps" && s.first > 0 && s.buys < p.parts ? s.startT + s.buys * p.every : null;
}

export const PAUSES: { id: string; ms: number; label: string }[] = [
  { id: "1", ms: DAY, label: "Day" },
  { id: "7", ms: 7 * DAY, label: "Week" },
  { id: "14", ms: 14 * DAY, label: "2 weeks" },
  { id: "30", ms: 30 * DAY, label: "30 days" },
];
