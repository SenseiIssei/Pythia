// A strategy replayed on real candles. No screen and no storage here, so every
// rule can be tested. It asks the same signal code the live engine runs
// (engine/strategies.ts) and leans against the strategy wherever a candle
// leaves something open, like the engine's own backtester (research/backtest.rs):
//
// - A signal at a candle's close is filled at the open of the NEXT candle.
// - Stops and targets look at the candle's high and low. Both in one candle:
//   nobody can know which came first, so it counts as the stop.
// - A price that jumps over the stop fills at the open behind it. A target
//   fills only when the price goes through it, and never better than asked.
// - Every entry and every exit pays the fee and half the spread.
// - The newest 30 % are kept apart and only shown when asked for.
// - The same number of trades at random moments, with the same exits and
//   costs, says how much of a result was the rule and how much the market.

import { runStrategy } from "../engine/strategies";
import * as ind from "../engine/indicators";
import type { Market, StrategyConfig } from "../types";
import { BarSeries } from "./bars";
import { PAGE_BARS, TF_MS, fetchBars, type MarketRef, type Timeframe } from "./feeds";
import { atrLine } from "./indicators";
import type { Side } from "./risk";

/** Candles before the first decision, and the most a rule may look back at: both as in the engine. */
export const WARMUP = 70;
export const LOOKBACK = 260;
/** Less history than this says nothing about anything. */
export const MIN_BARS = 400;
/** Fewer trades than this cannot tell skill from luck. */
export const MIN_TRADES = 30;
export const RANDOM_RUNS = 500;
export const FIRST_PART = 0.7;
const ATR_LEN = 14;
const TRADES_KEPT = 50;
export const CURVE_POINTS = 300;
/** Hyperliquid gives away only its last 5000 candles of each length. */
const HL_MOST = 5000;
const PAGES_AT_ONCE = 4;

export interface Exits {
  /** Distance of the stop in typical candle moves (ATR); 0 = none. */
  stopAtr: number;
  /** The stop follows the price at that distance. */
  follow: boolean;
  /** Distance of the target; 0 = none. */
  targetAtr: number;
}

export interface TestOpts {
  /** What one side of a trade costs, bps: fee, half spread and slippage. */
  costBps: number;
  exits: Exits;
  shorts: boolean;
}

export interface TestTrade {
  side: Side;
  entryT: number;
  entry: number;
  exitT: number;
  exit: number;
  how: "stop" | "target" | "signal" | "end";
  /** Result after costs as a fraction. */
  net: number;
}

export interface PartResult {
  from: number;
  to: number;
  bars: number;
  /** Results as fractions of the start: 0.12 = 12 %. */
  net: number;
  gross: number;
  hold: number;
  maxFall: number;
  trades: number;
  wins: number;
  /** Average trade before costs, and what a trade paid, as fractions. */
  perTrade: number;
  costPerTrade: number;
  losingRun: number;
  random: { runs: number; median: number; winRate: number; /** Share of random runs that did at least as well. */ asGood: number } | null;
  /** The account over time, starting at 1, thinned out for a chart. */
  curve: number[];
  /** The newest trades. */
  list: TestTrade[];
}

type Decide = (i: number) => Side | null;

interface Walk {
  net: number;
  gross: number;
  maxFall: number;
  trades: number;
  wins: number;
  longs: number;
  asked: number;
  grossSum: number;
  costSum: number;
  losingRun: number;
}

