// A past stretch of a market for practice mode: the candles before the start,
// which are shown, and the ones after it, which stay hidden until their turn.

import { validBar, type Bar } from "./bars";
import { PAGE_BARS, TF_MS, fetchBars, type MarketRef, type Timeframe } from "./feeds";

const DAY = 86_400_000;
/** Candles shown before the first hidden one. */
const CONTEXT = 500;
/** Hyperliquid gives away only the last 5000 candles of each length. */
const HL_BARS = 5000;

/** Candles from `from` on, oldest first, and only finished ones: the running candle would change under the person. */
export function finished(rows: readonly Bar[], from: number, tfMs: number, now: number): Bar[] {
  return rows.filter((b) => validBar(b) && b.t >= from && b.t + tfMs <= now);
}

/** The hidden candles from `from` on. Empty when the present is reached. */
export async function ahead(m: MarketRef, tf: Timeframe, from: number, signal?: AbortSignal): Promise<Bar[]> {
  const ms = TF_MS[tf];
  if (from + ms > Date.now()) return [];
  return finished(await fetchBars(m, tf, from + PAGE_BARS * ms, signal), from, ms, Date.now());
}

export async function openPast(m: MarketRef, tf: Timeframe, start: number, signal?: AbortSignal): Promise<{ shown: Bar[]; hidden: Bar[] }> {
  const ms = TF_MS[tf];
  const from = Math.ceil(start / ms) * ms;
  const [before, hidden] = await Promise.all([fetchBars(m, tf, from, signal), ahead(m, tf, from, signal)]);
  return { shown: before.filter((b) => validBar(b) && b.t < from).slice(-CONTEXT), hidden };
}

/** How far back a random start may lie, and how close to today. */
export function startRange(m: MarketRef, tf: Timeframe, now: number): { min: number; max: number } {
  const ms = TF_MS[tf];
  const max = now - Math.max(DAY, 300 * ms);
  const reach = m.source === "hyperliquid" ? (HL_BARS - 200) * ms : 2 * 365 * DAY;
  return { min: Math.min(max, now - reach), max };
}

/** A random moment in that range, on a full hour. */
export function surprise(m: MarketRef, tf: Timeframe, now: number, random = Math.random()): number {
  const { min, max } = startRange(m, tf, now);
  return Math.floor((min + random * (max - min)) / 3_600_000) * 3_600_000;
}
