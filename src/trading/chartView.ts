// The arithmetic of the chart that does not need a canvas: round axis steps,
// how many decimals a price gets, where the time labels go.

import type { BarSeries } from "./bars";

/** A round step (1, 2, 2.5, 5 times a power of ten) that splits `range` into about `count` parts. */
export function niceStep(range: number, count: number): number {
  if (!(range > 0) || !(count > 0)) return 1;
  const raw = range / count;
  const p = 10 ** Math.floor(Math.log10(raw));
  const m = raw / p;
  return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10) * p;
}

/** Decimals that show a step of this size: 0.25 needs two, 500 none. */
export function stepDigits(step: number): number {
  if (!(step > 0) || !Number.isFinite(step)) return 2;
  for (let d = 0; d <= 10; d++) {
    const x = step * 10 ** d;
    if (Math.abs(x - Math.round(x)) < 1e-6 * Math.max(1, x)) return d;
  }
  return 10;
}

/** Decimals for a price on its own: five meaningful digits, two at least, none lost on tiny coins. */
export function priceDigits(p: number): number {
  if (!(p > 0) || !Number.isFinite(p)) return 2;
  return Math.max(2, Math.min(12, 4 - Math.floor(Math.log10(p))));
}

/** "1.2M", "830K", "12.4": volumes in little space. */
export function shortNumber(x: number): string {
  if (!Number.isFinite(x)) return "n/a";
  const a = Math.abs(x);
  if (a >= 1e9) return `${(x / 1e9).toFixed(2)}B`;
  if (a >= 1e6) return `${(x / 1e6).toFixed(2)}M`;
  if (a >= 1e3) return `${(x / 1e3).toFixed(2)}K`;
  return x.toFixed(a >= 100 ? 0 : a >= 1 ? 2 : 4);
}

const MIN = 60_000;
const HOUR = 3_600_000;
const DAY = 86_400_000;
const TIME_STEPS = [MIN, 5 * MIN, 15 * MIN, 30 * MIN, HOUR, 2 * HOUR, 4 * HOUR, 6 * HOUR, 12 * HOUR, DAY, 2 * DAY, 7 * DAY, 14 * DAY, 30 * DAY, 90 * DAY, 180 * DAY, 365 * DAY];

/** The label step whose labels sit at least `minPx` apart. */
export function timeStep(tfMs: number, barW: number, minPx: number): number {
  const need = (minPx / barW) * tfMs;
  return TIME_STEPS.find((s) => s >= need && s >= tfMs) ?? 365 * DAY;
}

export interface TimeTick {
  i: number;
  t: number;
  /** The first candle of a new day (or, on day steps, of a new year): drawn stronger. */
  major: boolean;
}

/** The candles that get a time label between i0 and i1. `offsetMs` is local time minus UTC. */
export function timeTicks(s: BarSeries, i0: number, i1: number, step: number, offsetMs: (t: number) => number): TimeTick[] {
  const out: TimeTick[] = [];
  for (let i = Math.max(1, i0); i <= i1 && i < s.n; i++) {
    const a = s.t[i - 1] + offsetMs(s.t[i - 1]);
    const b = s.t[i] + offsetMs(s.t[i]);
    const newDay = Math.floor(a / DAY) !== Math.floor(b / DAY);
    if (step >= DAY) {
      if (Math.floor(a / step) !== Math.floor(b / step)) out.push({ i, t: s.t[i], major: new Date(a).getUTCFullYear() !== new Date(b).getUTCFullYear() });
    } else if (newDay || Math.floor(a / step) !== Math.floor(b / step)) {
      out.push({ i, t: s.t[i], major: newDay });
    }
  }
  return out;
}

/**
 * Where a moment sits on the candle axis, as a fractional index. Between two
 * candles it is interpolated, outside them it runs on at the candle length.
 */
export function timeToIndex(s: BarSeries, t: number, tfMs: number): number {
  if (s.n === 0) return 0;
  const i = s.indexAt(t);
  if (i < 0) return (t - s.t[0]) / tfMs;
  if (i === s.n - 1) return i + (t - s.t[i]) / tfMs;
  return i + (t - s.t[i]) / (s.t[i + 1] - s.t[i]);
}

/** The moment at a fractional index, the inverse of timeToIndex. */
export function indexToTime(s: BarSeries, x: number, tfMs: number): number {
  if (s.n === 0) return 0;
  if (x < 0) return s.t[0] + x * tfMs;
  if (x >= s.n - 1) return s.t[s.n - 1] + (x - (s.n - 1)) * tfMs;
  const i = Math.floor(x);
  return s.t[i] + (x - i) * (s.t[i + 1] - s.t[i]);
}

/** Distance from a point to a line segment, for picking a drawing. */
export function segmentDistance(px: number, py: number, ax: number, ay: number, bx: number, by: number): number {
  const dx = bx - ax;
  const dy = by - ay;
  const len = dx * dx + dy * dy;
  const k = len === 0 ? 0 : Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / len));
  return Math.hypot(px - ax - k * dx, py - ay - k * dy);
}