/** Goes through candles [from, to) once. `decide(i)` answers at the close of candle i, while nothing is open. */
export function walk(s: BarSeries, atr: Float64Array, from: number, to: number, o: TestOpts, decide: Decide, curve?: Float64Array, onTrade?: (t: TestTrade) => void): Walk {
  const c = o.costBps / 10_000;
  const w: Walk = { net: 1, gross: 1, maxFall: 0, trades: 0, wins: 0, longs: 0, asked: 0, grossSum: 0, costSum: 0, losingRun: 0 };
  let d = 0; // 1 long, -1 short, 0 nothing open
  let entry = 0;
  let entryT = 0;
  let stop = 0;
  let target = 0;
  let gap = 0;
  let best = 0;
  let peak = 1;
  let losing = 0;

  const close = (t: number, x: number, how: TestTrade["how"]) => {
    const g = d * (x / entry - 1);
    const cost = c + (c * x) / entry;
    // Nothing can lose more than all of it.
    const n = Math.max(-1, g - cost);
    w.gross *= Math.max(0, 1 + g);
    w.net *= 1 + n;
    w.trades++;
    w.grossSum += g;
    w.costSum += cost;
    if (d > 0) w.longs++;
    if (n > 0) {
      w.wins++;
      losing = 0;
    } else w.losingRun = Math.max(w.losingRun, ++losing);
    onTrade?.({ side: d > 0 ? "long" : "short", entryT, entry, exitT: t, exit: x, how, net: n });
    d = 0;
  };

  for (let i = from; i < to; i++) {
    let fresh = false;
    if (d === 0 && w.net > 0) {
      w.asked++;
      const side = decide(i - 1);
      if (side === "long" || (side === "short" && o.shorts)) {
        d = side === "long" ? 1 : -1;
        entry = s.o[i];
        entryT = s.t[i];
        const a = atr[i - 1];
        gap = a > 0 ? o.exits.stopAtr * a : 0;
        stop = gap > 0 ? entry - d * gap : 0;
        target = a > 0 && o.exits.targetAtr > 0 ? entry + d * o.exits.targetAtr * a : 0;
        best = entry;
        fresh = true;
      }
    }
    if (d !== 0) {
      const worst = d > 0 ? s.l[i] : s.h[i];
      const far = d > 0 ? s.h[i] : s.l[i];
      if (gap > 0 && !fresh && (s.o[i] - stop) * d <= 0) close(s.t[i], s.o[i], "stop");
      else if (gap > 0 && (worst - stop) * d <= 0) close(s.t[i], stop, "stop");
      else if (target > 0 && (far - target) * d > 0) close(s.t[i], target, "target");
      // What the candle reached moves the stop only for the candles after it.
      else if (o.exits.follow && gap > 0 && (far - best) * d > 0) {
        best = far;
        stop = best - d * gap;
      }
    }
    if (d !== 0 && i === to - 1) close(s.t[i], s.c[i], "end");
    const value = d === 0 ? w.net : w.net * Math.max(0, 1 + d * (s.c[i] / entry - 1) - c);
    if (value > peak) peak = value;
    w.maxFall = Math.max(w.maxFall, 1 - value / peak);
    if (curve) curve[i - from] = value;
  }
  w.net -= 1;
  w.gross -= 1;
  return w;
}

/** The strategy's own signal at the close of a candle, with the engine's rule not to trade against the 60 candle trend. */
export function ruleOf(cfg: StrategyConfig, s: BarSeries): Decide {
  const id = "test";
  const market: Market = { id, venue: "crypto", symbol: id, kind: "crypto", price: 0, change24h: 0, updatedAt: 0 };
  const markets = new Map([[id, market]]);
  const history = new Map<string, number[]>();
  // A paused strategy gives no signals, and only its rule matters here.
  const rule: StrategyConfig = { ...cfg, state: "paper", universe: [id] };
  return (i) => {
    const closes = Array.from(s.c.subarray(Math.max(0, i + 1 - LOOKBACK), i + 1));
    market.price = closes[closes.length - 1];
    history.set(id, closes);
    const side = runStrategy(rule, markets, history)[0]?.side;
    if (!side) return null;
    const trend = ind.roc(closes, 60);
    if (trend !== null && ((trend > 0.01 && side === "sell") || (trend < -0.01 && side === "buy"))) return null;
    return side === "buy" ? "long" : "short";
  };
}

