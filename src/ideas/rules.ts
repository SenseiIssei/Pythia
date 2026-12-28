// The rules behind the ideas: plain arithmetic on closed 1 hour candles, no AI.
// Each looks at the last closed candle and those before it, never at a later
// one. Only what goes up is an idea, because Chartaurus's orders buy and sell spot;
// what goes down is told to whoever holds that coin (own.ts).

import type { BarSeries } from "../trading/bars";
import { TF_MS } from "../trading/feeds";
import { emaLine } from "../trading/indicators";
import { LOOKBACK, closedCount, hitsAt, usualRange } from "../trading/scan";

export const TF = "1h";
export const HOUR = TF_MS[TF];
const DAY = 24 * HOUR;

/** In this order: the first one that fits names the idea, the others are added to its reasons. */
export const RULES = ["pattern", "breakout", "level", "move", "volume", "trend"] as const;
export type RuleId = (typeof RULES)[number];

/** Stop and target in usual candles, the same for every rule, so that the results compare. */
export const STOP = 4;
export const TARGET = 6;
/** What reached neither by then is closed. */
export const HOLD = 72;

const FAST = 24;
const SLOW = 96;
/** Candles before a slow average has forgotten where it began. */
const SETTLED = 250;
/** A usual candle below 0.02 % is a coin that is a dollar; above 10 % nothing about it is usual. */
const STILL = 0.0002;
const WILD = 0.1;

export interface Look {
  /** Index of the last closed candle. */
  i: number;
  /** The price now, the last one the exchange gave. */
  price: number;
  /** A usual candle's range, in price. */
  usual: number;
  /** Up and down, the rules that fit the last closed candle. */
  up: RuleId[];
  down: RuleId[];
  /** Yesterday's high and low; null when a candle of it is missing. */
  yesterday: { h: number; l: number } | null;
  /** The shorter average is above the longer one; null with too few candles. */
  trendUp: boolean | null;
  /** The last closed candle's volume, in usual ones. */
  volume: number;
  /** What the price did in the last 24 candles, as a fraction. */
  day: number;
}

let fast = new Float64Array(0);
let slow = new Float64Array(0);
const sorted = new Float64Array(LOOKBACK);

/** 1 or -1 when the candle `i` is the day's first close beyond yesterday's high or low. */
function levelBreak(s: BarSeries, i: number, y: { h: number; l: number }): 1 | -1 | 0 {
  const from = s.indexAt(Math.floor(s.t[i] / DAY) * DAY);
  const side = (k: number) => (s.c[k] > y.h ? 1 : s.c[k] < y.l ? -1 : 0);
  const now = side(i);
  if (now === 0) return 0;
  for (let k = Math.max(0, from); k < i; k++) if (side(k) === now) return 0;
  return now;
}

function yesterdayOf(s: BarSeries, i: number): { h: number; l: number } | null {
  const today = Math.floor(s.t[i] / DAY) * DAY;
  const a = s.indexAt(today - DAY);
  const b = s.indexAt(today - HOUR);
  if (a < 0 || s.t[a] !== today - DAY || b - a !== 23) return null;
  let h = -Infinity;
  let l = Infinity;
  for (let k = a; k <= b; k++) {
    h = Math.max(h, s.h[k]);
    l = Math.min(l, s.l[k]);
  }
  return { h, l };
}

