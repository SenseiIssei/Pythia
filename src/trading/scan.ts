// What the scanner looks for in one market, one closed candle at a time. Every
// check uses that candle and those before it, never a later one, so a hit in
// the list is what could be seen when the candle closed.

import type { BarSeries } from "./bars";

export type HitKind = "high" | "low" | "openHigh" | "openLow" | "volume" | "move" | "own";

export interface Hit {
  kind: HitKind;
  /** volume and move: how many times the usual. */
  times?: number;
  /** own: the person's rule that holds, by id and name. */
  rule?: string;
  name?: string;
}

/** Candles a breakout looks back over, and those that say what volume is usual. */
export const LOOKBACK = 50;
const ATR_BARS = 14;
const VOLUME_TIMES = 5;
const MOVE_TIMES = 2.5;
const OPENING_MS = 30 * 60_000;
const DAY_MS = 86_400_000;

/** Which day an opening range belongs to: coins never close, shares open in New York. */
export type Opening = "utc" | "newYork";

let newYork: Intl.DateTimeFormat | null = null;

/** When the trading day that holds `t` began; null while the New York exchange is closed. Its holidays are not known here. */
export function openingOf(t: number, kind: Opening): number | null {
  if (kind === "utc") return Math.floor(t / DAY_MS) * DAY_MS;
  newYork ??= new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", weekday: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  const p: Record<string, string> = {};
  for (const x of newYork.formatToParts(t)) p[x.type] = x.value;
  const min = Number(p.hour) * 60 + Number(p.minute);
  if (p.weekday === "Sat" || p.weekday === "Sun" || min < 570 || min >= 960) return null;
  return Math.floor(t / 60_000) * 60_000 - (min - 570) * 60_000;
}

/** The average range of the ATR_BARS candles before `i`. */
export function usualRange(s: BarSeries, i: number): number {
  let sum = 0;
  for (let k = i - ATR_BARS; k < i; k++) sum += Math.max(s.h[k] - s.l[k], Math.abs(s.h[k] - s.c[k - 1]), Math.abs(s.l[k] - s.c[k - 1]));
  return sum / ATR_BARS;
}

const scratch = new Float64Array(LOOKBACK);

/** The middle volume of the candles before `i`: one earlier burst does not move it. */
export function usualVolume(s: BarSeries, i: number): number {
  scratch.set(s.v.subarray(i - LOOKBACK, i));
  scratch.sort();
  return (scratch[LOOKBACK / 2 - 1] + scratch[LOOKBACK / 2]) / 2;
}

function extreme(x: Float64Array, from: number, to: number, sign: 1 | -1): number {
  let e = -Infinity;
  for (let k = from; k < to; k++) e = Math.max(e, sign * x[k]);
  return e;
}

/** The first close beyond the day's first half hour, on either side. */
function openingBreak(s: BarSeries, i: number, tfMs: number, kind: Opening): "openHigh" | "openLow" | null {
  const open = openingOf(s.t[i], kind);
  if (open == null || tfMs > OPENING_MS || s.t[i] < open + OPENING_MS) return null;
  const a = s.indexAt(open);
  const n = OPENING_MS / tfMs;
  // Every candle of the half hour has to be there, or the range is a guess.
  if (a < 0 || s.t[a] !== open || a + n > i || s.t[a + n - 1] !== open + OPENING_MS - tfMs) return null;
  const hi = extreme(s.h, a, a + n, 1);
  const lo = -extreme(s.l, a, a + n, -1);
  const up = s.c[i] > hi;
  if (!up && !(s.c[i] < lo)) return null;
  for (let k = a + n; k < i; k++) if (up ? s.c[k] > hi : s.c[k] < lo) return null;
  return up ? "openHigh" : "openLow";
}

/** What stands out in the closed candle `i`; empty for most. */
export function hitsAt(s: BarSeries, i: number, tfMs: number, kind: Opening): Hit[] {
  // One more candle than the window: a breakout must be new.
  if (i < LOOKBACK + 1 || i >= s.n) return [];
  const out: Hit[] = [];
  for (const sign of [1, -1] as const) {
    const x = sign === 1 ? s.h : s.l;
    if (sign * s.c[i] > extreme(x, i - LOOKBACK, i, sign) && sign * s.c[i - 1] <= extreme(x, i - 1 - LOOKBACK, i - 1, sign)) out.push({ kind: sign === 1 ? "high" : "low" });
  }
  const open = openingBreak(s, i, tfMs, kind);
  if (open) out.push({ kind: open });
  // Only the first loud candle: a busy hour is one event, not twelve.
  const vol = usualVolume(s, i);
  if (vol > 0 && s.v[i] >= VOLUME_TIMES * vol && s.v[i - 1] < VOLUME_TIMES * usualVolume(s, i - 1)) out.push({ kind: "volume", times: s.v[i] / vol });
  const range = usualRange(s, i);
  const body = Math.abs(s.c[i] - s.c[i - 1]);
  if (range > 0 && body >= MOVE_TIMES * range) out.push({ kind: "move", times: body / range });
  return out;
}

/** How many of the candles are closed: a newer one follows, or their time is over. */
export function closedCount(s: BarSeries, tfMs: number, now: number): number {
  return s.n > 0 && s.t[s.n - 1] + tfMs > now ? s.n - 1 : s.n;
}

/** What a person reads. */
export function hitText(h: Hit): string {
  const x = h.times == null ? "" : h.times >= 10 ? h.times.toFixed(0) : h.times.toFixed(1);
  switch (h.kind) {
    case "high":
      return `Above the high of the last ${LOOKBACK} candles`;
    case "low":
      return `Below the low of the last ${LOOKBACK} candles`;
    case "openHigh":
      return "Above the day's first half hour";
    case "openLow":
      return "Below the day's first half hour";
    case "volume":
      return `Volume ${x} times the usual`;
    case "move":
      return `Moved ${x} times a usual candle`;
    case "own":
      return `Your rule: ${h.name ?? ""}`;
  }
}