// mulberry32: small, and the same start number always gives the same row.
export function rng(seed: number): () => number {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/** Entries at random moments, as often and as often long as the rule's. */
function randomRuns(s: BarSeries, atr: Float64Array, from: number, to: number, o: TestOpts, like: Walk, runs: number): PartResult["random"] {
  if (like.trades === 0) return null;
  const chance = like.trades / like.asked;
  const longs = like.longs / like.trades;
  const next = rng(20_261_223);
  const decide: Decide = () => (next() >= chance ? null : next() < longs ? "long" : "short");
  const nets = new Float64Array(runs);
  let wins = 0;
  let trades = 0;
  let asGood = 0;
  for (let k = 0; k < runs; k++) {
    const w = walk(s, atr, from, to, o, decide);
    nets[k] = w.net;
    wins += w.wins;
    trades += w.trades;
    if (w.net >= like.net) asGood++;
  }
  nets.sort();
  // The rule itself counts as one of the runs, so the share is never zero.
  return { runs, median: nets[runs >> 1], winRate: trades ? wins / trades : 0, asGood: (asGood + 1) / (runs + 1) };
}

function part(s: BarSeries, atr: Float64Array, from: number, to: number, o: TestOpts, rule: Decide, tfMs: number, runs: number): PartResult {
  const values = new Float64Array(to - from);
  const list: TestTrade[] = [];
  const w = walk(s, atr, from, to, o, rule, values, (t) => {
    list.push(t);
    if (list.length > TRADES_KEPT) list.shift();
  });
  const c = o.costBps / 10_000;
  const grow = s.c[to - 1] / s.o[from];
  const every = Math.max(1, Math.ceil(values.length / CURVE_POINTS));
  const curve = [1];
  for (let i = every - 1; i < values.length - 1; i += every) curve.push(values[i]);
  curve.push(values[values.length - 1]);
  return {
    from: s.t[from],
    to: s.t[to - 1] + tfMs,
    bars: to - from,
    net: w.net,
    gross: w.gross,
    hold: grow - 1 - c - c * grow,
    maxFall: w.maxFall,
    trades: w.trades,
    wins: w.wins,
    perTrade: w.trades ? w.grossSum / w.trades : 0,
    costPerTrade: w.trades ? w.costSum / w.trades : 0,
    losingRun: w.losingRun,
    random: randomRuns(s, atr, from, to, o, w, runs),
    curve,
    list,
  };
}

/** Both parts of the history, or null when there is too little of it. The later one starts with nothing open. */
export function realTest(cfg: StrategyConfig, s: BarSeries, tf: Timeframe, o: TestOpts, runs = RANDOM_RUNS): { first: PartResult; later: PartResult } | null {
  if (s.n < MIN_BARS) return null;
  const atr = new Float64Array(s.n);
  atrLine(s.h, s.l, s.c, s.n, ATR_LEN, atr);
  const rule = ruleOf(cfg, s);
  const cut = WARMUP + Math.floor((s.n - WARMUP) * FIRST_PART);
  return { first: part(s, atr, WARMUP, cut, o, rule, TF_MS[tf], runs), later: part(s, atr, cut, s.n, o, rule, TF_MS[tf], runs) };
}

/** How likely the best of `tests` tries looks at least this good by luck alone. */
export const luckAfter = (asGood: number, tests: number): number => 1 - Math.pow(1 - Math.min(1, asGood), Math.max(1, tests));

export interface Verdict {
  tone: "info" | "warning" | "success";
  title: string;
  text: string;
}

const times = (p: number) => (p < 0.01 ? "less than 1 in 100" : `about ${Math.round(p * 100)} in 100`);

/** One plain reading of a part. `tests` is how many settings were tried (first part) or looked at (later part). */
export function verdictOf(r: PartResult, tests: number, later: boolean): Verdict {
  if (r.trades === 0 || !r.random) return { tone: "info", title: "The rule never traded here", text: "No candle met its conditions in this stretch, so there is nothing to judge." };
  if (r.trades < MIN_TRADES)
    return { tone: "info", title: "Too few trades to tell", text: `${r.trades === 1 ? "One trade" : `${r.trades} trades`} can turn out well or badly by luck alone. Below ${MIN_TRADES} trades a result says little, whatever it is.` };
  if (r.net <= 0) {
    return r.gross > 0
      ? { tone: "warning", title: "The costs took more than the rule made", text: "Before costs the trades ended with a gain, but trading cost more than that." }
      : { tone: "warning", title: "It lost money here", text: "The trades ended with a loss even before costs, and the costs came on top." };
  }
  const luck = luckAfter(r.random.asGood, tests);
  const tried = tests > 1 ? `, counting the ${tests} settings ${later ? "looked at here" : "you have tried"}` : "";
  if (luck > 0.05)
    return { tone: "info", title: "It made money, but luck explains it", text: `Entries at random moments do as well in ${times(luck)} cases${tried}. That is not enough to believe in the rule.` };
  return later
    ? { tone: "success", title: "It held up on the later part", text: `Random entries do as well in ${times(luck)} cases${tried}. That is rare, and still no promise: the next months can be different. Try it with practice money first.` }
    : { tone: "info", title: "Better than random entries here", text: `They do as well in ${times(luck)} cases${tried}. The part kept back is the real check.` };
}

/** Binance opened then; no market here has older candles. */
const OLDEST = Date.UTC(2017, 6, 14);
export const reachesAll = (tf: Timeframe, count: number, now = Date.now()): boolean => count * TF_MS[tf] >= now - OLDEST;

/** How many candles can be asked for: Hyperliquid has fewer, and nothing beyond the first length that reaches everything. */
export function lengthsFor(m: MarketRef, tf: Timeframe): number[] {
  const all = m.source === "hyperliquid" ? [2000, HL_MOST] : [2000, 6000, 20_000];
  const end = all.findIndex((n) => reachesAll(tf, n));
  return end < 0 ? all : all.slice(0, end + 1);
}

/** The newest finished candles, up to `count`, read backwards, a few pages at a time. */
export async function loadHistory(m: MarketRef, tf: Timeframe, count: number, signal: AbortSignal, progress: (n: number) => void, now = Date.now()): Promise<BarSeries> {
  const s = new BarSeries(count);
  const step = TF_MS[tf];
  // Everything before the candle still being made.
  let before = Math.floor(now / step) * step;
  while (s.n < count) {
    const pages = Math.min(PAGES_AT_ONCE, Math.ceil((count - s.n) / PAGE_BARS));
    const got = await Promise.all(Array.from({ length: pages }, (_, k) => fetchBars(m, tf, before - k * PAGE_BARS * step, signal)));
    signal.throwIfAborted();
    // Newest first. Where the exchange has a hole a page reaches further back; what the next one repeats is dropped.
    for (const rows of got) if (s.prepend(rows) === 0) return s;
    before = s.t[0];
    progress(s.n);
  }
  return s;
}