/** What one market shows at `now`; null when its candles are too few, too old or not worth a look. */
export function look(s: BarSeries, now: number): Look | null {
  const n = closedCount(s, HOUR, now);
  const i = n - 1;
  // The running candle has to be there: its price is the entry.
  if (i < LOOKBACK + 1 || n === s.n || s.t[i] + HOUR !== s.t[n]) return null;
  const price = s.c[n];
  const usual = usualRange(s, n);
  if (!(usual / price >= STILL && usual / price <= WILD)) return null;

  const up: RuleId[] = [];
  const down: RuleId[] = [];
  const rose = s.c[i] > s.c[i - 1];
  for (const h of hitsAt(s, i, HOUR, "utc")) {
    if (h.kind === "high") up.push("breakout");
    else if (h.kind === "low") down.push("breakout");
    else if (h.kind === "volume" || h.kind === "move") (rose ? up : down).push(h.kind);
  }
  const yesterday = yesterdayOf(s, i);
  const broke = yesterday ? levelBreak(s, i, yesterday) : 0;
  if (broke !== 0) (broke > 0 ? up : down).push("level");

  let trendUp: boolean | null = null;
  if (n >= SETTLED) {
    if (fast.length < n) {
      fast = new Float64Array(s.cap);
      slow = new Float64Array(s.cap);
    }
    emaLine(s.c, n, FAST, fast);
    emaLine(s.c, n, SLOW, slow);
    trendUp = fast[i] > slow[i];
    if (trendUp !== fast[i - 1] > slow[i - 1]) (trendUp ? up : down).push("trend");
  }
  sorted.set(s.v.subarray(i - LOOKBACK, i));
  sorted.sort();
  const middle = (sorted[LOOKBACK / 2 - 1] + sorted[LOOKBACK / 2]) / 2;
  const order = (a: RuleId, b: RuleId) => RULES.indexOf(a) - RULES.indexOf(b);
  return {
    i,
    price,
    usual,
    up: up.sort(order),
    down: down.sort(order),
    yesterday,
    trendUp,
    volume: middle > 0 ? s.v[i] / middle : 0,
    day: price / s.c[n - FAST] - 1,
  };
}

export const stopOf = (p: number, usual: number) => p - STOP * usual;
export const targetOf = (p: number, usual: number) => p + TARGET * usual;

/** What a trade leaves, as a fraction, when each side costs `side` bps of its amount. */
export const netOf = (entry: number, exit: number, side: number) => (exit / entry) * (1 - side / 10_000) - (1 + side / 10_000);

export interface Outcome {
  how: "target" | "stop" | "time";
  /** After costs, as a fraction. */
  net: number;
}

export interface Bet {
  /** Entry, a usual candle at that moment, and the costs of one side, bps. */
  p: number;
  u: number;
  c: number;
}

/** Share of the gain at the target that the costs of both sides take. */
export const costShare = (b: Bet) => (2 * b.c) / 10_000 / ((TARGET * b.u) / b.p);

/**
 * How a bet ended that was entered while the candle `bar` was running. The
 * rules lean against it: stop and target in one candle count as the stop, a
 * jumped stop fills at the open behind it, a target only when the price went
 * through. "open": not over yet. "missing": these candles do not reach back.
 */
export function settle(b: Bet, bar: number, s: BarSeries, now: number): Outcome | "open" | "missing" {
  const n = closedCount(s, HOUR, now);
  let k = s.indexAt(bar);
  if (k < 0 || s.t[k] !== bar) return "missing";
  const stop = stopOf(b.p, b.u);
  const target = targetOf(b.p, b.u);
  const last = bar + (HOLD - 1) * HOUR;
  let close = b.p;
  for (let first = true; k < n && s.t[k] <= last; k++, first = false) {
    if (s.l[k] <= stop) return { how: "stop", net: netOf(b.p, first ? stop : Math.min(stop, s.o[k]), b.c) };
    if (s.h[k] > target) return { how: "target", net: netOf(b.p, target, b.c) };
    close = s.c[k];
  }
  return now >= last + HOUR && n > 0 && s.t[n - 1] >= last ? { how: "time", net: netOf(b.p, close, b.c) } : "open";
}

/** The running candle has been at the stop or the target already: what comes after the entry could not be told apart. */
export const spent = (b: Bet, s: BarSeries) => s.l[s.n - 1] <= stopOf(b.p, b.u) || s.h[s.n - 1] > targetOf(b.p, b.u);
